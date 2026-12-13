"""Independent audit for a finite learned geometric Hopfield network.

No model download, source execution, authority creation or task-answer lookup.
The caller owns browser admission, cancellation and residency checkpoints.
"""
from __future__ import annotations

import base64
import copy
import math
from pathlib import Path
import struct
import time

AI_SCHEMA='gg.cloud-gpu.ai-request.v1'
AI_KERNEL=Path(__file__).resolve().parents[1]/'qml/components/engine/RelationCloudAIGPUKernel.js'
FIELDS={'schema','operation','resume','neurons','scale','states','trainedPatterns','patterns','input','sweeps'}

class AIError(ValueError):
    pass

def _require(ok,code):
    if not ok: raise AIError(code)

def _integer(value,low,high):
    return type(value) is int and low<=value<=high

def _bits(value):
    return type(value) is list and len(value)==16 and all(type(v) is int and v in (0,1) for v in value)

def validate_request(request):
    _require(type(request) is dict and set(request)==FIELDS,'AI_REQUEST_FIELDS_INVALID')
    _require(request['schema']==AI_SCHEMA,'AI_REQUEST_SCHEMA_INVALID')
    _require(request['operation'] in ('train','recall') and type(request['resume']) is bool,'AI_OPERATION_INVALID')
    _require(type(request['neurons']) is int and request['neurons']==16 and type(request['scale']) is int and request['scale']==360,'AI_SHAPE_INVALID')
    count=request['trainedPatterns'];states=request['states']
    _require(_integer(count,0,32) and _integer(request['sweeps'],1,32),'AI_TRAINING_COUNT_INVALID')
    _require(type(states) is list and len(states)==272,'AI_STATE_INVALID')
    for i,angle in enumerate(states[:256]):
        _require(_integer(angle,148,212),'AI_WEIGHT_INVALID');weight=angle-180
        _require(abs(weight)<=count and angle==states[(i%16)*16+i//16], 'AI_WEIGHT_INVALID')
        _require(weight==0 if i%17==0 else (weight-count)%2==0,'AI_WEIGHT_INVALID')
    _require(all(type(v) is int and v in (0,180) for v in states[256:]),'AI_NEURON_INVALID')
    patterns=request['patterns'];stimulus=request['input']
    _require(type(patterns) is list and type(stimulus) is list,'AI_PATTERNS_INVALID')
    if request['operation']=='train':
        _require(request['sweeps']==1 and not stimulus and 1<=len(patterns)<=32-count,'AI_TRAINING_BUDGET_INVALID')
        _require(all(_bits(p) for p in patterns),'AI_PATTERN_INVALID')
    else:
        _require(not patterns,'AI_RECALL_ORACLE_FORBIDDEN');_require(_bits(stimulus),'AI_PATTERN_INVALID')
    return request

def _lut():
    quarter=[(math.floor(360*math.cos(k*math.pi/180)+.5),math.floor(360*math.sin(k*math.pi/180)+.5)) for k in range(90)]
    result=[]
    for a in range(360):
        x,y=quarter[a%90];result.append(((x,y),(-y,x),(-x,-y),(y,-x))[a//90])
    return result

def reference_ai(request):
    validate_request(request);state=list(request['states']);count=request['trainedPatterns']
    neuron_updates=weight_updates=0
    if request['operation']=='train':
        # Sum signed outer products independently per stored matrix element.
        for i in range(16):
            for j in range(16):
                if i!=j:
                    state[i*16+j]+=sum((2*p[i]-1)*(2*p[j]-1) for p in request['patterns'])
                    weight_updates+=len(request['patterns'])
        count+=len(request['patterns'])
    else:
        state[256:]=[bit*180 for bit in request['input']]
        for _ in range(request['sweeps']):
            for i in range(16):
                field=sum((state[i*16+j]-180)*(1 if state[256+j]==180 else -1) for j in range(16))
                if field: state[256+i]=180 if field>0 else 0
                neuron_updates+=1
    lut=_lut();xyz=[v for i,a in enumerate(state) for v in (lut[a][0]/360,lut[a][1]/360,i/272)]
    xyz=list(struct.unpack('<816f',struct.pack('<816f',*xyz)))
    return dict(degrees=state,positions=xyz,trainedPatterns=count,neuronUpdates=neuron_updates,trainingWeightUpdates=weight_updates)

def _decode(text,count,code):
    _require(type(text) is str and len(text)==4*((count*4+2)//3),'AI_OUTPUT_ENCODING_INVALID')
    try: raw=base64.b64decode(text,validate=True)
    except (ValueError,TypeError): raise AIError('AI_OUTPUT_ENCODING_INVALID') from None
    _require(len(raw)==count*4 and base64.b64encode(raw).decode('ascii')==text,'AI_OUTPUT_ENCODING_INVALID')
    return list(struct.unpack('<'+str(count)+code,raw))

def verify_result(request,value):
    started=time.perf_counter();validate_request(request)
    _require(type(value) is dict and value.get('status') in ('PASS','ERROR','UNAVAILABLE','SOFTWARE_ONLY','CANCELLED'),'AI_RESULT_INVALID')
    result=copy.deepcopy(value)
    if result['status']!='PASS':
        result.pop('degrees',None);result.pop('positions',None);return result
    _require(result.get('schema')=='gg.cloud-gpu.ai-result.v1','AI_RESULT_SCHEMA_INVALID')
    expected=reference_ai(request)
    _require(_decode(result.get('degrees'),272,'I')==expected['degrees'],'AI_OUTPUT_STATE_MISMATCH')
    actual=_decode(result.get('positions'),816,'f')
    _require(all(math.isfinite(x) and abs(x-y)<=3e-7 for x,y in zip(actual,expected['positions'])),'AI_OUTPUT_POSITION_MISMATCH')
    for key in ('trainedPatterns','neuronUpdates','trainingWeightUpdates'):
        _require(type(result.get(key)) is int and result[key]==expected[key],'AI_OUTPUT_ACCOUNTING_INVALID')
    config=result.get('configuration')
    expected_config=dict(operation=request['operation'],resume=request['resume'],neurons=16,scale=360,sweeps=request['sweeps'],count=272,inputTrainedPatterns=request['trainedPatterns'])
    _require(type(config) is dict and config==expected_config and all(type(config[k]) is type(v) for k,v in expected_config.items()),'AI_RESULT_CONFIG_INVALID')
    for key,truth in [('persistentSession',True),('residentAfterJob',True),('aiStateRetained',True),('deviceReleased',False),('temporaryBuffersReleased',True),('stateReused',request['resume'])]:
        _require(result.get(key) is truth,'AI_RESIDENCY_UNVERIFIED')
    _require(result.get('aiResidentStateBytes')==1088 and result.get('aiAllocatedBytes')==3968,'AI_BUFFER_ACCOUNTING_INVALID')
    _require(type(result.get('gpuStateBytes')) is int and 0<=result['gpuStateBytes']<=32768,'AI_LEGACY_STATE_BYTES_INVALID')
    _require(type(result.get('stateUploadCount')) is int and result['stateUploadCount']==int(not request['resume']),'AI_STATE_UPLOAD_INVALID')
    _require(type(result.get('sessionRuns')) is int and result['sessionRuns']>=1 and type(result.get('cumulativeStateUploads')) is int and result['cumulativeStateUploads']==1,'AI_SESSION_ACCOUNTING_INVALID')
    _require(all(type(result.get(k)) is int and result[k]==v for k,v in [('computeDispatchCount',1),('projectionDispatchCount',1),('hostTransfersBetweenSteps',0)]),'AI_DISPATCH_ACCOUNTING_INVALID')
    expected_temp=32+max(4,len(request['patterns'])*64)+64+3264+1088+3264+32
    _require(type(result.get('aiTransientBufferBytes')) is int and result['aiTransientBufferBytes']==expected_temp,'AI_BUFFER_ACCOUNTING_INVALID')
    _require(type(result.get('adapter')) is dict and result['adapter'].get('fallback') is False,'AI_HARDWARE_UNVERIFIED')
    times=result.get('timings')
    _require(type(times) is dict,'AI_TIMING_INVALID')
    for key in ('adapterMs','allocationMs','compileMs','uploadMs','computeWallMs','projectionMs','readbackMs'):
        _require(type(times.get(key)) in (int,float) and math.isfinite(times[key]) and times[key]>=0,'AI_TIMING_INVALID')
    gpu=times.get('gpuMs');_require(gpu is None or type(gpu) in (int,float) and math.isfinite(gpu) and gpu>=0,'AI_TIMING_INVALID')
    _require(type(times.get('cpuReferenceMs')) in (int,float) and times['cpuReferenceMs']==0,'AI_TIMING_INVALID')
    _require(result.get('gpuTimingResolved') is (gpu is not None and gpu>=1),'AI_TIMING_INVALID')
    _require(type(result.get('kernelWallMs')) in (int,float) and math.isfinite(result['kernelWallMs']) and result['kernelWallMs']>=0,'AI_TIMING_INVALID')
    result.update(backendVerified=True,backendMismatches=0,backendVerifyMs=(time.perf_counter()-started)*1000)
    return result
