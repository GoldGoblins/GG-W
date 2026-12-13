"""Independent exact audit for a finite ternary geometric associative model.

Learned factors represent a Hebbian matrix with its diagonal removed. They are
retained model parameters, not an external task-answer lookup. This stateless
GPU path does not replace the legacy resident arithmetic, dynamics or AI state.
"""
from __future__ import annotations

import base64
import copy
import math
from pathlib import Path
import struct
import time

NEURAL_SCHEMA='gg.cloud-gpu.ai-request.v2'
NEURAL_KERNEL=Path(__file__).resolve().parents[1]/'qml/components/engine/RelationCloudNeuralGPUKernel.js'
FIELDS={'schema','operation','neurons','factorCount','factors','states','patterns','input','sweeps','threshold'}
ANGLES=frozenset((0,90,180))

class NeuralError(ValueError):
    pass

def _require(ok,code):
    if not ok: raise NeuralError(code)

def _integer(value,low,high):
    return type(value) is int and low<=value<=high

def encode_angles(values):
    return base64.b64encode(bytes(values)).decode('ascii')

def decode_angles(text,count):
    _require(type(text) is str and len(text)==4*((count+2)//3),'NEURAL_ANGLE_ENCODING_INVALID')
    try: raw=base64.b64decode(text,validate=True)
    except (ValueError,TypeError): raise NeuralError('NEURAL_ANGLE_ENCODING_INVALID') from None
    _require(len(raw)==count and base64.b64encode(raw).decode('ascii')==text,'NEURAL_ANGLE_ENCODING_INVALID')
    _require(all(v in ANGLES for v in raw),'NEURAL_ANGLE_VALUE_INVALID')
    return list(raw)

def request_data(request):
    _require(type(request) is dict and set(request)==FIELDS,'NEURAL_REQUEST_FIELDS_INVALID')
    _require(request['schema']==NEURAL_SCHEMA,'NEURAL_REQUEST_SCHEMA_INVALID')
    _require(request['operation'] in ('train','recall'),'NEURAL_OPERATION_INVALID')
    n,p=request['neurons'],request['factorCount']
    _require(_integer(n,1,2048) and _integer(p,0,32),'NEURAL_SHAPE_INVALID')
    _require(_integer(request['sweeps'],1,16) and _integer(request['threshold'],0,64),'NEURAL_PARAMETER_INVALID')
    _require(n*max(p,1)*request['sweeps']<=1048576,'NEURAL_WORK_BUDGET_EXCEEDED')
    factors=decode_angles(request['factors'],n*p);states=decode_angles(request['states'],n)
    patterns=request['patterns']
    _require(type(patterns) is list,'NEURAL_PATTERNS_INVALID')
    if request['operation']=='train':
        _require(1<=len(patterns)<=32-p and request['input']=='' and request['sweeps']==1,'NEURAL_TRAINING_INVALID')
        patterns=[decode_angles(value,n) for value in patterns];stimulus=[]
    else:
        _require(not patterns,'NEURAL_RECALL_PATTERNS_FORBIDDEN')
        stimulus=decode_angles(request['input'],n)
    return factors,states,patterns,stimulus,n,p

def validate_request(request):
    request_data(request);return request

def value(angle):return angle//90-1

def _overlaps(factors,states,n,p):
    return [sum(value(factors[a*n+j])*value(states[j]) for j in range(n)) for a in range(p)]

def energy_twice(factors,states,n,p,threshold):
    overlaps=_overlaps(factors,states,n,p)
    return -sum(v*v for v in overlaps)+sum(
        (sum(value(factors[a*n+i])**2 for a in range(p))+2*threshold)*value(states[i])**2
        for i in range(n))

def project_angles(states):
    positions=[]
    for angle in states:
        positions.extend((1,0,0) if angle==0 else (0,1,0) if angle==90 else (-1,0,0))
    return positions

def reference_neural(request):
    began=time.perf_counter();factors,states,patterns,stimulus,n,p=request_data(request)
    threshold=request['threshold'];changes=updates=writes=0
    if request['operation']=='train':
        before=energy_twice(factors,states,n,p,threshold)
        factors=factors+[v for pattern in patterns for v in pattern];p+=len(patterns);writes=len(patterns)*n
        after=energy_twice(factors,states,n,p,threshold)
    else:
        states=list(stimulus);before=energy_twice(factors,states,n,p,threshold)
        overlaps=_overlaps(factors,states,n,p)
        diagonals=[sum(value(factors[a*n+i])**2 for a in range(p)) for i in range(n)]
        for _ in range(request['sweeps']):
            for i in range(n):
                previous=value(states[i])
                field=sum(value(factors[a*n+i])*overlaps[a] for a in range(p))-diagonals[i]*previous
                next_value=1 if field>threshold else -1 if field < -threshold else 0
                updates+=1
                if next_value!=previous:
                    delta=next_value-previous;states[i]=(next_value+1)*90;changes+=1
                    for a in range(p):overlaps[a]+=value(factors[a*n+i])*delta
        after=energy_twice(factors,states,n,p,threshold)
        _require(after<=before,'NEURAL_REFERENCE_ENERGY_INCREASED')
    return dict(neurons=n,factorCount=p,factors=factors,states=states,positions=project_angles(states),
        neuronUpdates=updates,factorWrites=writes,changes=changes,energyBefore=before,energyAfter=after,
        cpuMs=(time.perf_counter()-began)*1000)

def allocated_bytes(request):
    _,_,patterns,_,n,p=request_data(request)
    q=p+len(patterns);f=max(4,4*n*q)
    pattern_bytes=max(4,4*n*len(patterns));input_bytes=4*n if request['operation']=='recall' else 4
    return 2*f+32*n+pattern_bytes+input_bytes+128

def _positions(text,n):
    _require(type(text) is str and len(text)==4*((n*12+2)//3),'NEURAL_POSITION_ENCODING_INVALID')
    try: raw=base64.b64decode(text,validate=True)
    except (ValueError,TypeError): raise NeuralError('NEURAL_POSITION_ENCODING_INVALID') from None
    _require(len(raw)==n*12 and base64.b64encode(raw).decode('ascii')==text,'NEURAL_POSITION_ENCODING_INVALID')
    return list(struct.unpack('<'+str(n*3)+'f',raw))

def verify_result(request,value_result):
    began=time.perf_counter();_,_,_,_,n,_=request_data(request)
    _require(type(value_result) is dict and value_result.get('status') in ('PASS','ERROR','CANCELLED','SOFTWARE_ONLY','UNAVAILABLE'),'NEURAL_RESULT_INVALID')
    result=copy.deepcopy(value_result)
    if result['status']!='PASS':
        for name in ('factors','states','positions'):result.pop(name,None)
        return result
    _require(result.get('schema')=='gg.cloud-gpu.ai-result.v2','NEURAL_RESULT_SCHEMA_INVALID')
    reference=reference_neural(request);p=reference['factorCount']
    for key in ('neurons','factorCount','neuronUpdates','factorWrites','changes','energyBefore','energyAfter'):
        _require(type(result.get(key)) is int and result[key]==reference[key],'NEURAL_'+key.upper()+'_MISMATCH')
    _require(decode_angles(result.get('factors'),n*p)==reference['factors'],'NEURAL_FACTORS_MISMATCH')
    _require(decode_angles(result.get('states'),n)==reference['states'],'NEURAL_STATES_MISMATCH')
    _require(_positions(result.get('positions'),n)==reference['positions'],'NEURAL_POSITIONS_MISMATCH')
    for key in ('deviceReleased','buffersReleased','persistentSession','residentAfterJob'):
        _require(result.get(key) is True,'NEURAL_LIFETIME_UNVERIFIED')
    for key in ('stateReused','neuralStateRetained'):_require(result.get(key) is False,'NEURAL_STATE_LIFETIME_INVALID')
    _require(type(result.get('neuralAllocatedBytes')) is int and result['neuralAllocatedBytes']==allocated_bytes(request),'NEURAL_BUFFER_ACCOUNTING_INVALID')
    for key,expected in [('stateUploadCount',1),('factorUploadCount',1),('uploadCount',5),('computeDispatchCount',2),('neuralResidentStateBytes',0)]:
        _require(type(result.get(key)) is int and result[key]==expected,'NEURAL_TRANSFER_ACCOUNTING_INVALID')
    _require(_integer(result.get('gpuStateBytes'),0,32768),'NEURAL_LEGACY_STATE_INVALID')
    _require(type(result.get('adapter')) is dict and result['adapter'].get('fallback') is False,'NEURAL_HARDWARE_UNVERIFIED')
    times=result.get('timings');_require(type(times) is dict,'NEURAL_TIMING_INVALID')
    for field in ('adapterMs','allocationMs','compileMs','uploadMs','computeWallMs','projectionMs','readbackMs'):
        _require(type(times.get(field)) in (int,float) and math.isfinite(times[field]) and times[field]>=0,'NEURAL_TIMING_INVALID')
    gpu=times.get('gpuMs')
    _require(gpu is None or type(gpu) in (int,float) and math.isfinite(gpu) and gpu>=1,'NEURAL_TIMING_INVALID')
    _require(result.get('gpuTimingResolved') is (gpu is not None),'NEURAL_TIMING_INVALID')
    _require(type(result.get('kernelWallMs')) in (int,float) and math.isfinite(result['kernelWallMs']) and result['kernelWallMs']>=0,'NEURAL_TIMING_INVALID')
    result.update(backendVerified=True,backendMismatches=0,backendVerifyMs=(time.perf_counter()-began)*1000)
    return result
