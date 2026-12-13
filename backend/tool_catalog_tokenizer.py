"""One explicit, pinned o200k_base counter for raw JSON text, fully offline.

Vocabulary bytes are read and verified once per measurement. Native CoreBPE is built
from that immutable RAM snapshot with the pattern/specials in the verified
official tiktoken source. No registry factory, cache loader or network fallback
is called, including when a file/package is missing, replaced or corrupted.
"""
from __future__ import annotations

import ast
import base64
from functools import lru_cache
import hashlib
import json
import importlib.util
import importlib.machinery
from importlib.metadata import PackageNotFoundError,distribution,version
import os
from pathlib import Path
import stat
import struct
import sys
import threading
import types
from typing import NamedTuple

from backend.application_paths import DATA_ROOT
from backend.platform_files import secure_open,NOFOLLOW,NONBLOCK,is_link

ENCODING='o200k_base'
PACKAGE_VERSION='0.14.0'
WHEEL_SHA256='90a762670c7f968184723769a06ed51f5cf5ce5dcd1e30164f25c72d85c2d1f1'
CONSTRUCTOR_SHA256='c1e4c453c2fcf8102342c2fc3771aa647f22012ce05cb9751d2bc55830738088'
CORE_SHA256='fd279aa5d510e937a0e1ed48e9a2a346756aacae5d3533cbd27ce6261d728d18'
EXTENSION_RELATIVE='tiktoken/_tiktoken.cp313-win_amd64.pyd'
EXTENSION_SHA256='23f7cedb588c4ca31ed2f319adf72e06b1450ab69af54afee59237a616539f6a'
VOCABULARY_SHA256='446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d'
VOCABULARY_BYTES=3613922
MAX_JSON_BYTES=1024*1024
_native_lock=threading.Lock()
_native_attestation=None


class _NativeBinding(NamedTuple):
    root:str
    native_type:type
    core:object
    encode:object
    decode:object
    module:object


def _native_extension(installed_root,ranks,specials,pattern):
    """Bind a first native load, never an unproven already-loaded package.

    The private native object/method descriptors are retained directly;
    public tiktoken.Encoding/core/registry/module attributes are never used.
    A Windows deny-write/delete handle binds hashing and OS loading to one
    file. An extension mapped before our own binding is explicitly unavailable
    rather than inferred to match disk bytes that might have been restored.
    """
    global _native_attestation
    root=str(Path(installed_root).resolve())
    with _native_lock:
        if _native_attestation is not None:
            if _native_attestation.root!=root:raise ValueError('OFFLINE_NATIVE_RUNTIME_TARGET_CHANGED')
            return _native_attestation
        if os.name!='nt':raise ValueError('OFFLINE_NATIVE_PLATFORM_NOT_PINNED')
        from ctypes import WinDLL,create_unicode_buffer
        from ctypes import wintypes
        kernel=WinDLL('kernel32',use_last_error=True)
        mapped=kernel.GetModuleHandleW
        mapped.argtypes=[wintypes.LPCWSTR];mapped.restype=wintypes.HMODULE
        path=Path(root)/EXTENSION_RELATIVE
        if mapped(str(path)) or mapped(path.name) or 'tiktoken._tiktoken' in sys.modules:
            raise ValueError('OFFLINE_NATIVE_EXTENSION_ALREADY_LOADED_UNBOUND')
        if any(is_link(part) for part in (path,*path.parents)):
            raise ValueError('OFFLINE_PACKAGE_UNSAFE_PATH')
        fd=secure_open(path,os.O_RDONLY|NOFOLLOW|NONBLOCK|getattr(os,'O_BINARY',0),
                       deny_delete=True,deny_write=True)
        with os.fdopen(fd,'rb') as stream:
            before=os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_size>8*1024*1024:
                raise ValueError('OFFLINE_NATIVE_IMAGE_INVALID')
            raw=stream.read(8*1024*1024+1)
            if hashlib.sha256(raw).hexdigest()!=EXTENSION_SHA256:
                raise ValueError('OFFLINE_NATIVE_IMAGE_HASH_MISMATCH')
            # Recheck under the write/delete-denying handle. A DLL loaded and
            # its original disk file restored before this lock is not attested.
            if mapped(str(path)) or mapped(path.name) or 'tiktoken._tiktoken' in sys.modules:
                raise ValueError('OFFLINE_NATIVE_EXTENSION_ALREADY_LOADED_UNBOUND')
            spec=importlib.util.spec_from_file_location('_gg_catalog_verified._tiktoken',path)
            if spec is None or not isinstance(spec.loader,importlib.machinery.ExtensionFileLoader):
                raise ValueError('OFFLINE_NATIVE_LOADER_INVALID')
            native=importlib.util.module_from_spec(spec)
            spec.loader.exec_module(native)
            loaded=mapped(str(path))
            filename=kernel.GetModuleFileNameW
            filename.argtypes=[wintypes.HMODULE,wintypes.LPWSTR,wintypes.DWORD];filename.restype=wintypes.DWORD
            actual=create_unicode_buffer(32768)
            length=filename(loaded,actual,len(actual)) if loaded else 0
            if not length or length>=len(actual):raise ValueError('OFFLINE_NATIVE_LOADED_IMAGE_UNAVAILABLE')
            loaded_path=actual.value
            if loaded_path.startswith('\\\\?\\'):loaded_path=loaded_path[4:]
            if Path(loaded_path).resolve()!=path.resolve():
                raise ValueError('OFFLINE_NATIVE_LOADED_IMAGE_MISMATCH')
            after=os.fstat(stream.fileno())
            current=os.stat(path,follow_symlinks=False)
            handle_state=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
            # Windows fstat and path stat expose different ctime meanings.
            # Compare ctime within the held handle, and file identity/size/
            # modification time against the still delete/write-locked name.
            path_state=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
            if handle_state(before)!=handle_state(after) or path_state(before)!=path_state(current):
                raise ValueError('OFFLINE_NATIVE_IMAGE_CHANGED_DURING_LOAD')
            core=native.CoreBPE
            construct,encode,decode=core.__new__,core.encode_ordinary,core.decode_bytes
            if (not isinstance(core,type) or not isinstance(construct,types.BuiltinFunctionType)
                    or not isinstance(encode,types.MethodDescriptorType)
                    or not isinstance(decode,types.MethodDescriptorType)):
                raise ValueError('OFFLINE_NATIVE_API_IDENTITY_INVALID')
            # Construct once before publishing the private binding. A later
            # poisoned public __new__/Encoding/registry cache can never create
            # a different object even if our outer vocabulary cache is cleared.
            instance=construct(core,ranks,specials,pattern)
            if type(instance) is not core:raise ValueError('OFFLINE_NATIVE_OBJECT_IDENTITY_INVALID')
            _native_attestation=_NativeBinding(root,core,instance,encode,decode,native)
            return _native_attestation


