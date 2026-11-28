"""Actual encrypted validator ownership, binding and uncertain-write recovery."""
from copy import deepcopy
from hashlib import sha256
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from backend import gg_consensus_profile as store,portable_wallet_vault as vault
from backend import gg_node_vault
from tests.test_lan_consensus_anchor import paired_peers


class ValidatorProfileTests(unittest.TestCase):
    def setUp(self):
        self.unlock=vault.session('disposable validator fixture password');self.unlock.__enter__();self.addCleanup(self.unlock.__exit__,None,None,None)
        self.temp=tempfile.TemporaryDirectory(prefix='gg-validator-profile-');self.addCleanup(self.temp.cleanup)
        self.scope=patch.object(store,'ROOT',Path(self.temp.name)/'validators');self.scope.start();self.addCleanup(self.scope.stop)
        self.peers=paired_peers(self);self.profiles=[];self.addCleanup(self.cleanup)

    def cleanup(self):
        for profile in reversed(self.profiles):profile.close()

    def profile(self,index=0):
        profile=store.ValidatorProfile.create('Validator'+str(index),self.peers[index%2],label='Owned validator '+str(index),p2p_port=22001+index)
        self.profiles.append(profile);return profile

    def network(self):
        profiles=[self.profile(index) for index in range(4)]
        bundle=self.peers[0].create_session([peer.public_invite() for peer in self.peers],enable_dag_transactions=True,
            consensus_invites=[profile.public_invite() for profile in profiles])
        return profiles,bundle

    def reopen(self,profile):
        name=profile.name;profile.close();opened=store.ValidatorProfile.open(name);self.profiles.append(opened);return opened

    def startup_audit_fixture(self):
        from backend.gg_financial_dag import source_hash
        from tests.test_protocol_integrated_profiles import public_protocol_pin

        profile=self.profile()
        pin=public_protocol_pin({**profile.public_invite()['body'],'power':'1'})
        profile.bind_protocol(pin)
        profile.claim_native_start()
        native=profile.root/'native'
        native.mkdir(mode=0o700)
        store.set_private_mode(native,0o700)
        # The profile gate is structural. This fixture does not assert SDK verification.
        certificate={'schema':'gg.consensus.proof.v1','genesis':pin['genesis'],
            'genesis_hash':pin['genesis_hash'],'state':{'height':8,'state_root':'a'*64},
            'signed_header':{'header':{'height':'9'},'commit':{'block_id':{'hash':'b'*64}}}}
        profile.remember_certificate(certificate)
        receipt={'schema':store.STARTUP_AUDIT_SCHEMA,'genesis_hash':pin['genesis_hash'],
            'source':source_hash(pin['genesis']['financial_dag']),'certificate_height':9,
            'certificate_block':'b'*64,'state_root':'a'*64,'journal':'c'*64,'time_ns':'1234567890',
            'next_segment':2,'cache_sha256':'d'*64,'archives':{'segments':2,'digest':'e'*64}}
        return profile,certificate,receipt

    def test_startup_audit_persists_separately_and_respects_exact_or_later_floor(self):
        profile,certificate,receipt=self.startup_audit_fixture()
        self.assertIsNone(profile.public_startup_audit())
        before=profile._db.execute('SELECT record FROM state WHERE id=1').fetchone()
        self.assertEqual(profile.validate_startup_audit(receipt,exact_floor=True),receipt)
        self.assertTrue(profile.remember_startup_audit(receipt))
        self.assertEqual(profile._db.execute('SELECT record FROM state WHERE id=1').fetchone(),before)
        profile=self.reopen(profile)
        self.assertEqual(profile.public_startup_audit(),receipt)
        profile.public_startup_audit()['archives']['segments']=1
        self.assertEqual(profile.public_startup_audit(),receipt)
        certificate['state']={'height':9,'state_root':'f'*64}
        certificate['signed_header']={'header':{'height':'10'},'commit':{'block_id':{'hash':'1'*64}}}
        profile.remember_certificate(certificate)
        self.assertEqual(profile.public_startup_audit(),receipt)
        with self.assertRaisesRegex(ValueError,'AUDIT_INVALID'):
            profile.validate_startup_audit(receipt,exact_floor=True)
        profile.close()
        self.assertIsNone(profile.public_startup_audit())

    def test_startup_audit_rejects_malformed_mismatched_and_rebound_receipts(self):
        profile,_,receipt=self.startup_audit_fixture()
        for changes in ({'extra':'value'},{'certificate_height':10},{'certificate_height':True},
                {'certificate_block':'f'*64},{'state_root':'f'*64},{'source':'f'*64},{'journal':'A'*64},
                {'time_ns':'001'},{'next_segment':4},{'archives':{'segments':True,'digest':'e'*64}}):
            with self.subTest(fields=tuple(changes)):
                bad={**receipt,**changes}
                with self.assertRaisesRegex(ValueError,'AUDIT_INVALID'):
                    profile.validate_startup_audit(bad)
                self.assertFalse(profile.remember_startup_audit(bad))
        self.assertTrue(profile.remember_startup_audit(receipt))
        path=profile.root/store.STARTUP_AUDIT_FILE
        original=path.read_bytes()
        envelope=store.unpack(original)
        envelope['receipt']['journal']='f'*64
        path.write_bytes(store.pack(envelope))
        self.assertIsNone(profile.public_startup_audit())
        path.write_bytes(original+b'\n')
        self.assertIsNone(profile.public_startup_audit())
        path.write_bytes(original)
        native=profile.root/'native'
        native.rename(profile.root/'previous-native')
        native.mkdir(mode=0o700)
        store.set_private_mode(native,0o700)
        self.assertIsNone(profile.public_startup_audit())

    def test_startup_audit_optional_write_failure_preserves_previous_receipt_and_profile(self):
        profile,_,receipt=self.startup_audit_fixture()
        self.assertTrue(profile.remember_startup_audit(receipt))
        with patch('backend.gg_consensus_wal_archive._rename',side_effect=OSError('fixture replaces nothing')):
            self.assertFalse(profile.remember_startup_audit({**receipt,'journal':'f'*64}))
        self.assertEqual(profile.snapshot()['state'],'BOUND')
        self.assertEqual(profile.public_startup_audit(),receipt)
        self.assertEqual(list(profile.root.glob('.startup-audit-*.tmp')),[])

    def test_startup_audit_candidate_preserves_current_slot_until_signed_receipt_is_durable(self):
        from backend.gg_consensus_wal_archive import _rename

        profile,certificate,receipt=self.startup_audit_fixture()
        stage=profile.root/store.STARTUP_AUDIT_CANDIDATE
        slot_a,slot_b=(profile.root/name for name in store.STARTUP_AUDIT_CACHE_SLOTS)
        legacy=profile.root/store.STARTUP_AUDIT_LEGACY_CACHE
        old_raw=b'legacy audited cache fixture'
        legacy.write_bytes(old_raw)
        store.set_private_mode(legacy,0o600)
        old={**receipt,'cache_sha256':sha256(old_raw).hexdigest()}
        self.assertTrue(profile.remember_startup_audit(old,candidate=True))
        self.assertEqual(profile.public_startup_audit(),old)
        self.assertFalse(slot_a.exists())
        self.assertFalse(slot_b.exists())

        def staged(raw,record):
            # Match the native writer's owner mode and inherited Windows ACL.
            with os.fdopen(os.open(stage,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as stream:
                stream.write(raw)
            return {**record,'cache_sha256':sha256(raw).hexdigest()}

        first_raw=b'first staged checkpoint fixture'
        first=staged(first_raw,receipt)
        self.assertTrue(profile.remember_startup_audit(first,candidate=True))
        self.assertEqual(slot_a.read_bytes(),first_raw)
        self.assertEqual(profile.public_startup_audit(),first)

        certificate['state']={'height':9,'state_root':'f'*64}
        certificate['signed_header']={'header':{'height':'10'},'commit':{'block_id':{'hash':'1'*64}}}
        profile.remember_certificate(certificate)
        second_raw=b'next staged checkpoint fixture'
        second=staged(second_raw,{**receipt,'certificate_height':10,'certificate_block':'1'*64,'state_root':'f'*64})

        def fail_receipt_rename(source,destination,*,replace=False):
            if destination.name==store.STARTUP_AUDIT_FILE:
                raise OSError('fixture loses receipt publication after the cache was moved')
            return _rename(source,destination,replace=replace)

        with patch('backend.gg_consensus_wal_archive._rename',side_effect=fail_receipt_rename):
            self.assertFalse(profile.remember_startup_audit(second,candidate=True))
        self.assertEqual(profile.public_startup_audit(),first)
        self.assertEqual(slot_a.read_bytes(),first_raw)
        self.assertEqual(slot_b.read_bytes(),second_raw)
        self.assertFalse(stage.exists())
        profile=self.reopen(profile)
        self.assertEqual(profile.public_startup_audit(),first)
        self.assertTrue(profile.remember_startup_audit(second,candidate=True))
        self.assertFalse(profile.remember_startup_audit(first,candidate=True))
        self.assertEqual(profile.public_startup_audit(),second)

        third_raw=b'third staged checkpoint fixture'
        third=staged(third_raw,second)
        self.assertTrue(profile.remember_startup_audit(third,candidate=True))
        self.assertEqual(profile.public_startup_audit(),third)
        self.assertEqual(slot_a.read_bytes(),third_raw)
        self.assertEqual(slot_b.read_bytes(),second_raw)
        self.assertEqual(legacy.read_bytes(),old_raw)
        self.assertEqual(list(profile.root.glob('.startup-audit-*.tmp')),[])

    def test_startup_audit_candidate_requires_exact_private_unlinked_payload(self):
        profile,_,receipt=self.startup_audit_fixture()
        self.assertTrue(profile.remember_startup_audit(receipt))
        stage=profile.root/store.STARTUP_AUDIT_CANDIDATE
        raw=b'invalid candidate fixture'
        stage.write_bytes(raw)
        store.set_private_mode(stage,0o600)
        expected={**receipt,'cache_sha256':sha256(raw).hexdigest()}
        for record in (receipt,{**expected,'state_root':'c'*64}):
            self.assertFalse(profile.remember_startup_audit(record,candidate=True))
        hardlink=profile.root/'fixture-linked-candidate'
        os.link(stage,hardlink)
        self.assertFalse(profile.remember_startup_audit(expected,candidate=True))
        self.assertEqual(hardlink.read_bytes(),raw)
        hardlink.unlink()
        with stage.open('r+b') as stream:
            stream.truncate(store.STARTUP_AUDIT_CACHE_MAX+1)
        self.assertFalse(profile.remember_startup_audit(expected,candidate=True))
        self.assertEqual(profile.public_startup_audit(),receipt)
        self.assertTrue(all(not (profile.root/name).exists() for name in store.STARTUP_AUDIT_CACHE_SLOTS))

    def test_exact_owned_identity_and_immutable_anchor_survive_full_profile_close(self):
        profiles,bundle=self.network();profile=profiles[0];invite=profile.public_invite()
        anchor=profile.bind_anchor(bundle,self.peers[0].public_key)
        keys=[key.pubkey().hex() for key in profile.native_signers()]
        reopened=self.reopen(profile)
        self.assertEqual(reopened.public_invite(),invite);self.assertEqual(reopened.anchor(),anchor)
        self.assertEqual([key.pubkey().hex() for key in reopened.native_signers()],keys)
        self.assertEqual(reopened.bind_anchor(bundle,self.peers[0].public_key),anchor)
        changed=self.peers[0].create_session([peer.public_invite() for peer in self.peers],enable_dag_transactions=True,
            consensus_invites=[item.public_invite() for item in profiles])
        with self.assertRaisesRegex(ValueError,'ALREADY_BOUND'):reopened.bind_anchor(changed,self.peers[0].public_key)
        self.assertEqual(reopened.anchor(),anchor)

    def test_only_member_profile_can_bind_and_only_bound_profile_can_start(self):
        profiles,bundle=self.network();extra=self.profile(4)
        with self.assertRaisesRegex(ValueError,'NOT_A_MEMBER'):extra.bind_anchor(bundle,self.peers[0].public_key)
        with self.assertRaisesRegex(ValueError,'ANCHOR_REQUIRED'):profiles[0].claim_native_start()
        self.assertFalse(extra.snapshot()['native_started'])

    def test_kernel_lease_missing_database_and_recreation_fail_closed(self):
        profile=self.profile()
        with self.assertRaisesRegex(ValueError,'IN_USE'):store.ValidatorProfile.open(profile.name)
        with self.assertRaisesRegex(ValueError,'EXISTS_USE_RESUME'):self.profile()
        profile.close();path=profile.root/'validator.sqlite3';path.unlink()
        with self.assertRaises(ValueError):store.ValidatorProfile.open(profile.name)
        self.assertFalse(path.exists())

    def test_no_plaintext_key_bytes_and_copy_to_different_profile_path_rejected(self):
        profile=self.profile();private=[bytes(key) for key in profile._keys];profile.close()
        for path in profile.root.iterdir():
            if path.is_file():
                raw=path.read_bytes()
                for key in private:self.assertNotIn(key,raw)
        copied=Path(store.ROOT)/'Copied';shutil.copytree(profile.root,copied)
        with self.assertRaises(ValueError):store.ValidatorProfile.open('Copied')

    def test_changed_signed_metadata_never_becomes_a_new_identity(self):
        profile=self.profile();root=profile.root;profile.close()
        db=sqlite3.connect(root/'validator.sqlite3')
        try:
            from backend.gg_node_store import unpack,pack
            envelope=unpack(bytes(db.execute('SELECT record FROM state').fetchone()[0]))
            envelope['body']['native_started']=True
            db.execute('UPDATE state SET record=?',(pack(envelope),));db.commit()
        finally:db.close()
        with self.assertRaises(ValueError):store.ValidatorProfile.open(profile.name)

    def test_lost_startup_reply_requires_history_instead_of_reinitializing(self):
        profiles,bundle=self.network();profile=profiles[0];profile.bind_anchor(bundle,self.peers[0].public_key)
        self.assertTrue(profile.claim_native_start())
        reopened=self.reopen(profile)
        with self.assertRaisesRegex(ValueError,'HISTORY_MISSING'):reopened.claim_native_start()
        # A directory alone only selects RESUME. The native runtime must still
        # require its real genesis/database/signing history and reject absence.
        (reopened.root/'native').mkdir()
        self.assertFalse(reopened.claim_native_start())

    def test_failure_before_or_after_commit_latches_and_reopens_exact_anchor(self):
        for after in (False,True):
            with self.subTest(after_commit=after),patch.object(store,'ROOT',Path(self.temp.name)/('fault-'+str(after))):
                # Use separate roots because each profile is deliberately
                # immutable once created, including failed initialization.
                profiles,bundle=self.network()
                profile=profiles[0];commit=profile._commit
                def fail():
                    if after:commit()
                    raise sqlite3.OperationalError('owned injected failure')
                with patch.object(profile,'_commit',side_effect=fail):
                    with self.assertRaisesRegex(ValueError,'WRITE_FAILED'):profile.bind_anchor(bundle,self.peers[0].public_key)
                self.assertEqual(profile.snapshot()['state'],'FAULT')
                with self.assertRaisesRegex(ValueError,'NOT_WRITABLE'):profile.claim_native_start()
                reopened=self.reopen(profile)
                self.assertEqual(reopened.anchor() is not None,after)

    def test_portable_password_protection_reopens_only_under_correct_private_context(self):
        with patch.object(gg_node_vault,'provider',return_value='SCRYPT_AES256_GCM'):
            profile=self.profile();invite=profile.public_invite();profile.close()
            with vault.session('a different disposable fixture password'):
                with self.assertRaises(ValueError):store.ValidatorProfile.open(profile.name)
            reopened=store.ValidatorProfile.open(profile.name);self.profiles.append(reopened)
            self.assertEqual(reopened.public_invite(),invite)

if __name__=='__main__':unittest.main()
