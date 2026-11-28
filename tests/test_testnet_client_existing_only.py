"""Existing-only request proofs cannot fall through to a new payment attempt."""
from contextlib import ExitStack,contextmanager
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from backend import gg_testnet_client_session as client
from backend.gg_node_store import pack
from backend.test_artifact_budget import ArtifactBudget


class ExistingOnlyClientTests(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        temp=self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-existing-only-',
            dir=os.environ.get('GG_PAYMENT_PROPOSAL_SCRATCH')))
        self.budget=self.stack.enter_context(ArtifactBudget(Path(temp)))
        self.root=self.budget.path
        # RFC8032 PUBLIC vectors only. No private key or signing is needed.
        self.sender='0x'+'d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a'
        self.recipient='0x'+'3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c'
        self.anchor={'genesis_hash':'a'*64};self.profile='PublicFixture'
        self.runtime=SimpleNamespace(accounts={self.profile:SimpleNamespace(public_address=lambda:self.sender[2:],anchor=lambda:self.anchor)},
            owner=SimpleNamespace(descriptor=lambda:{'public_keys':[self.sender[2:],self.recipient[2:]]}),
            dispatch=Mock(side_effect=AssertionError('Unexpected financial command')))

    def session(self,locked):
        session=client.ClientSession(self.root,lambda:None)
        @contextmanager
        def controlled(*_):yield
        session._locked=locked;session._controlled=controlled
        session._runtime=lambda *_:SimpleNamespace(anchor=self.anchor)
        return session

    def test_missing_or_deleted_under_lock_never_reserves_signs_or_posts(self):
        name='pay-'+'a'*24
        for deletion in (False,True):
            path=self.root/'client-session'/('request-'+name+'.json')
            if deletion:path.parent.mkdir(exist_ok=True);path.write_text('{}',encoding='utf-8')
            @contextmanager
            def locked(_):
                if deletion:path.unlink()
                yield
            session=self.session(locked)
            session._save=Mock(side_effect=AssertionError('Unexpected reservation'))
            with self.subTest(deletion=deletion),self.assertRaisesRegex(ValueError,'EXISTING_REQUEST_REQUIRED'):
                session.transfer(self.runtime,1,self.profile,self.recipient,1,name,
                    lambda *_:self.fail('Unexpected work'),existing_only=True)
            session._save.assert_not_called();self.runtime.dispatch.assert_not_called()
        self.budget.check_budget()

    def test_present_request_uses_existing_proof_branch_without_new_financial_command(self):
        @contextmanager
        def locked(*_):yield
        session=self.session(locked);name='pay-'+'b'*24
        session.directory.mkdir(exist_ok=True)
        (session.directory/('request-'+name+'.json')).write_text('{}',encoding='utf-8')
        payload=dict(node_index=1,profile=self.profile,genesis_hash=self.anchor['genesis_hash'],sender=self.sender,
            recipient=self.recipient,amount_atomic='1',producer_slot=0)
        record=dict(schema=client.SCHEMA,state='ATTEMPTED',request_name=name,payload=payload,
            payload_hash=hashlib.sha256(pack(payload)).hexdigest(),broadcast_attempts=1,block='e'*64,transaction_id='f'*64)
        session._read=lambda *_:deepcopy(record);session._original=Mock();session._save=Mock();session._observe_safely=Mock()
        session._completion=Mock(return_value={'state':'APPLIED','receipt_outcome':'APPLIED','certificate_height':86})
        value=session.transfer(self.runtime,1,self.profile,self.recipient,1,name,
            lambda *_:self.fail('Unexpected work'),existing_only=True)
        self.assertEqual(value['state'],'APPLIED');session._original.assert_called_once()
        self.runtime.dispatch.assert_not_called();self.budget.check_budget()


if __name__=='__main__':unittest.main()