def vocabulary_path():
    return DATA_ROOT/'tokenizers/o200k_base.tiktoken'


def _read_vocabulary():
    path=vocabulary_path()
    if any(is_link(part) for part in (path,*path.parents)):
        raise ValueError('OFFLINE_VOCABULARY_UNSAFE_PATH')
    fd=secure_open(path,os.O_RDONLY|NOFOLLOW|NONBLOCK|getattr(os,'O_BINARY',0))
    with os.fdopen(fd,'rb') as stream:
        before=os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size!=VOCABULARY_BYTES or before.st_nlink!=1:
            raise ValueError('OFFLINE_VOCABULARY_SIZE_OR_FILE_INVALID')
        raw=stream.read(VOCABULARY_BYTES+1)
        after=os.fstat(stream.fileno())
    fields=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
    if fields(before)!=fields(after) or len(raw)!=VOCABULARY_BYTES:
        raise ValueError('OFFLINE_VOCABULARY_CHANGED_DURING_READ')
    if hashlib.sha256(raw).hexdigest()!=VOCABULARY_SHA256:
        raise ValueError('OFFLINE_VOCABULARY_HASH_MISMATCH')
    return raw


def _registered_pattern(source):
    """Literal data only; never execute the constructor's cache/network loader."""
    tree=ast.parse(source)
    function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==ENCODING)
    assignments={target.id:node.value for node in function.body if isinstance(node,ast.Assign)
                 for target in node.targets if isinstance(target,ast.Name)}
    join=assignments['pat_str']
    if (not isinstance(join,ast.Call) or not isinstance(join.func,ast.Attribute) or join.func.attr!='join'
            or ast.literal_eval(join.func.value)!='|' or len(join.args)!=1 or join.keywords):
        raise ValueError('OFFLINE_PATTERN_UNSUPPORTED')
    parts=ast.literal_eval(join.args[0])
    if not isinstance(parts,list) or not parts or any(not isinstance(p,str) for p in parts):
        raise ValueError('OFFLINE_PATTERN_INVALID')
    constants={target.id:ast.literal_eval(node.value) for node in tree.body if isinstance(node,ast.Assign)
        and isinstance(node.value,ast.Constant) and isinstance(node.value.value,str)
        for target in node.targets if isinstance(target,ast.Name)}
    special=assignments['special_tokens']
    if not isinstance(special,ast.Dict):raise ValueError('OFFLINE_SPECIAL_TOKENS_INVALID')
    specials={constants[key.id] if isinstance(key,ast.Name) else ast.literal_eval(key):ast.literal_eval(value)
              for key,value in zip(special.keys,special.values)}
    return '|'.join(parts),specials


