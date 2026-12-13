"""Pinned offline encoding, real local vocabulary, no model/network fallback."""
from __future__ import annotations

import base64
from contextlib import ExitStack
import hashlib
from importlib.metadata import distribution
import json
from pathlib import Path
import socket
import struct
import tempfile
import types
import unittest
from unittest.mock import patch
import urllib.request

from backend import tool_catalog_tokenizer as tokenizer
from backend.test_artifact_budget import ArtifactBudget


class OfflineCatalogTokenizerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        value=tokenizer.count_json_text(b'{"hello":"world"}',encoding='o200k_base')
        if value['status']!='VERIFIED_OFFLINE_ENCODING_COUNT':
            raise unittest.SkipTest('Optional approved pinned offline tokenizer/vocabulary unavailable: '+value.get('reason','UNKNOWN'))
        cls.vocabulary=tokenizer._read_vocabulary()

    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        temporary=self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-offline-tokens-'))
        self.budget=self.stack.enter_context(ArtifactBudget(Path(temporary),byte_cap=128*1024**2))
        self.vocab=self.budget.path/'o200k_base.tiktoken';self.vocab.write_bytes(self.vocabulary)
        self.stack.enter_context(patch.object(tokenizer,'vocabulary_path',return_value=self.vocab))
        import requests,tiktoken,tiktoken.load
        self.requests=[]
        def forbidden(*_args,**_kwargs):
            self.requests.append(True)
            raise AssertionError('OFFLINE_PATH_ATTEMPTED_NETWORK_OR_FACTORY')
        for owner,name in [(socket,'socket'),(socket,'create_connection'),(urllib.request,'urlopen'),
                           (requests,'get'),(tiktoken,'get_encoding'),(tiktoken.load,'read_file_cached')]:
            self.stack.enter_context(patch.object(owner,name,side_effect=forbidden))

    def tearDown(self):
        self.assertEqual(self.requests,[])
        self.budget.check_budget()

    def test_exact_frozen_json_vector_has_registered_encoding_and_reproducible_ids(self):
        raw=b'{"hello":"world"}'
        value=tokenizer.count_json_text(raw,encoding='o200k_base')
        self.assertEqual(value['status'],'VERIFIED_OFFLINE_ENCODING_COUNT')
        self.assertEqual(value['count'],5)
        self.assertEqual(value['token_ids_sha256'],'e17d8425ba7f44e957169e890cd249f9945f1b90391e3b03325b637b3d1df830')
        self.assertEqual(value['payload_sha256'],hashlib.sha256(raw).hexdigest())
        self.assertEqual(value['package']['version'],'0.14.0')
        self.assertEqual(value['vocabulary']['sha256'],tokenizer.VOCABULARY_SHA256)
        self.assertEqual(value['provider_usage'],'NOT_INFERRED')
        self.assertIsNone(value['model'])

    def test_unicode_and_special_spellings_match_official_constructor_with_in_memory_ranks(self):
        import tiktoken
        import tiktoken_ext.openai_public as official
        ranks={base64.b64decode(token):int(rank) for token,rank in (line.split() for line in self.vocabulary.splitlines())}
        def provided_bytes(url,expected_hash):
            self.assertEqual(url,'https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken')
            self.assertEqual(expected_hash,tokenizer.VOCABULARY_SHA256)
            return ranks
        # Independent reference constructor uses only these already verified
        # ranks. Its network/cache loader is replaced in a private globals
        # copy, never by changing another worker's factory/network policy.
        constructor=types.FunctionType(official.o200k_base.__code__,
            {**official.o200k_base.__globals__,'load_tiktoken_bpe':provided_bytes})
        reference=tiktoken.Encoding(**constructor())
        raw=json.dumps({'text':'Räkor 🐉 och <|endoftext|>','quote':'”dubbel”\u202f rad\n'},ensure_ascii=False,separators=(',',':')).encode('utf-8')
        expected=reference.encode_ordinary(raw.decode('utf-8'))
        value=tokenizer.count_json_text(raw,encoding='o200k_base')
        self.assertEqual(value['count'],len(expected))
        self.assertEqual(value['token_ids_sha256'],hashlib.sha256(b''.join(struct.pack('<I',t) for t in expected)).hexdigest())
        self.assertEqual(reference.decode(expected),raw.decode('utf-8'))

    def test_no_explicit_encoding_does_not_read_vocabulary_or_load_encoder(self):
        with patch.object(tokenizer,'_read_vocabulary',side_effect=AssertionError('NOT_SELECTED')):
            value=tokenizer.count_json_text(b'{}')
        self.assertEqual(value['status'],'ENCODING_NOT_SELECTED')
        self.assertIsNone(value['count'])

    def test_pretty_json_keeps_exact_payload_and_does_not_claim_compact_serialization(self):
        compact=b'{"hello":"world"}'
        pretty=b'{\n  "hello": "world"\n}'
        value=tokenizer.count_json_text(pretty,encoding='o200k_base')
        self.assertEqual(value['status'],'VERIFIED_OFFLINE_ENCODING_COUNT')
        self.assertEqual(value['serialization'],'RAW_EXACT_UTF8_JSON_TEXT')
        self.assertEqual(value['payload_sha256'],hashlib.sha256(pretty).hexdigest())
        self.assertEqual(value['payload_utf8_bytes'],len(pretty))
        self.assertNotEqual(value['payload_sha256'],hashlib.sha256(compact).hexdigest())

    def test_missing_vocabulary_stays_unavailable_even_after_previous_success(self):
        self.assertEqual(tokenizer.count_json_text(b'{}',encoding='o200k_base')['status'],'VERIFIED_OFFLINE_ENCODING_COUNT')
        self.vocab.unlink()
        value=tokenizer.count_json_text(b'{}',encoding='o200k_base')
        self.assertEqual(value['status'],'UNAVAILABLE_OFFLINE_TOKENIZER')
        self.assertEqual(value['reason'],'OFFLINE_VOCABULARY_MISSING')
        self.assertIsNone(value['count'])

    def test_same_size_corrupt_vocabulary_cannot_reuse_old_encoder_or_fetch_replacement(self):
        changed=bytearray(self.vocabulary);changed[0]^=1;self.vocab.write_bytes(changed)
        value=tokenizer.count_json_text(b'{}',encoding='o200k_base')
        self.assertEqual(value['reason'],'OFFLINE_VOCABULARY_HASH_MISMATCH')
        self.assertIsNone(value['count'])

    def test_deleted_original_after_verified_read_uses_only_same_bytes_then_next_read_is_unavailable(self):
        original=tokenizer._package_sources
        def after_read():
            self.vocab.unlink()
            return original()
        with patch.object(tokenizer,'_package_sources',side_effect=after_read), \
             patch.object(tokenizer,'_read_vocabulary',wraps=tokenizer._read_vocabulary) as read:
            value=tokenizer.count_json_text(b'{"hello":"world"}',encoding='o200k_base')
        self.assertEqual(read.call_count,1)
        self.assertEqual(value['count'],5)
        self.assertEqual(tokenizer.count_json_text(b'{}',encoding='o200k_base')['reason'],'OFFLINE_VOCABULARY_MISSING')

    def test_unapproved_package_version_is_unknown_without_factory_or_fallback(self):
        with patch.object(tokenizer,'version',return_value='0.0.0'):
            value=tokenizer.count_json_text(b'{}',encoding='o200k_base')
        self.assertEqual(value['reason'],'OFFLINE_PACKAGE_VERSION_NOT_PINNED')
        self.assertIsNone(value['count'])

    def test_bad_json_unknown_encoding_and_oversize_input_are_rejected_before_resource_read(self):
        with patch.object(tokenizer,'_read_vocabulary',side_effect=AssertionError('INVALID_INPUT_READ')):
            for raw,encoding,reason in [(b'not-json','o200k_base','JSON_INVALID'),(b'{}','unknown','ENCODING_UNSUPPORTED'),
                                       (b' '* (tokenizer.MAX_JSON_BYTES+1),'o200k_base','INPUT_LIMIT')]:
                with self.subTest(reason=reason),self.assertRaisesRegex(ValueError,reason):
                    tokenizer.count_json_text(raw,encoding=encoding)


if __name__=='__main__':unittest.main()
