"""Bounded audit for W=F F^T from XYZ or up to 32 geometry/motion channels.

All N-squared entries remain derived relationships. Requests and scratch are
bounded; independent Float64 and deterministic Float32 audits check outputs.
"""
from __future__ import annotations
import base64
import copy
import math
from pathlib import Path
import struct
import time

MATRIX_SCHEMA='gg.cloud-gpu.matrix-request.v1'
MATRIX_FEATURE_SCHEMA='gg.cloud-gpu.matrix-request.v2'
MATRIX_KERNEL=Path(__file__).resolve().parents[1]/'qml/components/engine/RelationCloudMatrixGPUKernel.js'
UNIT=2**-24
MIN_NORMAL=2**-126
class MatrixError(ValueError):pass

def _require(ok,code):
    if not ok:raise MatrixError(code)
def f32(value):return struct.unpack('<f',struct.pack('<f',value))[0]
def _canonical(value,limit):
    return type(value) in (float,int) and abs(value)<=limit and math.isfinite(value) and f32(value)==value

def _decode(text,count,limit=None):
    _require(type(text) is str and len(text)==4*((count*4+2)//3),'MATRIX_OUTPUT_ENCODING_INVALID')
    try:raw=base64.b64decode(text,validate=True)
    except (ValueError,TypeError):raise MatrixError('MATRIX_OUTPUT_ENCODING_INVALID') from None
    _require(len(raw)==count*4 and base64.b64encode(raw).decode('ascii')==text,'MATRIX_OUTPUT_ENCODING_INVALID')
    values=list(struct.unpack('<'+str(count)+'f',raw))
    if limit is not None:_require(all(math.isfinite(v) and abs(v)<=limit for v in values),'MATRIX_PACKED_VALUE_INVALID')
    return values

def request_data(request):
    _require(type(request) is dict,'MATRIX_REQUEST_FIELDS_INVALID')
    if request.get('schema')==MATRIX_SCHEMA:
        _require(set(request)=={'schema','positions','input'},'MATRIX_REQUEST_FIELDS_INVALID')
        x,p=request['input'],request['positions']
        _require(type(x) is list and 1<=len(x)<=8192,'MATRIX_COUNT_INVALID')
        _require(type(p) is list and len(p)==3*len(x),'MATRIX_POSITIONS_INVALID')
        _require(all(_canonical(v,16) for v in p),'MATRIX_POSITION_INVALID')
        _require(all(_canonical(v,1) for v in x),'MATRIX_INPUT_INVALID')
        return p,x,len(x),3
    _require(request.get('schema')==MATRIX_FEATURE_SCHEMA,'MATRIX_REQUEST_SCHEMA_INVALID')
    _require(set(request)=={'schema','count','channels','features','input'},'MATRIX_REQUEST_FIELDS_INVALID')
    n,d=request['count'],request['channels']
    _require(type(n) is int and 1<=n<=8192,'MATRIX_COUNT_INVALID')
    _require(type(d) is int and 1<=d<=32,'MATRIX_CHANNEL_COUNT_INVALID')
    return _decode(request['features'],n*d,16),_decode(request['input'],n,1),n,d

def validate_request(request):request_data(request);return request

def reference_matrix(request,*,decoded=None):
    p,x,n,d=decoded or request_data(request)
    moments=[math.fsum(p[d*j+a]*x[j] for j in range(n)) for a in range(d)]
    output=[math.fsum(p[d*i+a]*moments[a] for a in range(d)) for i in range(n)]
    return dict(count=n,channels=d,moments=moments,output=output)
def _gamma(k):return k*UNIT/(1-k*UNIT)

def error_bounds(request,reference=None,*,decoded=None):
    """Absolute forward-error bounds for tree reduction and D-term output."""
    p,x,n,d=decoded or request_data(request);ref=reference or reference_matrix(request,decoded=(p,x,n,d));groups=(n+255)//256
    absolute=[math.fsum(abs(p[d*j+a]*x[j]) for j in range(n)) for a in range(d)]
    moment=[_gamma(8+groups+2)*v+(n+groups+16)*MIN_NORMAL for v in absolute]
    dg=_gamma(2*d+1)
    output=[(1+dg)*math.fsum(abs(p[d*i+a])*moment[a] for a in range(d))
            +dg*math.fsum(abs(p[d*i+a]*ref['moments'][a]) for a in range(d))
            +(64*n+64)*d*MIN_NORMAL for i in range(n)]
    return dict(moments=moment,output=output)

def shader_moments(request,*,decoded=None):
    """Independent deterministic per-channel Float32 reduction tree."""
    p,x,n,d=decoded or request_data(request);result=[0.0]*d
    for first in range(0,n,256):
        for axis in range(d):
            scratch=[f32(p[d*j+axis]*x[j]) if j<n else 0.0 for j in range(first,first+256)]
            stride=128
            while stride:
                for lane in range(stride):scratch[lane]=f32(scratch[lane]+scratch[lane+stride])
                stride//=2
            result[axis]=f32(result[axis]+scratch[0])
    return result

def allocated_bytes(count,channels=3):return 4*count*(channels+3)+4*channels*((count+255)//256)+8*channels+48

def verify_result(request,value):
    began=time.perf_counter();decoded=request_data(request);p,x,n,d=decoded
    _require(type(value) is dict and value.get('status') in ('PASS','ERROR','CANCELLED','SOFTWARE_ONLY','UNAVAILABLE'),'MATRIX_RESULT_INVALID')
    result=copy.deepcopy(value)
    if result['status']!='PASS':result.pop('output',None);result.pop('moments',None);return result
    v2=request['schema']==MATRIX_FEATURE_SCHEMA
    _require(result.get('schema')=='gg.cloud-gpu.matrix-result.v'+('2' if v2 else '1'),'MATRIX_RESULT_SCHEMA_INVALID')
    _require(type(result.get('count')) is int and result['count']==n,'MATRIX_COUNT_INVALID')
    if v2:_require(type(result.get('channels')) is int and result['channels']==d,'MATRIX_CHANNEL_COUNT_INVALID')
    reference=reference_matrix(request,decoded=decoded);bounds=error_bounds(request,reference,decoded=decoded)
    actual=_decode(result.get('output'),n);moments=result.get('moments')
    _require(type(moments) is list and len(moments)==d and all(_canonical(v,131072) for v in moments),'MATRIX_MOMENTS_INVALID')
    expected_tree=shader_moments(request,decoded=decoded)
    for axis,(got,expected) in enumerate(zip(moments,expected_tree)):
        bits=struct.unpack('<I',struct.pack('<f',abs(expected)))[0]
        ulp=struct.unpack('<f',struct.pack('<I',bits+1))[0]-abs(expected)
        tight=4*ulp+(n+48)*MIN_NORMAL
        _require(abs(got-expected)<=tight and abs(got-reference['moments'][axis])<=bounds['moments'][axis],'MATRIX_MOMENT_MISMATCH')
    errors=[]
    for i,(got,expected) in enumerate(zip(actual,reference['output'])):
        _require(math.isfinite(got) and abs(got-expected)<=bounds['output'][i],'MATRIX_OUTPUT_MISMATCH')
        local=math.fsum(p[d*i+a]*moments[a] for a in range(d))
        local_bound=_gamma(2*d+1)*math.fsum(abs(p[d*i+a]*moments[a]) for a in range(d))+64*d*MIN_NORMAL
        _require(abs(got-local)<=local_bound,'MATRIX_OUTPUT_MISMATCH');errors.append(abs(got-expected))
    _require(type(result.get('matrixAllocatedBytes')) is int and result['matrixAllocatedBytes']==allocated_bytes(n,d),'MATRIX_BUFFER_ACCOUNTING_INVALID')
    _require(type(result.get('computeDispatchCount')) is int and result['computeDispatchCount']==3,'MATRIX_DISPATCH_INVALID')
    for key in ('deviceReleased','buffersReleased','persistentSession','residentAfterJob'):_require(result.get(key) is True,'MATRIX_LIFETIME_UNVERIFIED')
    _require(type(result.get('gpuStateBytes')) is int and 0<=result['gpuStateBytes']<=32768,'MATRIX_LEGACY_STATE_BYTES_INVALID')
    _require(type(result.get('adapter')) is dict and result['adapter'].get('fallback') is False,'MATRIX_HARDWARE_UNVERIFIED')
    times=result.get('timings');_require(type(times) is dict,'MATRIX_TIMING_INVALID')
    for field in ('adapterMs','allocationMs','compileMs','uploadMs','computeWallMs','readbackMs'):
        _require(type(times.get(field)) in (int,float) and math.isfinite(times[field]) and times[field]>=0,'MATRIX_TIMING_INVALID')
    gpu=times.get('gpuMs');_require(gpu is None or type(gpu) in (int,float) and math.isfinite(gpu) and gpu>=1,'MATRIX_TIMING_INVALID')
    _require(result.get('gpuTimingResolved') is (gpu is not None),'MATRIX_TIMING_INVALID')
    _require(type(times.get('cpuReferenceMs')) in (int,float) and times['cpuReferenceMs']==0,'MATRIX_TIMING_INVALID')
    _require(type(result.get('kernelWallMs')) in (int,float) and math.isfinite(result['kernelWallMs']) and result['kernelWallMs']>=0,'MATRIX_TIMING_INVALID')
    result.update(backendVerified=True,backendMismatches=0,backendVerifyMs=(time.perf_counter()-began)*1000,
        maxAbsoluteError=max(errors),maxAllowedError=max(bounds['output']))
    return result