def _package_sources():
    if version('tiktoken')!=PACKAGE_VERSION:raise ValueError('OFFLINE_PACKAGE_VERSION_NOT_PINNED')
    installed=distribution('tiktoken')
    root=Path(installed.locate_file(''))
    sources={}
    for relative,expected in [('tiktoken_ext/openai_public.py',CONSTRUCTOR_SHA256),
                              ('tiktoken/core.py',CORE_SHA256),(EXTENSION_RELATIVE,EXTENSION_SHA256)]:
        path=root/relative
        if any(is_link(part) for part in (path,*path.parents)):
            raise ValueError('OFFLINE_PACKAGE_UNSAFE_PATH')
        fd=secure_open(path,os.O_RDONLY|NOFOLLOW|NONBLOCK|getattr(os,'O_BINARY',0))
        with os.fdopen(fd,'rb') as stream:
            before=os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_size>8*1024*1024:
                raise ValueError('OFFLINE_PACKAGE_SOURCE_SIZE_INVALID')
            raw=stream.read(8*1024*1024+1)
            after=os.fstat(stream.fileno())
        state=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
        if state(before)!=state(after) or len(raw)!=before.st_size:
            raise ValueError('OFFLINE_PACKAGE_SOURCE_CHANGED_DURING_READ')
        if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('OFFLINE_PACKAGE_SOURCE_HASH_MISMATCH')
        sources[relative]=raw
    return root,sources


@lru_cache(maxsize=1)
def _encoder(vocabulary,constructor_source,installed_root):
    ranks={}
    for line in vocabulary.splitlines():
        token,rank=line.split()
        key=base64.b64decode(token,validate=True)
        if key in ranks:raise ValueError('OFFLINE_VOCABULARY_DUPLICATE_TOKEN')
        ranks[key]=int(rank)
    if len(ranks)!=199998 or set(ranks.values())!=set(range(199998)):
        raise ValueError('OFFLINE_VOCABULARY_RANKS_INVALID')
    pattern,specials=_registered_pattern(constructor_source)
    return _native_extension(installed_root,ranks,specials,pattern)


def count_json_text(raw,*,encoding=None):
    """Count the caller's exact UTF-8 bytes, not provider framing or usage."""
    if not isinstance(raw,bytes) or len(raw)>MAX_JSON_BYTES:raise ValueError('TOOL_TOKENIZER_INPUT_LIMIT')
    try:text=raw.decode('utf-8')
    except UnicodeError:raise ValueError('TOOL_TOKENIZER_UTF8_INVALID') from None
    try:json.loads(text,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('TOOL_TOKENIZER_JSON_INVALID')))
    except (json.JSONDecodeError,RecursionError):raise ValueError('TOOL_TOKENIZER_JSON_INVALID') from None
    if encoding not in (None,ENCODING):raise ValueError('TOOL_TOKENIZER_ENCODING_UNSUPPORTED')
    result={'status':'ENCODING_NOT_SELECTED','count':None,'encoding':encoding,
        'meaning':'EXACT_RAW_JSON_TEXT_ENCODING_ONLY_NOT_PROVIDER_USAGE',
        'serialization':'RAW_EXACT_UTF8_JSON_TEXT',
        'payload_sha256':hashlib.sha256(raw).hexdigest(),'payload_utf8_bytes':len(raw),
        'model':None,'provider_usage':'NOT_INFERRED','network_fallback':False,
        'package':{'name':'tiktoken','version':None,'pinned_version':PACKAGE_VERSION,
                   'approved_wheel_sha256':WHEEL_SHA256},
        'vocabulary':{'name':ENCODING,'sha256':VOCABULARY_SHA256,'bytes':VOCABULARY_BYTES}}
    if encoding is None:return result
    try:
        # Never pass a path/URL to a tiktoken loader: the encoder consumes only
        # these verified bytes even if the original file disappears afterwards.
        vocabulary=_read_vocabulary()
        installed_root,sources=_package_sources()
        binding=_encoder(vocabulary,sources['tiktoken_ext/openai_public.py'],str(installed_root.resolve()))
        encoder=binding.core
        if type(encoder) is not binding.native_type:raise ValueError('OFFLINE_NATIVE_OBJECT_IDENTITY_INVALID')
        tokens=binding.encode(encoder,text)
        if binding.decode(encoder,tokens).decode('utf-8')!=text:raise ValueError('OFFLINE_TOKEN_ROUNDTRIP_FAILED')
        result.update(status='VERIFIED_OFFLINE_ENCODING_COUNT',count=len(tokens),
            token_ids_sha256=hashlib.sha256(b''.join(struct.pack('<I',t) for t in tokens)).hexdigest())
        result['package'].update(version=PACKAGE_VERSION,constructor_source_sha256=CONSTRUCTOR_SHA256,
            core_source_sha256=CORE_SHA256,extension_sha256=EXTENSION_SHA256,
            python_core_wrapper='VERIFIED_SOURCE_SNAPSHOT_NOT_IMPORTED_OR_USED',
            execution='PRIVATE_VERIFIED_NATIVE_COREBPE_CAPTURED_DESCRIPTORS')
    except (OSError,ValueError,KeyError,StopIteration,PackageNotFoundError,ImportError,SyntaxError,RuntimeError) as error:
        result.update(status='UNAVAILABLE_OFFLINE_TOKENIZER',reason=str(error) if str(error).startswith('OFFLINE_') else
            'OFFLINE_VOCABULARY_MISSING' if isinstance(error,FileNotFoundError) else 'OFFLINE_PACKAGE_OR_VOCABULARY_UNAVAILABLE')
    return result
