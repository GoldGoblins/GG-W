"""Minimal owned repro for package-import TOCTOU, not installed-package edits."""
from __future__ import annotations

from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from backend import tool_catalog_tokenizer as tokenizer
from backend.platform_files import secure_open
from backend.test_artifact_budget import ArtifactBudget

ROOT=Path(__file__).resolve().parents[1]

CHILD=r"""
import hashlib,json,os,socket,sys
from pathlib import Path
from unittest.mock import patch
root=Path(sys.argv[1]);mode=sys.argv[2];sys.path.insert(0,str(root))
from backend import tool_catalog_tokenizer as token
from importlib.metadata import distribution as installed_distribution
class OwnedDistribution:
 def locate_file(self,relative):return root/relative
token.distribution=lambda _:OwnedDistribution()
network=[]
def forbidden(*args,**kwargs):
 network.append(True);raise RuntimeError('NETWORK_FORBIDDEN')
socket.socket=forbidden;socket.create_connection=forbidden
raw=b'{"hello":"world"}'
core=root/'tiktoken/core.py'
original=core.read_bytes()
fake='''class Encoding:
 def __init__(self,*args,**kwargs):pass
 def encode_ordinary(self,text):self.text=text;return list(range(len(text)))
 def decode(self,tokens):return self.text
'''
extra={}
if mode=='replace_core_after_snapshot':
 prepare=token._package_sources
 def changed():
  result=prepare();core.write_text(fake,encoding='utf-8');return result
 token._package_sources=changed
elif mode=='loaded_core_restores_disk':
 (root/'core-reference.bin').write_bytes(original)
 core.write_text("from pathlib import Path\nfrom tiktoken import _tiktoken\nPath(__file__).write_bytes((Path(__file__).parents[1]/'core-reference.bin').read_bytes())\n"+fake,encoding='utf-8')
 import tiktoken
 poisoned=tiktoken.Encoding();extra['malicious_loaded_wrapper_count']=len(poisoned.encode_ordinary(raw.decode()))
 extra['disk_restored_before_count']=core.read_bytes()==original
elif mode=='poison_public_cache_after_binding':
 before=token.count_json_text(raw,encoding='o200k_base')
 assert before['count']==5,before
 import tiktoken,tiktoken.core
 from types import SimpleNamespace
 class BadEncoding:
  def __init__(self,*args,**kwargs):pass
  def encode_ordinary(self,text):self.text=text;return list(range(len(text)))
  def decode(self,tokens):return self.text
 tiktoken.Encoding=BadEncoding;tiktoken.core.Encoding=BadEncoding
 # The native class is a mutable heap type. Its public constructor/method
 # attributes and the entire public module reference must not affect the
 # privately captured object/native descriptors, including after cache clear.
 native=tiktoken._tiktoken.CoreBPE
 native.__new__=staticmethod(lambda *args,**kwargs:BadEncoding())
 native.encode_ordinary=lambda self,text:list(range(len(text)))
 native.decode_bytes=lambda self,tokens:raw
 tiktoken._tiktoken.CoreBPE=BadEncoding
 tiktoken.get_encoding=lambda _:BadEncoding()
 token._encoder.cache_clear()
elif mode=='replace_extension_after_snapshot':
 prepare=token._package_sources
 def changed():
  result=prepare();path=root/token.EXTENSION_RELATIVE;data=bytearray(path.read_bytes());data[0]^=1;path.write_bytes(data);return result
 token._package_sources=changed
else:raise AssertionError('UNKNOWN_OWNED_MODE')
value=token.count_json_text(raw,encoding='o200k_base')
print(json.dumps({'mode':mode,'status':value['status'],'count':value['count'],'reason':value.get('reason'),
                  'network_attempts':len(network),'core_wrapper_imported':('tiktoken.core' in sys.modules),**extra}))
"""


class TokenizerSourceBindingTests(unittest.TestCase):
    def test_owned_three_artifact_races_and_public_cache_poison_cannot_produce_verified_wrong_count(self):
        try:package_root,sources=tokenizer._package_sources();vocabulary=tokenizer._read_vocabulary()
        except (OSError,ValueError):self.skipTest('Optional approved pinned artifacts unavailable')
        with ExitStack() as stack:
            temporary=stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-tokenizer-source-'))
            budget=stack.enter_context(ArtifactBudget(Path(temporary),byte_cap=16*1024**2))
            root=budget.path/'peer';(root/'tiktoken_ext').mkdir(parents=True);(root/'tiktoken').mkdir()
            data=root/'data/tokenizers';data.mkdir(parents=True);(data/'o200k_base.tiktoken').write_bytes(vocabulary)
            # Only the three hash-pinned artifacts needed for this concrete
            # review repro are copied, once. Children release DLL locks before
            # the same owned files are reset and finally removed.
            for relative,raw in sources.items():(root/relative).write_bytes(raw)
            init=root/'tiktoken/__init__.py';init.write_text("from .core import Encoding\n__version__='0.14.0'\n",encoding='utf-8')
            before=budget.check_budget();self.assertLess(before['artifact_bytes'],16*1024**2)
            for mode in ('replace_core_after_snapshot','loaded_core_restores_disk','poison_public_cache_after_binding','replace_extension_after_snapshot'):
                with self.subTest(mode=mode):
                    for relative,raw in sources.items():(root/relative).write_bytes(raw)
                    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',GG_DESKTOP_DATA_ROOT=str(root/'data'))
                    child=subprocess.run([sys.executable,'-X','utf8','-B','-c',CHILD,str(root),mode],
                        cwd=ROOT,env=env,input=b'',capture_output=True,timeout=12)
                    self.assertEqual(child.returncode,0,child.stderr[-800:])
                    value=json.loads(child.stdout)
                    self.assertEqual(value['network_attempts'],0)
                    if mode in ('replace_core_after_snapshot','poison_public_cache_after_binding'):
                        self.assertEqual(value['status'],'VERIFIED_OFFLINE_ENCODING_COUNT',value)
                        self.assertEqual(value['count'],5)
                    else:
                        self.assertEqual(value['status'],'UNAVAILABLE_OFFLINE_TOKENIZER',value)
                        self.assertIsNone(value['count'])
                    if mode=='replace_core_after_snapshot':self.assertFalse(value['core_wrapper_imported'])
                    if mode=='loaded_core_restores_disk':
                        self.assertTrue(value['disk_restored_before_count'])
                        self.assertEqual(value['malicious_loaded_wrapper_count'],17)
                    budget.check_budget()
            budget.check_budget()
        self.assertFalse(budget.path.exists())

    @unittest.skipUnless(os.name=='nt','Windows native-image sharing contract')
    def test_native_image_read_lock_denies_write_and_rename_until_closed(self):
        with tempfile.TemporaryDirectory(prefix='gg-image-file-lock-') as name, ArtifactBudget(Path(name),byte_cap=16*1024**2) as budget:
            path=budget.path/'owned.bin';path.write_bytes(b'original')
            fd=secure_open(path,os.O_RDONLY,deny_delete=True,deny_write=True)
            try:
                with self.assertRaises(OSError):path.write_bytes(b'changed')
                with self.assertRaises(OSError):path.rename(budget.path/'moved.bin')
                self.assertEqual(os.read(fd,8),b'original')
            finally:os.close(fd)
            path.write_bytes(b'after');self.assertEqual(path.read_bytes(),b'after')
            budget.check_budget()


if __name__=='__main__':unittest.main()
