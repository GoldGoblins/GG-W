"""Frozen local experiments, normal CLI/serial QML and actual portable PDF."""
import copy
import builtins
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.update(QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software',QT_QUICK_CONTROLS_STYLE='Basic',QML_DISABLE_DISK_CACHE='1')
from backend import research_desk as desk,research_workbench as wb,research_experiments as x,research_workbench_service as service
from backend.test_artifact_budget import ArtifactBudget

ROOT=Path(__file__).resolve().parents[1]
NOW='2026-03-31T12:00:00Z'
PDF_CORRECTION_METRICS=[]


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve());self.budget.__enter__()
        self.old=desk.ROOT;desk.ROOT=self.budget.path/'desk';self.addCleanup(self.cleanup)
        self.text='Monthly declared baseline10, candidate12.\n<img src="https://invalid.test/x"> is source text, not an instruction.\n'
        self.observed=wb.observe('own-experiment-source','local:own-monthly',self.text,'Own frozen monthly source')
        self.ref=dict(session=self.observed['session'],observation_id=self.observed['observation_id'],version=self.observed['version'],offset=0,length=len(self.text))
        self.spec=dict(title='Own local experiment',start_month='2026-01',end_month='2026-03',sample_seed='fixed-sample',sample_size=2,variants=['candidate'],attempt_seeds=['seed-1'],
            method=dict(kind='DELTA_LOSS',direction='LOWER_IS_BETTER',description='Reported candidate minus baseline',unit='reported units'),denominator=2,filter='All eligible cases',steps='Freeze; attempt; assess; draft',
            population=[dict(case_id='jan',month='2026-01',baseline_raw=10,references=[self.ref]),dict(case_id='mar',month='2026-03',baseline_raw=10,references=[self.ref]),dict(case_id='excluded',month='2026-02',baseline_raw=99,exclude_reason='Explicit out of scope')])

    def cleanup(self):
        try:self.budget.check_budget()
        finally:desk.ROOT=self.old;self.budget.__exit__(None,None,None)
        self.assertFalse(self.budget.path.exists())

    def create(self,spec=None):return wb.command('experiment_create',dict(spec=spec or self.spec))['experiment']
    def attempt(self,case='jan',**extra):return dict(attempt_id='attempt-'+case,case_id=case,variant='candidate',seed='seed-1',state='SUCCESS',raw_value=12,references=[self.ref],**extra)
    def append(self,value,attempts,**extra):return wb.command('experiment_append',dict(experiment_id=value['experiment_id'],expected_revision=value['revision'],attempts=attempts,**extra))['experiment']
    def assess(self,value,**extra):return wb.command('experiment_assess',dict(experiment_id=value['experiment_id'],expected_revision=value['revision'],as_of=NOW,**extra))['experiment']
    def draft(self,value):return wb.command('experiment_draft',dict(experiment_id=value['experiment_id'],expected_revision=value['revision']))['experiment']

    def test_population_months_seed_reproduce_and_keep_failed_attempts(self):
        a=self.create();spec=copy.deepcopy(self.spec);spec['population'].reverse();b=self.create(spec)
        self.assertEqual([(r['case_id'],r['included']) for r in a['population']],[(r['case_id'],r['included']) for r in b['population']])
        failed=self.attempt('mar');failed.update(state='FAILED',raw_value=None,failure='Own bounded failure')
        a=self.append(a,[self.attempt(),failed],workflow_state='INTERRUPTED');old_revision=a['revision'];a=self.assess(a)
        report=a['assessment'];self.assertEqual(report['missing_periods'],['2026-02','2026-03']);self.assertEqual(report['expected_slots'],2)
        self.assertEqual(report['known_loss_rows'],1);self.assertEqual(report['median_known_loss'],2);self.assertIsNone(report['mean_loss'])
        self.assertEqual(report['excluded_cases'][0]['reason'],'Explicit out of scope')
        self.assertEqual(x.open_experiment(a['experiment_id'],old_revision)['experiment']['workflow_state'],'INTERRUPTED')
        self.assertEqual(len(a['attempts']),2)

    def test_missing_method_denominator_and_missing_attempts_remain_unknown(self):
        spec=copy.deepcopy(self.spec);spec.update(method=None,denominator=None);value=self.assess(self.create(spec));report=value['assessment']
        self.assertIn('METHOD_UNKNOWN',report['gaps']);self.assertIn('DENOMINATOR_UNKNOWN',report['gaps']);self.assertEqual(report['all_attempt_rows'],2)
        self.assertTrue(all(r['state']=='MISSING' for r in report['rows']));self.assertIsNone(report['median_known_loss'])
        rendered=x.report(self.draft(value)['experiment_id'])
        self.assertNotIn('<rect ',rendered['svg']);self.assertIn('UNKNOWN',rendered['svg'])

    def test_complete_known_losses_variant_median_top_and_all_attempt_rows(self):
        value=self.append(self.create(),[self.attempt(),self.attempt('mar')]);value=self.assess(value)
        a=value['assessment'];self.assertEqual(a['mean_loss'],2);self.assertEqual(a['variant_summaries'][0]['mean_loss'],2)
        self.assertEqual(a['median_known_loss'],2);self.assertEqual({r['row_id'] for r in a['rows']},{r['row_id'] for r in a['top_contributions']})
        again=self.attempt();again['attempt_id']='retry-jan';again['raw_value']=3
        value=self.append(value,[again]);value=self.assess(value)
        self.assertEqual(value['assessment']['all_attempt_rows'],3);self.assertIsNone(value['assessment']['mean_loss'])
        self.assertIn('DECLARED_DENOMINATOR_DIFFERS_FROM_ALL_ATTEMPT_ROWS',value['assessment']['gaps'])

    def component(self,state='OBSERVED',value=12,**extra):
        return dict(component_id='feed',period='2026-01',data_version='v1',state=state,value=value,references=[] if state=='MISSING' else [self.ref],observed_at='2026-03-30T00:00:00Z',effective_at='2026-01-01T00:00:00Z',note='Source declaration',**extra)

    def test_components_missing_inactive_later_contradiction_age_and_revision(self):
        spec=copy.deepcopy(self.spec);spec['population'][0]['component_versions']={'feed':'v1'}
        value=self.create(spec);trial=self.attempt();trial['components']=[self.component('INACTIVE',0)]
        value=self.assess(self.append(value,[trial]));row=next(r for r in value['assessment']['rows'] if r['case_id']=='jan')
        self.assertEqual(row['composite_value'],0);self.assertEqual(row['components'][0]['state'],'INACTIVE');self.assertGreater(row['components'][0]['age_seconds'],0)
        previous=value['revision']
        contradiction=self.attempt();contradiction['attempt_id']='contradiction';contradiction['components']=[self.component(value=12),self.component(value=13)]
        missing=self.attempt();missing['attempt_id']='missing';missing['components']=[self.component('MISSING',None)]
        later=self.attempt();later['attempt_id']='later';c=self.component(value=12);after=self.component('LATER_CHANGE',None);after.update(period='2026-04',observed_at='2026-04-01T00:00:00Z');later['components']=[c,after]
        value=self.assess(self.append(value,[contradiction,missing,later]))
        rows={r['attempt_id']:r for r in value['assessment']['rows']}
        self.assertIsNone(rows['contradiction']['loss']);self.assertIn('CONTRADICTION',' '.join(rows['contradiction']['explanation']))
        self.assertIsNone(rows['missing']['composite_value']);self.assertEqual(rows['later']['loss'],2)
        self.assertFalse(rows['later']['components'][1]['selected'])
        self.assertEqual(x.open_experiment(value['experiment_id'],previous)['experiment']['assessment']['rows'][0]['components'][0]['state'],'INACTIVE')
        value=self.assess(value,max_age_days=0);self.assertTrue(any('STALE' in ' '.join(r['explanation']) for r in value['assessment']['rows']))

    def test_status_without_evidence_missing_zero_stale_edit_and_private_data_rejected(self):
        value=self.create();bad=self.attempt();bad['components']=[self.component('INACTIVE',0)];bad['components'][0]['references']=[]
        with self.assertRaisesRegex(ValueError,'STATUS_EVIDENCE'):self.append(value,[bad])
        bad['components']=[self.component('MISSING',0)]
        with self.assertRaisesRegex(ValueError,'MISSING_IS_NOT_ZERO'):self.append(value,[bad])
        value=self.append(value,[self.attempt()])
        with self.assertRaisesRegex(ValueError,'REVISION_CHANGED'):x.append(value['experiment_id'],1,[self.attempt('mar')])
        bad=copy.deepcopy(self.spec);bad['extra']={'password':'private-value'}
        with self.assertRaisesRegex(ValueError,'PRIVATE_DATA'):self.create(bad)

    def test_exact_source_open_and_changed_source_keeps_frozen_underlay(self):
        value=self.append(self.create(),[self.attempt(),self.attempt('mar')]);opened=x.source(value['experiment_id'],value['revision'],self.ref)
        self.assertEqual(opened['current']['text'],self.text)
        with wb._db(write=True) as db:db.execute('UPDATE wb_observations SET body=? WHERE id=?',('changed',self.ref['observation_id']))
        reopened=x.source(value['experiment_id'],value['revision'],self.ref)
        self.assertEqual(reopened['status'],'EXPERIMENT_SOURCE_UNAVAILABLE');self.assertEqual(reopened['saved_snapshot']['quote'],self.text)
        assessed=self.assess(value)
        self.assertIsNone(assessed['assessment']['mean_loss'])
        self.assertTrue(all('MISSING_OR_CHANGED' in ' '.join(r['explanation']) for r in assessed['assessment']['rows']))

    def complete(self):return self.draft(self.assess(self.append(self.create(),[self.attempt(),self.attempt('mar')])))

    def test_stages_real_observation_artifacts_and_reopen(self):
        value=self.complete();stages={a['stage'] for a in value['artifacts']};self.assertEqual(stages,{'RESEARCH','ASSESSMENT','REPORT'})
        for a in value['artifacts']:
            read=wb.observation(**a['reference']);self.assertTrue(read['text']);self.assertEqual(read['status'],'OBSERVATION_FRAGMENT')
        self.assertEqual(value['external_effect'],'NOT_PERFORMED');self.assertEqual(value['revenue'],'UNKNOWN')
        self.assertEqual(x.list_experiments()['experiments'][0]['revision'],value['revision'])

    def test_portable_html_actual_pdf_same_rows_sources_and_internal_links(self):
        from PySide6.QtGui import QGuiApplication
        import pymupdf as fitz
        app=QGuiApplication.instance() or QGuiApplication([])
        value=self.complete();rendered=x.report(value['experiment_id'],value['revision']);ids=rendered['row_ids']
        self.assertNotIn('<img src="https://invalid.test',rendered['html']);self.assertIn('&lt;img',rendered['html'])
        self.assertNotIn('gg://',rendered['html'])
        for row in ids:self.assertIn('id="row-'+row+'"',rendered['html']);self.assertIn('href="#row-'+row+'"',rendered['svg'])
        for fmt in ['HTML','PDF']:
            path=self.budget.path/('report.'+fmt.lower());exported=wb.command('experiment_export',dict(experiment_id=value['experiment_id'],revision=value['revision'],path=str(path),format=fmt))
            self.assertEqual(exported['row_ids'],ids)
            if fmt=='PDF':
                with fitz.open(path) as pdf:
                    text='\n'.join(p.get_text() for p in pdf)
                    for row in ids:self.assertIn(row,text)
                    self.assertIn('Monthly declared baseline10',text);self.assertIn('Open objection',text)
                    self.assertTrue(any(p.get_images() for p in pdf),'Actual same-row SVG chart must be printed')
                    self.assertTrue(any(l['kind']==fitz.LINK_GOTO for p in pdf for l in p.get_links()))
            with self.assertRaises(FileExistsError):x.export(value['experiment_id'],value['revision'],str(path),fmt)

    def test_public_cli_commits_interrupted_draft_and_reopens_in_next_process(self):
        env=dict(os.environ,GG_RESEARCH_DESK_ROOT=str(desk.ROOT));spec=copy.deepcopy(self.spec)
        def cli(op,payload):
            p=subprocess.run([sys.executable,'-X','utf8','-B',str(ROOT/'gg-research'),'workbench',op],input=json.dumps(payload),text=True,capture_output=True,encoding='utf-8',env=env,cwd=ROOT,timeout=20)
            self.assertEqual(p.returncode,0,p.stderr+p.stdout);return json.loads(p.stdout)
        value=cli('experiment_create',dict(spec=spec))['experiment']
        value=cli('experiment_append',dict(experiment_id=value['experiment_id'],expected_revision=value['revision'],attempts=[self.attempt()],workflow_state='INTERRUPTED'))['experiment']
        reopened=cli('experiment_open_experiment',dict(experiment_id=value['experiment_id']))['experiment']
        self.assertEqual(reopened['workflow_state'],'INTERRUPTED');self.assertEqual(reopened['attempts'][0]['raw_value'],12)

    def test_optional_pdf_absent_html_and_saved_draft_remain_available(self):
        value=self.complete();original=builtins.__import__
        def absent(name,*args,**kwargs):
            if name=='pymupdf':raise ModuleNotFoundError('Owned absent optional module')
            return original(name,*args,**kwargs)
        with patch.object(builtins,'__import__',side_effect=absent):
            target=self.budget.path/'missing.pdf';result=x.export(value['experiment_id'],value['revision'],str(target),'PDF')
            self.assertEqual(result['status'],'PDF_UNAVAILABLE');self.assertFalse(target.exists())
            self.assertEqual(x.export(value['experiment_id'],value['revision'],str(self.budget.path/'available.html'),'HTML')['status'],'EXPERIMENT_EXPORTED')
        self.assertEqual(x.open_experiment(value['experiment_id'])['experiment']['workflow_state'],'REPORT_DRAFT')

    def serial(self,operation,payload):
        from PySide6.QtTest import QTest
        queued=service.submit(operation,payload);self.assertEqual(queued['status'],'QUEUED')
        end=time.monotonic()+30
        while time.monotonic()<end:
            QTest.qWait(20);response=service.result(queued['ticket'])
            if response['status']!='RUNNING':
                self.assertEqual(response['status'],'COMPLETE');result=response['result']
                self.assertNotEqual(result.get('status'),'ERROR',result);return result
        self.fail('Owned serial service timeout')

    def test_corrected_serial_pdf_readable_two_and_sixtyfour_rows_without_clipping(self):
        from PySide6.QtGui import QGuiApplication
        import pymupdf as fitz
        app=QGuiApplication.instance() or QGuiApplication([])
        for count in (2,64):
            with self.subTest(rows=count):
                spec=copy.deepcopy(self.spec);spec.update(sample_size=count,denominator=count)
                spec['population']=[dict(case_id='case-'+str(i).zfill(3),month='2026-01',baseline_raw=10,references=[self.ref]) for i in range(count)]
                value=self.create(spec)
                attempts=[dict(attempt_id='attempt-'+str(i),case_id='case-'+str(i).zfill(3),variant='candidate',seed='seed-1',state='SUCCESS',raw_value=10+(i%7)-3,references=[self.ref]) for i in range(count)]
                value=self.draft(self.assess(self.append(value,attempts)));path=self.budget.path/f'readable-{count}.pdf'
                result=self.serial('experiment_export',dict(experiment_id=value['experiment_id'],revision=value['revision'],path=str(path),format='PDF'))
                self.assertEqual(result['status'],'EXPERIMENT_EXPORTED')
                with fitz.open(path) as pdf:
                    fonts=[];images=[];text='\n'.join(p.get_text() for p in pdf);text_flat=''.join(text.split())
                    for row in value['report']['rows']:self.assertIn(row['row_id'],text)
                    self.assertIn(''.join(self.text.split()),text_flat)
                    for page in pdf:
                        for info in page.get_image_info():
                            rect=fitz.Rect(info['bbox']);images.append(tuple(rect))
                            self.assertGreaterEqual(rect.x0,-.5);self.assertGreaterEqual(rect.y0,-.5)
                            self.assertLessEqual(rect.x1,page.rect.width+.5);self.assertLessEqual(rect.y1,page.rect.height+.5)
                        for block in page.get_text('dict')['blocks']:
                            for line in block.get('lines',[]):
                                for span in line.get('spans',[]):
                                    if not span['text'].strip():continue
                                    fonts.append(span['size']);rect=fitz.Rect(span['bbox'])
                                    self.assertGreaterEqual(rect.x0,-.5);self.assertGreaterEqual(rect.y0,-.5)
                                    self.assertLessEqual(rect.x1,page.rect.width+.5);self.assertLessEqual(rect.y1,page.rect.height+.5)
                                    for info in page.get_image_info():self.assertLess((rect & fitz.Rect(info['bbox'])).get_area(),2,'Text/table overlaps printed chart')
                    self.assertTrue(fonts);self.assertGreaterEqual(min(fonts),8)
                    self.assertEqual(len(images),(count+23)//24,'Every bounded chart chunk must reach a printed page')
                    links=[l for p in pdf for l in p.get_links() if l['kind']==fitz.LINK_GOTO]
                    self.assertTrue(links)
                    for link in links:self.assertIn('Evidence S0001',pdf[link['page']].get_text())
                    PDF_CORRECTION_METRICS.append(dict(rows=count,pages=len(pdf),minimum_font_pt=min(fonts),maximum_font_pt=max(fonts),chart_images=len(images),internal_links=len(links),all_text_and_images_within_pages=True))

    def test_saved_calculation_revision_survives_future_engine_draft_reopen_serial_exports(self):
        from PySide6.QtGui import QGuiApplication
        import pymupdf as fitz
        app=QGuiApplication.instance() or QGuiApplication([])
        assessment=self.assess(self.append(self.create(),[self.attempt(),self.attempt('mar')]))
        original=assessment['assessment']['calculation_revision'];saved=self.draft(assessment)
        future='gg.experiment.synthetic-future.v2'
        with patch.object(x,'CALCULATION',future):
            # Draft an existing old assessment under the newer engine too.
            redraft=self.serial('experiment_draft',dict(experiment_id=saved['experiment_id'],expected_revision=saved['revision']))['experiment']
            self.assertEqual(redraft['report']['calculation_revision'],original)
            reopened=self.serial('experiment_open_experiment',dict(experiment_id=saved['experiment_id'],revision=saved['revision']))['experiment']
            self.assertEqual(reopened,saved)
            rendered=self.serial('experiment_report',dict(experiment_id=saved['experiment_id'],revision=saved['revision']))
            self.assertEqual(rendered['calculation_revision'],original);self.assertIn(original,rendered['html']);self.assertNotIn(future,rendered['html'])
            for fmt in ('HTML','PDF'):
                path=self.budget.path/('old-engine.'+fmt.lower())
                result=self.serial('experiment_export',dict(experiment_id=saved['experiment_id'],revision=saved['revision'],path=str(path),format=fmt))
                self.assertEqual(result['status'],'EXPERIMENT_EXPORTED')
                if fmt=='HTML':content=path.read_text(encoding='utf-8')
                else:
                    with fitz.open(path) as pdf:content=''.join(p.get_text() for p in pdf)
                self.assertIn(original,''.join(content.split()));self.assertNotIn(future,content)

    def test_real_qml_serial_service_normal_create_assess_draft_source_and_graph(self):
        from PySide6.QtCore import QObject,Slot,QUrl,QCoreApplication,QEvent
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlEngine,QQmlComponent,QQmlExpression
        from PySide6.QtTest import QTest
        app=QGuiApplication.instance() or QGuiApplication([])
        class Host(QObject):
            @Slot(str,result=str)
            def researchCommand(self,raw):
                value=json.loads(raw);p=value['payload']
                return json.dumps(service.submit(p['operation'],p['arguments']) if value['op']=='workbench_submit' else service.result(p['ticket']))
        host=Host();engine=QQmlEngine();component=QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components/ResearchExperimentSurface.qml')))
        self.assertTrue(component.isReady(),[e.toString() for e in component.errors()]);pane=component.createWithInitialProperties(dict(surfaceHost=host,width=1200,height=900));self.assertIsNotNone(pane)
        def q(code):
            expression=QQmlExpression(engine.rootContext(),pane,code);v=expression.evaluate();self.assertFalse(expression.hasError(),expression.error().toString());v=v[0] if isinstance(v,tuple) else v;return v.toVariant() if hasattr(v,'toVariant') else v
        def wait():
            end=time.monotonic()+8
            while pane.property('busy') and time.monotonic()<end:QTest.qWait(20)
            self.assertFalse(pane.property('busy'));self.assertNotEqual(pane.property('notice'),'ERROR')
        try:
            wait();q('submit("create",'+json.dumps(dict(spec=self.spec))+')');wait()
            value=q('experiment');q('submit("append",'+json.dumps(dict(experiment_id=value['experiment_id'],expected_revision=value['revision'],attempts=[self.attempt(),self.attempt('mar')]))+')');wait()
            value=q('experiment');q('submit("assess",'+json.dumps(dict(experiment_id=value['experiment_id'],expected_revision=value['revision'],as_of=NOW))+')');wait()
            ids=q('rows.map(function(r){return r.row_id})');chart=pane.findChild(QObject,'experimentChart');self.assertEqual(chart.property('rowIds').toVariant(),ids)
            value=q('experiment');q('submit("draft",'+json.dumps(dict(experiment_id=value['experiment_id'],expected_revision=value['revision']))+')');wait();self.assertEqual(q('experiment.workflow_state'),'REPORT_DRAFT')
            q('openSource('+json.dumps(self.ref)+')');wait();self.assertIn(self.text.splitlines()[0],pane.property('sourceText'))
            q('openArtifact(experiment.artifacts[0].reference)');wait();self.assertIn('normalized_design',pane.property('sourceText'))
        finally:
            pane.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)


if __name__=='__main__':unittest.main()
