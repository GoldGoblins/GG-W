"""Versioned handoffs through actual FLOW admission, ACK, CLI and QML paths."""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from backend.flow_handoff import SCHEMA,HandoffError,PreparedHandoff,validate
from backend.flow_runtime import FlowRuntime
from backend.flow_tui import FlowService
from backend.test_artifact_budget import ArtifactBudget


def contract(sources=None,kind='DRAFT',review=False):
    return dict(schema=SCHEMA,kind=kind,sources=sources or [],done_when='Usable final report with exact evidence',
        next_action='Review the current draft',remaining_work=['Run exact source and input contract check'],
        require_sources=True,require_review=review)


def response(context,note='Useful processed draft',role='worker'):
    refs=[{k:v for k,v in row.items() if k in ('path','source_sha256','start_line','end_line')} for row in context['sources']]
    value=dict(summary='Useful versioned result',findings=['Exact frozen evidence'],artifacts=['source.txt'],
        verdict='APPROVE' if role=='reviewer' else 'COMPLETE',handoff=dict(note=note,
            decision='Keep this supported decision',next_action='Perform the remaining declared check',
            remaining_work=['Compare later against the same source revision'],source_refs=refs,
            input_revisions=[row['revision_sha256'] for row in context['inputs']]))
    if 'reflection' in context['contract']:
        reflection=context['contract']['reflection'];ids=[row['id'] for row in reflection['observations']]
        value['handoff']['reflection']=dict(interpretations=[dict(id='pattern',kind='RECURRING_PATTERN',
            text='Tentative recurring observation, open to user correction',observation_ids=ids)],
            questions=['Useful source-bound question '+str(index+1) for index in range(5)],
            thirty_day_plan=[dict(category=category,day_start=1+index*7,day_end=min(30,7+index*8),
                text='Tentative '+category+' proposal',observation_ids=ids) for index,category in enumerate(('STOP','HANDOFF','KEEP','ONLY_ME'))],
            corrections_applied=reflection['corrections'])
    return value


