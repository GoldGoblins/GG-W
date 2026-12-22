"""Bounded portable learned models, stored as actual binary .ggmodel files.

Optional bounded rehearsal material shares the model's integrity envelope.
No render buffers, executable loader or object deserialization is stored.
Construction/inspection/listing missing storage have no filesystem side effects.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import struct
import threading

try:
    import numpy as np
except ImportError:  # Minimal non-vector runtimes retain the literal observer.
    np=None

from backend.application_paths import STATE_ROOT
from backend.platform_files import atomic_replace, secure_open, set_private_mode, sync_directory
from backend.platform_support import file_locks

MAX_LEGACY_MODEL_FILE_BYTES=1024**2
MAX_MODEL_FILE_BYTES=64*1024**2
MAX_GUEST_MODEL_FILE_BYTES=MAX_MODEL_FILE_BYTES
MAX_FILES_MODEL_FILE_BYTES=8*1024**2
MAX_ENTRIES=32
STORE_LIMIT=256*1024**2
MAX_SCENE_TIME=2**32-1
# Each engine owns one mutable entry. The coordinate-authoritative engine never
# replaces the earlier learned network. Explicit saves retain content addresses.
CHECKPOINT_ID='continuous-checkpoint'
GEOMETRIC_CHECKPOINT_ID='geometric-checkpoint'
_CHECKPOINT_IDS=(CHECKPOINT_ID,GEOMETRIC_CHECKPOINT_ID)
_CHECKPOINT_WITNESS_LIMIT=512*1024
HEADER=32
DIGEST=32
META_LIMIT=16384
PRACTICE_LIMIT=4608
MAX_LEARNING_STATE_BYTES=8192
MAGIC=b'GGMDL001'
MANIFEST='gg.model-file.manifest.v1'
TERNARY='gg.cloud-neural.model.v1'
LANGUAGE='gg.cloud-language.model.v1'
LANGUAGE_SCENE='gg.cloud-language.model.v2'
GEOMETRIC='gg.cloud-geometric-computer.model.v1'
GEOMETRIC_VOLUME='gg.cloud-geometric-computer.model.v2'
GEOMETRIC_MACHINE='gg.cloud-geometric-computer.model.v3'
PROCESSOR='gg.cloud-geometric-cpu.rv32i.v1'
GEOMETRIC_GUEST='gg.cloud-geometric-computer.model.v4'
GUEST_PROCESSOR='gg.cloud-geometric-cpu.rv32im-paged.v1'
PAGED_MEMORY='gg.cloud-paged-geometry.memory.v1'
SINGLE_CLOUD_MEMORY='gg.cloud-paged-geometry.single-cloud-memory.v1'
TENSOR='gg.cloud-geometric-tensor.matrix.v1'
FACTORIZED_TENSOR='gg.cloud-geometric-tensor.factorized.v1'
TENSOR_BINDING='gg.cloud-geometric-tensor.mlp-binding.v1'
CAUSAL_LANGUAGE='gg.cloud-geometric-language.decoder.v1'
SHARED_FEATURES='gg.cloud-geometric.shared-byte-features.v1'
CAUSAL_KNOWLEDGE_DOMAINS=('language','arithmetic','logic','geometry','science','state')
MAX_TENSOR_BYTES=512*1024**2
PAGE_BYTES=4096
PAGE_SCALARS=3072
FILES_BYTES=16*1024**2
FILES_FIRST_PAGE=0xe00000//PAGE_BYTES
FILES_MAX_PAGES=512
_ID=re.compile(r'[0-9a-f]{64}\Z')
_TEMPORARY=re.compile(r'\.model-save-[0-9a-f]{24}\.tmp\Z')
_ARRAYS=('input','hiddenBias','output','outputBias','generator','positions','velocities')
_SCENE_ARRAYS=('localPositions','pointSpin','centers','frames','orientations','cloudSpin','cloudOrbit')
_GEOMETRY_SCALARS=('schema','count','clouds','pointsPerCloud','phaseBits','centerCloud','epoch','normalizationScale')


class ModelStoreError(ValueError):
    pass


def _need(condition,code):
    if not condition:
        raise ModelStoreError(code)


def _keys(value,names):
    _need(type(value) is dict and set(value)==set(names),'MODEL_FIELDS_INVALID')


def _integer(value,low,high):
    _need(type(value) is int and low<=value<=high,'MODEL_INTEGER_INVALID')
    return value


def _causal_language_metadata(language,tensor,binding):
    anchors=type(language) is dict and 'knowledgeAnchors' in language
    factorized=type(language) is dict and 'factorRank' in language
    _keys(language,('schema','width','layers','heads','ffn','context','offset','seed','steps')
          +(('knowledgeAnchors',) if anchors else ())+(('factorRank',) if factorized else ()))
    if anchors:
        values=language['knowledgeAnchors']
        _keys(values,CAUSAL_KNOWLEDGE_DOMAINS)
        for value in values.values():
            _need(type(value) in (int,float) and 0<=value<=10**9 and math.isfinite(value),
                  'MODEL_CAUSAL_KNOWLEDGE_ANCHOR_INVALID')
    _need(language['schema']==CAUSAL_LANGUAGE,'MODEL_CAUSAL_LANGUAGE_SCHEMA_INVALID')
    width=_integer(language['width'],8,1024)
    layers=_integer(language['layers'],1,24)
    heads=_integer(language['heads'],1,32)
    ffn=_integer(language['ffn'],8,4096)
    _need(width%heads==0 and (width//heads)%2==0,'MODEL_CAUSAL_LANGUAGE_HEADS_INVALID')
    _integer(language['context'],2,256)
    _integer(language['seed'],0,2**32-1)
    _integer(language['steps'],0,2**48-1)
    offset=_integer(language['offset'],0,144000000)
    rank=_integer(language['factorRank'],1,width) if factorized else 0
    ffn_rank=min(rank,ffn)
    projection=(8*rank*width+3*ffn_rank*(width+ffn) if factorized else 4*width*width+3*width*ffn)
    parameters=258*width+layers*(projection+2*width)+width
    _need(parameters<=144000000,'MODEL_CAUSAL_LANGUAGE_PARAMETER_LIMIT')
    capacity=((tensor['rows']+tensor['columns'])*tensor['rank']
              if tensor['schema']==FACTORIZED_TENSOR else tensor['rows']*tensor['columns'])
    _need(offset+parameters<=capacity,'MODEL_CAUSAL_LANGUAGE_MEMORY_INVALID')
    # MLP factors and decoder parameters are different disjoint address ranges
    # in the same cloud, never competing authorities for an existing value.
    _need(tensor['schema']!=FACTORIZED_TENSOR or (offset>=64*tensor['rank']
                                               and offset+parameters<=tensor['rows']*tensor['rank']),
          'MODEL_CAUSAL_LANGUAGE_BINDING_OVERLAP')
    return parameters


def _shared_features_metadata(shared,tensor,language):
    _keys(shared,('schema','offset','width'))
    _need(shared['schema']==SHARED_FEATURES,'MODEL_SHARED_FEATURES_INVALID')
    offset=_integer(shared['offset'],0,MAX_TENSOR_BYTES//2)
    width=_integer(shared['width'],8,1024)
    _need(type(language) is dict and type(tensor) is dict and tensor['schema']==FACTORIZED_TENSOR
          and width==language['width'],'MODEL_SHARED_FEATURES_INVALID')
    count=2*width;rank=tensor['rank'];capacity=(tensor['rows']+tensor['columns'])*rank
    _need(offset==(tensor['rows']+32)*rank and 32+(count+rank-1)//rank<=tensor['columns']-2
          and offset+count<=capacity and 2*(offset+count)<=tensor['memory']['byteLength'],
          'MODEL_SHARED_FEATURES_INVALID')
    return count


def _pairs(entries):
    result={}
    for key,value in entries:
        _need(key not in result,'MODEL_DUPLICATE_JSON_KEY')
        result[key]=value
    return result


def _constant(_value):
    raise ModelStoreError('MODEL_NUMBER_INVALID')


def _canonical(value):
    # Match the JS container's Number spelling, including scene times/scales
    # below 1e-6 and integral floats. V1 metadata contains only integer numbers.
    def encode(item):
        if type(item) is float:
            _need(math.isfinite(item),'MODEL_NUMBER_INVALID')
            if item==0:
                return '0'
            sign='-' if item<0 else ''
            raw=repr(abs(item)).lower()
            mantissa,_,exponent=raw.partition('e')
            whole,_,fraction=mantissa.partition('.')
            digits=(whole+fraction).lstrip('0') or '0'
            power=(int(exponent) if exponent else 0)-len(fraction)
            while len(digits)>1 and digits.endswith('0'):
                digits=digits[:-1];power+=1
            point=len(digits)+power
            if 1e-6<=abs(item)<1e21:
                body=('0.'+'0'*(-point)+digits if point<=0 else
                      digits+'0'*(point-len(digits)) if point>=len(digits) else digits[:point]+'.'+digits[point:])
            else:
                order=point-1
                body=digits[0]+('.'+digits[1:] if len(digits)>1 else '')+'e'+('+' if order>=0 else '')+str(order)
            return sign+body
        if type(item) is dict:
            return '{'+','.join(json.dumps(key,ensure_ascii=False)+':'+encode(item[key]) for key in sorted(item))+'}'
        if type(item) is list:
            return '['+','.join(encode(entry) for entry in item)+']'
        return json.dumps(item,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    return encode(value).encode('utf-8')


def _number(value,low,high,code):
    _need(type(value) in (int,float) and math.isfinite(value) and low<=value<=high,code)
    return value


def _scene_metadata(scene,h,k,v,*,geometric=False,volume=False,extra_words=0):
    has_roles=type(scene) is dict and 'roles' in scene
    _keys(scene,('schema','time','geometry')+(('roles',) if has_roles and not geometric else ()))
    _need(scene['schema']=='gg.cloud-language.scene.v1','MODEL_SCENE_SCHEMA_INVALID')
    _number(scene['time'],0,MAX_SCENE_TIME,'MODEL_SCENE_TIME_INVALID')
    g=scene['geometry'];_keys(g,_GEOMETRY_SCALARS)
    _need(g['schema']=='gg.cloud.geometry.v1','MODEL_SCENE_GEOMETRY_INVALID')
    n=_integer(g['count'],1,8192);c=_integer(g['clouds'],1,16);p=_integer(g['pointsPerCloud'],1,2048)
    _need(n==c*p,'MODEL_SCENE_SHAPE_INVALID')
    _integer(g['phaseBits'],2,12);_integer(g['centerCloud'],0,c-1)
    _need(type(g['epoch']) is int and g['epoch']==0,'MODEL_SCENE_EPOCH_INVALID')
    _number(g['normalizationScale'],math.nextafter(0,1),1,'MODEL_SCENE_SCALE_INVALID')
    if geometric:
        words=_geometric_neural_words(h,k,v)+extra_words
        _need(n>=((words*16+35)//36 if volume else words),'MODEL_SCENE_CAPACITY_INVALID')
    elif has_roles:
        roles=scene['roles'];_keys(roles,('schema','baseVocab','hiddenBank'))
        _need(roles['schema']=='gg.cloud-language.roles.v1','MODEL_SCENE_ROLES_INVALID')
        base=_integer(roles['baseVocab'],2,64);bank=_integer(roles['hiddenBank'],4,1024)
        _need(base<=v and bank==min(1024,n-(k+1)*base) and h<=bank
              and bank+(k+1)*v<=n,'MODEL_SCENE_CAPACITY_INVALID')
    else:
        _need(h<=min(1024,n-k*v-v),'MODEL_SCENE_CAPACITY_INVALID')
    return tuple(('scene.'+name,'f32le',n*3 if i<2 else c*9 if name=='frames' else c*3)
                 for i,name in enumerate(_SCENE_ARRAYS))


def _scene_arrays(g,arrays):
    bounds=dict(localPositions=1,pointSpin=6,centers=8,frames=1.00001,
                orientations=180,cloudSpin=2,cloudOrbit=2)
    for name,bound in bounds.items():
        _need(all(abs(x)<=bound for x in arrays[name]),'MODEL_SCENE_ARRAY_BOUNDS_INVALID')
    local=arrays['localPositions']
    _need(all(math.hypot(*local[i:i+3])<=1+2e-7 for i in range(0,len(local),3)),'MODEL_SCENE_POSITION_INVALID')
    center=g['centerCloud']*3
    _need(all(arrays[name][center+a]==0 for name in ('centers','cloudOrbit') for a in range(3)),
          'MODEL_SCENE_CENTER_FIXED')
    frames=arrays['frames']
    for cloud in range(g['clouds']):
        f=cloud*9
        for col in range(3):
            for other in range(3):
                dot=sum(frames[f+col*3+a]*frames[f+other*3+a] for a in range(3))
                _need(abs(dot-(1 if col==other else 0))<2e-5,'MODEL_SCENE_FRAME_INVALID')
        a=frames[f:f+9]
        determinant=a[0]*(a[4]*a[8]-a[7]*a[5])-a[3]*(a[1]*a[8]-a[7]*a[2])+a[6]*(a[1]*a[5]-a[4]*a[2])
        _need(abs(determinant-1)<3e-5,'MODEL_SCENE_FRAME_INVALID')


def _geometric_neural_words(h,k,v):
    """The bounded coordinate layout, retaining the exact legacy k=4 offsets."""
    return h*(v+2*k+2)+3*v+k+13


def _geometric_cells(model,arrays):
    """Independently observe phase words through the rounded world geometry.

    This mirrors the published geometric observation arithmetic, not a stored
    symbolic shadow. Every phase must retain four times the Float32 rounding
    envelope before any cell is admitted as an instruction or model operand.
    """
    g=model['scene']['geometry'];time=model['scene']['time']
    _need(all(value==0 for value in arrays['pointSpin']),'MODEL_GEOMETRIC_POINT_SPIN_INVALID')
    f32=lambda value:struct.unpack('<f',struct.pack('<f',value))[0]

    def rotate(vector,omega):
        x,y,z=vector;wx,wy,wz=omega;speed=math.hypot(wx,wy,wz)
        if speed==0 or time==0:
            return list(vector)
        ax,ay,az=wx/speed,wy/speed,wz/speed
        angle=speed*time;c=math.cos(angle);s=math.sin(angle)
        d=(ax*x+ay*y+az*z)*(1-c)
        return [f32(x*c+(ay*z-az*y)*s+ax*d),f32(y*c+(az*x-ax*z)*s+ay*d),f32(z*c+(ax*y-ay*x)*s+az*d)]

    words=[];tau=2*math.pi;epsilon=2**-52;modulus=65536
    for cloud in range(g['clouds']):
        k=cloud*3;f=cloud*9
        center=rotate(arrays['centers'][k:k+3],arrays['cloudOrbit'][k:k+3])
        frame=[]
        for column in range(3):
            frame.extend(rotate(arrays['frames'][f+column*3:f+column*3+3],arrays['cloudSpin'][k:k+3]))
        a,b,c=frame[0],frame[3],frame[6]
        d,e,z=frame[1],frame[4],frame[7]
        h,i,j=frame[2],frame[5],frame[8]
        co=[e*j-z*i,c*i-b*j,b*z-c*e,z*h-d*j,a*j-c*h,c*d-a*z,d*i-e*h,b*h-a*i,a*e-b*d]
        determinant=a*co[0]+b*co[3]+c*co[6]
        _need(abs(determinant-1)<3e-5,'MODEL_GEOMETRIC_FRAME_INVALID')
        for column in range(3):
            for other in range(3):
                dot=sum(frame[column*3+axis]*frame[other*3+axis] for axis in range(3))
                _need(abs(dot-(1 if column==other else 0))<2e-5,'MODEL_GEOMETRIC_FRAME_INVALID')
        inverse=[value/determinant for value in co]
        for point in range(g['pointsPerCloud']):
            at=(cloud*g['pointsPerCloud']+point)*3;x,y,z=arrays['localPositions'][at:at+3]
            world=[f32(center[axis]+frame[axis]*x+frame[3+axis]*y+frame[6+axis]*z) for axis in range(3)]
            _need(all(abs(value)<=10 for value in world),'MODEL_GEOMETRIC_WORLD_BOUNDS_INVALID')
            delta=[world[axis]-center[axis] for axis in range(3)]
            local=[sum(inverse[row*3+axis]*delta[axis] for axis in range(3)) for row in range(3)]
            radius=math.hypot(local[0],local[1])
            _need(math.isfinite(radius) and radius>1e-7,'MODEL_GEOMETRIC_RADIUS_INVALID')
            angle=math.fmod(math.fmod(math.atan2(local[1],local[0]),tau)+tau,tau)
            word=math.floor(angle/tau*modulus+.5)%modulus
            difference=abs(math.atan2(math.sin(angle-word*tau/modulus),math.cos(angle-word*tau/modulus)))
            boundary=max(0,math.pi/modulus-difference)
            scale=1+max(*(abs(value) for value in world),*(abs(value) for value in center))
            error=[2**-24*abs(value)+2**-150+128*epsilon*scale for value in world]
            ex=sum(abs(inverse[axis])*error[axis] for axis in range(3))
            ey=sum(abs(inverse[3+axis])*error[axis] for axis in range(3))
            radial_error=math.hypot(ex,ey)
            angular_error=math.asin(radial_error/radius)+64*epsilon if radial_error<radius else math.pi
            _need(boundary/angular_error>=4,'MODEL_GEOMETRIC_MARGIN_INVALID')
            words.append(word)

    clouds=g['clouds'];points=g['pointsPerCloud'];h=model['hidden'];v=len(model['vocab']);k=model['context']
    def cell(index):
        # A fixed address reference spreads logical zeroes over phase space;
        # it is part of the kernel, not extra per-model learned state.
        return (words[(index%clouds)*points+index//clouds]-((index*40503+7919)&65535))&65535
    cursor=h*(2*k)+h+v*h+v
    _need(all(cell(cursor+i)<v for i in range(k)),'MODEL_GEOMETRIC_INPUT_INVALID');cursor+=k
    _need(all(abs((value if value<32768 else value-65536))<=1024
              for value in (cell(cursor+i) for i in range(h))),'MODEL_GEOMETRIC_HIDDEN_INVALID');cursor+=h+v
    _need(all(cell(cursor+i)<=1024 for i in range(v)),'MODEL_GEOMETRIC_PROBABILITY_INVALID');cursor+=v
    _need(cell(cursor)<v and (cell(cursor+1)<v or cell(cursor+1)==65535) and cell(cursor+2)<=4,
          'MODEL_GEOMETRIC_CONTROL_INVALID');cursor+=7
    steps=sum(cell(cursor+i)*65536**i for i in range(3));cursor+=3
    transitions=sum(cell(cursor+i)*65536**i for i in range(3))
    return {'steps':steps,'transitions':transitions,'cells':_geometric_neural_words(h,k,v)}


def _volume_offset(address):
    """The fixed unsigned 32-bit address mixer, shared by no learned state."""
    value=((address+1)*0x9e3779b1)&0xffffffff
    value^=value>>16;value=(value*0x7feb352d)&0xffffffff
    value^=value>>15;value=(value*0x846ca68b)&0xffffffff
    value^=value>>16
    return value&4095


def _geometric_volume_cells_scalar(model,arrays):
    """Independent v2 XYZ volume observation and conservative grid admission.

    H(p)=p*||p||2/||p||infinity is globally 3*sqrt(3) Lipschitz in the
    infinity norm. Propagating the rounded world-coordinate box through the
    true frame inverse and that global bound also covers origin/tie points.
    V1 phase arithmetic above remains a separate, unchanged decoder.
    """
    g=model['scene']['geometry'];time=model['scene']['time']
    _need(all(value==0 for value in arrays['pointSpin']),'MODEL_GEOMETRIC_POINT_SPIN_INVALID')
    f32=lambda value:struct.unpack('<f',struct.pack('<f',value))[0]
    def rotate(vector,omega):
        x,y,z=vector;wx,wy,wz=omega;speed=math.hypot(wx,wy,wz)
        if speed==0 or time==0:
            return list(vector)
        ax,ay,az=wx/speed,wy/speed,wz/speed
        angle=speed*time;c=math.cos(angle);s=math.sin(angle);d=(ax*x+ay*y+az*z)*(1-c)
        return [f32(x*c+(ay*z-az*y)*s+ax*d),f32(y*c+(az*x-ax*z)*s+ay*d),f32(z*c+(ax*y-ay*x)*s+az*d)]

    physical=[];epsilon=2**-52
    for cloud in range(g['clouds']):
        k=cloud*3;f=cloud*9
        center=rotate(arrays['centers'][k:k+3],arrays['cloudOrbit'][k:k+3]);frame=[]
        for column in range(3):
            frame.extend(rotate(arrays['frames'][f+column*3:f+column*3+3],arrays['cloudSpin'][k:k+3]))
        a,b,c=frame[0],frame[3],frame[6];d,e,z=frame[1],frame[4],frame[7];h,i,j=frame[2],frame[5],frame[8]
        co=[e*j-z*i,c*i-b*j,b*z-c*e,z*h-d*j,a*j-c*h,c*d-a*z,d*i-e*h,b*h-a*i,a*e-b*d]
        determinant=a*co[0]+b*co[3]+c*co[6]
        _need(abs(determinant-1)<3e-5,'MODEL_GEOMETRIC_FRAME_INVALID')
        for column in range(3):
            for other in range(3):
                dot=sum(frame[column*3+axis]*frame[other*3+axis] for axis in range(3))
                _need(abs(dot-(1 if column==other else 0))<2e-5,'MODEL_GEOMETRIC_FRAME_INVALID')
        inverse=[value/determinant for value in co]
        for point in range(g['pointsPerCloud']):
            at=(cloud*g['pointsPerCloud']+point)*3;x,y,z=arrays['localPositions'][at:at+3]
            world=[f32(center[axis]+frame[axis]*x+frame[3+axis]*y+frame[6+axis]*z) for axis in range(3)]
            _need(all(abs(value)<=10 for value in world),'MODEL_GEOMETRIC_WORLD_BOUNDS_INVALID')
            delta=[world[axis]-center[axis] for axis in range(3)]
            local=[sum(inverse[row*3+axis]*delta[axis] for axis in range(3)) for row in range(3)]
            maximum=max(abs(value) for value in local);radius=math.hypot(*local)
            cube=[value*radius/maximum for value in local] if maximum else [0,0,0]
            world_max=max(abs(value) for value in world);center_max=max(abs(value) for value in center)
            world_error=[2**-24*abs(value)+2**-150+128*epsilon*(1+max(world_max,center_max)) for value in world]
            local_error=[sum(abs(inverse[row*3+axis])*world_error[axis] for axis in range(3))
                         +256*epsilon*(1+world_max+center_max+maximum) for row in range(3)]
            error=3*math.sqrt(3)*max(local_error)+128*epsilon*(1+max(abs(value) for value in cube))
            fields=[]
            for value in cube:
                q=math.floor((value+1)*2048)
                _need(0<=q<4096,'MODEL_GEOMETRIC_VOLUME_BOUNDS_INVALID')
                low=2*q/4096-1;high=2*(q+1)/4096-1
                _need(min(value-low,high-value)/error>=4,'MODEL_GEOMETRIC_VOLUME_MARGIN_INVALID')
                fields.append(q)
            physical.append(fields)

    # Three 12-bit fields per logical point form one little-endian bit stream.
    # Never use a 32-bit coercion for its 36-bit aggregate.
    fields=[];clouds=g['clouds'];points=g['pointsPerCloud']
    for point in range(g['count']):
        q=physical[(point%clouds)*points+point//clouds]
        fields.extend((q[axis]-_volume_offset(point*3+axis))&4095 for axis in range(3))
    neural_count=_geometric_neural_words(model['hidden'],model['context'],len(model['vocab']))
    guest=model['schema']==GEOMETRIC_GUEST
    machine=model['schema']==GEOMETRIC_MACHINE or guest
    count=neural_count+(200 if guest else 72+model['machine']['ramBytes']//2 if machine else 0);words=[]
    for index in range(count):
        cursor=index*16;left=16;word=shift=0
        while left:
            field=cursor//12;within=cursor%12;take=min(left,12-within)
            word|=((fields[field]>>within)&((1<<take)-1))<<shift
            cursor+=take;shift+=take;left-=take
        words.append(word)
    return _geometric_volume_summary(model,words)


def _geometric_volume_summary(model,words):
    """One semantic policy shared by scalar and vector observers."""
    h=model['hidden'];v=len(model['vocab']);k=model['context'];neural_count=_geometric_neural_words(h,k,v)
    guest=model['schema']==GEOMETRIC_GUEST
    machine=model['schema']==GEOMETRIC_MACHINE or guest
    count=neural_count+(200 if guest else 72+model['machine']['ramBytes']//2 if machine else 0)
    cursor=h*(2*k)+h+v*h+v
    if 'tensorBinding' in model:
        # Bound models retain their learned matrices and biases only in the
        # declared geometric factor cells. The primary word slots are zeros,
        # never a competing copy that can drift from the factor authority.
        _need(all(value==0 for value in words[:cursor]),'MODEL_TENSOR_PRIMARY_WEIGHTS_NOT_ZERO')
    _need(all(words[cursor+i]<v for i in range(k)),'MODEL_GEOMETRIC_INPUT_INVALID');cursor+=k
    _need(all(abs((value if value<32768 else value-65536))<=1024 for value in words[cursor:cursor+h]),
          'MODEL_GEOMETRIC_HIDDEN_INVALID');cursor+=h+v
    _need(all(value<=1024 for value in words[cursor:cursor+v]),'MODEL_GEOMETRIC_PROBABILITY_INVALID');cursor+=v
    _need(words[cursor]<v and (words[cursor+1]<v or words[cursor+1]==65535) and words[cursor+2]<=4,
          'MODEL_GEOMETRIC_CONTROL_INVALID');cursor+=7
    steps=sum(words[cursor+i]*65536**i for i in range(3));cursor+=3
    transitions=sum(words[cursor+i]*65536**i for i in range(3))
    summary={'steps':steps,'transitions':transitions,'cells':count,'memoryPoints':(count*16+35)//36,'axisBits':12}
    if machine:
        # All processor state is observed from the appended little-endian word
        # range. Neither metadata nor an executable loader supplies registers.
        cpu=words[neural_count:neural_count+72]
        _need(cpu[0]==0 and cpu[1]==0,'MODEL_PROCESSOR_X0_INVALID')
        pc=cpu[64]+cpu[65]*65536;trap=cpu[66]
        _need(0<=trap<=9,'MODEL_PROCESSOR_TRAP_INVALID')
        # PC is a literal uint32 register. Misalignment or an address outside
        # guest RAM faults at FETCH, never during read-only file admission.
        # RAM contents, including unsupported opcodes, are also literal data.
        summary['processor']={'ramBytes':model['machine']['ramBytes'],'pc':pc,'trapCode':trap,
                              'retired':sum(cpu[69+i]*65536**i for i in range(3))}
        if guest:
            device=words[neural_count+72:neural_count+200]
            _need(device[2]<32 and device[3]<=32,'MODEL_GUEST_KEY_QUEUE_INVALID')
            frames=device[68]+device[69]*65536
            if frames:
                pointer=device[70]+device[71]*65536;width=device[72];height=device[73]
                stride=device[74]+device[75]*65536
                image_format=device[76];palette=device[80]+device[81]*65536
                _need(1<=width<=320 and 1<=height<=200 and width*(1 if image_format==1 else 4)<=stride<=4096
                      and image_format in (0,1) and pointer+stride*height<=model['machine']['ramBytes']
                      and (image_format==0 or palette+768<=model['machine']['ramBytes']),
                      'MODEL_GUEST_FRAME_INVALID')
            summary['processor'].update(isa='rv32im',paged=True,frames=frames)
    return summary


def _geometric_volume_cells_vector_impl(model,arrays):
    """Ordered independent primary-coordinate admission, never an execution cache.

    Pose rotation/inversion retain the scalar arithmetic. Ufuncs preserve each
    multiply/add before the Float32 world observation and the inverse sums;
    no BLAS, dot product or fused contraction changes that order. The radial
    norm may round differently from math.hypot, so cells near a boundary or
    the strict4x margin rerun the literal observer rather than relaxing it.
    """
    g=model['scene']['geometry'];time=model['scene']['time'];epsilon=2**-52
    _need(all(value==0 for value in arrays['pointSpin']),'MODEL_GEOMETRIC_POINT_SPIN_INVALID')
    f32=lambda value:struct.unpack('<f',struct.pack('<f',value))[0]
    def rotate(vector,omega):
        x,y,z=vector;wx,wy,wz=omega;speed=math.hypot(wx,wy,wz)
        if speed==0 or time==0:
            return list(vector)
        ax,ay,az=wx/speed,wy/speed,wz/speed
        angle=speed*time;c=math.cos(angle);s=math.sin(angle);d=(ax*x+ay*y+az*z)*(1-c)
        return [f32(x*c+(ay*z-az*y)*s+ax*d),f32(y*c+(az*x-ax*z)*s+ay*d),f32(z*c+(ax*y-ay*x)*s+az*d)]

    positions=np.asarray(arrays['localPositions'],dtype=np.float64).reshape((-1,3))
    physical=np.empty((g['count'],3),dtype=np.uint32)
    for cloud in range(g['clouds']):
        k=cloud*3;f=cloud*9
        center=rotate(arrays['centers'][k:k+3],arrays['cloudOrbit'][k:k+3]);frame=[]
        for column in range(3):
            frame.extend(rotate(arrays['frames'][f+column*3:f+column*3+3],arrays['cloudSpin'][k:k+3]))
        a,b,c=frame[0],frame[3],frame[6];d,e,z=frame[1],frame[4],frame[7];h,i,j=frame[2],frame[5],frame[8]
        co=[e*j-z*i,c*i-b*j,b*z-c*e,z*h-d*j,a*j-c*h,c*d-a*z,d*i-e*h,b*h-a*i,a*e-b*d]
        determinant=a*co[0]+b*co[3]+c*co[6]
        _need(abs(determinant-1)<3e-5,'MODEL_GEOMETRIC_FRAME_INVALID')
        for column in range(3):
            for other in range(3):
                dot=sum(frame[column*3+axis]*frame[other*3+axis] for axis in range(3))
                _need(abs(dot-(1 if column==other else 0))<2e-5,'MODEL_GEOMETRIC_FRAME_INVALID')
        inverse=[value/determinant for value in co]
        start=cloud*g['pointsPerCloud'];stop=start+g['pointsPerCloud'];position=positions[start:stop]
        world=[]
        for axis in range(3):
            value=center[axis]+frame[axis]*position[:,0]
            value=value+frame[3+axis]*position[:,1]
            value=value+frame[6+axis]*position[:,2]
            world.append(value.astype(np.float32).astype(np.float64))
        _need(bool(np.all((np.abs(world[0])<=10)&(np.abs(world[1])<=10)&(np.abs(world[2])<=10))),
              'MODEL_GEOMETRIC_WORLD_BOUNDS_INVALID')
        delta=[world[axis]-center[axis] for axis in range(3)];local=[]
        for row in range(3):
            value=np.zeros(g['pointsPerCloud'],dtype=np.float64)
            for axis in range(3):
                value=value+inverse[row*3+axis]*delta[axis]
            local.append(value)
        maximum=np.maximum(np.maximum(np.abs(local[0]),np.abs(local[1])),np.abs(local[2]))
        radius=np.sqrt((local[0]*local[0]+local[1]*local[1])+local[2]*local[2])
        cube=[np.divide(value*radius,maximum,out=np.zeros_like(value),where=maximum!=0) for value in local]
        world_max=np.maximum(np.maximum(np.abs(world[0]),np.abs(world[1])),np.abs(world[2]))
        center_max=max(abs(value) for value in center)
        world_error=[]
        for value in world:
            error=2**-24*np.abs(value)+2**-150
            world_error.append(error+128*epsilon*(1+np.maximum(world_max,center_max)))
        padding=256*epsilon*(((1+world_max)+center_max)+maximum)
        local_error=[]
        for row in range(3):
            error=np.zeros(g['pointsPerCloud'],dtype=np.float64)
            for axis in range(3):
                error=error+abs(inverse[row*3+axis])*world_error[axis]
            local_error.append(error+padding)
        cube_max=np.maximum(np.maximum(np.abs(cube[0]),np.abs(cube[1])),np.abs(cube[2]))
        error=3*math.sqrt(3)*np.maximum(np.maximum(local_error[0],local_error[1]),local_error[2])+128*epsilon*(1+cube_max)
        # All admitted positions/poses have bounded magnitude. This guard is
        # deliberately far above the few-ULP sqrt/hypot and threshold-product
        # discrepancy; ambiguous cases go through the exact scalar policy.
        guard=4096*epsilon*(1+cube_max)
        for axis,value in enumerate(cube):
            q=np.floor((value+1)*2048)
            _need(bool(np.all((q>=0)&(q<4096))),'MODEL_GEOMETRIC_VOLUME_BOUNDS_INVALID')
            low=2*q/4096-1;high=2*(q+1)/4096-1
            distance=np.minimum(value-low,high-value)
            _need(bool(np.all(distance>=4*error+guard)),'MODEL_GEOMETRIC_VOLUME_MARGIN_INVALID')
            physical[start:stop,axis]=q.astype(np.uint32)

    order=np.arange(g['count'],dtype=np.uint32)
    logical=physical[(order%g['clouds'])*g['pointsPerCloud']+order//g['clouds']].reshape(-1)
    salt=(np.arange(g['count']*3,dtype=np.uint32)+np.uint32(1))*np.uint32(0x9e3779b1)
    salt^=salt>>np.uint32(16);salt*=np.uint32(0x7feb352d)
    salt^=salt>>np.uint32(15);salt*=np.uint32(0x846ca68b);salt^=salt>>np.uint32(16)
    fields=(logical-salt)&np.uint32(4095)
    neural_count=_geometric_neural_words(model['hidden'],model['context'],len(model['vocab']))
    guest=model['schema']==GEOMETRIC_GUEST;machine=model['schema']==GEOMETRIC_MACHINE or guest
    count=neural_count+(200 if guest else 72+model['machine']['ramBytes']//2 if machine else 0)
    cursor=np.arange(count,dtype=np.uint32)*np.uint32(16);field=cursor//np.uint32(12);within=cursor%np.uint32(12)
    # A16-bit word spans exactly two12-bit fields; keep their intermediate
    # aggregate unsigned32 and never coerce a36-bit point into that width.
    words=((fields[field]>>within)|(fields[field+np.uint32(1)]<<(np.uint32(12)-within)))&np.uint32(65535)
    return _geometric_volume_summary(model,words.tolist())


def _geometric_volume_cells_vector(model,arrays):
    with np.errstate(all='ignore'):
        return _geometric_volume_cells_vector_impl(model,arrays)


def _geometric_volume_cells(model,arrays):
    if np is None or model['scene']['geometry']['count']<64:
        return _geometric_volume_cells_scalar(model,arrays)
    try:
        return _geometric_volume_cells_vector(model,arrays)
    except ModelStoreError:
        # Preserve scalar first-error order and exactly the original4x policy.
        return _geometric_volume_cells_scalar(model,arrays)


def _tensor_reserved_zero_masks(model):
    """Bounded inactive MLP halfword masks; generic matrix cells stay free.

    These fixed future-neuron addresses match the published binding layout,
    not a decoded parameter cache. Only allocated pages are ever inspected.
    """
    if model.get('tensorBinding')!=TENSOR_BINDING:
        return None
    tensor=model['tensor'];rank=tensor['rank'];right=tensor['rows']*rank
    hidden=model['hidden'];vocab=len(model['vocab']);features=2*model['context'];masks={}
    def zero(index):
        word=index//2;masks[word]=masks.get(word,0)|(65535<<((index%2)*16))
    for row in range(64):
        for column in range(128):
            if row>=vocab or column>=hidden:
                zero(row*rank+column)
    for row in range(32):
        for column in range(128):
            if row>=features or column>=hidden:
                zero(right+row*rank+column)
    for column in range(hidden,128):
        zero(right+(tensor['columns']-2)*rank+column)
    for column in range(vocab,64):
        zero(right+(tensor['columns']-1)*rank+column)
    return masks


def _guest_page_coordinates_scalar(model,arrays,raw,page_indices,section,*,byte_length=None,expected_words=None,fixed_cloud=None,tensor_weights=None,packed_cells=False):
    """Independent paged-coordinate admission using the shared nine poses.

    Decode one Float32 XYZ word at a time; no ordinary guest-RAM mirror or
    all-pages Python-float tuple is constructed by native file inspection.
    """
    _need(page_indices is not None and section is not None,'MODEL_PAGED_SECTIONS_INVALID')
    at,count=section
    _need(count==len(page_indices)*(1024 if packed_cells else PAGE_SCALARS),'MODEL_PAGED_SECTIONS_INVALID')
    byte_length=model['machine']['ramBytes'] if byte_length is None else byte_length
    reserved_masks=_tensor_reserved_zero_masks(model) if packed_cells else None
    time=model['scene']['time'];epsilon=2**-52;u32=2**-24
    widths=(2048,2048,1024);shifts=(0,11,22)
    f32=lambda value:struct.unpack('<f',struct.pack('<f',value))[0]
    def rotate(vector,omega):
        x,y,z=vector;wx,wy,wz=omega;speed=math.hypot(wx,wy,wz)
        if speed==0 or time==0:
            return list(vector)
        ax,ay,az=wx/speed,wy/speed,wz/speed;angle=speed*time
        c=math.cos(angle);s=math.sin(angle);dot=(ax*x+ay*y+az*z)*(1-c)
        return [f32(x*c+(ay*z-az*y)*s+ax*dot),f32(y*c+(az*x-ax*z)*s+ay*dot),
                f32(z*c+(ax*y-ay*x)*s+az*dot)]
    poses=[]
    for cloud in range(model['scene']['geometry']['clouds']):
        k=cloud*3;f=cloud*9
        center=rotate(arrays['centers'][k:k+3],arrays['cloudOrbit'][k:k+3]);frame=[]
        for column in range(3):
            frame.extend(rotate(arrays['frames'][f+column*3:f+column*3+3],arrays['cloudSpin'][k:k+3]))
        a,b,c=frame[0],frame[3],frame[6];d,e,g=frame[1],frame[4],frame[7];h,i,j=frame[2],frame[5],frame[8]
        co=[e*j-g*i,c*i-b*j,b*g-c*e,g*h-d*j,a*j-c*h,c*d-a*g,d*i-e*h,b*h-a*i,a*e-b*d]
        determinant=a*co[0]+b*co[3]+c*co[6]
        _need(abs(determinant-1)<3e-5,'MODEL_GEOMETRIC_FRAME_INVALID')
        poses.append((center,frame,[value/determinant for value in co]))
    def salt(word,axis):
        value=(word+((axis+1)*0x9e3779b1&0xffffffff))&0xffffffff
        value^=value>>16;value=value*0x7feb352d&0xffffffff
        value^=value>>15;value=value*0x846ca68b&0xffffffff;value^=value>>16
        return value&(widths[axis]-1)
    for page_number,index in enumerate(page_indices):
        for offset in range(1024):
            if packed_cells:
                cell=struct.unpack_from('<I',raw,at+(page_number*1024+offset)*4)[0]
                position=tuple((((cell>>shift)&(width-1))+.5)/width-.5 for width,shift in zip(widths,shifts))
            else:
                position=struct.unpack_from('<3f',raw,at+(page_number*PAGE_SCALARS+offset*3)*4)
            _need(all(math.isfinite(value) and -.5<value<.5 for value in position),'MODEL_PAGED_POSITION_INVALID')
            word=index*1024+offset;center,frame,inverse=poses[word%9 if fixed_cloud is None else fixed_cloud]
            world=[f32(center[axis]+frame[axis]*position[0]+frame[3+axis]*position[1]+frame[6+axis]*position[2])
                   for axis in range(3)]
            max_world=max(abs(value) for value in world);max_center=max(abs(value) for value in center)
            observed=0
            for axis,width in enumerate(widths):
                value=uncertainty=0.0
                for d in range(3):
                    coefficient=inverse[axis*3+d];value+=coefficient*(world[d]-center[d])
                    uncertainty+=abs(coefficient)*(u32*abs(world[d])+2**-150+128*epsilon*(1+max_world+max_center))
                error=uncertainty+256*epsilon*(1+max_world+max_center+abs(value))
                q=math.floor((value+.5)*width)
                _need(0<=q<width,'MODEL_PAGED_CELL_BOUNDS_INVALID')
                distance=min(value-(q/width-.5),(q+1)/width-.5-value)
                _need(distance/error>=4,'MODEL_PAGED_MARGIN_INVALID')
                observed|=((q-salt(word,axis))&(width-1))<<shifts[axis]
            if word*4>=byte_length:
                _need(observed==0,'MODEL_PAGED_PADDING_INVALID')
            if tensor_weights is not None and tensor_weights%2 and word==tensor_weights//2:
                _need(observed>>16==0,'MODEL_TENSOR_PADDING_INVALID')
            if reserved_masks:
                _need(observed&reserved_masks.get(word,0)==0,'MODEL_TENSOR_RESERVED_NONZERO')
            if expected_words is not None and word in expected_words:
                _need(observed==expected_words[word],'MODEL_FILES_HEADER_INVALID')


def _guest_page_coordinates_vector_impl(model,arrays,raw,page_indices,section,*,byte_length=None,expected_words=None,fixed_cloud=None,tensor_weights=None,packed_cells=False):
    """The same observation in bounded65536-point NumPy chunks.

    This is native *admission*, not an execution backend. Each ufunc operation
    preserves the scalar multiply/add order: no dot product, BLAS reduction,
    fused arithmetic or approximate margin replaces the scalar policy. Input
    coordinates remain a read-only view; decoded values are temporary checks.
    """
    import numpy as np

    _need(page_indices is not None and section is not None,'MODEL_PAGED_SECTIONS_INVALID')
    at,count=section
    _need(count==len(page_indices)*(1024 if packed_cells else PAGE_SCALARS),'MODEL_PAGED_SECTIONS_INVALID')
    byte_length=model['machine']['ramBytes'] if byte_length is None else byte_length
    reserved_masks=_tensor_reserved_zero_masks(model) if packed_cells else None
    epsilon=2**-52;u32_error=2**-24;time=model['scene']['time']
    f32=lambda value:struct.unpack('<f',struct.pack('<f',value))[0]
    def rotate(vector,omega):
        x,y,z=vector;wx,wy,wz=omega;speed=math.hypot(wx,wy,wz)
        if speed==0 or time==0:
            return list(vector)
        ax,ay,az=wx/speed,wy/speed,wz/speed;angle=speed*time
        c=math.cos(angle);s=math.sin(angle);dot=(ax*x+ay*y+az*z)*(1-c)
        return [f32(x*c+(ay*z-az*y)*s+ax*dot),f32(y*c+(az*x-ax*z)*s+ay*dot),
                f32(z*c+(ax*y-ay*x)*s+az*dot)]
    poses=[]
    for cloud in range(model['scene']['geometry']['clouds']):
        k=cloud*3;f=cloud*9
        center=rotate(arrays['centers'][k:k+3],arrays['cloudOrbit'][k:k+3]);frame=[]
        for column in range(3):
            frame.extend(rotate(arrays['frames'][f+column*3:f+column*3+3],arrays['cloudSpin'][k:k+3]))
        a,b,c=frame[0],frame[3],frame[6];d,e,g=frame[1],frame[4],frame[7];h,i,j=frame[2],frame[5],frame[8]
        co=[e*j-g*i,c*i-b*j,b*g-c*e,g*h-d*j,a*j-c*h,c*d-a*g,d*i-e*h,b*h-a*i,a*e-b*d]
        determinant=a*co[0]+b*co[3]+c*co[6]
        _need(abs(determinant-1)<3e-5,'MODEL_GEOMETRIC_FRAME_INVALID')
        poses.append((center,frame,[value/determinant for value in co]))
    cells=np.frombuffer(raw,dtype='<u4',count=count,offset=at) if packed_cells else None
    positions=None if packed_cells else np.frombuffer(raw,dtype='<f4',count=count,offset=at).reshape((-1,3))
    point_count=count if packed_cells else len(positions)
    indices=np.asarray(page_indices,dtype=np.uint32)
    for start in range(0,point_count,65536):
        stop=min(start+65536,point_count)
        if packed_cells:
            selected_cells=cells[start:stop]
            chunk=np.column_stack([(((selected_cells>>np.uint32(shift))&np.uint32(width-1)).astype(np.float64)+.5)/width-.5
                                   for width,shift in zip((2048,2048,1024),(0,11,22))])
        else:
            chunk=positions[start:stop]
        _need(bool(np.all(np.isfinite(chunk)&(chunk>-.5)&(chunk<.5))),'MODEL_PAGED_POSITION_INVALID')
        order=np.arange(start,stop,dtype=np.uint32)
        words=indices[order//np.uint32(1024)]*np.uint32(1024)+order%np.uint32(1024)
        clouds=words%np.uint32(9) if fixed_cloud is None else np.full(len(words),fixed_cloud,dtype=np.uint32)
        for cloud,(center,frame,inverse) in enumerate(poses):
            selected=clouds==cloud
            if not np.any(selected):
                continue
            position=chunk[selected].astype(np.float64)
            world=[]
            for axis in range(3):
                # Cast to Float32 at exactly the world-observation boundary,
                # then widen the observed value for the inverse calculation.
                value=center[axis]+frame[axis]*position[:,0]
                value=value+frame[3+axis]*position[:,1]
                value=value+frame[6+axis]*position[:,2]
                world.append(value.astype(np.float32).astype(np.float64))
            max_world=np.maximum(np.maximum(np.abs(world[0]),np.abs(world[1])),np.abs(world[2]))
            max_center=max(abs(value) for value in center)
            common=(1.0+max_world)+max_center
            padding=words[selected]*np.uint32(4)>=byte_length
            has_padding=bool(np.any(padding));tail=words[selected]==tensor_weights//2 if tensor_weights is not None and tensor_weights%2 else None
            zero_masks=np.fromiter((reserved_masks.get(int(word),0) for word in words[selected]),dtype=np.uint32,count=len(position)) if reserved_masks else None
            check_reserved=zero_masks is not None and bool(np.any(zero_masks))
            observe_words=has_padding or bool(expected_words) or tail is not None and bool(np.any(tail)) or check_reserved
            observed=np.zeros(len(position),dtype=np.uint32) if observe_words else None
            for axis,(width,shift) in enumerate(zip((2048,2048,1024),(0,11,22))):
                value=np.zeros(len(position),dtype=np.float64)
                uncertainty=np.zeros(len(position),dtype=np.float64)
                for d in range(3):
                    coefficient=inverse[axis*3+d]
                    value=value+coefficient*(world[d]-center[d])
                    error=u32_error*np.abs(world[d])+2**-150
                    error=error+128*epsilon*common
                    uncertainty=uncertainty+abs(coefficient)*error
                error=uncertainty+256*epsilon*(common+np.abs(value))
                q=np.floor((value+.5)*width)
                _need(bool(np.all((q>=0)&(q<width))),'MODEL_PAGED_CELL_BOUNDS_INVALID')
                distance=np.minimum(value-(q/width-.5),(q+1)/width-.5-value)
                _need(bool(np.all(distance/error>=4)),'MODEL_PAGED_MARGIN_INVALID')
                if observe_words:
                    salt=words[selected]+np.uint32(((axis+1)*0x9e3779b1)&0xffffffff)
                    salt^=salt>>np.uint32(16);salt*=np.uint32(0x7feb352d)
                    salt^=salt>>np.uint32(15);salt*=np.uint32(0x846ca68b);salt^=salt>>np.uint32(16)
                    observed|=((q.astype(np.uint32)-salt)&np.uint32(width-1))<<np.uint32(shift)
            if has_padding:
                _need(bool(np.all(observed[padding]==0)),'MODEL_PAGED_PADDING_INVALID')
            if tail is not None and bool(np.any(tail)):
                _need(bool(np.all((observed[tail]>>np.uint32(16))==0)),'MODEL_TENSOR_PADDING_INVALID')
            if check_reserved:
                _need(bool(np.all((observed&zero_masks)==0)),'MODEL_TENSOR_RESERVED_NONZERO')
            for word,expected in (expected_words or {}).items():
                _need(bool(np.all(observed[words[selected]==word]==expected)),'MODEL_FILES_HEADER_INVALID')


def _guest_page_coordinates_vector(model,arrays,raw,page_indices,section,*,byte_length=None,expected_words=None,fixed_cloud=None,tensor_weights=None,packed_cells=False):
    import numpy as np
    # Admission must not inherit another subsystem's NumPy warning/exception
    # policy. Explicit finite/bounds/margin checks still reject unsafe values.
    with np.errstate(all='ignore'):
        return _guest_page_coordinates_vector_impl(model,arrays,raw,page_indices,section,byte_length=byte_length,expected_words=expected_words,fixed_cloud=fixed_cloud,tensor_weights=tensor_weights,packed_cells=packed_cells)


def _guest_page_coordinates(model,arrays,raw,page_indices,section,*,byte_length=None,expected_words=None,fixed_cloud=None,tensor_weights=None,packed_cells=False):
    # Packed tensor pages contain1024 cells rather than3072 scalar positions.
    # Even one allocated packed page benefits from the existing vector
    # observer. Minimal runtimes retain the literal scalar path; no import or
    # approximation is required to admit a checkpoint there.
    if np is None or section is None or section[1]<(1024 if packed_cells else 4*PAGE_SCALARS):
        return _guest_page_coordinates_scalar(model,arrays,raw,page_indices,section,byte_length=byte_length,expected_words=expected_words,fixed_cloud=fixed_cloud,tensor_weights=tensor_weights,packed_cells=packed_cells)
    try:
        return _guest_page_coordinates_vector(model,arrays,raw,page_indices,section,byte_length=byte_length,expected_words=expected_words,fixed_cloud=fixed_cloud,tensor_weights=tensor_weights,packed_cells=packed_cells)
    except ModelStoreError:
        # Preserve scalar first-error diagnostics on malformed input. The
        # retained oracle also prevents harmless vector round-off from turning
        # a scalar-admissible file into a rejection; the threshold stays four.
        return _guest_page_coordinates_scalar(model,arrays,raw,page_indices,section,byte_length=byte_length,expected_words=expected_words,fixed_cloud=fixed_cloud,tensor_weights=tensor_weights,packed_cells=packed_cells)


def decode_file(text):
    _need(type(text) is str and 0<len(text)<=4*((MAX_GUEST_MODEL_FILE_BYTES+2)//3),'MODEL_BASE64_INVALID')
    try:
        raw=base64.b64decode(text,validate=True)
    except (ValueError,TypeError) as error:
        raise ModelStoreError('MODEL_BASE64_INVALID') from error
    _need(base64.b64encode(raw).decode('ascii')==text,'MODEL_BASE64_INVALID')
    return raw


def _learning_state(value):
    """Independent admission for bounded, literal TRAIN rehearsal material."""
    # Match String.trim rather than Python's broader Unicode whitespace set.
    trim_chars='\u0009\u000a\u000b\u000c\u000d\u0020\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff'
    coast = type(value) is dict and 'coast' in value
    motion = type(value) is dict and 'motion' in value
    rsi = type(value) is dict and 'rsi' in value
    _keys(value, ('schema', 'revision', 'materials') + (('coast',) if coast else ())
          + (('motion',) if motion else ()) + (('rsi',) if rsi else ()))
    if rsi:
        rule = value['rsi']
        _need(type(rule) is list and len(rule) == 17 and all(type(n) is int for n in rule)
              and rule[0] == 1 and 0 <= rule[1] <= 0xffffffff and 0 <= rule[2] < 8
              and all(128 <= n <= 512 for n in rule[3:]), 'MODEL_LEARNING_STATE_RSI_INVALID')
    if motion:
        bins = value['motion']
        _need(type(bins) is list and len(bins) == 15 and
              all(type(n) is int and 0 <= n <= 4 for n in bins), 'MODEL_LEARNING_STATE_MOTION_INVALID')
    if coast:
        policy = value['coast']
        _need(type(policy) is list and len(policy) == 18 and all(
            type(n) is int and (abs(n) <= 48 if i < 9 else 1 <= abs(n) <= 8)
            for i, n in enumerate(policy)), 'MODEL_LEARNING_STATE_COAST_INVALID')
    _need(value['schema']=='gg.cloud-omni.session.v1','MODEL_LEARNING_STATE_SCHEMA_INVALID')
    _integer(value['revision'],0,2**32-1)
    materials=value['materials']
    _need(type(materials) is list and len(materials)<=16,'MODEL_LEARNING_STATE_MATERIALS_INVALID')
    owned=0
    for material in materials:
        controller=type(material) is dict and 'owner' in material
        _keys(material,('kind','value','owner','returns') if controller else ('kind','value'))
        _need(material['kind'] in ('text','rows'),'MODEL_LEARNING_STATE_KIND_INVALID')
        if controller:
            owned+=1
            _need(material['owner']=='doom-policy-v1' and material['kind']=='rows' and owned==1,
                  'MODEL_LEARNING_STATE_CONTROLLER_INVALID')
        text=material['value']
        _need(type(text) is str and bool(text.strip(trim_chars)) and '\x00' not in text
              and all(not 0xd800<=ord(c)<=0xdfff for c in text),'MODEL_LEARNING_STATE_TEXT_INVALID')
        _need(len(text.encode('utf-8'))<=4096,'MODEL_LEARNING_STATE_MATERIAL_TOO_LARGE')
        if material['kind']=='rows':
            lines=[line for line in text.split('\n') if line.strip(trim_chars)]
            _need(1<=len(lines)<=(16 if controller else 64),'MODEL_LEARNING_STATE_ROW_COUNT_INVALID')
            inputs=set()
            for line in lines:
                try:
                    row=json.loads(line,object_pairs_hook=_pairs,parse_constant=_constant)
                except (json.JSONDecodeError,RecursionError) as error:
                    raise ModelStoreError('MODEL_LEARNING_STATE_ROW_JSON_INVALID') from error
                _keys(row,('input','target'))
                _need(type(row['input']) is list and 4<=len(row['input'])<=16,'MODEL_LEARNING_STATE_ROW_INVALID')
                _need(all(type(c) is str and len(c)==1 and c!='�' and not 0xe100<=ord(c)<=0xe10f
                          and not 0xd800<=ord(c)<=0xdfff and c!='\x00'
                          for c in [*row['input'],row['target']]),'MODEL_LEARNING_STATE_ROW_SYMBOL_INVALID')
                if controller:
                    key=tuple(row['input'])
                    _need(len(key)==16 and key[0]=='d' and key[1] in ('o','a') and key not in inputs
                          and row['target'] in ('mnp' if key[1]=='o' else 'abcdefghijk'),
                          'MODEL_LEARNING_STATE_CONTROLLER_INVALID')
                    inputs.add(key)
            if controller:
                returns=material['returns']
                _need(type(returns) is list and len(returns)==len(lines)
                      and all(type(score) in (int,float) and math.isfinite(score) and 0<score<=1000000 for score in returns),
                      'MODEL_LEARNING_STATE_CONTROLLER_INVALID')
    encoded=_canonical(value)
    _need(len(encoded)<=MAX_LEARNING_STATE_BYTES,'MODEL_LEARNING_STATE_TOO_LARGE')
    return len(encoded)


def _practice(record):
    """Match the XYZ centre layout before admitting the model to the store."""
    _keys(record, ('v', 'trials', 'replay', 'centres', 'course', 'turn', 'pairs', 'files'))
    invalid = 'MODEL_PRACTICE_INVALID'
    _integer(record['v'], 1, 1)
    for name in ('course', 'turn', 'pairs', 'files'):
        _integer(record[name], 0, 10**14)
    for name in ('trials', 'replay'):
        _need(type(record[name]) is list and len(record[name]) == 6, invalid)
        for n in record[name]:
            _integer(n, 0, 10**14)
    encoded = record['centres']
    _need(type(encoded) is str and len(encoded) <= 4060, invalid)
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as error:
        raise ModelStoreError(invalid) from error
    _need(base64.b64encode(raw).decode('ascii') == encoded and len(raw) % 17 == 0 and len(raw) <= 179*17, invalid)
    counts, seen = [0]*6, set()
    for i in range(0, len(raw), 17):
        lane = sum(raw[i] >= end for end in (2, 5, 7, 9, 11, 13))
        row = raw[i+1:i+17]
        _need(lane < 6 and (lane, row) not in seen and all(not (b & (b >> 1) & 85) for b in row), invalid)
        seen.add((lane, row))
        counts[lane] += 1
    _need(all(max(c, r) <= n for c, r, n in zip(counts, record['replay'], record['trials'])), invalid)


def _metadata(manifest):
    has_learning_state=type(manifest) is dict and 'learningState' in manifest
    practice = type(manifest) is dict and 'practice' in manifest
    _keys(manifest, ('schema','kind','label','model','sections') + (('learningState',) if has_learning_state else ())
          + (('practice',) if practice else ()))
    if practice:
        _need(has_learning_state and manifest['kind'] == 'geometric', 'MODEL_PRACTICE_INVALID')
        _practice(manifest['practice'])
    _need(manifest['schema']==MANIFEST,'MODEL_MANIFEST_VERSION_INVALID')
    label=manifest['label']
    _need(type(label) is str and len(label.encode('utf-16-le'))<=160
          and all(ord(c)>=32 and ord(c)!=127 for c in label),'MODEL_LABEL_INVALID')
    model=manifest['model']
    kind=manifest['kind']
    if has_learning_state:
        _need(kind in ('language','geometric'),'MODEL_LEARNING_STATE_KIND_INVALID')
        learning_bytes=_learning_state(manifest['learningState'])
    if kind=='ternary':
        _keys(model,('schema','neurons','factorCount'))
        _need(model['schema']==TERNARY,'MODEL_KIND_INVALID')
        n=_integer(model['neurons'],1,2048)
        p=_integer(model['factorCount'],0,32)
        specs=(('factors','trit2',n*p),('states','trit2',n))
        summary={'neurons':n,'factorCount':p}
    elif kind=='geometric':
        guest=type(model) is dict and model.get('schema')==GEOMETRIC_GUEST
        machine=type(model) is dict and model.get('schema')==GEOMETRIC_MACHINE or guest
        volume=type(model) is dict and model.get('schema') in (GEOMETRIC_VOLUME,GEOMETRIC_MACHINE,GEOMETRIC_GUEST)
        files=type(model) is dict and 'files' in model
        tensor=type(model) is dict and 'tensor' in model
        binding=type(model) is dict and 'tensorBinding' in model
        causal=type(model) is dict and 'language' in model
        shared=type(model) is dict and 'sharedFeatures' in model
        _keys(model,('schema','vocab','context','hidden','bits','scale','scene')+(('axisBits',) if volume else ())+(('machine',) if machine else ())+(('memory',) if guest else ())+(('files',) if files else ())+(('tensor',) if tensor else ())+(('tensorBinding',) if binding else ())+(('language',) if causal else ())+(('sharedFeatures',) if shared else ()))
        _need(model['schema'] in (GEOMETRIC,GEOMETRIC_VOLUME,GEOMETRIC_MACHINE,GEOMETRIC_GUEST),'MODEL_KIND_INVALID')
        _need(not files or model['schema'] in (GEOMETRIC_VOLUME,GEOMETRIC_MACHINE),'MODEL_FILES_KIND_INVALID')
        _need(not tensor or volume,'MODEL_TENSOR_KIND_INVALID')
        _need(not binding or (volume and tensor and type(model['tensorBinding']) is str
                             and model['tensorBinding']==TENSOR_BINDING),'MODEL_TENSOR_BINDING_INVALID')
        _need(not causal or (volume and tensor),'MODEL_CAUSAL_LANGUAGE_KIND_INVALID')
        h=_integer(model['hidden'],4,128 if volume else 64)
        k=_integer(model['context'],4,16 if volume else 4)
        _need(type(model['bits']) is int and model['bits']==16
              and type(model['scale']) is int and model['scale']==1024,'MODEL_GEOMETRIC_LAYOUT_INVALID')
        if volume:
            _need(type(model['axisBits']) is int and model['axisBits']==12,'MODEL_GEOMETRIC_LAYOUT_INVALID')
        vocab=model['vocab']
        _need(type(vocab) is list and 2<=len(vocab)<=64 and all(type(c) is str and len(c)==1 and c!='\x00'
              and not 0xd800<=ord(c)<=0xdfff for c in vocab) and len(set(vocab))==len(vocab),'MODEL_VOCAB_INVALID')
        v=len(vocab)
        extra_words=0
        if guest:
            descriptor=model['machine'];_keys(descriptor,('schema','ramBytes','clockHz','assetBytes','assetHash'))
            _need(descriptor['schema']==GUEST_PROCESSOR,'MODEL_PROCESSOR_SCHEMA_INVALID')
            ram=_integer(descriptor['ramBytes'],PAGE_BYTES,16*1024**2)
            _need(ram%PAGE_BYTES==0,'MODEL_PROCESSOR_RAM_INVALID')
            _integer(descriptor['clockHz'],1000,10**9);asset_bytes=_integer(descriptor['assetBytes'],0,32*1024**2)
            _need(type(descriptor['assetHash']) is str and
                  (descriptor['assetHash']=='' if asset_bytes==0 else _ID.fullmatch(descriptor['assetHash'])),
                  'MODEL_ASSET_DESCRIPTOR_INVALID')
            memory=model['memory'];_keys(memory,('schema','byteLength','pageCount'))
            _need(memory['schema']==PAGED_MEMORY and type(memory['byteLength']) is int and memory['byteLength']==ram,'MODEL_PAGED_MEMORY_INVALID')
            page_count=_integer(memory['pageCount'],0,ram//PAGE_BYTES);extra_words=200
        elif machine:
            descriptor=model['machine'];_keys(descriptor,('schema','ramBytes'))
            _need(descriptor['schema']==PROCESSOR,'MODEL_PROCESSOR_SCHEMA_INVALID')
            ram=_integer(descriptor['ramBytes'],256,8192)
            _need(ram%4==0,'MODEL_PROCESSOR_RAM_INVALID');extra_words=72+ram//2
        specs=_scene_metadata(model['scene'],h,k,v,geometric=True,volume=volume,extra_words=extra_words)
        if guest:
            _need(model['scene']['geometry']['clouds']==9,'MODEL_GUEST_CLOUDS_INVALID')
            specs+=(('memory.pageIndices','f32le',page_count),('memory.pagePositions','f32le',page_count*PAGE_SCALARS))
        if files:
            descriptor=model['files'];_keys(descriptor,('schema','byteLength','pageCount'))
            _need(descriptor['schema']==PAGED_MEMORY and type(descriptor['byteLength']) is int
                  and descriptor['byteLength']==FILES_BYTES,'MODEL_FILES_MEMORY_INVALID')
            files_count=_integer(descriptor['pageCount'],0,FILES_MAX_PAGES)
            _need(model['scene']['geometry']['clouds']==9,'MODEL_FILES_CLOUDS_INVALID')
            specs+=(('files.pageIndices','f32le',files_count),('files.pagePositions','f32le',files_count*PAGE_SCALARS))
        if tensor:
            descriptor=model['tensor'];factorized=type(descriptor) is dict and descriptor.get('schema')==FACTORIZED_TENSOR
            _keys(descriptor,('schema','rows','columns','bits','scale','memory')+(('rank',) if factorized else ()))
            _need(descriptor['schema'] in (TENSOR,FACTORIZED_TENSOR) and type(descriptor['bits']) is int and descriptor['bits']==16
                  and type(descriptor['scale']) is int and descriptor['scale']==1024,'MODEL_TENSOR_LAYOUT_INVALID')
            rows=_integer(descriptor['rows'],1,4194304 if factorized else 12000)
            columns=_integer(descriptor['columns'],1,4194304 if factorized else 12000)
            rank=_integer(descriptor['rank'],1,512) if factorized else None
            _need(not binding or (factorized and rank>=128 and rows>=64 and columns>=34),'MODEL_TENSOR_BINDING_INVALID')
            tensor_parameters=(rows+columns)*rank if factorized else rows*columns
            memory=descriptor['memory'];_keys(memory,('schema','byteLength','fixedCloud','pageCount'))
            tensor_bytes=4*((tensor_parameters+1)//2)
            _need(memory['schema']==SINGLE_CLOUD_MEMORY and type(memory['byteLength']) is int
                  and memory['byteLength']==tensor_bytes<=MAX_TENSOR_BYTES,'MODEL_TENSOR_MEMORY_INVALID')
            _need(model['scene']['geometry']['clouds']==9,'MODEL_TENSOR_CLOUDS_INVALID')
            _integer(memory['fixedCloud'],0,8)
            tensor_pages=_integer(memory['pageCount'],0,(tensor_bytes+PAGE_BYTES-1)//PAGE_BYTES)
            _need(HEADER+DIGEST+sum(count*4 for _,_,count in specs)+tensor_pages*(PAGE_BYTES+4)
                  <=MAX_MODEL_FILE_BYTES,'MODEL_FILE_TOO_LARGE')
            specs+=(('tensor.memory.pageIndices','f32le',tensor_pages),('tensor.memory.pageCells','u32le',tensor_pages*1024))
        summary={'hidden':h,'context':k,'vocabularySize':v,'boundGeometry':True,
                 'clouds':model['scene']['geometry']['clouds'],'sceneTime':model['scene']['time']}
        if causal:
            language_parameters=_causal_language_metadata(model['language'],model['tensor'],binding)
            summary.update(ownLanguage=True,languageParameters=language_parameters,
                           languageSteps=model['language']['steps'],languageContext=model['language']['context'])
            if 'factorRank' in model['language']:
                language=model['language'];width=language['width'];ffn=language['ffn'];layers=language['layers']
                summary.update(languageFactorRank=language['factorRank'],
                               languageFactorParameters=language_parameters-(258*width+2*layers*width+width),
                               languageEffectiveParameters=258*width+layers*(4*width*width+3*width*ffn+2*width)+width)
        if shared:
            count=_shared_features_metadata(model['sharedFeatures'],model.get('tensor'),model.get('language'))
            summary.update(sharedFeatures=True,sharedFeatureParameters=count,sharedFeatureWidth=model['sharedFeatures']['width'])
        if binding:
            summary['factorLearning']=True
        if tensor:
            summary.update(tensorRows=rows,tensorColumns=columns,tensorAddressCapacity=rows*columns,
                           tensorLogicalBytes=tensor_bytes,tensorFixedCloud=memory['fixedCloud'],
                           tensorRepresentation='factorized' if factorized else 'dense',
                           tensorIndependentParameters=tensor_parameters)
            if factorized:
                summary.update(tensorRank=rank,tensorGeneratedPositions=rows*columns)
    else:
        _need(kind=='language','MODEL_KIND_INVALID')
        _need(type(model) is dict and model.get('schema') in (LANGUAGE,LANGUAGE_SCENE),'MODEL_KIND_INVALID')
        shared=model['schema']==LANGUAGE_SCENE
        _keys(model,('schema','vocab','context','hidden','seed','rng','steps')+(('scene',) if shared else ()))
        h=_integer(model['hidden'],4,1024)
        k=_integer(model['context'],1,8)
        for field in ('seed','rng','steps'):
            _integer(model[field],0,2**32-1)
        vocab=model['vocab']
        _need(type(vocab) is list and 2<=len(vocab)<=64 and vocab[0]=='�','MODEL_VOCAB_INVALID')
        _need(all(type(c) is str and len(c)==1 and not 0xd800<=ord(c)<=0xdfff for c in vocab)
              and len(set(vocab))==len(vocab),'MODEL_VOCAB_INVALID')
        v=len(vocab)
        counts=(h*k*8,h,v*h,v,8,h*3,h*3)
        specs=tuple((name,'f32le',count) for name,count in zip(_ARRAYS,counts))
        summary={'hidden':h,'context':k,'vocabularySize':v,'steps':model['steps']}
        if shared:
            specs+=_scene_metadata(model['scene'],h,k,v)
            summary.update(boundGeometry=True,clouds=model['scene']['geometry']['clouds'],sceneTime=model['scene']['time'])
    if has_learning_state:
        summary.update(hasLearningState=True,learningStateBytes=learning_bytes)
    sections=manifest['sections']
    _need(type(sections) is list and len(sections)==len(specs),'MODEL_SECTIONS_INVALID')
    offset=model_bytes=0
    for section,(name,encoding,count) in zip(sections,specs):
        _keys(section,('name','encoding','count','offset','bytes'))
        amount=(count+3)//4 if encoding=='trit2' else count*4
        _need(section==dict(name=name,encoding=encoding,count=count,offset=offset,bytes=amount)
              and all(type(section[key]) is int for key in ('count','offset','bytes')),'MODEL_SECTION_SHAPE_INVALID')
        offset+=amount
        model_bytes+=count*(1 if encoding=='trit2' else 4)
    return offset,model_bytes,summary


def _model_file_envelope(raw):
    """The unchanged ordered bounds/integrity/metadata admission."""
    _need(type(raw) is bytes and HEADER+DIGEST<=len(raw)<=MAX_GUEST_MODEL_FILE_BYTES,'MODEL_FILE_SIZE_INVALID')
    _need(raw[:8]==MAGIC and struct.unpack_from('<H',raw,8)[0]==1,'MODEL_FILE_VERSION_INVALID')
    version,header,meta_size,payload_size,section_count,reserved,size,flags=struct.unpack_from('<HHIIHHII',raw,8)
    _need(header==HEADER and reserved==0 and flags==0,'MODEL_HEADER_INVALID')
    _need(0<meta_size<=META_LIMIT+PRACTICE_LIMIT and size==len(raw) and HEADER+meta_size+payload_size+DIGEST==size,'MODEL_FILE_SIZE_INVALID')
    digest=hashlib.sha256(memoryview(raw)[:-DIGEST]).digest()
    _need(digest==raw[-DIGEST:],'MODEL_INTEGRITY_MISMATCH')
    encoded=raw[HEADER:HEADER+meta_size]
    try:
        manifest=json.loads(encoded.decode('utf-8'),object_pairs_hook=_pairs,parse_constant=_constant)
    except (json.JSONDecodeError,UnicodeError,RecursionError) as error:
        raise ModelStoreError('MODEL_METADATA_INVALID') from error
    _need(_canonical(manifest)==encoded,'MODEL_METADATA_NONCANONICAL')
    if meta_size > META_LIMIT:
        _need(type(manifest) is dict and 'practice' in manifest and
              len(_canonical({k: v for k, v in manifest.items() if k != 'practice'})) <= META_LIMIT,
              'MODEL_FILE_SIZE_INVALID')
    offset,model_bytes,summary=_metadata(manifest)
    _need(len(raw)<=(MAX_GUEST_MODEL_FILE_BYTES if manifest['model']['schema']==GEOMETRIC_GUEST or 'tensor' in manifest['model'] else
                    MAX_FILES_MODEL_FILE_BYTES if 'files' in manifest['model'] else MAX_LEGACY_MODEL_FILE_BYTES),
          'MODEL_FILE_SIZE_INVALID')
    _need(offset==payload_size and section_count==len(manifest['sections']),'MODEL_SECTIONS_INVALID')
    start=HEADER+meta_size
    return digest,manifest,start,size,model_bytes,summary


def _model_page_indices(model,name,raw,at,count):
    memory=model['tensor']['memory'] if name=='tensor.memory' else model[name]
    values=struct.unpack_from('<'+str(count)+'f',raw,at);previous=-1;page_indices=[]
    for value in values:
        _need(math.isfinite(value) and value.is_integer() and previous<value<(memory['byteLength']+PAGE_BYTES-1)//PAGE_BYTES
              and (name!='files' or value>=FILES_FIRST_PAGE),'MODEL_PAGED_ORDER_INVALID')
        previous=int(value);page_indices.append(previous)
    return page_indices


def _tensor_page_summary(model,scene_values,raw,page_indices,page_section):
    descriptor=model['tensor'];memory=descriptor['memory']
    parameters=(descriptor['rows']+descriptor['columns'])*descriptor['rank'] if descriptor['schema']==FACTORIZED_TENSOR else descriptor['rows']*descriptor['columns']
    _guest_page_coordinates(model,scene_values,raw,page_indices,page_section,byte_length=memory['byteLength'],
                            fixed_cloud=memory['fixedCloud'],tensor_weights=parameters,packed_cells=True)
    return dict(allocatedTensorPages=len(page_indices),tensorCoordinateBytes=len(page_indices)*PAGE_BYTES,
                tensorAllocatedLogicalBytes=sum(min(PAGE_BYTES,memory['byteLength']-index*PAGE_BYTES) for index in page_indices))


def validate_model_file(raw):
    """Independent full admission; no caller hint or retained trust is accepted."""
    digest,manifest,start,size,model_bytes,summary=_model_file_envelope(raw)
    scene_values={};paged={name:dict(indices=None,section=None) for name in ('memory','files','tensor.memory')}
    for section in manifest['sections']:
        at=start+section['offset']
        count=section['count']
        if section['encoding']=='trit2':
            for i in range(count):
                _need(((raw[at+(i>>2)]>>((i&3)*2))&3)!=3,'MODEL_TERNARY_CODE_INVALID')
            if count%4:
                _need(raw[at+section['bytes']-1]>>((count%4)*2)==0,'MODEL_TERNARY_PADDING_INVALID')
        elif section['name'] in ('memory.pageIndices','files.pageIndices','tensor.memory.pageIndices'):
            name=section['name'].removesuffix('.pageIndices')
            paged[name]['indices']=_model_page_indices(manifest['model'],name,raw,at,count)
        elif section['name'] in ('memory.pagePositions','files.pagePositions','tensor.memory.pageCells'):
            # Validate coordinate words page by page below. Do not retain a
            # second Python float tuple the size of all guest RAM pages.
            paged[section['name'].removesuffix('.pagePositions').removesuffix('.pageCells')]['section']=(at,count)
        else:
            values=struct.unpack_from('<'+str(count)+'f',raw,at)
            _need(all(math.isfinite(value) for value in values),'MODEL_FLOAT_INVALID')
            if section['name'].startswith('scene.'):
                scene_values[section['name'][6:]]=values
            elif section['name'] in ('positions','velocities'):
                _need(all(math.hypot(*values[i:i+3])<=1.00001 for i in range(0,count,3)),'MODEL_GEOMETRY_BOUNDS_INVALID')
            else:
                _need(all(abs(value)<=64 for value in values),'MODEL_PARAMETER_BOUNDS_INVALID')
    if scene_values:
        _scene_arrays(manifest['model']['scene']['geometry'],scene_values)
        if manifest['kind']=='geometric':
            summary.update((_geometric_volume_cells if manifest['model']['schema'] in (GEOMETRIC_VOLUME,GEOMETRIC_MACHINE,GEOMETRIC_GUEST) else _geometric_cells)(manifest['model'],scene_values))
    if manifest['model']['schema']==GEOMETRIC_GUEST:
        page_indices=paged['memory']['indices'];page_section=paged['memory']['section']
        _guest_page_coordinates(manifest['model'],scene_values,raw,page_indices,page_section)
        summary.update(pagedMemory=True,allocatedPages=len(page_indices),coordinatePageBytes=len(page_indices)*PAGE_SCALARS*4)
    if 'files' in manifest['model']:
        page_indices=paged['files']['indices'];page_section=paged['files']['section']
        _need(not page_indices or page_indices[0]==FILES_FIRST_PAGE,'MODEL_FILES_HEADER_INVALID')
        expected_words={FILES_FIRST_PAGE*1024:0x31534647,FILES_FIRST_PAGE*1024+1:1} if page_indices else None
        _guest_page_coordinates(manifest['model'],scene_values,raw,page_indices,page_section,byte_length=FILES_BYTES,expected_words=expected_words)
        summary.update(savedFiles=True,allocatedFilePages=len(page_indices),coordinateFileBytes=len(page_indices)*PAGE_SCALARS*4)
    if 'tensor' in manifest['model']:
        summary.update(_tensor_page_summary(manifest['model'],scene_values,raw,
                       paged['tensor.memory']['indices'],paged['tensor.memory']['section']))
    return {'id':digest.hex(),'kind':manifest['kind'],'label':manifest['label'],'bytes':size,
            'modelBytes':model_bytes,**summary}


def _checkpoint_sections(raw,envelope,witness):
    """Reuse only exact, independently admitted, unchanged v2 section bytes.

    The private witness proves facts about its immutable fully admitted bytes,
    independently of the current pathname. The store still freshly admits the
    old disk file in inventory and rereads it before any replacement. A changed
    primary/archive/layout takes the full incoming validator. Every incoming
    tensor page still receives its exact geometric observation.
    """
    digest,manifest,start,size,model_bytes,summary=envelope
    old_raw,_,old_summary,old_manifest,old_start=witness
    model=manifest['model'];old_model=old_manifest['model']
    if (manifest['kind']!='geometric' or model['schema']!=GEOMETRIC_VOLUME
            or 'language' not in model or 'tensor' not in model
            or 'language' not in old_model or 'tensor' not in old_model):
        return None
    def fixed(value):
        result={key:item for key,item in value.items() if key not in ('language','tensor')}
        tensor={**value['tensor'],'memory':{key:item for key,item in value['tensor']['memory'].items() if key!='pageCount'}}
        return result,tensor
    if fixed(model)!=fixed(old_model):
        return None
    old_sections={section['name']:section for section in old_manifest['sections']}
    for section in manifest['sections']:
        if section['name'] in ('tensor.memory.pageIndices','tensor.memory.pageCells'):
            continue
        previous=old_sections.get(section['name'])
        if previous is None or any(section[key]!=previous[key] for key in ('name','encoding','count','bytes')):
            return None
        at=start+section['offset'];old_at=old_start+previous['offset'];length=section['bytes']
        if raw[at:at+length]!=old_raw[old_at:old_at+length]:
            return None
    sections={section['name']:section for section in manifest['sections']}
    indices=sections['tensor.memory.pageIndices'];cells=sections['tensor.memory.pageCells']
    page_indices=_model_page_indices(model,'tensor.memory',raw,start+indices['offset'],indices['count'])
    # These four tiny arrays suffice for the existing paged observer. They
    # are freshly read from the exact compared scene, never cached operands.
    scene_values={}
    for name in ('centers','frames','cloudSpin','cloudOrbit'):
        section=sections['scene.'+name]
        scene_values[name]=struct.unpack_from('<'+str(section['count'])+'f',raw,start+section['offset'])
    summary.update({key:old_summary[key] for key in ('steps','transitions','cells','memoryPoints','axisBits')})
    if 'files' in model:
        summary.update({key:old_summary[key] for key in ('savedFiles','allocatedFilePages','coordinateFileBytes')})
    summary.update(_tensor_page_summary(model,scene_values,raw,page_indices,(start+cells['offset'],cells['count'])))
    return {'id':digest.hex(),'kind':manifest['kind'],'label':manifest['label'],'bytes':size,
            'modelBytes':model_bytes,**summary}


def _id(value):
    _need(type(value) is str and (value in _CHECKPOINT_IDS or _ID.fullmatch(value)),'MODEL_ID_INVALID')
    return value


def _model_schema(raw):
    """Internal inspection of bytes that already passed independent admission."""
    metadata_bytes=struct.unpack_from('<I',raw,12)[0]
    return json.loads(raw[HEADER:HEADER+metadata_bytes].decode('utf-8'))['model']['schema']


def _directory(path,missing_ok=False):
    _need(path.is_absolute() and '..' not in path.parts,'MODEL_DIRECTORY_INVALID')
    for part in reversed((path,*path.parents)):
        try:
            info=os.lstat(part)
        except FileNotFoundError:
            if missing_ok:
                return False
            raise ModelStoreError('MODEL_DIRECTORY_MISSING')
        _need(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
              and not getattr(info,'st_file_attributes',0)&0x400,'MODEL_LINK_OR_TYPE_INVALID')
    return True


def _regular(info):
    _need(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
          and not getattr(info,'st_file_attributes',0)&0x400 and info.st_nlink==1,'MODEL_LINK_OR_TYPE_INVALID')


class ModelStore:
    def __init__(self,root=None):
        self.root=Path(root) if root is not None else STATE_ROOT/'relation-models'
        self._lock=threading.RLock()
        # One bounded, immutable, successfully committed v2 checkpoint only.
        # Public validation and every filesystem read retain their full policy.
        self._checkpoint_witness=None

    def _checkpoint_admission(self,raw):
        witness=self._checkpoint_witness
        if witness is None or len(raw)>_CHECKPOINT_WITNESS_LIMIT:
            return validate_model_file(raw)
        # These are mathematical facts about exact immutable source bytes, not
        # a claim about a current disk path. Inventory and the final precommit
        # read below still independently admit that actual old file before a
        # write. Invalid incoming bytes retain their original first-error order.
        envelope=_model_file_envelope(raw)
        if raw==witness[0]:
            return copy.deepcopy(witness[2])
        reused=_checkpoint_sections(raw,envelope,witness)
        return validate_model_file(raw) if reused is None else reused

    def _remember_checkpoint(self,raw,summary,*,observed=None):
        # This is best-effort bookkeeping AFTER the existing durable commit.
        # Failure cannot undo/replay that accepted effect or change its result.
        self._checkpoint_witness=None
        if len(raw)>_CHECKPOINT_WITNESS_LIMIT:
            return
        try:
            _,manifest,start,_,_,_=_model_file_envelope(raw)
            if manifest['kind']!='geometric' or manifest['model']['schema']!=GEOMETRIC_VOLUME:
                return
            # Dedup performs no write: its final existing full read is already
            # the fresh observation. Actual replacement always rereads here.
            retained,identity=(self._read_raw(GEOMETRIC_CHECKPOINT_ID) if observed is None else observed)
            if retained==raw:
                self._checkpoint_witness=(raw,identity,copy.deepcopy(summary),manifest,start)
        except Exception:
            self._checkpoint_witness=None

    def request(self,action,payload=''):
        try:
            with self._lock:
                if action=='model-inspect':
                    return {'status':'PASS',**validate_model_file(decode_file(payload))}
                if action=='model-list':
                    _need(payload=='','MODEL_LIST_PAYLOAD_INVALID')
                    with self._read_lock():
                        entries,temporaries=self._inventory()
                        temporary_bytes=sum(info.st_size for _,info in temporaries)
                        storage_bytes=sum(v['bytes'] for v in entries)+temporary_bytes
                        _need(storage_bytes<=STORE_LIMIT,'MODEL_STORE_FULL')
                    return {'status':'PASS','entries':entries,'storageBytes':storage_bytes,'temporaryBytes':temporary_bytes,
                            'maxEntries':MAX_ENTRIES,'maxStorageBytes':STORE_LIMIT,'maxFileBytes':MAX_GUEST_MODEL_FILE_BYTES,
                            'maxLegacyFileBytes':MAX_LEGACY_MODEL_FILE_BYTES}
                if action=='model-load':
                    with self._read_lock():
                        raw,summary=self._load(_id(payload))
                    return {'status':'PASS','file':base64.b64encode(raw).decode('ascii'),**summary}
                if action in ('model-save','model-checkpoint','model-geometric-checkpoint'):
                    _need(type(payload) is str and len(payload)<=4*((MAX_GUEST_MODEL_FILE_BYTES+2)//3)+32,'MODEL_SAVE_SIZE_INVALID')
                    try:
                        value=json.loads(payload,object_pairs_hook=_pairs,parse_constant=_constant)
                    except (json.JSONDecodeError,RecursionError) as error:
                        raise ModelStoreError('MODEL_SAVE_JSON_INVALID') from error
                    _keys(value,('file',))
                    raw=decode_file(value['file'])
                    summary=(self._checkpoint_admission(raw) if action=='model-geometric-checkpoint'
                             else validate_model_file(raw))
                    if action=='model-geometric-checkpoint':
                        _need(summary['kind']=='geometric','MODEL_CHECKPOINT_KIND_INVALID')
                    elif action=='model-checkpoint':
                        _need(summary['kind']!='geometric','MODEL_CHECKPOINT_KIND_INVALID')
                    checkpoint=GEOMETRIC_CHECKPOINT_ID if action=='model-geometric-checkpoint' else CHECKPOINT_ID if action=='model-checkpoint' else None
                    return self._save(raw,summary,checkpoint=checkpoint)
                raise ModelStoreError('MODEL_ACTION_INVALID')
        except ModelStoreError as error:
            return {'status':'FULL' if str(error)=='MODEL_STORE_FULL' else 'ERROR','error':str(error)}
        except (OSError,ValueError,TypeError,KeyError,OverflowError,RecursionError):
            return {'status':'ERROR','error':'MODEL_STORE_IO_OR_FORMAT_ERROR'}

    @staticmethod
    def _file_identity(info):
        return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)

    def _read_raw(self,address):
        _directory(self.root)
        fd=secure_open(self.root/(_id(address)+'.ggmodel'),os.O_RDONLY)
        with os.fdopen(fd,'rb') as stream:
            before=os.fstat(stream.fileno());_regular(before)
            # A small checkpoint must not allocate a64MiB read buffer. Observe
            # its complete reported extent plus an EOF sentinel, retaining the
            # original hard cap and before/after fd identity checks. Size is
            # only an allocation bound; it never grants content admission.
            raw=stream.read(min(before.st_size,MAX_GUEST_MODEL_FILE_BYTES)+1)
            after=os.fstat(stream.fileno());_regular(after)
            _need(self._file_identity(before)==self._file_identity(after),'MODEL_STORED_FILE_CHANGED')
            _need(len(raw)==min(before.st_size,MAX_GUEST_MODEL_FILE_BYTES+1),'MODEL_STORED_FILE_CHANGED')
        return raw,self._file_identity(after)

    def _load(self,address,*,capture=None):
        raw,identity=self._read_raw(address)
        witness=self._checkpoint_witness
        summary=(copy.deepcopy(witness[2]) if address==GEOMETRIC_CHECKPOINT_ID and witness is not None
                 and identity==witness[1] and raw==witness[0] else validate_model_file(raw))
        if address in _CHECKPOINT_IDS:
            _need((summary['kind']=='geometric')==(address==GEOMETRIC_CHECKPOINT_ID),'MODEL_CHECKPOINT_KIND_INVALID')
            summary={**summary,'contentId':summary['id'],'id':address,'checkpoint':True}
        else:
            _need(summary['id']==address,'MODEL_STORED_ID_MISMATCH')
        if capture is not None and address in capture:
            capture[address]=(raw,identity)
        return raw,summary

    def _inventory(self,*,capture=None):
        """Validate file names, types and bounds without changing leftovers."""
        if not _directory(self.root,True):
            return [],[]
        result=[]
        temporaries=[]
        with os.scandir(self.root) as listing:
            for entry in listing:
                info=os.lstat(entry.path)
                _regular(info)
                if entry.name=='.store.lock':
                    continue
                if _TEMPORARY.fullmatch(entry.name):
                    _need(0<=info.st_size<=MAX_GUEST_MODEL_FILE_BYTES,'MODEL_FILE_SIZE_INVALID')
                    temporaries.append((self.root/entry.name,info))
                    continue
                _need(entry.name.endswith('.ggmodel') and
                      (entry.name[:-8] in _CHECKPOINT_IDS or _ID.fullmatch(entry.name[:-8])),
                      'MODEL_UNEXPECTED_ENTRY')
                _need(HEADER+DIGEST<=info.st_size<=MAX_GUEST_MODEL_FILE_BYTES,'MODEL_FILE_SIZE_INVALID')
                _need(len(result)<MAX_ENTRIES,'MODEL_STORE_FULL')
                _,summary=self._load(entry.name[:-8],capture=capture)
                result.append(summary)
                _need(sum(row['bytes'] for row in result)<=STORE_LIMIT,'MODEL_STORE_FULL')
        return sorted(result,key=lambda row:(row['label'],row['id'])),temporaries

    def _recover_temporaries(self,temporaries):
        """Called only during an explicit save while holding the write lock."""
        recovered=0
        for path,observed in temporaries:
            _directory(self.root)
            current=os.lstat(path)
            _regular(current)
            _need(_TEMPORARY.fullmatch(path.name) and 0<=current.st_size<=MAX_GUEST_MODEL_FILE_BYTES,
                  'MODEL_FILE_SIZE_INVALID')
            _need((current.st_dev,current.st_ino,current.st_size,current.st_mtime_ns)
                  ==(observed.st_dev,observed.st_ino,observed.st_size,observed.st_mtime_ns),
                  'MODEL_TEMPORARY_CHANGED')
            path.unlink()
            recovered+=current.st_size
        if temporaries:
            sync_directory(self.root)
        return {'recoveredTemporaryBytes':recovered,'recoveredTemporaryFiles':len(temporaries)}

    @contextmanager
    def _read_lock(self):
        if not _directory(self.root,True):
            yield
            return
        try:
            fd=secure_open(self.root/'.store.lock',os.O_RDONLY)
        except FileNotFoundError:
            yield
            return
        try:
            _regular(os.fstat(fd));file_locks.flock(fd,file_locks.LOCK_SH)
            try:
                yield
            finally:
                file_locks.flock(fd,file_locks.LOCK_UN)
        finally:
            os.close(fd)

    @contextmanager
    def _write_lock(self):
        fd=secure_open(self.root/'.store.lock',os.O_RDWR|os.O_CREAT,0o600)
        try:
            _regular(os.fstat(fd));file_locks.flock(fd,file_locks.LOCK_EX)
            try:
                yield
            finally:
                file_locks.flock(fd,file_locks.LOCK_UN)
        finally:
            os.close(fd)

    def _write_atomic(self,raw,address):
        """Write one admitted file while the caller owns the store write lock."""
        temporary=self.root/('.model-save-'+secrets.token_hex(12)+'.tmp')
        created=False
        try:
            fd=secure_open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            created=True
            with os.fdopen(fd,'wb') as stream:
                stream.write(raw);stream.flush();os.fsync(stream.fileno())
            _directory(self.root)
            atomic_replace(temporary,self.root/(_id(address)+'.ggmodel'))
            created=False
            sync_directory(self.root)
        finally:
            if created:
                _directory(self.root)
                temporary.unlink(missing_ok=True)

    def _save(self,raw,summary,*,checkpoint=None):
        admitted_summary=summary
        if not _directory(self.root,True):
            self.root.mkdir(parents=True,mode=0o700,exist_ok=True)
            set_private_mode(self.root,0o700)
        _directory(self.root)
        with self._write_lock():
            address=checkpoint if checkpoint else summary['id']
            # One request-local witness retains only the target's independently
            # admitted bytes. Re-read all raw bytes and file identity before
            # reuse; any mutation/replacement takes the normal full admission.
            # No cross-request metadata/stat cache grants file authority.
            captured={address:None}
            entries,temporaries=self._inventory(capture=captured)
            recovery=self._recover_temporaries(temporaries)
            if checkpoint:
                summary={**summary,'contentId':summary['id'],'id':address,'checkpoint':True}
            existing=next((v for v in entries if v['id']==address),None);retained=None
            if existing:
                retained,identity=self._read_raw(address)
                witness=captured[address]
                if witness is None or witness[1]!=identity or witness[0]!=retained:
                    confirmed={address:None}
                    retained,existing=self._load(address,capture=confirmed)
                    identity=confirmed[address][1]
                    entries=[existing if row['id']==address else row for row in entries]
                if retained==raw:
                    if checkpoint==GEOMETRIC_CHECKPOINT_ID:
                        self._remember_checkpoint(raw,admitted_summary,observed=(retained,identity))
                    return {'status':'PASS',**summary,'deduplicated':True,**recovery}
                _need(checkpoint,'MODEL_ID_COLLISION')
            backup_id=None;backup_existing=None
            # Guest installation replaces the current runtime workload in the
            # same coordinate checkpoint. V2/V3 already use XYZ, and the guest
            # retains their learner; opening after further learning must not
            # manufacture another immutable archive. Genuine legacy phase/XYZ
            # representation upgrades retain the existing backup policy.
            if (address==GEOMETRIC_CHECKPOINT_ID and retained is not None
                    and ((_model_schema(raw)==GEOMETRIC_VOLUME and _model_schema(retained)==GEOMETRIC)
                         or (_model_schema(raw)==GEOMETRIC_MACHINE and _model_schema(retained) in (GEOMETRIC,GEOMETRIC_VOLUME))
                         or (_model_schema(raw)==GEOMETRIC_GUEST and _model_schema(retained)==GEOMETRIC))):
                backup_id=retained[-DIGEST:].hex()
                backup_existing=next((row for row in entries if row['id']==backup_id),None)
                if backup_existing:
                    backup_raw,_=self._load(backup_id)
                    _need(backup_raw==retained,'MODEL_ID_COLLISION')
                # The immutable legacy backup is committed before the new slot.
                # Account for both the backup and replacement scratch at peak;
                # no backup or checkpoint bytes are touched on quota failure.
                backup_bytes=0 if backup_existing else len(retained)
                _need(len(entries)+(0 if existing else 1)+(0 if backup_existing else 1)<=MAX_ENTRIES
                      and sum(row['bytes'] for row in entries)+backup_bytes+len(raw)<=STORE_LIMIT,
                      'MODEL_STORE_FULL')
                _need(shutil.disk_usage(self.root).free>=backup_bytes+len(raw),'MODEL_STORE_FULL')
            # Atomic replacement temporarily retains the previous checkpoint;
            # scratch is one bounded model file, reclaimed on commit/failure.
            _need((existing is not None or len(entries)<MAX_ENTRIES) and
                  sum(v['bytes'] for v in entries)-(existing['bytes'] if existing else 0)+len(raw)<=STORE_LIMIT,
                  'MODEL_STORE_FULL')
            backup={}
            if backup_id:
                if not backup_existing:
                    self._write_atomic(retained,backup_id)
                backup={'preservedPreviousModel':True,'backupBytes':len(retained),'backupDeduplicated':bool(backup_existing)}
            self._write_atomic(raw,address)
            if checkpoint==GEOMETRIC_CHECKPOINT_ID:
                self._remember_checkpoint(raw,admitted_summary)
            return {'status':'PASS',**summary,'deduplicated':False,**recovery,**backup}
