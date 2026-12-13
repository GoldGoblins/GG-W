"""Actual FLOW graph/event/host measurements with deterministic synthetic work."""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from backend.flow_runtime import FlowRuntime
from backend.flow_tui import FlowService
from tests import test_flow_handoff as handoff_tests


class FlowMetricsTests(unittest.TestCase):
    def setUp(self):
        self.f=handoff_tests.FlowHandoffTests('runTest');self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.service=self.f.service;self.store=self.f.store;self.budget=self.f.budget
        raw=json.dumps(list(range(1,9))).encode('utf-8');(self.f.workspace/'input.json').write_bytes(raw)
        self.f.sources.append(dict(path='input.json',kind='RAW_SOURCE',source_sha256=hashlib.sha256(raw).hexdigest(),start_line=1,end_line=1))
        self.actors=[];self.controls=[];self.summaries=[]

    def wait(self,predicate,timeout=5):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            value=predicate()
            if value:return value
            time.sleep(.002)
        self.fail('Owned metrics fixture exceeded its fixed bound')

    def start(self,layout='graph',fault=False,context='',deny_write=False,stop_key=None,prove_independent=False):
        self.service.configure(dict(retries=1 if layout=='loop' or stop_key else 0,max_calls=20,max_inflight=2))
        dependencies={'warm':[],'a':['warm'],'b':['a'],'c':['b']}
        if layout=='graph':dependencies=dict(dependencies,b=['warm'],c=['a','b'])
        contract=handoff_tests.contract(self.f.sources,kind='NOTE')
        contract['done_when']='Include exact middle-source evidence and the deterministic source total.'
        contract['remaining_work']=['Exception: this numerical fixture is not model-quality evidence.']
        jobs=[]
        for key in ('warm','a','b','c'):
            item=dict(key=key,prompt='Compute synthetic source component '+key,handoff_contract=copy.deepcopy(contract),depends_on=dependencies[key])
            if key==stop_key:item['role_contract']=dict(schema='gg.flow-role-contract.v1',mode='CANDIDATE_WRITER',input_files=[],output_files=['partial.md','pending.md'])
            jobs.append(item)
        self.service.import_plan(dict(request='Same deterministic frozen workload and output checks',jobs=jobs))
        run=self.service._selected;self.service._prepare_run(run)
        self.store.bind_scope(run,dict(self.store.run(run)['scope'],assistant_context=context))
        actor=self.actor(layout,fault,context,deny_write,stop_key,prove_independent)
        self.service.runtime.providers={'codex':actor};self.service.runtime.authorize=lambda current:True
        self.service._allowed=lambda current:self.service.runtime._allowed(current)
        self.service.start()
        if prove_independent:
            def independent():
                rows={row['key']:row for row in self.store.snapshot(run)['jobs']}
                return rows['b']['state'] in ('COMPLETED','FAILED') and rows['a']['state']=='RUNNING'
            self.wait(independent)
            actor.independent_completed_before_delayed_branch=True
            actor.release_delayed.set()
        return run,actor

    def actor(self,layout,fault,context,deny_write=False,stop_key=None,prove_independent=False):
        outer=self
        class Actor:
            def __init__(actor):
                actor.calls=[];actor.context_sizes=[];actor.a_started=threading.Event();actor.stop_started=threading.Event()
                actor.release_delayed=threading.Event()
                actor.independent_completed_before_delayed_branch=False
            def execute(actor,job,cancelled=None):
                actor.calls.append((job['key'],job['attempts']))
                packet=job['_native_role_inputs'];handoff=job['_native_handoff']
                with tempfile.TemporaryDirectory(prefix='gg-metrics-role-',dir=outer.budget.path) as directory:
                    with packet.bound(Path(directory)/'role'):
                        text=packet.read_input('context.json');delivered=json.loads(text)['prerequisites']
                        outer.assertEqual(delivered['assistant_context'],context)
                        outer.assertEqual(delivered['handoff'],handoff.context)
                        outer.assertTrue(any('Include exact middle-source evidence' in row['done_when'] for row in handoff.context['declared_constraints']))
                        outer.assertTrue(any('Exception:' in text for row in handoff.context['declared_constraints'] for text in row['remaining_work']))
                        outer.assertTrue(any(row['start_line']==3001 and 'Important evidence exactly in the middle' in row['excerpt'] for row in handoff.context['sources']))
                        actor.context_sizes.append(len(text.encode('utf-8')))
                        numbers=json.loads(next(row['excerpt'] for row in handoff.context['sources'] if row['path']=='input.json'))
                        if job['key']=='a':
                            actor.a_started.set();end=time.monotonic()+.18
                            while time.monotonic()<end:
                                if cancelled():return dict(ok=False,error='CANCELLED',retryable=True)
                                time.sleep(.002)
                            if prove_independent:
                                end=time.monotonic()+2
                                while not actor.release_delayed.wait(.002):
                                    if cancelled():return dict(ok=False,error='CANCELLED',retryable=True)
                                    if time.monotonic()>end:raise AssertionError('Owned delayed branch barrier exceeded its fixed bound')
                        if job['key']=='b' and layout=='graph':outer.assertTrue(actor.a_started.wait(1))
                        if job['key']==stop_key:
                            packet.write_candidate('partial.md','Saved before interruption');actor.stop_started.set()
                            end=time.monotonic()+3
                            while not cancelled() and time.monotonic()<end:time.sleep(.002)
                            if cancelled():
                                packet.completion='STOPPED';return dict(ok=False,error='CANCELLED',retryable=True)
                            raise AssertionError('Owned stop barrier must be released by cancellation')
                        if deny_write:
                            with outer.assertRaises(PermissionError):packet.write_candidate('outside.md','DENIED')
                        total=sum(numbers[:4]) if job['key']=='a' else sum(numbers[4:]) if job['key']=='b' else sum(numbers)
                        output=handoff_tests.response(handoff.context,'Synthetic source total '+str(total),job['role'])
                        if fault and job['key']=='b' and job['attempts']==1:output['handoff']['input_revisions']=['f'*64]
                        packet.completion='COMPLETED'
                        return dict(ok=True,output=output,usage=dict(input_tokens=20,cached_input_tokens=8,output_tokens=5),
                            format_validation='VALID',measurements={'model_compute_seconds':999,'monetary_cost':0})
        actor=Actor();self.actors.append(actor);return actor

    def settle(self,run):
        self.wait(lambda:not self.service.runtime.status(run)['execution']['running'])
        value=self.service.status(run);self.summaries.append(value['measurements']);return value

    def test_same_workload_chain_feedback_loop_graph_and_detected_faults(self):
        baseline=[];failed=[];measurements=[]
        for fault in (False,True):
            for layout in ('chain','loop','graph'):
                run,actor=self.start(layout,fault);state=self.settle(run);metrics=state['measurements']
                self.assertEqual(metrics['action_authority'],'NONE')
                self.assertIsNone(metrics['monetary_cost']['amount']);self.assertIsNone(metrics['model_compute']['seconds'])
                self.assertGreater(metrics['observed_dispatch_span_seconds'],0)
                rows={row['key']:row for row in self.store.snapshot(run)['jobs']}
                measurements.append(dict(layout=layout,fault_injected=fault,state=state['run']['state'],
                    dispatches=metrics['dispatches'],retries=metrics['retries'],accepted_results=metrics['completed_current_results'],
                    critical_seconds=metrics['critical_path']['seconds'],critical_nodes=metrics['critical_path']['nodes'],
                    critical_state=metrics['critical_path']['state'],observed_span_seconds=metrics['observed_dispatch_span_seconds'],
                    money_state=metrics['monetary_cost']['state']))
                if not fault:
                    self.assertEqual(state['run']['state'],'COMPLETED')
                    self.assertEqual(metrics['critical_path']['state'],'COMPLETE_OBSERVED_GRAPH')
                    self.assertGreater(metrics['critical_path']['seconds'],0)
                    self.assertEqual(metrics['completed_current_results'],6)
                    path=[row['key'] for row in metrics['critical_path']['path']]
                    if layout=='graph':self.assertEqual(len([key for key in path if key in ('a','b')]),1)
                    else:self.assertTrue({'a','b'}<=set(path))
                    baseline.append(metrics)
                else:
                    expected='COMPLETED' if layout=='loop' else 'FAILED'
                    self.assertEqual(state['run']['state'],expected)
                    node=self.service.detail(rows['b']['id'])['measurements']
                    self.assertTrue(any(row['code']=='HANDOFF_OUTPUT_INVALID' for row in node['events']['failures']))
                    local=[span for trace in node['host_intervals'] for span in trace['phases'] if span['phase']=='verification' and span['error_code']=='HANDOFF_OUTPUT_INVALID']
                    self.assertTrue(local,'Error must have its actual host-check source')
                    if layout=='loop':
                        self.assertEqual([row for row in actor.calls if row[0]=='b'],[('b',1),('b',2)])
                        self.assertEqual(metrics['retries'],1);self.assertEqual(metrics['dispatches'],7)
                    else:
                        self.assertEqual(rows['c']['state'],'BLOCKED');self.assertEqual(rows['a']['state'],'COMPLETED')
                        self.assertEqual(metrics['critical_path']['state'],'PARTIAL_OBSERVED_GRAPH')
                    failed.append(metrics)
        self.assertEqual(len({row['workload_digest'] for row in baseline+failed}),1)
        self.assertEqual({row['capacity']['configured'] for row in baseline+failed},{2})
        self.assertEqual(baseline[0]['critical_path']['nodes'],6)
        self.assertEqual(baseline[2]['critical_path']['nodes'],5)
        print('FLOW_GRAPH_MEASUREMENT '+json.dumps(dict(cases=measurements,scope='Deterministic synthetic workload; same saved task/specs/caps; cold shared-process effects included; no model performance/quality or causal timing claim.'),sort_keys=True))

    def test_delayed_branch_does_not_block_independent_completed_work(self):
        run,actor=self.start(prove_independent=True);state=self.settle(run)
        self.assertTrue(actor.independent_completed_before_delayed_branch)
        self.assertEqual(state['run']['state'],'COMPLETED')
        self.assertEqual(state['measurements']['capacity']['peak_admitted_leases'],2)

    def test_host_phase_sources_tool_denial_provider_reports_and_unknown_quality_are_separate(self):
        run,actor=self.start(deny_write=True);state=self.settle(run)
        node=next(row for row in self.store.snapshot(run)['jobs'] if row['key']=='a')
        detail=self.service.detail(node['id'])['measurements']
        groups={phase for trace in detail['host_intervals'] for phase in trace['aggregates']}
        self.assertTrue({'context','handoff','retrieval','role_packet','adapter','tool_read','tool_write','verification','settlement'}<=groups)
        worker=next(trace for trace in detail['host_intervals'] if trace['stage']=='WORKER')
        self.assertGreater(worker['aggregates']['adapter']['seconds'],.17)
        self.assertEqual(worker['aggregates']['tool_write']['raised'],1)
        self.assertEqual(worker['aggregates']['tool_write']['byte_observations'],0)
        self.assertGreater(worker['aggregates']['retrieval']['bytes'],len(self.f.raw))
        self.assertTrue(all(trace['observation_source']=='HOST_MONOTONIC_STOPWATCH' for trace in detail['host_intervals']))
        self.assertIsNone(detail['external_tools']['seconds']);self.assertIsNone(detail['model_compute']['seconds'])
        self.assertEqual(detail['source_relevance'],'NOT_ASSESSED');self.assertEqual(detail['answer_correctness'],'NOT_ASSESSED')
        reports=state['measurements']['provider_reported_usage'];self.assertEqual(reports['provenance'],'UNTRUSTED_PROVIDER_REPORTED')
        self.assertEqual(reports['providers']['codex']['counters']['input_tokens'],'120')
        self.assertEqual(state['measurements']['actual_handoff_contract_checks'],6)
        self.assertEqual(state['measurements']['accepted_handoff_transfers'],9)
        self.assertEqual(detail['data_revision']['state'],'SOURCE_REVISION_AT_ACCEPTANCE_ONLY')
        self.assertGreater(state['measurements']['satisfied_prerequisite_contracts'],0)

    def test_short_long_context_keeps_sources_requirement_and_exception_after_old_clip_boundary(self):
        contexts=['Keep this observation.',('bounded context '*300)+' REQUIRED_AFTER_4000 Exception: retain source positions.']
        observed=[]
        for context in contexts:
            run,actor=self.start(context=context);state=self.settle(run)
            self.assertEqual(state['run']['state'],'COMPLETED')
            self.assertTrue(actor.context_sizes);observed.append((state['measurements']['workload_digest'],max(actor.context_sizes)))
        self.assertGreater(len(contexts[1]),4000)
        self.assertEqual(observed[0][0],observed[1][0]);self.assertGreater(observed[1][1]-observed[0][1],4000)

    def test_real_selected_cache_hit_records_lookup_and_retrieval_without_provider_execution(self):
        from tests import test_flow_selected_analysis as fixtures
        f=fixtures.FlowSelectedAnalysisTests('runTest');f.setUp();self.addCleanup(f.doCleanups)
        source,ids=f.new_run(max_calls=2);f.execute_next(source);f.execute_next(source)
        reader,ids=f.new_run(max_calls=2);before=len(f.invocations);job,result=f.execute_next(reader)
        self.assertEqual(result['flow_origin']['kind'],'SOURCE_CACHE_REUSED');self.assertEqual(len(f.invocations),before)
        detail=f.service._public_job(f.service.store.job(job['id']),True)['measurements']
        worker=next(row for row in detail['host_intervals'] if row['stage']=='WORKER')
        self.assertIn('cache',worker['aggregates']);self.assertIn('retrieval',worker['aggregates']);self.assertNotIn('adapter',worker['aggregates'])
        f.service._selected=reader;metrics=f.service.status()['measurements']
        self.assertEqual(metrics['cached_results_not_provider_execution'],1)
        self.assertEqual(metrics['completed_current_results'],0)
        self.assertIsNone(metrics['model_compute']['seconds'])

    def test_loaded_rows_and_empty_status_reads_do_not_become_completed_work(self):
        run,actor=self.start();before=self.settle(run)['measurements']
        for _ in range(5):after=self.service.status()['measurements']
        self.assertEqual(after['status_reads']['total']-before['status_reads']['total'],5)
        self.assertEqual(after['status_reads']['unchanged_event_watermark']-before['status_reads']['unchanged_event_watermark'],5)
        self.assertEqual(after['status_reads']['rows_read']-before['status_reads']['rows_read'],30)
        self.assertEqual(after['completed_current_results'],before['completed_current_results'])
        self.assertEqual(after['dispatches'],before['dispatches'])

    def test_pause_reopen_same_workload_counts_new_attempts_and_keeps_safe_partial_data(self):
        run,actor=self.start('chain',stop_key='b');self.assertTrue(actor.stop_started.wait(3))
        before=self.service.status()['measurements'];self.assertEqual(before['completed_current_results'],2)
        self.service.pause();self.service.runtime.close();self.wait(lambda:not self.service.runtime.status(run)['execution']['running'])
        rows={row['key']:row for row in self.store.snapshot(run)['jobs']};safe=rows['a']['result']
        partial=self.service.detail(rows['b']['id'])['role_io']['record'];self.assertEqual(len(partial['candidate_outputs']),1)
        self.service.close()
        reopened=FlowService(self.budget.path/'flow.sqlite',providers={});self.addCleanup(reopened.close)
        self.service=reopened;self.store=reopened.store;reopened._selected=run
        actor=self.actor('chain',False,'')
        reopened.runtime.providers={'codex':actor};reopened.runtime.authorize=lambda current:True
        reopened._allowed=lambda current:reopened.runtime._allowed(current)
        for _ in range(5):paused=reopened.status()['measurements']
        self.assertEqual(paused['completed_current_results'],2);self.assertFalse(actor.calls)
        self.assertGreater(paused['status_reads']['rows_read'],paused['completed_current_results'])
        reopened.resume();state=self.settle(run)
        self.assertEqual(state['run']['state'],'COMPLETED');self.assertEqual(state['measurements']['completed_current_results'],6)
        self.assertEqual(state['measurements']['workload_digest'],before['workload_digest'])
        self.assertFalse(any(key in ('warm','a') for key,attempt in actor.calls))
        self.assertEqual(self.store.job(rows['a']['id'])['result'],safe)
        self.assertEqual(self.store.db.execute('SELECT body FROM flow_role_io WHERE job_id=? AND attempt=1',(rows['b']['id'],)).fetchone()['body'],json.dumps(partial,ensure_ascii=False,sort_keys=True,separators=(',',':')))
        self.assertEqual(state['measurements']['retries'],1)

    def test_caller_supplied_timing_or_check_marker_cannot_become_native_measurement(self):
        run=self.store.create_run('Owned uninstrumented direct caller',self.service.config,{})
        job_id=self.store.add_jobs(run,[dict(key='plain',prompt='Plain data')])[0]
        self.store.control(run,'resume');job=self.store.claim(run,'owned-direct',1,30)[0]
        self.store.complete(job_id,job['lease'],dict(ok=True,output=dict(summary='Ordinary result'),handoff_receipt={'check_status':'PASSED'},measurements={'model_compute_seconds':123}))
        from backend.flow_metrics import run_view,job_view
        summary=run_view(self.store,self.store.run(run),{})
        self.assertEqual(summary['actual_handoff_contract_checks'],0);self.assertIsNone(summary['model_compute']['seconds'])
        self.assertEqual(job_view(self.store,self.store.job(job_id))['host_intervals'],[])

    def test_long_critical_path_has_full_saved_weight_and_explicit_display_truncation(self):
        from backend.flow_metrics import run_view
        run=self.store.create_run('Owned long saved event path',dict(self.service.config,max_calls=40),{})
        self.store.add_jobs(run,[dict(key='part-'+str(index),prompt='Data-only event boundary fixture',
            depends_on=['part-'+str(index-1)] if index else []) for index in range(31)])
        self.store.control(run,'resume')
        for _ in range(31):
            job=self.store.claim(run,'owned-event-path',1,30)[0];time.sleep(.001)
            self.store.complete(job['id'],job['lease'],dict(ok=True,output={'summary':'One saved non-model result'}))
        state=self.store.run(run);summary=run_view(self.store,state,{});path=summary['critical_path']
        self.assertEqual(state['state'],'COMPLETED')
        self.assertEqual(path['nodes'],31);self.assertEqual(len(path['path']),24);self.assertTrue(path['path_truncated'])
        self.assertGreater(path['seconds'],0)
        self.assertEqual(summary['completed_current_results'],31);self.assertIsNone(summary['model_compute']['seconds'])

    def test_reclaimed_lease_is_upper_bound_and_late_ack_cannot_add_computation(self):
        from backend.flow_metrics import job_view,run_view
        run=self.store.create_run('Owned lease interval observation',dict(self.service.config,retries=1),{})
        job_id=self.store.add_jobs(run,[dict(key='only',prompt='Owned non-model data')])[0]
        self.store.control(run,'resume');first=self.store.claim(run,'first',1,30)[0];time.sleep(.005)
        self.store._tx(lambda:self.store.db.execute('UPDATE jobs SET lease_until=0 WHERE id=?',(job_id,)))
        self.assertEqual(self.store.recover(run),1);second=self.store.claim(run,'second',1,30)[0]
        self.assertFalse(self.store.complete(job_id,first['lease'],dict(ok=True,output={'summary':'Late result'})))
        time.sleep(.005);self.store.complete(job_id,second['lease'],dict(ok=True,output={'summary':'One current result'}))
        node=job_view(self.store,self.store.job(job_id));summary=run_view(self.store,self.store.run(run),{})
        self.assertEqual(node['events']['closed_attempts'],2);self.assertEqual(node['events']['lease_upper_bound_intervals'],1)
        self.assertEqual(summary['completed_current_results'],1);self.assertEqual(summary['dispatches'],2)
        self.assertEqual(summary['critical_path']['path'][0]['kind'],'LEASE_INTERVAL_UPPER_BOUND')
        self.assertIsNone(summary['model_compute']['seconds']);self.assertEqual(node['host_intervals'],[])

    def event_job(self,label,retries=0,role='worker'):
        run=self.store.create_run(label,dict(self.service.config,retries=retries),{})
        job_id=self.store.add_jobs(run,[dict(key='only',role=role,prompt='Owned non-model event fixture')])[0]
        self.store.control(run,'resume')
        return run,job_id,self.store.claim(run,'owned-metric-boundary',1,30)[0]

    def test_expired_exhausted_and_retryable_leases_both_remain_upper_bounds(self):
        from backend.flow_metrics import job_view,run_view
        for retries in (0,1):
            with self.subTest(retries=retries):
                run,job_id,job=self.event_job('Owned expiry upper bound',retries)
                time.sleep(.005)
                self.store._tx(lambda:self.store.db.execute('UPDATE jobs SET lease_until=0 WHERE id=?',(job_id,)))
                self.assertEqual(self.store.recover(run),1)
                detail=job_view(self.store,self.store.job(job_id))['events']
                saved=self.store.db.execute('SELECT * FROM flow_metric_nodes WHERE job_id=?',(job_id,)).fetchone()
                self.assertEqual(detail['closed_attempts'],1);self.assertEqual(detail['lease_upper_bound_intervals'],1)
                self.assertEqual(saved['kind'],'LEASE_INTERVAL_UPPER_BOUND')
                self.assertEqual(saved['elapsed'],detail['closed_attempt_seconds'])
                self.assertEqual(self.store.job(job_id)['state'],'READY' if retries else 'FAILED')
                if not retries:
                    self.assertEqual(run_view(self.store,self.store.run(run),{})['critical_path']['path'][0]['kind'],'LEASE_INTERVAL_UPPER_BOUND')
                self.assertFalse(self.store.complete(job_id,job['lease'],dict(ok=True,output={'summary':'Late'})))

    def test_binding_fence_refreshes_closed_attempts_atomically_for_each_ack_path(self):
        from unittest.mock import patch
        from backend.flow_metrics import node_events
        for operation in ('complete','fail','commit_plan'):
            for retries in (1,2):
                with self.subTest(operation=operation,retries=retries):
                    run,job_id,first=self.event_job('Owned fenced metric closure',retries,'planner' if operation=='commit_plan' else 'worker')
                    time.sleep(.005);self.store.fail(job_id,first['lease'],'OWNED_RETRY',retryable=True)
                    second=self.store.claim(run,'owned-metric-boundary',1,30)[0];expected=self.store.run(run)
                    time.sleep(.01);self.store.bind_scope(run,{'owned_marker':'changed'})
                    before=self.store.snapshot(run);cursor=self.store.db.execute('SELECT MAX(cursor) FROM flow_events').fetchone()[0]
                    def ack():
                        if operation=='complete':return self.store.complete(job_id,second['lease'],dict(ok=True,output={'summary':'Stale'}),expected_run=expected)
                        if operation=='fail':return self.store.fail(job_id,second['lease'],'OLD_FAILURE',expected_run=expected)
                        return self.store.commit_plan(job_id,second['lease'],dict(ok=True,output={'summary':'Stale plan'}),
                            [dict(key='never-created',prompt='Must never dispatch')],expected_run=expected)
                    def denied_refresh(store,identity):
                        self.assertTrue(store.db.in_transaction);self.assertEqual(identity,job_id)
                        self.assertEqual(store.job(job_id)['state'],'READY' if retries==2 else 'FAILED')
                        raise RuntimeError('OWNED_METRIC_ROLLBACK')
                    with patch('backend.flow_metrics.refresh_node',side_effect=denied_refresh):
                        with self.assertRaisesRegex(RuntimeError,'OWNED_METRIC_ROLLBACK'):ack()
                    self.assertEqual(self.store.snapshot(run),before)
                    self.assertEqual(self.store.db.execute('SELECT MAX(cursor) FROM flow_events').fetchone()[0],cursor)
                    self.assertFalse(ack())
                    detail=node_events(self.store,self.store.job(job_id))
                    saved=self.store.db.execute('SELECT * FROM flow_metric_nodes WHERE job_id=?',(job_id,)).fetchone()
                    self.assertEqual(detail['closed_attempts'],2);self.assertEqual(detail['open_attempts'],0)
                    self.assertEqual(saved['elapsed'],detail['closed_attempt_seconds']);self.assertEqual(saved['critical'],saved['elapsed'])
                    self.assertEqual(self.store.run(run)['state'],'PAUSED');self.assertEqual(self.store.run(run)['reason'],'AUTHORIZATION_CHANGED')
                    self.assertEqual(self.store.job(job_id)['result'],{});self.assertEqual(len(self.store.snapshot(run)['jobs']),1)

    def test_mixed_reported_and_derived_usage_preserves_field_origins(self):
        from backend.flow_metrics import run_view
        run=self.store.create_run('Owned mixed accounting fields',self.service.config,{})
        self.store.add_jobs(run,[dict(key='part-'+str(i),prompt='Owned non-model usage') for i in range(3)])
        self.store.control(run,'resume')
        samples=[dict(input_tokens=2,output_tokens=3),dict(input_tokens=4,output_tokens=1,total_tokens=5),dict(total_tokens=0)]
        for sample in samples:
            job=self.store.claim(run,'owned-usage',1,30)[0]
            result=dict(ok=True,output={'summary':'Owned usage'},usage=sample)
            self.assertTrue(self.store.record_usage(job['id'],job['lease'],result))
            self.assertFalse(self.store.record_usage(job['id'],job['lease'],result))
            self.assertTrue(self.store.complete(job['id'],job['lease'],result))
        usage=run_view(self.store,self.store.run(run),{})['provider_reported_usage'];provider=usage['providers']['codex']
        self.assertEqual(usage['reports'],3);self.assertEqual(usage['receipts'],3)
        self.assertEqual(provider['counters'],dict(input_tokens='6',output_tokens='4',total_tokens='5'))
        self.assertEqual(provider['field_reports'],dict(input_tokens=2,output_tokens=2,total_tokens=2))
        self.assertEqual(provider['derived_counters'],dict(total_tokens='5'))
        self.assertEqual(provider['derived_field_reports'],dict(total_tokens=1))
        self.assertEqual(provider['total_sources'],dict(DERIVED_INPUT_PLUS_OUTPUT=1,REPORTED=2))
        self.assertEqual(usage['derived_provenance'],'HOST_DERIVED_FROM_REPORTED_COUNTERS')

    def test_unavailable_and_empty_cache_usage_are_receipts_without_provider_reports(self):
        from backend.flow_metrics import run_view
        for result in (dict(ok=False,error='PROVIDER_UNAVAILABLE'),dict(ok=True,output={'summary':'Cached data'},usage={},flow_origin={'kind':'SOURCE_CACHE_REUSED'})):
            with self.subTest(ok=result['ok']):
                run,job_id,job=self.event_job('Owned absent provider observations')
                self.assertTrue(self.store.record_usage(job_id,job['lease'],result))
                if result['ok']:self.store.complete(job_id,job['lease'],result)
                else:self.store.fail(job_id,job['lease'],result['error'])
                usage=run_view(self.store,self.store.run(run),{})['provider_reported_usage'];provider=usage['providers']['codex']
                self.assertEqual(usage['state'],'NOT_OBSERVED');self.assertEqual(usage['reports'],0);self.assertEqual(usage['receipts'],1)
                self.assertEqual(provider['reports'],0);self.assertEqual(provider['empty_receipts'],1)
                self.assertEqual(provider['counters'],{});self.assertEqual(provider['field_reports'],{})
                self.assertEqual(provider['derived_counters'],{});self.assertEqual(provider['total_sources'],dict(UNKNOWN=1))

    def test_legacy_aggregate_rebuild_uses_only_validated_immutable_receipts_once(self):
        from backend.flow_store import FlowStore
        from backend.flow_metrics import run_view
        path=self.budget.path/'owned-legacy-usage.sqlite';store=FlowStore(path)
        try:
            run=store.create_run('Owned legacy accounting',self.service.config,{})
            store.add_jobs(run,[dict(key='part-'+str(i),prompt='Owned migration data') for i in range(3)])
            store.control(run,'resume')
            for index in range(3):
                job=store.claim(run,'owned-legacy',1,30)[0]
                result=dict(ok=True,output={'summary':'Owned saved result'},usage=dict(input_tokens=2,output_tokens=3) if index==0 else {})
                store.record_usage(job['id'],job['lease'],result);store.complete(job['id'],job['lease'],result)
                if index==2:
                    legacy=json.loads(store.db.execute('SELECT usage_body FROM flow_attempt_identity WHERE job_id=?',(job['id'],)).fetchone()[0])
                    del legacy['usage']['reported'];del legacy['usage']['total_source']
                    store.db.execute('UPDATE flow_attempt_identity SET usage_body=? WHERE job_id=?',(json.dumps(legacy),job['id']))
            store.db.execute('UPDATE flow_metric_usage SET body=? WHERE run_id=?',(json.dumps({'codex':dict(reports=3,counters={'total_tokens':'5'},field_reports={'total_tokens':1})}),run))
            raw=[tuple(row) for row in store.db.execute('SELECT * FROM flow_attempt_identity ORDER BY job_id')]
            before=store.snapshot(run);events=[tuple(row) for row in store.db.execute('SELECT * FROM flow_events ORDER BY cursor')]
            outcomes=[tuple(row) for row in store.db.execute('SELECT * FROM flow_attempt_outcomes')]
            store.close();store=FlowStore(path)
            usage=run_view(store,store.run(run),{})['provider_reported_usage'];provider=usage['providers']['codex']
            self.assertEqual(usage['receipts'],2);self.assertEqual(usage['reports'],1);self.assertEqual(usage['unverifiable_receipts'],1)
            self.assertEqual(provider['empty_receipts'],1);self.assertEqual(provider['field_reports'],dict(input_tokens=1,output_tokens=1))
            self.assertEqual(provider['derived_counters'],dict(total_tokens='5'))
            saved=store.db.execute('SELECT body FROM flow_metric_usage WHERE run_id=?',(run,)).fetchone()[0]
            store.close();store=FlowStore(path)
            self.assertEqual(store.db.execute('SELECT body FROM flow_metric_usage WHERE run_id=?',(run,)).fetchone()[0],saved)
            self.assertEqual([tuple(row) for row in store.db.execute('SELECT * FROM flow_attempt_identity ORDER BY job_id')],raw)
            self.assertEqual([tuple(row) for row in store.db.execute('SELECT * FROM flow_events ORDER BY cursor')],events)
            self.assertEqual([tuple(row) for row in store.db.execute('SELECT * FROM flow_attempt_outcomes')],outcomes)
            self.assertEqual(store.snapshot(run),before)
        finally:store.close()

    def test_normal_sealed_rebudget_tracks_each_fixed_cap_in_workload_digest(self):
        plan=dict(request='Same bounded rebudget workload',jobs=[dict(key='only',prompt='Owned non-model fixed-cap comparison')])
        self.service.configure(dict(max_calls=20,max_inflight=2,retries=0));self.service.import_plan(plan)
        run=self.service._selected;self.service._prepare_run(run);before=self.service.status(run)['measurements']
        for changes in (dict(max_calls=21),dict(max_inflight=3),dict(timeout_s=301)):
            self.service._selected=run;self.service.rebudget(changes)
            after=self.service.status(run)['measurements'];self.assertNotEqual(after['workload_digest'],before['workload_digest'])
            self.service.configure({key:after['policy'][key] for key in ('max_calls','max_inflight','timeout_s')})
            self.service.import_plan(plan);fresh=self.service._selected;self.service._prepare_run(fresh)
            self.assertEqual(after['workload_digest'],self.service.status(fresh)['measurements']['workload_digest'])
            self.assertEqual(after['dispatches'],0);self.assertEqual(after['completed_current_results'],0)
            self.service._selected=run
            with self.assertRaises(ValueError):self.service.rebudget(dict(max_calls=0))
            self.assertEqual(self.service.status(run)['measurements']['workload_digest'],after['workload_digest'])
            before=after
        self.assertEqual(self.service.providers,{})

    def test_stored_native_measurement_rejects_spoofed_authority_or_negative_time(self):
        run,actor=self.start();self.settle(run)
        row=self.store.db.execute("SELECT job_id,attempt,stage,body FROM flow_metric_attempts WHERE stage='WORKER' LIMIT 1").fetchone()
        original=json.loads(row['body'])
        for update in ({'action_authority':'ALL'},{'elapsed_seconds':-1},{'phases':[dict(original['phases'][0],source='../private')]}):
            with self.subTest(update=update):
                self.store.db.execute('UPDATE flow_metric_attempts SET body=? WHERE job_id=? AND attempt=? AND stage=?',
                    (json.dumps(dict(original,**update)),row['job_id'],row['attempt'],row['stage']))
                with self.assertRaises(ValueError):self.service.detail(row['job_id'])
        self.store.db.execute('UPDATE flow_metric_attempts SET body=? WHERE job_id=? AND attempt=? AND stage=?',
            (row['body'],row['job_id'],row['attempt'],row['stage']))

    def test_normal_cli_and_both_qml_surfaces_show_same_locked_measurements(self):
        from backend.flow_operator import FlowOperatorServer
        from backend.platform_support import host_environment
        run,actor=self.start();state=self.settle(run)
        node=next(row for row in self.store.snapshot(run)['jobs'] if row['key']=='a')
        server=FlowOperatorServer(self.budget.path/'endpoint');self.addCleanup(server.close)
        self.store.bind_scope(run,dict(self.store.run(run)['scope'],operator_client=server.client_id))
        env=host_environment(dict(os.environ));env.update(server.endpoint_environment());env['GG_DESKTOP_STATE_ROOT']=str(self.budget.path/'empty-state')
        root=Path(__file__).resolve().parents[1]
        process=subprocess.Popen([sys.executable,'-X','utf8','-B',str(root/'gg-flow'),'--timeout','3','detail',run,node['id']],cwd=root,env=env,
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            end=time.monotonic()+5
            while time.monotonic()<end:
                server.drain(lambda action,payload,expected:self.service.assistant_command(action,payload,expected,client_id=server.client_id))
                try:out,err=process.communicate(timeout=.02);break
                except subprocess.TimeoutExpired:pass
            else:self.fail('Owned metrics CLI timed out')
            self.assertEqual(process.returncode,0,err.decode('utf-8','replace'))
            self.assertEqual(json.loads(out)['measurements'],self.service.detail(node['id'])['measurements'])
        finally:
            if process.poll() is None:process.terminate();process.communicate(timeout=2)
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
                item=component.createWithInitialProperties({'width':1100,'height':1000,'surfaceHost':host});self.assertIsNotNone(item)
                try:
                    flow=item if name=='FlowTuiHole.qml' else item.findChild(QObject,'flowTuiHost');flow.setProperty('statusJson',json.dumps(service.status()));app.processEvents()
                    summary=flow.findChild(QObject,'flowMeasurementsSummary');self.assertIsNotNone(summary)
                    self.assertIn('gg.flow-measurement-definitions.v1',summary.property('text'));self.assertIn('inte nya beräkningar',summary.property('text'))
                    wrapper=engine.newQObject(flow);value=wrapper.property('loadDetail').callWithInstance(wrapper,[engine.toScriptValue(node['id'])])
                    self.assertFalse(value.isError(),value.toString())
                    for text in ('Nodmätning','retrieval','verification','Kontrollkällor','inte ren modellberäkning'):
                        self.assertIn(text,flow.property('jobDetail'))
                finally:
                    item.deleteLater();component.deleteLater();engine.deleteLater();host.deleteLater()
                    QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);app.processEvents()


if __name__=='__main__':unittest.main()