class FlowHandoffTests(unittest.TestCase):
    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve());self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.workspace=self.budget.path/'workspace';self.workspace.mkdir()
        self.raw=('Background line with bounded context\n'*3000+'Important evidence exactly in the middle\n'+'Other context\n'*3000).encode('utf-8')
        (self.workspace/'source.txt').write_bytes(self.raw)
        (self.workspace/'draft.md').write_text('Original external draft\n',encoding='utf-8')
        (self.workspace/'checklist.md').write_text('Required evidence\nUseful output\n',encoding='utf-8')
        self.sources=[]
        for path,kind,start,end in (('source.txt','RAW_SOURCE',3001,3001),('draft.md','DRAFT',1,1),('checklist.md','CHECKLIST',1,2)):
            self.sources.append(dict(path=path,kind=kind,source_sha256=hashlib.sha256((self.workspace/path).read_bytes()).hexdigest(),start_line=start,end_line=end))
        self.service=FlowService(self.budget.path/'flow.sqlite',providers={});self.addCleanup(self.service.close)
        self.store=self.service.store
        self.service.configure(dict(workspace=str(self.workspace),max_calls=20,max_inflight=2,retries=1))

    def reflection(self,previous=None,corrections=None):
        ref={k:v for k,v in self.sources[0].items() if k!='kind'};started=int(time.time())
        return dict(schema='gg.flow-reflection-contract.v1',observations=[dict(id='observation',
            text='My own declared observation, not an established personality trait',source_ref=ref)],
            previous_revision=previous,corrections=corrections or [],started_at=started,compare_at=started+30*86400)

    def plan(self,second=False,reflection=None):
        first=contract(self.sources)
        if reflection is not None:first['reflection']=reflection
        jobs=[dict(key='draft',prompt='Prepare useful source-bound draft',handoff_contract=first)]
        if second:
            other=contract(kind='NOTE')
            if reflection is not None:other['reflection']=reflection
            jobs.append(dict(key='revised',prompt='Revise exactly the prior draft',depends_on=['draft'],handoff_contract=other))
        self.service.import_plan(dict(request='Owned exact source handoff',jobs=jobs))
        run=self.service._selected;self.service._prepare_run(run)
        return run

    def claim(self,run):
        self.store.control(run,'resume');job=self.store.claim(run,'owned-handoff',1,30)[0]
        prepared=PreparedHandoff(self.store,job,self.store.run(run));prepared.record()
        return job,prepared

    def runtime(self,run,mutate=None):
        outer=self;calls=[]
        class Provider:
            def execute(provider,job,cancelled=None):
                handoff=job['_native_handoff'];packet=job['_native_role_inputs'];calls.append((job['key'],job['attempts']))
                with tempfile.TemporaryDirectory(dir=outer.budget.path) as scratch:
                    with packet.bound(Path(scratch)/'role'):
                        frozen=json.loads(packet.read_input('context.json'))
                        outer.assertEqual(frozen['prerequisites']['handoff'],handoff.context)
                        outer.assertTrue(any('Important evidence exactly in the middle' in row['excerpt'] for row in handoff.context['sources']))
                        output=response(handoff.context,'Useful '+job['key']+' draft revision '+str(job['attempts']),job['role'])
                        if mutate is not None:output=mutate(job,output)
                        packet.completion='COMPLETED'
                return dict(ok=True,output=output,handoff_receipt={'source_write_authority':'ALL'})
        runtime=FlowRuntime(self.store,{'codex':Provider()},lambda current:True,
            capacity_probe=lambda path,active,maximum:(maximum,'OWNED_CAPACITY'));self.addCleanup(runtime.close)
        runtime.start(run);deadline=time.monotonic()+5
        while time.monotonic()<deadline and runtime.status(run)['execution']['running']:time.sleep(.005)
        self.assertFalse(runtime.status(run)['execution']['running'])
        return runtime,calls

    def test_admission_rejects_private_unknown_and_mixed_uncontracted_steps(self):
        for value in (dict(contract(self.sources),unknown='ignored'),dict(contract(self.sources),sources=[dict(self.sources[0],path='.env')]),
                dict(contract(self.sources),sources=[dict(self.sources[0],source_sha256='wrong')])):
            with self.subTest(value=value):
                with self.assertRaises((ValueError,HandoffError)):validate(value)
        self.service.import_plan(dict(request='Mixed invalid plan',jobs=[dict(key='typed',prompt='typed',handoff_contract=contract(self.sources)),dict(key='untyped',prompt='untyped')]))
        with self.assertRaisesRegex(ValueError,'HANDOFF_ALL_WORKERS_REQUIRE_CONTRACT'):self.service._prepare_run(self.service._selected)
        self.assertEqual(self.store.run(self.service._selected)['calls'],0)

    def test_context_limit_fails_boundedly_instead_of_trimming_forever(self):
        run=self.plan();job=self.store.snapshot(run)['jobs'][0]
        current=self.store.run(run);current['scope']=dict(current['scope'],parent_goal='p'*4000,assistant_context='a'*4000)
        with self.assertRaisesRegex(HandoffError,'HANDOFF_CONTEXT_LIMIT'):
            self.service.runtime._context(job,current,dict(compact_but_large='x'*18000))

    def test_completed_but_unverified_legacy_input_cannot_prepare_a_typed_consumer(self):
        run=self.store.create_run('Owned missing input contract',self.service.config,{})
        ids=self.store.add_jobs(run,[dict(key='legacy',prompt='Legacy result'),dict(key='typed',prompt='Needs exact input',
            depends_on=['legacy'],handoff_contract=contract(self.sources))])
        self.store.control(run,'resume');legacy=self.store.claim(run,'legacy',1,30)[0]
        self.store.complete(legacy['id'],legacy['lease'],dict(ok=True,output=dict(summary='Ordinary result, no verified handoff')))
        consumer=self.store.claim(run,'typed',1,30)[0]
        with self.assertRaisesRegex(HandoffError,'HANDOFF_VERIFICATION_MISSING'):
            PreparedHandoff(self.store,consumer,self.store.run(run))
        self.assertEqual(self.store.job(ids[0])['state'],'COMPLETED')

    def test_normal_three_stage_handoff_preserves_exact_inputs_sources_and_draft_changes(self):
        run=self.plan(second=True);runtime,calls=self.runtime(run)
        self.assertEqual(runtime.status(run)['run']['state'],'COMPLETED')
        jobs=self.store.snapshot(run)['jobs'];final=next(row for row in jobs if row['role']=='integrator')
        receipt=self.service.detail(final['id'])['handoff']['accepted']
        self.assertEqual(receipt['contract']['kind'],'FINAL');self.assertEqual(receipt['source_write_authority'],'NONE')
        self.assertEqual({row['kind'] for row in receipt['sources']},{'RAW_SOURCE','DRAFT','CHECKLIST'})
        source=next(row for row in receipt['sources'] if row['kind']=='RAW_SOURCE')
        self.assertEqual(source['source_sha256'],hashlib.sha256(self.raw).hexdigest());self.assertEqual(source['start_line'],3001)
        self.assertEqual(source['excerpt'],'Important evidence exactly in the middle')
        for job in jobs:
            accepted=job['result']['handoff_receipt']
            self.assertEqual(accepted['context_sha256'],hashlib.sha256(__import__('backend.flow_handoff',fromlist=['encoded']).encoded(self.service.detail(job['id'])['handoff']['context'])).hexdigest())
            self.assertEqual(accepted['check_status'],'PASSED')
            self.assertEqual(accepted['attempts_until_acceptance'],1)
            self.assertGreaterEqual(accepted['runtime_context_utf8_bytes'],accepted['context_utf8_bytes'])
            self.assertIsNone(accepted['native_request_utf8_bytes'])
            for ref in accepted['inputs']:
                previous=self.store.job(ref['job_id'])['result']['handoff_receipt']
                self.assertEqual(ref['revision_sha256'],previous['revision_sha256'])
        self.assertTrue(any(row['draft_changed'] for row in receipt['draft_changes']))
        self.assertIn('input_revision',receipt['draft_changes'][0]);self.assertEqual(len(calls),4)

    def test_empty_missing_citation_wrong_revision_and_missing_native_context_cannot_ack(self):
        run=self.plan();job,prepared=self.claim(run);valid=response(prepared.context)
        cases=[dict(valid,summary=''),dict(valid,handoff={}),dict(valid,handoff=dict(valid['handoff'],source_refs=[])),
            dict(valid,handoff=dict(valid['handoff'],input_revisions=['f'*64]))]
        for output in cases:
            with self.subTest(output=output):
                with self.assertRaises(HandoffError):self.store.complete(job['id'],job['lease'],dict(ok=True,output=output))
                self.assertEqual(self.store.job(job['id'])['state'],'RUNNING')
                self.assertTrue(all(row['state']=='WAITING' for row in self.store.snapshot(run)['jobs'] if row['id']!=job['id']))
        self.store.db.execute('DELETE FROM flow_handoff_context WHERE job_id=?',(job['id'],))
        with self.assertRaisesRegex(HandoffError,'HANDOFF_VERIFICATION_MISSING'):
            self.store.complete(job['id'],job['lease'],dict(ok=True,output=valid))

    def test_retries_only_rejected_step_and_keeps_last_accepted_draft(self):
        run=self.plan(second=True)
        def mutate(job,output):
            if job['key']=='revised' and job['attempts']==1:output['handoff']['input_revisions']=['f'*64]
            return output
        runtime,calls=self.runtime(run,mutate)
        self.assertEqual(runtime.status(run)['run']['state'],'COMPLETED')
        self.assertEqual([row for row in calls if row[0]=='draft'],[('draft',1)])
        self.assertEqual([row for row in calls if row[0]=='revised'],[('revised',1),('revised',2)])
        job=next(row for row in self.store.snapshot(run)['jobs'] if row['key']=='revised')
        self.assertEqual(job['result']['handoff_receipt']['attempts_until_acceptance'],2)

    def test_disappeared_required_source_pauses_and_restores_exact_last_safe_step(self):
        run=self.plan(second=True);job,prepared=self.claim(run)
        self.store.complete(job['id'],job['lease'],dict(ok=True,output=response(prepared.context)))
        (self.workspace/'source.txt').unlink()
        runtime,calls=self.runtime(run)
        self.assertEqual(calls,[]);self.assertEqual(runtime.status(run)['run']['state'],'PAUSED')
        self.assertEqual(runtime.status(run)['run']['reason'],'HANDOFF_REQUIRED_SOURCE_MISSING')
        self.assertEqual(self.store.job(job['id'])['state'],'COMPLETED')
        self.assertEqual(self.service.detail(job['id'])['handoff']['accepted']['note'],'Useful processed draft')
        (self.workspace/'source.txt').write_bytes(self.raw)
        runtime.close();runtime,calls=self.runtime(run)
        self.assertEqual(runtime.status(run)['run']['state'],'COMPLETED')
        self.assertFalse(any(key=='draft' for key,attempt in calls))

    def test_source_change_after_provider_check_cannot_commit_or_release_successor(self):
        run=self.plan();job,prepared=self.claim(run)
        (self.workspace/'source.txt').write_text('Different source revision',encoding='utf-8')
        with self.assertRaisesRegex(HandoffError,'HANDOFF_REQUIRED_SOURCE_REVISION'):
            self.store.complete(job['id'],job['lease'],dict(ok=True,output=response(prepared.context)))
        self.assertEqual(self.store.job(job['id'])['state'],'RUNNING')
        self.assertTrue(all(row['state']=='WAITING' for row in self.store.snapshot(run)['jobs'] if row['id']!=job['id']))

    def test_reflection_requires_five_questions_observation_support_fixed_window_and_four_proposal_kinds(self):
        reflection=self.reflection();run=self.plan(reflection=reflection);job,prepared=self.claim(run)
        valid=response(prepared.context)
        for edit in ('personality','unsupported_observation','missing_question','missing_category','outside_window'):
            bad=copy.deepcopy(valid);value=bad['handoff']['reflection']
            if edit=='personality':value['interpretations'][0]['kind']='PERSONALITY'
            elif edit=='unsupported_observation':value['interpretations'][0]['observation_ids']=['invented']
            elif edit=='missing_question':value['questions'].pop()
            elif edit=='missing_category':value['thirty_day_plan'].pop()
            else:value['thirty_day_plan'][0]['day_end']=31
            with self.subTest(edit=edit):
                with self.assertRaisesRegex(HandoffError,'HANDOFF_REFLECTION_OUTPUT_INVALID'):
                    self.store.complete(job['id'],job['lease'],dict(ok=True,output=bad))
        invalid=dict(contract(self.sources),reflection=dict(reflection,compare_at=reflection['started_at']+31*86400))
        with self.assertRaisesRegex(HandoffError,'HANDOFF_REFLECTION_INVALID'):validate(invalid)
        self.store.complete(job['id'],job['lease'],dict(ok=True,output=valid))
        runtime,calls=self.runtime(run)
        self.assertEqual(runtime.status(run)['run']['state'],'COMPLETED')
        final=next(row for row in self.store.snapshot(run)['jobs'] if row['role']=='integrator')
        saved=self.service.detail(final['id'])['handoff']['accepted']['reflection']
        self.assertEqual(saved['personality_inference'],'NOT_ESTABLISHED');self.assertTrue(saved['proposals_only'])
        self.assertEqual(saved['contract']['compare_at'],reflection['compare_at'])
        self.assertEqual({row['category'] for row in saved['thirty_day_plan']},{'STOP','HANDOFF','KEEP','ONLY_ME'})

    def test_real_qml_user_correction_prepares_normal_plan_and_preserves_prior_revision_and_time_window(self):
        reflection=self.reflection();run=self.plan(reflection=reflection);runtime,calls=self.runtime(run)
        final=next(row for row in self.store.snapshot(run)['jobs'] if row['role']=='integrator');accepted=final['result']['handoff_receipt']
        runtime.close()
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen');os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic');os.environ['QML_DISABLE_DISK_CACHE']='1'
        from PySide6.QtCore import QObject,QUrl,QCoreApplication,QEvent,Slot
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlEngine,QQmlComponent
        app=QGuiApplication.instance() or QGuiApplication([]);service=self.service;root=Path(__file__).resolve().parents[1]
        class Host(QObject):
            imported=None
            @Slot(str,result=str)
            def flowTuiJobDetail(host,job_id):return json.dumps(service.detail(job_id))
            @Slot(str,result=str)
            def flowTuiImportPlan(host,raw):host.imported=json.loads(raw);return json.dumps(service.import_plan(host.imported))
        for name in ('FlowTuiHole.qml','AgentFlowSurface.qml'):
            with self.subTest(surface=name):
                self.service.select_run(run)
                engine=QQmlEngine();component=QQmlComponent(engine,QUrl.fromLocalFile(str(root/'qml/components'/name)))
                self.assertTrue(component.isReady(),[x.toString() for x in component.errors()]);host=Host()
                item=component.createWithInitialProperties({'width':1000,'height':800,'surfaceHost':host});self.assertIsNotNone(item)
                try:
                    flow=item if name=='FlowTuiHole.qml' else item.findChild(QObject,'flowTuiHost');app.processEvents();wrapper=engine.newQObject(flow)
                    value=wrapper.property('loadDetail').callWithInstance(wrapper,[engine.toScriptValue(final['id'])]);self.assertFalse(value.isError(),value.toString())
                    for text in ('Fem frågor','30-dagarsförslag','mönster och hypoteser'):
                        self.assertIn(text,flow.property('jobDetail'))
                    self.assertIsNotNone(flow.findChild(QObject,'flowReflectionPrepare'))
                    value=wrapper.property('prepareReflectionCorrection').callWithInstance(wrapper,[engine.toScriptValue('pattern'),engine.toScriptValue('User correction of the tentative pattern')])
                    self.assertTrue(value.toBool());self.assertEqual(self.store.run(run)['calls'],3)
                    value=wrapper.property('importJobs').callWithInstance(wrapper,[engine.toScriptValue(False)]);self.assertFalse(value.isError(),value.toString())
                    corrected=host.imported['jobs'][0]['handoff_contract']['reflection']
                    self.assertEqual(corrected['previous_revision']['revision_sha256'],accepted['revision_sha256'])
                    self.assertEqual(corrected['compare_at'],reflection['compare_at']);self.assertEqual(corrected['started_at'],reflection['started_at'])
                    self.assertEqual(self.store.run(self.service._selected)['calls'],0)
                finally:
                    item.deleteLater();component.deleteLater();engine.deleteLater();host.deleteLater()
                    QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);app.processEvents()
        target=self.service._selected;self.service._prepare_run(target);runtime,calls=self.runtime(target)
        self.assertEqual(runtime.status(target)['run']['state'],'COMPLETED')
        result=next(row for row in self.store.snapshot(target)['jobs'] if row['role']=='integrator')['result']['handoff_receipt']
        self.assertEqual(result['reflection']['user_corrections'],[dict(interpretation_id='pattern',text='User correction of the tentative pattern')])
        self.assertEqual(result['reflection']['contract']['previous_revision']['job_id'],final['id'])
        self.assertEqual(self.store.job(final['id'])['result']['handoff_receipt'],accepted)
        runtime.close();self.service.close()
        reopened=FlowService(self.budget.path/'flow.sqlite',providers={});self.addCleanup(reopened.close);reopened._selected=target
        corrected_job=next(row for row in reopened.store.snapshot(target)['jobs'] if row['role']=='integrator')
        self.assertEqual(reopened.detail(corrected_job['id'])['handoff']['accepted'],result)

    def test_prior_reflection_wrong_revision_and_other_client_are_denied_before_provider(self):
        reflection=self.reflection();run=self.plan(reflection=reflection);runtime,calls=self.runtime(run)
        final=next(row for row in self.store.snapshot(run)['jobs'] if row['role']=='integrator');accepted=final['result']['handoff_receipt']
        previous=dict(run_id=run,job_id=final['id'],revision_sha256='f'*64)
        corrected=dict(reflection,previous_revision=previous,corrections=[dict(interpretation_id='pattern',text='Owned user correction')])
        target=self.plan(reflection=corrected)
        self.store.control(target,'resume');job=self.store.claim(target,'owned-invalid-prior',1,30)[0]
        with self.assertRaisesRegex(HandoffError,'HANDOFF_REFLECTION_REVISION_INVALID'):PreparedHandoff(self.store,job,self.store.run(target))
        self.store.control(target,'cancel');self.store.bind_scope(run,dict(self.store.run(run)['scope'],operator_client='different-owned-client'))
        corrected['previous_revision']=dict(previous,revision_sha256=accepted['revision_sha256']);target=self.plan(reflection=corrected)
        self.store.control(target,'resume');job=self.store.claim(target,'owned-other-client',1,30)[0]
        with self.assertRaisesRegex(HandoffError,'HANDOFF_REFLECTION_NOT_OWNED'):PreparedHandoff(self.store,job,self.store.run(target))

    def test_normal_correction_import_rejects_shifted_window_before_new_run_or_dispatch(self):
        reflection=self.reflection();run=self.plan(reflection=reflection);runtime,calls=self.runtime(run);runtime.close()
        final=next(row for row in self.store.snapshot(run)['jobs'] if row['role']=='integrator')
        accepted=copy.deepcopy(final['result']['handoff_receipt'])
        previous=dict(run_id=run,job_id=final['id'],revision_sha256=accepted['revision_sha256'])
        original_counts=(self.store.db.execute('SELECT COUNT(*) FROM runs').fetchone()[0],
            self.store.db.execute('SELECT COUNT(*),SUM(calls) FROM runs').fetchone()[1],
            self.store.db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0])
        for shift in (-86400,86400):
            changed=dict(reflection,previous_revision=previous,started_at=reflection['started_at']+shift,
                compare_at=reflection['compare_at']+shift,corrections=[dict(interpretation_id='pattern',text='User correction must preserve the original comparison window')])
            with self.subTest(shift=shift):
                with self.assertRaisesRegex(HandoffError,'HANDOFF_REFLECTION_WINDOW_DRIFT'):
                    self.service.import_plan(dict(request='Rejected shifted correction',jobs=[dict(key='correction',prompt='Preserve prior dates',
                        handoff_contract=dict(contract(self.sources,kind='NOTE'),reflection=changed))]))
                self.assertEqual(self.service._selected,run)
                self.assertEqual((self.store.db.execute('SELECT COUNT(*) FROM runs').fetchone()[0],
                    self.store.db.execute('SELECT SUM(calls) FROM runs').fetchone()[0],
                    self.store.db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0]),original_counts)
                self.assertEqual(len(calls),3)
                self.assertEqual(self.store.job(final['id'])['result']['handoff_receipt'],accepted)
        valid=dict(changed,started_at=reflection['started_at'],compare_at=reflection['compare_at'])
        target=self.plan(reflection=valid);runtime,calls=self.runtime(target);runtime.close()
        self.assertEqual(self.store.run(target)['state'],'COMPLETED')
        final_valid=next(row for row in self.store.snapshot(target)['jobs'] if row['role']=='integrator')
        saved=final_valid['result']['handoff_receipt']['reflection']['contract']
        self.assertEqual((saved['started_at'],saved['compare_at']),(reflection['started_at'],reflection['compare_at']))
        self.assertEqual(self.store.job(final['id'])['result']['handoff_receipt'],accepted)

    def test_fork_and_model_switch_keep_original_accepted_revision_and_reject_old_note(self):
        run=self.plan(second=True);job,prepared=self.claim(run)
        self.store.complete(job['id'],job['lease'],dict(ok=True,output=response(prepared.context)))
        accepted=self.store.job(job['id'])['result']['handoff_receipt'];self.store.control(run,'pause')
        checkpoint=self.store.fork_checkpoint(run)['checkpoint'];cfg=copy.deepcopy(self.service.config)
        cfg['roles']['reviewer']['model']='owned-second-engine'
        cfg['roles']['integrator']['model']='owned-second-engine'
        target=self.store.fork_run(run,checkpoint,cfg);self.service._selected=target;self.service._prepare_run(target)
        runtime,calls=self.runtime(target)
        self.assertEqual(runtime.status(target)['run']['state'],'COMPLETED')
        self.assertFalse(any(key=='draft' for key,attempt in calls))
        revised=next(row for row in self.store.snapshot(target)['jobs'] if row['key']=='revised')
        ref=revised['result']['handoff_receipt']['inputs'][0]
        self.assertEqual(ref['revision_sha256'],accepted['revision_sha256'])
        self.assertEqual(ref['origin']['kind'],'SOURCE_RETAINED');self.assertEqual(ref['origin']['evidence_job'],job['id'])
        final=next(row for row in self.store.snapshot(target)['jobs'] if row['role']=='integrator')
        self.assertEqual(final['result']['handoff_receipt']['model'],'owned-second-engine')
        self.assertFalse(self.store.complete(job['id'],job['lease'],dict(ok=True,output=response(prepared.context,'Late old note'))))
        self.assertEqual(self.store.job(job['id'])['result']['handoff_receipt'],accepted)

    def test_actual_codex_adapter_requests_handoff_schema_from_native_context(self):
        from tests import test_flow_providers as fixtures
        from backend.flow_role_inputs import RoleInputs
        fixture=fixtures.ProviderTests('runTest');fixture.setUp();self.addCleanup(fixture.doCleanups)
        for name in ('source.txt','draft.md','checklist.md'):(fixture.workspace/name).write_bytes((self.workspace/name).read_bytes())
        self.service.configure(dict(workspace=str(fixture.workspace)));run=self.plan();job,prepared=self.claim(run)
        context=self.service.runtime._context(job,self.store.run(run),prepared.context)
        packet=RoleInputs(self.store,job,self.store.run(run),context)
        class FakeHandoffCodex(fixtures.FakeCodex):
            def __call__(runner,argv,**options):
                if 'sandbox' in argv and any('FLOW_ROLE_READ_OK' in str(arg) for arg in argv):
                    return 0,b'FLOW_ROLE_READ_OK\nFLOW_ROLE_INPUT_WRITE_DENIED\nFLOW_ROLE_ORIGINAL_READ_DENIED\nFLOW_ROLE_CANDIDATE_DENIED',b'','NONE'
                return super().__call__(argv,**options)
        fake=FakeHandoffCodex(stdout=fixtures.events(response(prepared.context)))
        provider=fixture.provider(fake,authorize=lambda effect:dict(task_id='fixture',target_object_id='flow.run.'+run,target_source_revision='fixture'))
        work=dict(job,workspace=str(fixture.workspace),context='{}',_native_role_inputs=packet,_native_handoff=prepared)
        result=provider.execute(work);self.assertTrue(result['ok'],result)
        self.assertIn('handoff',fake.schema['required'])
        self.assertEqual(fake.schema['properties']['handoff']['properties']['source_refs']['items']['enum'][0]['start_line'],3001)
        self.assertTrue(self.store.complete(job['id'],job['lease'],result))
        self.assertGreater(self.store.job(job['id'])['result']['handoff_receipt']['native_request_utf8_bytes'],len(context.encode('utf-8')))
        unbound=dict(work);unbound.pop('_native_handoff')
        self.assertEqual(provider.execute(unbound)['error'],'HANDOFF_NATIVE_INPUT_REQUIRED')

    def test_real_cli_and_both_qml_details_preserve_accepted_sources_and_pending_checks(self):
        from backend import flow_operator as operator
        from backend.platform_support import host_environment
        run=self.plan();runtime,calls=self.runtime(run)
        final=next(row for row in self.store.snapshot(run)['jobs'] if row['role']=='integrator')
        expected=self.service.detail(final['id'])['handoff']
        server=operator.FlowOperatorServer(self.budget.path/'endpoint');self.addCleanup(server.close)
        self.store.bind_scope(run,dict(self.store.run(run)['scope'],operator_client=server.client_id))
        env=host_environment(dict(os.environ));env.update(server.endpoint_environment());env['GG_DESKTOP_STATE_ROOT']=str(self.budget.path/'empty-state')
        root=Path(__file__).resolve().parents[1]
        child=subprocess.Popen([sys.executable,'-X','utf8','-B',str(root/'gg-flow'),'--timeout','3','detail',run,final['id']],cwd=root,env=env,
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                server.drain(lambda action,payload,binding:self.service.assistant_command(action,payload,binding,client_id=server.client_id))
                try:out,err=child.communicate(timeout=.02);break
                except subprocess.TimeoutExpired:pass
            else:self.fail('Owned handoff CLI did not settle')
            self.assertEqual(child.returncode,0,err.decode('utf-8','replace'));self.assertEqual(json.loads(out)['handoff'],expected)
        finally:
            if child.poll() is None:child.terminate();child.communicate(timeout=3)
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen');os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic');os.environ['QML_DISABLE_DISK_CACHE']='1'
        from PySide6.QtCore import QObject,QUrl,QCoreApplication,QEvent,Slot
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlEngine,QQmlComponent
        app=QGuiApplication.instance() or QGuiApplication([]);service=self.service
        class Host(QObject):
            @Slot(str,result=str)
            def flowTuiJobDetail(host,job_id):return json.dumps(service.detail(job_id))
        for name in ('FlowTuiHole.qml','AgentFlowSurface.qml'):
            with self.subTest(surface=name):
                engine=QQmlEngine();component=QQmlComponent(engine,QUrl.fromLocalFile(str(root/'qml/components'/name)))
                self.assertTrue(component.isReady(),[x.toString() for x in component.errors()]);host=Host()
                item=component.createWithInitialProperties({'width':1000,'height':800,'surfaceHost':host});self.assertIsNotNone(item)
                try:
                    flow=item if name=='FlowTuiHole.qml' else item.findChild(QObject,'flowTuiHost');app.processEvents()
                    wrapper=engine.newQObject(flow);value=wrapper.property('loadDetail').callWithInstance(wrapper,[engine.toScriptValue(final['id'])])
                    self.assertFalse(value.isError(),value.toString());shown=flow.property('jobDetail')
                    for text in ('Versionsbunden överlämning','Bearbetad anteckning','Senaste beslut','Exakt obligatorisk kontroll',
                            'Important evidence exactly in the middle','3001',expected['accepted']['revision_sha256']):self.assertIn(text,shown)
                finally:
                    item.deleteLater();component.deleteLater();engine.deleteLater();host.deleteLater()
                    QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);app.processEvents()


if __name__=='__main__':unittest.main()
