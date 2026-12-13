"""Fixed-choice contracts through real admission, provider and ACK boundaries."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import time
import unittest

from backend import flow_response_contracts as contracts
from backend.flow_runtime import FlowRuntime
from backend.flow_tui import FlowService
from backend.test_artifact_budget import ArtifactBudget


def contract(kind='CHOICE'):
    return dict(schema=contracts.SCHEMA,kind=kind,choices=['READY','WAIT'])


class FlowResponseContractTests(unittest.TestCase):
    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve());self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.service=FlowService(self.budget.path/'flow.sqlite',providers={});self.addCleanup(self.service.close)
        self.store=self.service.store

    def create(self,provider):
        self.service.import_plan(dict(request='Owned fixed independent questions',jobs=[
            dict(key='first',prompt='First fixed question',response_contract=contract()),
            dict(key='second',prompt='Second fixed question',response_contract=contract('STATUS'))]))
        run=self.service._selected
        runtime=FlowRuntime(self.store,{'codex':provider},lambda current:True,
            capacity_probe=lambda path,active,maximum:(maximum,'OWNED_CAPACITY'))
        self.addCleanup(runtime.close)
        return run,runtime

    def settle(self,runtime,run):
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            value=runtime.status(run)
            if not value['execution']['running']:return value
            time.sleep(.005)
        self.fail('Owned fixed-choice runtime did not settle')

    def test_exact_choices_and_schema_are_required_before_admission(self):
        for value in (dict(contract(),choices=['x','x']),dict(contract(),choices=[]),
                dict(contract(),choices=['x']*33),dict(contract(),action_authority='ALL')):
            with self.subTest(value=value):
                with self.assertRaises(contracts.ResponseContractError):contracts.validate(value)
        with self.assertRaises(contracts.ResponseContractError):contracts.validate(contract(),role='reviewer')
        schema=contracts.schema(contract());self.assertEqual(schema['properties']['category']['enum'],['READY','WAIT'])

    def test_normal_plan_batches_independent_questions_and_keeps_score_probability_separate(self):
        class Provider:
            def execute(provider,job,cancelled=None):
                if job['role']=='worker':return dict(ok=True,output=dict(category='READY',score=17,probability=.8))
                return dict(ok=True,output={'verdict':'APPROVE' if job['role']=='reviewer' else 'COMPLETE','summary':'Local fixture'})
        run,runtime=self.create(Provider())
        first=self.store.snapshot(run)['jobs'][:2]
        self.assertTrue(all(job['response_contract']['schema']==contracts.SCHEMA for job in first))
        self.assertTrue(all(self.store.dependencies(job['id'])['jobs']==[] for job in first))
        runtime.start(run);state=self.settle(runtime,run)
        self.assertEqual(state['run']['state'],'COMPLETED')
        for job in first:
            view=self.service.detail(job['id'])['response_validation']
            self.assertEqual(view['format_state'],'VALID');self.assertEqual(view['category'],'READY')
            self.assertEqual(view['score'],17);self.assertEqual(view['reported_probability'],.8)
            self.assertEqual(view['probability_calibration'],'NOT_ESTABLISHED')
            self.assertEqual(view['semantic_correctness'],'NOT_VERIFIED');self.assertEqual(view['action_authority'],'NONE')

    def test_invalid_choice_blocks_its_dependants_without_discarding_independent_result(self):
        called=[]
        class Provider:
            def execute(provider,job,cancelled=None):
                called.append(job['key'])
                return dict(ok=True,output=dict(category='UNDECLARED' if job['key']=='first' else 'WAIT',score=None,probability=None))
        run,runtime=self.create(Provider());runtime.start(run);self.settle(runtime,run)
        jobs=self.store.snapshot(run)['jobs'];first=next(j for j in jobs if j['key']=='first');second=next(j for j in jobs if j['key']=='second')
        self.assertEqual(first['state'],'FAILED');self.assertEqual(first['error'],'FLOW_RESPONSE_INVALID')
        self.assertEqual(first['result'],{});self.assertEqual(second['state'],'COMPLETED')
        self.assertFalse(any(j['role'] in ('reviewer','integrator') and j['state']=='COMPLETED' for j in jobs))
        self.assertEqual(set(called),{'first','second'})
        self.assertEqual(self.service.detail(first['id'])['response_validation']['format_state'],'INVALID')

    def test_timeout_remains_distinct_from_invalid_or_accepted_content(self):
        class Provider:
            def execute(provider,job,cancelled=None):return dict(ok=False,error='TIMEOUT',retryable=False)
        run,runtime=self.create(Provider());runtime.start(run);self.settle(runtime,run)
        for job in self.store.snapshot(run)['jobs']:
            if job['role']=='worker':self.assertEqual(self.service.detail(job['id'])['response_validation']['format_state'],'TIMEOUT')

    def test_validation_inside_store_ack_cannot_release_invalid_content(self):
        class Provider:pass
        run,runtime=self.create(Provider());self.store.control(run,'resume');job=self.store.claim(run,'owned')[0]
        before=self.store.events(run,limit=200)
        with self.assertRaises(contracts.ResponseContractError):
            self.store.complete(job['id'],job['lease'],dict(ok=True,output=dict(category='WRONG',score=1,probability=.3)))
        self.assertEqual(self.store.job(job['id'])['state'],'RUNNING')
        self.assertEqual(self.store.events(run,limit=200),before)
        accepted=dict(category='READY',score=None,probability=None)
        self.assertTrue(self.store.complete(job['id'],job['lease'],dict(ok=True,output=accepted,response_validation={'action_authority':'ALL'})))
        value=self.service.detail(job['id'])['response_validation'];self.assertEqual(value['action_authority'],'NONE')

    def test_existing_codex_adapter_requests_exact_schema_and_does_not_invent_capabilities(self):
        from tests import test_flow_providers as fixtures
        fixture=fixtures.ProviderTests('runTest');fixture.setUp();self.addCleanup(fixture.doCleanups)
        fake=fixtures.FakeCodex(stdout=fixtures.events(dict(category='WAIT',score=.25,probability=.75)))
        provider=fixture.provider(fake)
        result=provider.execute(fixture.job(response_contract=contract()))
        self.assertTrue(result['ok'],result)
        self.assertEqual(fake.schema['properties']['category']['enum'],['READY','WAIT'])
        capabilities=provider.describe()['structured_output']
        self.assertEqual(capabilities['model_decoding_guarantee'],'NOT_ESTABLISHED')
        self.assertEqual(capabilities['next_token_scoring'],'NOT_SUPPORTED')
        self.assertEqual(capabilities['tool_call'],'NOT_EXECUTED')

    def test_invalid_numbers_extra_fields_and_uncalibrated_probability_cannot_change_semantics(self):
        for output in (dict(category='READY',score=True,probability=.5),dict(category='READY',score=float('nan'),probability=.5),
                dict(category='READY',score=10**1000,probability=.5),dict(category='READY',score=1,probability=1.1),
                dict(category='READY',score=1,probability=.5,execute='anything')):
            with self.subTest(output=output):
                with self.assertRaises(contracts.ResponseContractError):contracts.check(contract(),output)


if __name__=='__main__':unittest.main()
