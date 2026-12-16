"""Own causal decoder: arithmetic gradients, learning, causality and ownership.

Installed Node executes production modules in the existing fixture's owned
TemporaryDirectory/ArtifactBudget. Only tiny RAM models are materialized;
the 142M layout test performs arithmetic without allocating its weights.
"""
import os
import unittest

from tests import test_game_engine_cloud_geometric_computer as fixture


def probe_causal_learning_repair(checkpoint_path):
    """Opt-in regression of the current stalled head; source is read-only.

    The checkpoint is captured once in RAM, never made into a source fixture.
    Real production coordinate operations must improve all six unchanged
    heldout areas and activate an added FFN output, beating a matched control.
    Only the compact numerical summary is returned; no model is retained.
    """
    import base64
    import json
    from pathlib import Path
    import subprocess
    import tempfile
    from backend.test_artifact_budget import ArtifactBudget

    raw=Path(checkpoint_path).read_bytes()
    if not fixture.NODE or not 0<len(raw)<=16*1024**2:
        raise ValueError('CAUSAL_REPAIR_PROBE_SOURCE_INVALID')
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        program=fixture.HARNESS+CAUSAL_REPAIR_PROBE.replace(
            '__CAUSAL_REPAIR_BASE64__',json.dumps(base64.b64encode(raw).decode('ascii')))
        completed=subprocess.run([fixture.NODE,'--input-type=module'],input=program,
            cwd=fixture.PROJECT,capture_output=True,text=True,encoding='utf-8',timeout=60)
        scratch.check_budget()
        if completed.returncode:
            raise RuntimeError(completed.stderr[-4000:])
        if len(completed.stdout.encode('utf-8'))>32768:
            raise RuntimeError('CAUSAL_REPAIR_PROBE_SUMMARY_BUDGET')
        return json.loads(completed.stdout)


CAUSAL_REPAIR_PROBE=r"""
const O=await import('./qml/components/engine/RelationCloudOmni.js'),L=await import('./qml/components/engine/RelationCloudCausalLanguage.js'),
 {unpackModel}=await import('./qml/components/engine/RelationCloudModelCodec.js'),
 {causalKnowledgeRetention:gate}=await import('./qml/components/engine/RelationCloudGeometricWorkbench.js'),
 source=(await unpackModel(new Uint8Array(Buffer.from(__CAUSAL_REPAIR_BASE64__,'base64')))).model,
 original=structuredClone(source),batch=O.causalKnowledgeDataset(O.initSession(),{round:37,context:source.language.context,examplesPerDomain:4}),
 before=await C.scoreCausalKnowledgeAsync(source,batch.validation),settings={learningRate:.1,gradientStrategy:'domain-minnorm',validationExamples:batch.validation},
 control=await C.trainCausalKnowledgeAsync(source,batch.train,{...settings,gradientMask:'norm'}),growth={kind:'ffn',add:1,seed:42,featureRow:0},
 grown=(await C.growCausalLanguageAsync(source,growth)).model,base={ffn:source.language.ffn,layers:source.language.layers},
 preserved=await C.scoreCausalKnowledgeAsync(grown,batch.validation),
 candidate=await C.trainCausalKnowledgeAsync(grown,batch.train,{...settings,gradientMask:'norm-growth',growthBase:base}),
 config=m=>Object.fromEntries(['width','layers','heads','ffn','context','factorRank'].filter(k=>Object.hasOwn(m.language,k)).map(k=>[k,m.language[k]])),
 oldMap=L.layout(config(source)),map=L.layout(config(candidate.model)),tile={row:candidate.model.language.offset/candidate.model.tensor.rank,column:0,
  rows:map.parameterCount/candidate.model.tensor.rank,columns:candidate.model.tensor.rank},weights=C.readTensorFactorTile(candidate.model,'left',tile);
assert.deepEqual(preserved.groups,before.groups);assert.equal(batch.train.length,24);assert.equal(batch.validation.length,12);
let effectiveOutputs=0;
for(const block of map.blocks){const p=block.down;
 for(let row=0;row<p.rows;row++)for(let column=base.ffn;column<p.columns;column++){
  let value=p.rank===undefined?weights[p.offset+row*p.columns+column]:0;
  if(p.rank!==undefined)for(let k=0;k<p.rank;k++)value+=weights[p.leftOffset+row*p.rank+k]*weights[p.rightOffset+column*p.rank+k];
  effectiveOutputs+=Number(value!==0);
 }
}
const summarize=result=>({trainBefore:result.beforeLoss,trainAfter:result.afterLoss,validation:result.validation.loss,
 deltas:Object.fromEntries(O.CAUSAL_KNOWLEDGE_DOMAINS.map(group=>[group,result.validation.groups[group].loss-before.groups[group].loss]))});
for(const result of [control,candidate]){
 assert.equal(result.status,'PASS');assert.ok(result.afterLoss<result.beforeLoss);
 assert.ok(gate(before,result.validation,source.language.knowledgeAnchors,{requireNonRegression:true}).accepted);
 assert.ok(result.validation.loss<before.loss);
}
assert.ok(candidate.validation.loss+1e-8<control.validation.loss);assert.ok(effectiveOutputs>0);
assert.equal(candidate.activatedGrowthOutputs,effectiveOutputs);
await C.assertCausalWorkDeltaAsync(source,candidate.model,{growth,activatedGrowthOutputs:effectiveOutputs});assert.deepEqual(source,original);
console.log(JSON.stringify({status:'PASS',sourceUnchanged:true,rows:{train:24,heldout:12},before:before.loss,
 parameters:{before:oldMap.parameterCount,after:map.parameterCount},effectiveNewOutputs:effectiveOutputs,
 control:summarize(control),candidate:summarize(candidate)}));
"""


def probe_native_causal_phases(checkpoint_path, *, rounds=3, iterations=100):
    """Opt-in installed-MSVC f64 phase feasibility probe, not an engine.

    Actual operands are captured from current coordinate-backed causal work.
    Only owned temporary C/object/DLL/link files are written. Node reference
    arrays and ctypes operands stay in RAM. Every native call includes input
    copies and owned output copies; Node and native timings are sequential
    across runtimes and are not whole-job/Qt or simultaneous paired timings.
    """
    import base64
    import ctypes
    import json
    import os
    from pathlib import Path
    import subprocess
    import tempfile
    import time
    from backend.platform_build import build_environment, build_tool
    from backend.test_artifact_budget import ArtifactBudget

    if os.name != 'nt' or not fixture.NODE:
        raise RuntimeError('Installed Windows MSVC and Node required')
    if (type(rounds) is not int or not 1 <= rounds <= 5
            or type(iterations) is not int or not 1 <= iterations <= 1000):
        raise ValueError('NATIVE_PHASE_PROBE_OPTIONS_INVALID')
    raw = Path(checkpoint_path).read_bytes()
    if not 0 < len(raw) <= 16 * 1024**2:
        raise ValueError('NATIVE_PHASE_SOURCE_BUDGET')
    with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
        frozen=scratch.path/'frozen.ggmodel';frozen.write_bytes(raw)
        program=NATIVE_PHASE_CAPTURE.replace('__NATIVE_PHASE_PATH__',json.dumps(str(frozen)))
        program=program.replace('__NATIVE_PHASE_ROUNDS__',str(rounds)).replace('__NATIVE_PHASE_ITERATIONS__',str(iterations))
        captured=subprocess.run([fixture.NODE,'--input-type=module'],input=program,cwd=fixture.PROJECT,
            capture_output=True,text=True,encoding='utf-8',timeout=60)
        if captured.returncode:
            raise RuntimeError(captured.stderr[-4000:])
        if len(captured.stdout.encode('utf-8'))>8*1024**2:
            raise RuntimeError('NATIVE_PHASE_OPERAND_BUDGET')
        payload=json.loads(captured.stdout);scratch.check_budget()
        environment=build_environment();compiler=build_tool('cl.exe',environment)
        environment.update(TEMP=str(scratch.path),TMP=str(scratch.path))
        source=scratch.path/'phase.c';source.write_text(NATIVE_PHASE_C,encoding='ascii')
        library_path=scratch.path/'phase.dll'
        flags=['/nologo','/O2','/MD','/TC','/fp:strict','/fp:contract-','/LD']
        def compile_phase(selected):
            return subprocess.run([compiler,*selected,str(source),'/Fo'+str(scratch.path/'phase.obj'),
                '/Fe'+str(library_path),'/link','/IMPLIB:'+str(scratch.path/'phase.lib'),
                '/PDB:'+str(scratch.path/'phase.pdb')],cwd=scratch.path,env=environment,
                capture_output=True,text=True,errors='replace',timeout=60,creationflags=subprocess.CREATE_NO_WINDOW)
        compiled=compile_phase(flags);unsupported_contract='D9002' in compiled.stdout+compiled.stderr
        if unsupported_contract:
            flags.remove('/fp:contract-');compiled=compile_phase(flags)
        if compiled.returncode:
            raise RuntimeError((compiled.stdout+compiled.stderr)[-3000:])
        scratch.check_budget()
        library=ctypes.CDLL(str(library_path));handle=library._handle
        D=ctypes.POINTER(ctypes.c_double);I=ctypes.c_int
        functions={}
        for name,ptrs,ints in [('linear',3,8),('backward',5,8),('rms',4,3),('attention_backward',10,3),('project3',7,10)]:
            fn=getattr(library,'ggp_'+name);fn.argtypes=[D]*ptrs+[I]*ints;fn.restype=I;functions[name]=fn
        def buffer(raw_bytes):
            return (ctypes.c_double*(len(raw_bytes)//8)).from_buffer_copy(raw_bytes)
        def output(length):return (ctypes.c_double*length)()
        def take(value):return ctypes.string_at(ctypes.addressof(value),ctypes.sizeof(value))
        def decode(value):
            decoded=base64.b64decode(value,validate=True)
            if len(decoded)%8 or len(decoded)>16*1024**2:raise ValueError('NATIVE_PHASE_BUFFER_INVALID')
            return decoded
        def prepare(record):
            return {**record,'inputs':{k:decode(v) for k,v in record['inputs'].items()},
                'outputs':{k:decode(v) for k,v in record['outputs'].items()}}
        def invoke(record):
            kind=record['kind'];x={k:buffer(v) for k,v in record['inputs'].items()};p=record.get('part',{});n=record['rows']
            expected=record['outputs'];y={k:output(len(v)//8) for k,v in expected.items()}
            if kind in ('linear','backward'):
                args=[p['columns'],p['rows'],p.get('rank',0),p.get('offset',0),p.get('leftOffset',0),p.get('rightOffset',0),n,len(record['inputs']['w'])//8]
                if kind=='linear':code=functions[kind](x['x'],x['w'],y['y'],*args)
                else:
                    gradient=x['gradient'];code=functions[kind](x['x'],x['dy'],x['w'],gradient,y['dx'],*args);y['gradient']=gradient
            elif kind=='rms':code=functions[kind](x['x'],x['w'],y['y'],y['inverse'],p['rows'],p['offset'],n)
            elif kind=='attention_backward':
                code=functions[kind](x['q'],x['k'],x['v'],x['p'],x['dy'],x['co'],x['si'],y['dq'],y['dk'],y['dv'],record['width'],record['heads'],n)
            elif kind=='project3':
                parts=record['parts'];args=[n,record['width'],parts[0]['rank'],record['normOffset']]
                for part in parts:args.extend([part['leftOffset'],part['rightOffset']])
                code=functions[kind](x['x'],x['w'],y['normalized'],y['inverse'],y['q'],y['k'],y['v'],*args)
            else:raise ValueError('NATIVE_PHASE_KIND_INVALID')
            if code:raise RuntimeError('NATIVE_PHASE_CALL_FAILED_'+str(code))
            return {key:take(value) for key,value in y.items()}
        try:
            results=[]
            for record in map(prepare,payload['records']):
                if invoke(record)!=record['outputs']:raise AssertionError('NATIVE_PHASE_BIT_MISMATCH_'+record['label'])
                for _ in range(4):invoke(record)
                samples=[]
                for _ in range(rounds):
                    began=time.perf_counter()
                    for _ in range(iterations):invoke(record)
                    samples.append((time.perf_counter()-began)*1000/iterations)
                if invoke(record)!=record['outputs']:raise AssertionError('NATIVE_PHASE_LATE_BIT_MISMATCH_'+record['label'])
                native=sorted(samples)[len(samples)//2];js=record['timing']['medianMs']
                results.append({'label':record['label'],'kind':record['kind'],'rows':record['rows'],
                    'part':record.get('part'),'inputBytes':sum(map(len,record['inputs'].values())),
                    'outputBytes':sum(map(len,record['outputs'].values())),'exactBits':True,
                    'jsMs':record['timing'],'nativeCopyCallCopyMs':{'samples':samples,'medianMs':native},
                    'sequentialRuntimeRatio':js/native})
            for record in map(prepare,payload['edges']):
                if invoke(record)!=record['outputs']:raise AssertionError('NATIVE_PHASE_EDGE_BIT_MISMATCH_'+record['label'])
            result={'status':'PASS','sourceUnchanged':payload['sourceUnchanged'],'parameters':payload['parameters'],
                'actualCoordinateOperands':True,'exactBits':True,'edgeCases':len(payload['edges']),
                'rounds':rounds,'iterations':iterations,'compiler':'Installed MSVC','flags':flags,
                'unsupportedContractFlagRetried':unsupported_contract,'dllBytes':library_path.stat().st_size,
                'results':results,'scope':'Numeric-phase feasibility only. Actual coordinate-derived operands/current JS scalar-order generators; f64 native loops use /fp:strict, no FMA/fast-math. Native times INCLUDE all inputcopies, ctypescall, outputcopies; JS reference replays resident inputobservations. Runtime trials are sequential, not simultaneous matched jobs. Full geometry reads/writes, ownership/margin admission, dataset, domain reduction, source/result transport, validation, checkpoint, UI and any exp/log are EXCLUDED. Inverse RoPE uses exact JS-generated coefficient bits, not C transcendental equivalents. No production model/DLL/backend changed.'}
        finally:
            functions.clear();library=None
            kernel=ctypes.WinDLL('kernel32',use_last_error=True);kernel.FreeLibrary.argtypes=[ctypes.c_void_p];kernel.FreeLibrary.restype=ctypes.c_int
            if not kernel.FreeLibrary(handle):raise OSError('NATIVE_PHASE_DLL_RELEASE_FAILED')
        scratch.check_budget();return result


NATIVE_PHASE_C = r"""
#include <math.h>
#include <stddef.h>
#define API __declspec(dllexport)
static int shape(int ni,int no,int rank,int rows){return ni>0&&ni<=4096&&no>0&&no<=4096&&rank>=0&&rank<=1024&&rows>0&&rows<=256;}
API int ggp_linear(const double*x,const double*w,double*y,int ni,int no,int rank,int offset,int left,int right,int rows,int wn){
 if(!shape(ni,no,rank,rows)||offset<0||left<0||right<0)return -1;
 if(rank){if(left+no*rank>wn||right+ni*rank>wn)return -2;double z[1024];
  for(int t=0;t<rows;t++){for(int k=0;k<rank;k++){double sum=0;for(int i=0;i<ni;i++)sum+=x[t*ni+i]*w[right+i*rank+k];z[k]=sum;}
   for(int o=0;o<no;o++){double sum=0;for(int k=0;k<rank;k++)sum+=z[k]*w[left+o*rank+k];y[t*no+o]=sum;}}}
 else{if(offset+ni*no>wn)return -2;for(int t=0;t<rows;t++)for(int o=0;o<no;o++){double sum=0;for(int i=0;i<ni;i++)sum+=x[t*ni+i]*w[offset+o*ni+i];y[t*no+o]=sum;}}
 return 0;
}
API int ggp_backward(const double*x,const double*dy,const double*w,double*gradient,double*dx,int ni,int no,int rank,int offset,int left,int right,int rows,int wn){
 if(!shape(ni,no,rank,rows)||offset<0||left<0||right<0)return -1;
 for(int i=0;i<rows*ni;i++)dx[i]=0;
 if(rank){if(left+no*rank>wn||right+ni*rank>wn)return -2;double z[1024],dz[1024];
  for(int t=0;t<rows;t++){for(int k=0;k<rank;k++)dz[k]=0;
   for(int k=0;k<rank;k++){double sum=0;for(int i=0;i<ni;i++)sum+=x[t*ni+i]*w[right+i*rank+k];z[k]=sum;}
   for(int o=0;o<no;o++){double d=dy[t*no+o];int base=left+o*rank;for(int k=0;k<rank;k++){gradient[base+k]+=d*z[k];dz[k]+=d*w[base+k];}}
   for(int i=0;i<ni;i++){int base=right+i*rank;double sum=0;for(int k=0;k<rank;k++){gradient[base+k]+=x[t*ni+i]*dz[k];sum+=dz[k]*w[base+k];}dx[t*ni+i]=sum;}}}
 else{if(offset+ni*no>wn)return -2;for(int t=0;t<rows;t++)for(int o=0;o<no;o++){double d=dy[t*no+o];int base=offset+o*ni;
  for(int i=0;i<ni;i++){dx[t*ni+i]+=d*w[base+i];gradient[base+i]+=d*x[t*ni+i];}}}
 return 0;
}
API int ggp_rms(const double*x,const double*w,double*y,double*inverse,int width,int offset,int rows){
 if(width<1||width>1024||offset<0||rows<1||rows>256)return -1;
 for(int t=0;t<rows;t++){double sum=0;for(int i=0;i<width;i++)sum+=x[t*width+i]*x[t*width+i];double r=1/sqrt(sum/width+1e-5);inverse[t]=r;
  for(int i=0;i<width;i++)y[t*width+i]=x[t*width+i]*r*w[offset+i];}return 0;
}
API int ggp_attention_backward(const double*q,const double*k,const double*v,const double*p,const double*dy,const double*co,const double*si,double*dq,double*dk,double*dv,int width,int heads,int rows){
 if(width<1||width>1024||heads<1||width%heads||rows<1||rows>256)return -1;int head=width/heads;if(head%2)return -1;
 for(int i=0;i<rows*width;i++)dq[i]=dk[i]=dv[i]=0;double scale=1/sqrt((double)head),dp[256];
 for(int h=0;h<heads;h++)for(int t=0;t<rows;t++){int pt=(h*rows+t)*rows;double mean=0;
  for(int s=0;s<=t;s++){double dot=0;for(int i=0;i<head;i++){int out=t*width+h*head+i,key=s*width+h*head+i;dot+=dy[out]*v[key];dv[key]+=p[pt+s]*dy[out];}dp[s]=dot;mean+=p[pt+s]*dot;}
  for(int s=0;s<=t;s++){double ds=p[pt+s]*(dp[s]-mean)*scale;for(int i=0;i<head;i++){int out=t*width+h*head+i,key=s*width+h*head+i;dq[out]+=ds*k[key];dk[key]+=ds*q[out];}}}
 for(int t=0;t<rows;t++)for(int h=0;h<heads;h++){int base=t*width+h*head;for(int i=0;i<head;i+=2){int at=t*(head/2)+i/2;double a=dq[base+i],b=dq[base+i+1],c=co[at],s=si[at];dq[base+i]=a*c-b*s;dq[base+i+1]=a*s+b*c;
  a=dk[base+i];b=dk[base+i+1];dk[base+i]=a*c-b*s;dk[base+i+1]=a*s+b*c;}}
 return 0;
}
API int ggp_project3(const double*x,const double*w,double*n,double*inverse,double*q,double*k,double*v,int rows,int width,int rank,int norm,int ql,int qr,int kl,int kr,int vl,int vr){
 int wn=0x7fffffff;if(ggp_rms(x,w,n,inverse,width,norm,rows))return -1;
 if(ggp_linear(n,w,q,width,width,rank,0,ql,qr,rows,wn)||ggp_linear(n,w,k,width,width,rank,0,kl,kr,rows,wn)||ggp_linear(n,w,v,width,width,rank,0,vl,vr,rows,wn))return -2;return 0;
}
"""


NATIVE_PHASE_CAPTURE = r"""
import assert from 'node:assert/strict';import {readFile} from 'node:fs/promises';
import * as C from './qml/components/engine/RelationCloudGeometricComputer.js';
import * as O from './qml/components/engine/RelationCloudOmni.js';
import {unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
const root=new URL('./qml/components/engine/',import.meta.url),kernelURL=new URL('RelationCloudCausalLanguage.js',root),coreURL=new URL('RelationCloudGeometricComputer.js',root),
 asURL=s=>'data:text/javascript;base64,'+Buffer.from(s).toString('base64'),absolute=s=>s.replace(/from '(\.\/[^']+)'/g,(_,p)=>'from '+JSON.stringify(new URL(p,root).href));
globalThis.__nativeCapture={records:{},projections:[]};let kernel=absolute(await readFile(kernelURL,'utf8'));
kernel+=`\nconst __nativeActual={linear,linearBack,rms,attentionBack};
linear=function*(x,w,part,rows){const label=part.rank===undefined?'dense-linear':'factor-linear',out=yield*__nativeActual.linear(x,w,part,rows),c=globalThis.__nativeCapture;
 if(!c.records[label])c.records[label]={kind:'linear',label,part:{...part},rows,inputs:{x:x.slice(),w:w.slice()},outputs:{y:out.slice()}};
 if(part.rank!==undefined&&c.projections.length<3)c.projections.push({part:{...part},out:out.slice()});return out;};
linearBack=function*(x,dy,w,part,rows,gradient){const label=part.rank===undefined?'dense-linear-back':'factor-linear-back',c=globalThis.__nativeCapture,
 before=c.records[label]?null:gradient.slice(),out=yield*__nativeActual.linearBack(x,dy,w,part,rows,gradient);
 if(before)c.records[label]={kind:'backward',label,part:{...part},rows,inputs:{x:x.slice(),dy:dy.slice(),w:w.slice(),gradient:before},outputs:{dx:out.slice(),gradient:gradient.slice()}};return out;};
rms=function*(x,w,part,rows){const out=yield*__nativeActual.rms(x,w,part,rows),c=globalThis.__nativeCapture;
 if(!c.records.rms)c.records.rms={kind:'rms',label:'rms',part:{...part},rows,inputs:{x:x.slice(),w:w.slice()},outputs:{y:out.y.slice(),inverse:out.inverse.slice()}};return out;};
attentionBack=function*(cache,dy,c,rows){const out=yield*__nativeActual.attentionBack(cache,dy,c,rows),cap=globalThis.__nativeCapture;
 if(!cap.records.attention){const head=c.width/c.heads,co=new Float64Array(rows*head/2),si=new Float64Array(co.length);
  for(let t=0;t<rows;t++)for(let i=0;i<head;i+=2){const angle=t*10000**(-i/head)*-1;co[t*head/2+i/2]=Math.cos(angle);si[t*head/2+i/2]=Math.sin(angle);}
  cap.records.attention={kind:'attention_backward',label:'attention-backward-with-js-rope',rows,width:c.width,heads:c.heads,
   inputs:{q:cache.q.slice(),k:cache.k.slice(),v:cache.v.slice(),p:cache.p.slice(),dy:dy.slice(),co,si},outputs:{dq:out.dq.slice(),dk:out.dk.slice(),dv:out.dv.slice()}};}return out;};
function __nativeDrain(g){let n;do{n=g.next();}while(!n.done);return n.value;}
export function __nativeReplay(r){const i=r.inputs,p=r.part,n=r.rows;
 if(r.kind==='linear')return {y:__nativeDrain(__nativeActual.linear(i.x,i.w,p,n))};
 if(r.kind==='backward'){const gradient=i.gradient.slice(),dx=__nativeDrain(__nativeActual.linearBack(i.x,i.dy,i.w,p,n,gradient));return {dx,gradient};}
 if(r.kind==='rms'){const out=__nativeDrain(__nativeActual.rms(i.x,i.w,p,n));return {y:out.y,inverse:out.inverse};}
 if(r.kind==='attention_backward')return __nativeDrain(__nativeActual.attentionBack(i,i.dy,{width:r.width,heads:r.heads},n));
 if(r.kind==='project3'){const norm=__nativeDrain(__nativeActual.rms(i.x,i.w,{rows:r.width,offset:r.normOffset},n)),out=r.parts.map(p=>__nativeDrain(__nativeActual.linear(norm.y,i.w,p,n)));return {normalized:norm.y,inverse:norm.inverse,q:out[0],k:out[1],v:out[2]};}
 throw Error('NATIVE_CAPTURE_KIND');}
`;
const kernelModule=await import(asURL(kernel));let core=absolute((await readFile(coreURL,'utf8')).replace("from './RelationCloudCausalLanguage.js'",'from '+JSON.stringify(asURL(kernel))));
core=core.replace("import('./RelationCloudGuestKernel.js')",'import('+JSON.stringify(new URL('RelationCloudGuestKernel.js',root).href)+')');
const instrumented=await import(asURL(core)),source=(await unpackModel(new Uint8Array(await readFile(__NATIVE_PHASE_PATH__)))).model,original=structuredClone(source),
 data=O.causalKnowledgeDataset(O.initSession(),{round:1,context:source.language.context,examplesPerDomain:4}),result=await instrumented.gradientCausalKnowledgeAsync(source,data.train[0],{budgetMs:15000});
assert.equal(result.status,'PASS');assert.deepEqual(source,original);
const cap=globalThis.__nativeCapture,r=cap.records.rms;assert.equal(cap.projections.length,3);
cap.records.project={kind:'project3',label:'rms-plus-three-qkv-projections',rows:r.rows,width:r.part.rows,normOffset:r.part.offset,
 parts:cap.projections.map(p=>p.part),inputs:r.inputs,outputs:{normalized:r.outputs.y,inverse:r.outputs.inverse,q:cap.projections[0].out,k:cap.projections[1].out,v:cap.projections[2].out}};
const records=Object.values(cap.records),edges=[];
for(const rank of [0,2]){const rows=2,part=rank?{rows:3,columns:4,rank,leftOffset:0,rightOffset:6}:{rows:3,columns:4,offset:0},
 x=Float64Array.of(-0,0,Number.MIN_VALUE,-Number.MIN_VALUE,1/3,-1/1024,0,-0),w=Float64Array.from({length:rank?14:12},(_,i)=>i%4===0?-0:(i-5)/1024),
 row={kind:'linear',label:'edge-linear-rank-'+rank,part,rows,inputs:{x,w},outputs:{}};row.outputs=kernelModule.__nativeReplay(row);edges.push(row);
 const back={kind:'backward',label:'edge-back-rank-'+rank,part,rows,inputs:{x,w,dy:Float64Array.of(-0,0,1/3,-1/3,0,-0),gradient:Float64Array.from({length:w.length},(_,i)=>i%2?-0:0)},outputs:{}};
 back.outputs=kernelModule.__nativeReplay(back);edges.push(back);}
const rmsEdge={kind:'rms',label:'edge-rms-signed-zero',part:{rows:4,offset:0},rows:2,inputs:{x:Float64Array.of(-0,0,Number.MIN_VALUE,-Number.MIN_VALUE,1/3,-.25,0,-0),w:Float64Array.of(-0,1,-1,1/1024)},outputs:{}};
rmsEdge.outputs=kernelModule.__nativeReplay(rmsEdge);edges.push(rmsEdge);
const encode=v=>Buffer.from(v.buffer,v.byteOffset,v.byteLength).toString('base64'),plain=r=>({...r,inputs:Object.fromEntries(Object.entries(r.inputs).map(([k,v])=>[k,encode(v)])),outputs:Object.fromEntries(Object.entries(r.outputs).map(([k,v])=>[k,encode(v)]))});
for(const record of records){for(let i=0;i<4;i++)kernelModule.__nativeReplay(record);const samples=[];let checksum=0;
 for(let round=0;round<__NATIVE_PHASE_ROUNDS__;round++){const began=performance.now();for(let i=0;i<__NATIVE_PHASE_ITERATIONS__;i++){const out=kernelModule.__nativeReplay(record);checksum+=Object.values(out)[0][0];}samples.push((performance.now()-began)/__NATIVE_PHASE_ITERATIONS__);}
 record.timing={samples,medianMs:[...samples].sort((a,b)=>a-b)[samples.length>>1]};assert.ok(Number.isFinite(checksum));
 const out=kernelModule.__nativeReplay(record);for(const [key,value]of Object.entries(record.outputs))assert.deepEqual(new Uint8Array(out[key].buffer),new Uint8Array(value.buffer));}
process.stdout.write(JSON.stringify({sourceUnchanged:true,parameters:C.describe(source).language.parameterCount,records:records.map(plain),edges:edges.map(plain)}));
"""


# Frozen pre-optimization derivative. The rest of the real module, including
# coordinate bridges and attention arithmetic, remains shared with production.
FULL_HEAD_REFERENCE = r"""
async function retiredFullHeadKernel(){
 const url=new URL('./qml/components/engine/RelationCloudCausalLanguage.js',import.meta.url);
 let source=(await readFile(url,'utf8')).replace(/\r\n/g,'\n');
 const oldDerivative=`function* derivatives(c,map,w,sequence,selection,bridge=null,scoreRow=null){
    ({sequence}=yield* geometricState(bridge,'SUPERVISION','enter',{sequence}));
    let result=yield* evaluate(c,map,w,sequence.subarray(0,sequence.length-1),true,bridge),
        gradient=new Float64Array(w.length),dy=new Float64Array(result.logits.length);
    ({sequence,logits:result.logits}=yield* geometricState(bridge,'LOSS','enter',{sequence,logits:result.logits}));
    const rows=sequence.length-1,width=c.width,{start,count}=selection;let loss=0,answerLoss=0,correct=true;
    for(let t=0;t<rows;t++){
        if(t<start||t>=start+count){yield;continue;}
        const at=t*VOCABULARY,target=sequence[t+1];let max=-Infinity,sum=0,best=0;
        for(let id=0;id<VOCABULARY;id++){if(result.logits[at+id]>max)best=id;max=Math.max(max,result.logits[at+id]);}
        for(let id=0;id<VOCABULARY;id++){dy[at+id]=Math.exp(result.logits[at+id]-max);sum+=dy[at+id];}
        const value=Math.log(sum)+max-result.logits[at+target];loss+=value/count;
        if(scoreRow){answerLoss+=value;correct&&=best===target;}
        for(let id=0;id<VOCABULARY;id++)dy[at+id]=(dy[at+id]/sum-(id===target?1:0))/count;yield;
    }
    if(scoreRow){scoreRow.loss=answerLoss/count;scoreRow.accuracy=Number(correct);}
    ({dy}=yield* geometricState(bridge,'LOSS','leave',{dy}));
    ({cache:result.cache,dy}=yield* geometricState(bridge,'BACKWARD','enter',{cache:result.cache,dy}));w=yield* geometricWeights(bridge,w);
    const tokens=result.cache.tokens;
    let dx=yield* linearBack(result.cache.final.y,dy,w,map.embedding,rows,gradient);
    dx=yield* rmsBack(result.cache.final,dx,w,map.finalNorm,rows,gradient);
    for(let b=result.cache.blocks.length-1;b>=0;b--){
        const cache=result.cache.blocks[b],part=cache.part,dh1=dx.slice(),dproduct=yield* linearBack(cache.product,dx,w,part.down,rows,gradient),
            dgate=new Float64Array(cache.gate.length),dup=new Float64Array(cache.up.length);
        for(let i=0;i<dproduct.length;i++){const s=sigmoid(cache.gate[i]);
            dgate[i]=dproduct[i]*cache.up[i]*s*(1+cache.gate[i]*(1-s));dup[i]=dproduct[i]*cache.gate[i]*s;}
        const dn2=yield* linearBack(cache.n2.y,dgate,w,part.gate,rows,gradient),dn2b=yield* linearBack(cache.n2.y,dup,w,part.up,rows,gradient);
        for(let i=0;i<dn2.length;i++)dn2[i]+=dn2b[i];
        const add1=yield* rmsBack(cache.n2,dn2,w,part.ffnNorm,rows,gradient);
        for(let i=0;i<dh1.length;i++)dh1[i]+=add1[i];
        const da=yield* linearBack(cache.att.y,dh1,w,part.o,rows,gradient),datt=yield* attentionBack(cache.att,da,c,rows),
            dn1=yield* linearBack(cache.n1.y,datt.dq,w,part.q,rows,gradient),
            dn1k=yield* linearBack(cache.n1.y,datt.dk,w,part.k,rows,gradient),dn1v=yield* linearBack(cache.n1.y,datt.dv,w,part.v,rows,gradient);
        for(let i=0;i<dn1.length;i++)dn1[i]+=dn1k[i]+dn1v[i];
        const add0=yield* rmsBack(cache.n1,dn1,w,part.attentionNorm,rows,gradient);
        dx=dh1;for(let i=0;i<dx.length;i++)dx[i]+=add0[i];yield;
    }
    for(let t=0;t<rows;t++){for(let i=0;i<width;i++)gradient[map.embedding.offset+tokens[t]*width+i]+=dx[t*width+i];yield;}
    ({gradient}=yield* geometricState(bridge,'BACKWARD','leave',{gradient}));
    let squared=0;for(const value of gradient){need(finite(value),'CAUSAL_NUMERICAL_NONFINITE');squared+=value*value;}
    need(finite(loss)&&finite(squared),'CAUSAL_NUMERICAL_NONFINITE');return {loss,gradients:gradient,gradNorm:Math.sqrt(squared)};
}`;
 const start=source.indexOf('function* derivatives('),end=source.indexOf('\nfunction drain(',start);
 assert.ok(start>=0&&end>start);source=source.slice(0,start)+oldDerivative+source.slice(end);
 source=source.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
 const moduleURL='data:text/javascript;base64,'+Buffer.from(source).toString('base64');
 return {kernel:await import(moduleURL),moduleURL};
}
"""


@unittest.skipUnless(fixture.NODE, 'Installed Node required')
class RelationCloudCausalLanguageTests(unittest.TestCase):
    def run_js(self, source, timeout=60):
        return fixture.RelationCloudGeometricComputerTests.run_js(self,
            "const L=await import('./qml/components/engine/RelationCloudCausalLanguage.js');\n"+source, timeout=timeout)

    def test_local_teacher_bf16_shards_against_known_two_position_result(self):
        self.run_js(r"""
const {referencePair}=await import('./qml/components/engine/RelationCloudTeacher.js');
const shape={d:4,ffn:4,head:2,kv:2,layers:1,vocab:3,bos:0};
const layer='model.layers.0.',eye=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
function shard(entries){
    const header={},values=[];
    for(const [name,shape,data] of entries){
        const start=values.length*2;values.push(...data);
        header[name+'.weight']={dtype:'BF16',shape,data_offsets:[start,values.length*2]};
    }
    const encoded=new TextEncoder().encode(JSON.stringify(header)),length=new DataView(new ArrayBuffer(8));
    length.setBigUint64(0,BigInt(encoded.length),true);
    const bits=new Uint32Array(Float32Array.from(values).buffer);
    return new Blob([length.buffer,encoded,Uint16Array.from(bits,x=>x>>>16)]);
}
const files=[
    shard([['model.embed_tokens',[3,4],[1,0,0,0,0,1,0,0,0,0,1,0]],
        [layer+'input_layernorm',[4],[1,1,1,1]],[layer+'post_attention_layernorm',[4],[1,1,1,1]],
        [layer+'self_attn.q_proj',[4,4],eye],[layer+'self_attn.k_proj',[2,4],eye.slice(0,8)],
        [layer+'self_attn.v_proj',[2,4],eye.slice(0,8)],[layer+'self_attn.o_proj',[4,4],eye]]),
    shard(['gate','up','down'].map(name=>[layer+'mlp.'+name+'_proj',[4,4],eye])
        .concat([['model.norm',[4],[1,1,1,1]],['lm_head',[3,4],eye.slice(0,12)]]))
];
const result=await referencePair(files,1,()=>{},shape);
// Explicit GQA: query [0,scale] at position one, rotated by one radian.
const gain=row=>1/Math.sqrt(row.reduce((s,x)=>s+x*x,0)/4+1e-5),scale=gain([1,0,0,0]);
const p=1/(1+Math.exp((1+Math.sin(1))*scale*scale/Math.sqrt(2)));
const y=[p*scale,1+(1-p)*scale,scale/2,scale/2];
const z=y.map(v=>{const a=v*gain(y);return v+a*a/(1+Math.exp(-a));});
const expected=1/z.slice(0,3).reduce((s,v)=>s+Math.exp((v-z[1])*gain(z)),0);
assert.equal(result.token,1);assert.ok(Math.abs(result.probability-expected)<1e-12);
assert.equal(result.bytes,(result.parameters-4)*2);
for(const bad of [[],[files[0]],[...files,files[0]],[files[0],files[1].slice(0,-1)]]){
    await assert.rejects(referencePair(bad,1,()=>{},shape),/TEACHER_FORMAT/);
}
await assert.rejects(referencePair(files,1),/TEACHER_FORMAT/);
""")

    def test_document_attention_against_full_decoder_and_long_range_influence(self):
        self.run_js(r"""
const bytes=Uint8Array.from({length:69},(_,i)=>(i*31+17)&255);
for(const shape of [{width:16,heads:4},{width:12,heads:2,factorRank:3}]){
    const c={...shape,layers:1,context:8,ffn:20},weights=L.initialize(c,73);
    const actual=L.forwardDocument(c,weights,bytes.subarray(0,65),bytes.subarray(65));
    const expected=L.forward({...c,context:69},weights,Uint16Array.from(bytes)).logits.slice(-L.VOCABULARY);
    assert.ok(actual.every((x,i)=>Math.abs(x-expected[i])<1e-11));
    const multi={...c,layers:3},w=L.initialize(multi,7);
    const local=bytes.slice(-8),tokens=Uint16Array.from(local);
    assert.deepEqual(L.forwardNext(multi,w,tokens),L.forward(multi,w,tokens).logits.slice(-L.VOCABULARY));
    assert.deepEqual(L.forwardDocument(multi,w,local),L.forwardNext(multi,w,tokens));
    const changed=bytes.slice();changed[0]^=1;
    assert.notDeepEqual(L.forwardDocument(multi,w,bytes),L.forwardDocument(multi,w,changed));
    assert.throws(()=>L.forwardDocument(multi,w,new Uint8Array(4000001)),/DOCUMENT_INVALID/);
}
""")

    @unittest.skipUnless(os.environ.get('GG_TEST_AQUARIUS')=='1', 'Optional pinned Aquarius installation')
    def test_world_parallel_fire_matches_serial_pixels_and_bounded_rewind(self):
        self.run_js(r"""
const {openAquarius,createFirePainter}=await import('./qml/components/engine/RelationCloudAquarius.js');
const world=await openAquarius(),painter=await createFirePainter();
const init=await world.resolve('@eld');
let last=init.image.pixels,prior;
for(let i=0;i<24;i++){
    const width=[320,256,192,160,128][i%5];
    const view={yaw:i*.18,pitch:.23,zoom:1.75};
    const tick=world.fireTick({steps:1+i%3,width,parallel:true});
    assert.equal(tick.history,Math.min(i+1,7));
    assert.equal(tick.fields.byteLength,401408);
    const painted=painter.paint(tick.fields,width,view);
    const serial=world.fireTick({steps:0,width,view});
    assert.equal(serial.history,tick.history);
    assert.deepEqual(painted,serial.image);
    const display=world.fireTick({steps:0,width,parallel:'display'});
    assert.equal(display.history,tick.history);
    const cells=32*48*32,raw=new Float32Array(tick.fields.buffer);
    assert.equal(display.fields.byteLength,106500);
    assert.deepEqual(display.fields.subarray(2*cells,-4),tick.fields.subarray(8*cells));
    for(let j=0;j<cells;j+=97){
        assert.ok(Math.abs(display.fields[j*2]*6200/255+300-Math.max(300,raw[j]))<=12.2);
        assert.ok(Math.abs(display.fields[j*2+1]/85-raw[cells+j])<=.006);
    }
    prior=last;last=world.fireTick({steps:0,width:320}).image.pixels;
    assert.notDeepEqual(prior,last);
}
const back=await world.resolve('@eld',null,-1);
assert.deepEqual(back.image.pixels,prior);
assert.equal(back.wasmBytes,init.wasmBytes);
assert.equal(back.history,6);
assert.throws(()=>world.fireTick({steps:4,width:320}));
assert.throws(()=>painter.paint(new Uint8Array(2),320));
const calm=await world.resolve('@eld lugn'),wind=await world.resolve('@eld vind höger');
assert.deepEqual(calm.image,init.image);
assert.notDeepEqual(calm.image,wind.image);
""")

    @unittest.skipUnless(os.environ.get('GG_TEST_AQUARIUS')=='1', 'Optional pinned Aquarius installation')
    def test_gg_field_camera_uses_original_coordinates_and_perspective(self):
        self.run_js(r"""
const {openAquarius}=await import('./qml/components/engine/RelationCloudAquarius.js');
const world=await openAquarius();
const fields=[];
for(let i=0;i<3;i++){
    const result=await world.resolve('@landskap',list=>list[i]??list[0]);
    assert.ok(result.camera.ground);
    assert.equal(result.camera.program.length,96);
    assert.deepEqual(result.camera.program.slice(16,48),result.camera.ground);
    const origin=result.camera.home;
    const walked=world.fieldTick({view:{...origin,moved:true,x:origin.x+1}});
    const turned=world.fieldTick({view:{...origin,moved:true,yaw:origin.yaw+1}});
    assert.notDeepEqual(walked.image.pixels,result.image.pixels);
    assert.notDeepEqual(turned.image.pixels,walked.image.pixels);
    assert.deepEqual(world.fieldTick({}).image,result.image);
    assert.throws(()=>world.fieldTick({view:{...origin,moved:true,y:NaN}}));
    assert.throws(()=>world.fieldTick({width:8192}));
    if(fields.length)assert.notDeepEqual(fields.at(-1),result.image.pixels);
    fields.push(result.image.pixels);
}
""")

    def test_island_tiles_bake_once_per_view(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {islandMaterials}=await import('./qml/components/engine/RelationCloudIslandMaterials.js');
const fibres=Uint8Array.from({length:512*512},(_,i)=>(i*31+(i>>9))%256);
const uniforms={fibres:{value:new T.DataTexture(fibres,512,512,T.RedFormat)}};
const bake=islandMaterials(uniforms);
// The measured relief remains a filtered linear material.
{
    const map=uniforms.coastGrain.value,w=128,h=128,channels=4;
    assert.equal(map.format,T.RGBAFormat);
    assert.equal(map.image.width,w);
    assert.equal(map.image.height,h);
    assert.equal(map.image.data.length,w*h*channels);
    assert.equal(map.colorSpace,T.NoColorSpace);
    assert.equal(map.generateMipmaps,true);
    assert.equal(map.minFilter,T.LinearMipmapLinearFilter);
    assert.equal(map.wrapS,T.MirroredRepeatWrapping);
    assert.equal(map.wrapT,T.MirroredRepeatWrapping);
    for(let i=0;i<channels;i++){
        let lo=255,hi=0;
        for(let j=i;j<map.image.data.length;j+=channels){
            lo=Math.min(lo,map.image.data[j]);
            hi=Math.max(hi,map.image.data[j]);
        }
        assert.ok(hi-lo>128);
    }
    map.onUpdate();
    assert.equal(map.image.data,null);
}
// The third coordinate is height. Only the horizontal axes repeat.
{
const cloud=uniforms.cloudField.value;
assert.ok(cloud.isData3DTexture);
assert.equal(cloud.format,T.RGBAFormat);
assert.equal(cloud.colorSpace,T.NoColorSpace);
assert.equal(cloud.wrapS,T.RepeatWrapping);
assert.equal(cloud.wrapT,T.RepeatWrapping);
assert.equal(cloud.wrapR,T.ClampToEdgeWrapping);
assert.equal(cloud.minFilter,T.LinearFilter);
assert.equal(cloud.magFilter,T.LinearFilter);
assert.equal(cloud.generateMipmaps,false);
const {data,width,height,depth}=cloud.image;
assert.deepEqual([width,height,depth],[128,128,24]);
const slice=width*height*4;
assert.equal(data.length,slice*depth);
let shadows=0,different=0,asymmetric=0;
const layers=new Set();
for(let k=0;k<data.length;k+=4){
    if(k<slice||k>=data.length-slice)assert.equal(data[k],0);
    if(k>=data.length-slice)assert.equal(data[k+1]+data[k+2],510);
    if(k<slice&&data[k+1]<130)shadows++;
    if(Math.abs(data[k+1]-data[k+2])>30)different++;
    if(data[k]>160){
        layers.add(Math.floor(k/slice));
        if(data[k+4*(width-1-2*(k/4%width))]===0)asymmetric++;
    }
}
assert.ok(layers.size>10&&shadows>100&&different>100&&asymmetric>1000);
cloud.onUpdate();
assert.equal(cloud.image.data,null);
}
const tiles=['basalt','heartwood','capillaries','meadowSky'];
const seen=[];
let active=null;
const renderer={
    setRenderTarget(target){active=target;},
    render(mesh){
        const layer=mesh.material.uniforms.layer.value;
        assert.equal(mesh.material.uniforms.fibres,uniforms.fibres);
        const seed=mesh.material.uniforms.materialSeed.value;
        assert.equal(seed.wrapS,T.RepeatWrapping);
        assert.equal(seed.wrapT,T.RepeatWrapping);
        assert.ok(seed.image.data.some((v,i)=>i%4===2&&v>100));
        // The extra row and column must wrap the texture before linear
        // interpolation, including at the seam in both dimensions.
        if(layer===0){
            const alpha=(x,y)=>seed.image.data[4*(x+y*512)+3];
            let x=0;
            for(const [w,h] of [[91,91],[3,8],[7,23],[7,177],[21,309],[3,30],[4,38],
                [9,93],[15,31],[27,63],[53,117],[109,221],[17,17],[92,92]]){
                for(let j=0;j<=h;j++)for(let i=0;i<=w;i++)
                    assert.equal(alpha(x+i,j),fibres[(j%h)*512+i%w]);
                x+=w+1;
            }
            assert.ok(x<=512);
        }
        assert.equal(active.texture,uniforms[tiles[layer]].value);
        assert.equal(active.width,512);
        assert.equal(active.height,512);
        assert.equal(active.depthBuffer,false);
        assert.equal(active.texture.generateMipmaps,true);
        assert.equal(active.texture.minFilter,T.LinearMipmapLinearFilter);
        assert.equal(active.texture.wrapS,T.RepeatWrapping);
        assert.equal(active.texture.wrapT,T.RepeatWrapping);
        seen.push(layer);
    }
};
bake(renderer);
assert.equal(active,null);
assert.deepEqual(seen,[0,1,2,3]);
for(let i=0;i<120;i++)bake(renderer);
assert.equal(seen.length,4);
""")

    def test_island_cloud_projection_tracks_both_eyes(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {cloudViews}=await import('./qml/components/engine/RelationCloudIslandClouds.js');
const u={clockS:{value:0},phase:{value:new T.Vector2()},reflected:{value:false}};
const camera=new T.PerspectiveCamera(),views=cloudViews(u,'');
const seen=[];
let active=null;
const renderer={
    setRenderTarget(t){active=t;},
    render(mesh,eye){
        assert.equal(eye,camera);
        assert.equal(mesh.material.uniforms,u);
        assert.equal(active.texture,u.reflected.value?views.mirror.value:views.main.value);
        assert.equal(active.width*9,active.height*16);
        seen.push(u.reflected.value);
    }
};
function frame(redraw){
    seen.length=0;
    views.project(renderer,camera);
    assert.deepEqual(seen,redraw?[false,true]:[]);
    assert.equal(active,null);
    assert.equal(u.reflected.value,false);
}
frame(true);
u.clockS.value=.05;frame(false);
camera.position.x+=.1;frame(true);
camera.rotation.y+=.001;frame(true);
u.phase.value.y=1;frame(true);
u.phase.value.x=1;frame(true);
u.clockS.value=.19;frame(true);
u.clockS.value=0;frame(true);
frame(false);
""")

    def test_island_granite_volume_and_canopy(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {graniteMass}=await import('./qml/components/engine/RelationCloudIslandGranite.js');
const {canopyField}=await import('./qml/components/engine/RelationCloudIslandCanopy.js');
const base=new T.Vector3(-21,.63,1.8);
const bounds=new T.Box3(),edges=new Map();
let vertices=0;
const point=(p,tint,f,u,v,n)=>{
    assert.ok(Number.isFinite(p.lengthSq())&&Math.abs(n.lengthSq()-1)<1e-5);
    bounds.expandByPoint(p);
    return ++vertices;
};
const triangle=(a,b,c)=>{
    for(const [i,j] of [[a,b],[b,c],[c,a]]){
        assert.ok(i>0&&i<=vertices&&i!==j);
        const key=Math.min(i,j)*1000000+Math.max(i,j);
        edges.set(key,(edges.get(key)??0)+(i<j?1:-1));
    }
};
graniteMass([{p:base,r:.85,ry:1.04,angle:1.4,stretch:.81},
    {p:base.clone().addScalar(.35),r:.56,ry:.43,angle:.67,stretch:.9}],point,triangle);
assert.ok(vertices>100&&edges.size>vertices&&bounds.containsPoint(base));
assert.ok([...edges.values()].every(balance=>balance===0),'open or reversed granite seam');
const scene=new T.Scene(),mirror=new T.Scene(),forest=canopyField();
forest.spray(base,.45);
forest.draw(scene,mirror,{},'');
const mesh=scene.children[0].geometry;
assert.equal(mesh,mirror.children[0].geometry);
assert.ok(mesh.instanceCount>0);
const {center3,ellipse,foliage}=mesh.attributes;
for(const a of [center3,ellipse,foliage])assert.equal(a.count,mesh.instanceCount);
const box=new T.Box3().setFromBufferAttribute(center3);
assert.ok(box.containsPoint(base));
for(let i=0;i<mesh.instanceCount;i++){
    assert.ok(ellipse.getX(i)>ellipse.getY(i)&&ellipse.getY(i)>0);
    assert.ok(Number.isFinite(ellipse.getZ(i)+ellipse.getW(i)));
}
""")

    def test_island_shared_buffers_and_mirror_bounds(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {createIsland}=await import('./qml/components/engine/RelationCloudIsland.js');
const scene=new T.Scene(),mirror=new T.Scene(),program=new Float32Array(96);
program[33]=.22;
const u={clockS:{value:8.1}};
createIsland(scene,program,u,'',mirror);
// The open-water shortcut must produce the exact relief used by the
// walker, including the last underwater rows beyond each island.
const {islandHeight}=await import('./qml/components/engine/RelationCloudSceneCamera.js');
const heights=u.heights.value.image,ground=program.subarray(16,48);
for(let y=0;y<heights.height;y+=7)for(let x=0;x<heights.width;x+=5){
    const h=islandHeight(ground,((x+.5)/heights.width-.5)*144,((y+.5)/heights.height-.5)*144);
    const k=2*(x+y*heights.width);
    assert.equal(heights.data[k]*256+heights.data[k+1],Math.min(65535,Math.max(0,Math.round((h+4)*4096))));
}
// The static occlusion mask occupies a single byte per texel and stays
// centred on actual objects even when the sun direction changes.
const contact=u.shadeMap.value;
assert.equal(contact.format,T.RedFormat);
const texel=x=>Math.floor((.5+x/(54+1.2*Math.abs(x)))*contact.image.width);
const shade=(x,z)=>contact.image.data[texel(x)+texel(z)*contact.image.width];
assert.ok(shade(.93,3.08)>180);
assert.equal(shade(63,-63),0);
assert.ok(contact.image.data.byteLength<=3*1024*1024);
const chunks=root=>root.children.filter(m=>m.geometry.attributes.pigment);
const tiles=chunks(scene),echoes=chunks(mirror),first=tiles[0].geometry;
assert.ok(tiles.length>2&&tiles.length===echoes.length);
assert.equal(u.flames.value.length,5);
for(const view of [scene,mirror]){
    // The five fires also use an instanced mesh.
    assert.deepEqual(view.children.filter(m=>m.isInstancedMesh).map(m=>m.count),[5,4,108,3]);
}
assert.equal(u.markers.value.length,5);
assert.equal(u.gullPose.value.length,8*4);
let offset=0,moving=0;
const point=new T.Vector3();
for(let k=0;k<tiles.length;k++){
    const obj=tiles[k],ref=echoes[k],geo=obj.geometry;
    assert.equal(geo,ref.geometry);
    assert.equal(geo.index,first.index);
    assert.equal(geo.attributes.position,first.attributes.position);
    assert.equal(geo.drawRange.start,offset);
    offset+=geo.drawRange.count;
    if(!obj.frustumCulled){moving++;continue;}
    for(let i=geo.drawRange.start;i<offset;i++){
        point.fromBufferAttribute(geo.attributes.position,geo.index.array[i]).divideScalar(500);
        assert.ok(obj.boundingSphere.containsPoint(point));
        point.y=2*program[33]-point.y;
        assert.ok(ref.boundingSphere.containsPoint(point));
    }
}
assert.equal(moving,1);
assert.equal(offset,first.index.count);
assert.equal(u.breakers.value.image.data.byteLength,256*256*4);
assert.equal(u.wakes.value.image.data.byteLength,384*384*4);
""")

    def test_island_wave_worker_finishes_before_buoyancy(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {createIsland}=await import('./qml/components/engine/RelationCloudIsland.js');
const {coastalModes}=await import('./qml/components/engine/RelationCloudSurf.js');
const program=new Float32Array(96);
program[33]=.22;
let request,closed=0;
globalThis.Worker=class {
    constructor(url){this.url=url;}
    postMessage(depth){request={owner:this,depth};}
    terminate(){closed++;}
};
const u={clockS:{value:0}};
const frame=createIsland(new T.Scene(),program,u,'',new T.Scene());
assert.equal(u.hullPose.value,null);
let packed;
globalThis.self={
    postMessage(field,transfers){
        assert.deepEqual(transfers,[field.buffer]);
        packed=field;
        request.owner.onmessage({data:field});
    },
    close(){}
};
await import(request.owner.url.href);
self.onmessage({data:request.depth});
await frame.ready;
assert.equal(closed,1);
assert.deepEqual(packed,coastalModes(request.depth));
assert.deepEqual(u.breakers.value.image.data,packed);
assert.ok(u.hullPose.value.every(Number.isFinite));
// A new window gets the same packed bed and waves but owns its wake.
const copy=structuredClone(frame.fields);
const target={clockS:{value:0}};
const second=createIsland(new T.Scene(),program,target,'',new T.Scene(),null,null,copy);
assert.equal(second.ready,undefined);
assert.equal(target.heights.value.image.data,copy.bed);
assert.equal(target.breakers.value.image.data,copy.modes);
assert.notEqual(target.wakes.value.image.data,u.wakes.value.image.data);
assert.deepEqual(target.hullPose.value,u.hullPose.value);
const other={clockS:{value:0}};
program[33]+=.12;
const third=createIsland(new T.Scene(),program,other,'',new T.Scene(),null,null,copy);
assert.notEqual(third.fields.bed,copy.bed);
assert.ok(third.ready);
self.onmessage({data:request.depth});
await third.ready;
assert.equal(closed,2);
""")

    def test_island_coast_and_water_are_world_fixed(self):
        self.run_js(r"""
globalThis.self=globalThis;
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {fieldTiles}=await import('./qml/components/engine/RelationCloudDisplayWorker.js');
const tiles=fieldTiles(),scene=new T.Scene(),camera=new T.PerspectiveCamera();
const land=new T.MeshBasicMaterial(),sea=new T.MeshBasicMaterial();
tiles(scene,land);tiles(scene,sea,true);
const samples=[];
for(const m of scene.children.filter(m=>m.material===land)){
    const w=scene.children.find(o=>o.material===sea&&o.position.equals(m.position));
    assert.equal(w.geometry,m.geometry);
    for(const node of [m,w]){
        const v=new T.Vector3().fromBufferAttribute(node.geometry.attributes.position,112);
        samples.push([node,v,node.localToWorld(v.clone())]);
    }
}
assert.equal(samples.length,288);
for(let i=0;i<17;i++){
    camera.position.set(0,4,6+i/8);camera.lookAt(-21,0,-19);
    camera.updateMatrixWorld();scene.updateMatrixWorld();
    for(const [node,v,world] of samples)assert.ok(node.localToWorld(v.clone()).equals(world));
}
const {outerIslands,islandHeight,walkHeight}=await import('./qml/components/engine/RelationCloudSceneCamera.js');
const g=new Float32Array(42);g.set([1,.45,.32,.4]);g[17]=-.15;
for(const [x,z,r,s] of outerIslands){
    let high=0;
    for(let i=-r;i<=r;i++)for(let j=-s;j<=s;j++){
        const h=islandHeight(g,x+i,z+j);
        high=Math.max(high,h-g[17]);
        assert.equal(walkHeight({ground:g,island:true},x+i,z+j),Math.max(h,g[17]));
    }
    assert.ok(high>.35);
}
// No rectangular shelf at the former sampling cut-off.
for(let i=-62;i<62;i+=.25)for(const z of [-32,32,33,34,-34,-33]){
    assert.ok(Math.abs(islandHeight(g,i,z-.001)-islandHeight(g,i,z+.001))<.04);
}
""")

    def test_island_wakes_are_local_conservative_and_clocked(self):
        self.run_js(r"""
const {wakeField,wakeSize:n,wakeHz:hz,surfSize}=await import('./qml/components/engine/RelationCloudSurf.js');
const still=new Uint8Array(surfSize*surfSize*4).fill(128);
const depth=new Float32Array(n*n).fill(1.25);
for(let j=0;j<n;j++)depth[n*j+n/2]=0;
const w=wakeField(depth,still,0);
const emit=(t,body)=>{
    body(1,-2+t,.5-t,2,.15);
    body(2,2+t,1.3,1,.25); // passing overhead
    body(3,3,0,3,.25);     // stationary in calm water
};
w.update(.25,emit);
assert.ok(w.level.every(v=>v===0)&&w.jets.every(v=>v===0));
for(let i=7;i<=20;i++)w.update(i/hz,emit);
assert.ok(w.foam.some(v=>v>0)&&w.level.some(v=>v>.001));
assert.ok(w.level.every((v,i)=>Number.isFinite(v)&&(i%n<n/2||v===0)));
assert.ok(Math.abs(w.level.reduce((a,b)=>a+b,0))<1e-5);
assert.deepEqual(Array.from(w.hits.slice(0,4)),[-1.5,2,.5,0]);
assert.equal(w.jets.filter((v,i)=>i%4===3&&v>0).length,1);
const previous=w.packed.slice();
assert.equal(w.update(20/hz,()=>assert.fail('paused')),false);
assert.deepEqual(w.packed,previous);
const other=wakeField(depth,still,0);
other.update(20/hz,emit);
assert.deepEqual(other.packed,previous);
let calls=0;
w.update(12345,()=>calls++);
assert.equal(calls,2*hz);
assert.ok(w.level.every(v=>v===0)&&w.jets.every(v=>v===0));
// A gull can skim at speed, with little vertical velocity.
const {gullAt}=await import('./qml/components/engine/RelationCloudLagoon.js');
const fly=(t,body)=>{
    const [x,y,z]=gullAt([],t,0);
    body(150,x,y-.075,z,.073,.022);
};
w.update(14,fly);
assert.ok(w.jets.every(v=>v===0));
w.update(18,fly);
assert.ok(w.jets[2]>.5&&w.hits[2]>17.7&&w.hits[2]<18);
""")

    def test_self_adapting_coast_inverse_validation_retention_and_pause_boundary(self):
        self.run_js(r"""
const {coastLearner,coastGround,coastSeed,shiftRidge,survey,coastHome,coastPrompt}=await import('./qml/components/engine/RelationCloudCoast.js');
const {rankRidges,coastProfile,coastSerial}=await import('./qml/components/engine/RelationCloudCoast.js');
const O=await import('./qml/components/engine/RelationCloudOmni.js');
const {islandHeight,slideCoast,beaconPoint,cottages}=await import('./qml/components/engine/RelationCloudSceneCamera.js');
for(const name of ['@strand','@ny ö','@ö 73','@lagun','@atoll'])assert.ok(coastPrompt.test(name));
for(const name of ['@eld','@ö -1','@ö 1234567','@ö 34;'])assert.ok(!coastPrompt.test(name));
const base=new Float32Array(32);base.set([1,.45,.32,.4]);base[17]=-.15;base[31]=-2.19;
const seed=coastSeed(base,0),model=coastLearner(base,seed);
const original=model.ground,copy=original.slice();
assert.equal(coastSerial('@ny ö',83),84);
assert.equal(coastSerial('@ö 21',83),21);
const scores=new Float64Array(258);
scores[55]=.99;
const order=rankRidges(scores);
assert.deepEqual(order,[6,0,1,2,3,4,5,7,8]);
const advised=coastLearner(base,seed,null,seed,order);
advised.advance(1);
assert.notEqual(advised.memory[9+6],4);
assert.equal(advised.memory[9],4);
const teaching=coastLearner(base,seed,null,seed,order);
assert.ok(teaching.advance(9));
const text=teaching.stats.lesson;
assert.equal(text.slice(0,-1),coastProfile(original));
const panel={train:[]},sample={text,tour:0,coast:true};
assert.ok(O.includeAquariusExample(panel,32,sample));
assert.deepEqual(panel.train,[{group:'replay',input:'@r:'+coastProfile(original),target:text.at(-1)}]);
assert.equal(O.includeAquariusExample(panel,32,sample),false);
assert.equal(O.includeAquariusExample({train:[]},16,sample),false);
for(let i=0;i<9;i++){
    shiftRidge(copy,i,i-4);shiftRidge(copy,i,4-i);assert.deepEqual(copy,original);
}
assert.throws(()=>shiftRidge(copy,0,9));assert.throws(()=>shiftRidge(copy,1,.5));
for(let i=0;i<90;i++){
    const before=model.stats.control;
    model.advance(1);
    const now=model.stats.control;
    assert.ok(now.loss<=before.loss&&now.wet<=before.wet&&now.steep<=before.steep);
}
assert.ok(model.stats.accepted>0&&model.stats.control.wet<model.stats.start.wet);
assert.equal(model.advance(10),false);
assert.equal(model.stats.attempts,90);
const memory=model.memory;
const session=O.cloneSession({...O.initSession(),coast:memory});
assert.ok(O.sessionBytes(session)-O.sessionBytes(O.initSession())<=85);
assert.notEqual(session.coast,memory);
const full=O.initSession();
full.materials.push({kind:'text',value:'a'.repeat(4096)},{kind:'text',value:'b'});
full.materials[1].value+='c'.repeat(O.MAX_SESSION_BYTES-O.sessionBytes(full));
assert.equal(O.withCoast(full,memory),null);
assert.equal(O.sessionBytes(full),O.MAX_SESSION_BYTES);
assert.deepEqual(O.withCoast(O.initSession(),memory),session);
for(const bad of [memory.slice(1),[49,...memory.slice(1)],Array(18).fill(0),[true,...memory.slice(1)]])
    assert.throws(()=>O.cloneSession({...session,coast:bad}),/OMNI_COAST/);
const restored=coastLearner(base,seed,JSON.parse(O.serializeSession(session)).coast);
assert.deepEqual(restored.ground,model.ground);
let next=memory;
for(let i=1;i<=3;i++){
    const trial=coastLearner(base,coastSeed(base,i),next,seed);
    trial.advance(90);
    const anchor=survey(coastGround(base,trial.memory,seed),true);
    assert.ok(anchor.loss<=model.stats.control.loss&&anchor.wet<=model.stats.control.wet);
    next=trial.memory;
    assert.notDeepEqual(trial.ground,original);
}
assert.deepEqual(memory,model.memory);
for(const id of [0,1]){
    const g=model.ground,p=coastHome({island:true,ground:g},id);
    assert.ok(p.y>islandHeight(g,p.x,p.z)+1);
    const [x,z]=beaconPoint(g,id),view={x:x+1.18,y:islandHeight(g,x,z)+1.4,z};
    slideCoast(g,view,x+1.04,z);assert.ok(view.x>x+1.13);
}
const [cx,cz,r,a]=cottages[0];
for(const side of [1,-1]){
    const v={x:cx+side*(r+.18)*Math.cos(a),z:cz+side*(r+.18)*Math.sin(a),y:1.55};
    slideCoast(base,v,cx+side*r*Math.cos(a),cz+side*r*Math.sin(a));
    assert.ok(Math.abs(Math.hypot(v.x-cx,v.z-cz)-r-(side>0?0:.13))<1e-5);
}
""")

    @unittest.skipUnless(os.environ.get('GG_TEST_AQUARIUS')=='1', 'Optional pinned Aquarius installation')
    def test_coast_transfer_across_new_sphere144_layouts(self):
        result=self.run_js(r"""
const {openAquarius}=await import('./qml/components/engine/RelationCloudAquarius.js');
const {coastGround,coastSeed,coastLearner,survey,transferCoast}=await import('./qml/components/engine/RelationCloudCoast.js');
const aq=await openAquarius();
let wins=0,same=0,rawWins=0,low=0,after=0,baseline=0,loss=0;
for(let i=0;i<3;i++){
    const {camera}=await aq.resolve('@lagun',a=>a[i]??a[0]);
    const g=camera.ground,seed=coastSeed(g,0);
    let memory=null;
    for(let id=0;id<4;id++){
        const learner=coastLearner(g,coastSeed(g,id),memory,seed);
        for(let k=0;k<30;k++)if(learner.advance(3))memory=learner.memory;
    }
    const before=memory.slice();
    for(let id=40;id<72;id++){
        const s=coastSeed(g,id),empty=coastGround(g,null,s);
        const a=survey(empty,true),raw=survey(coastGround(g,memory,s),true);
        const adapted=coastGround(g,transferCoast(g,s,memory),s),b=survey(adapted,true);
        assert.ok(b.loss<=a.loss&&b.wet<=a.wet&&b.steep<=a.steep);
        assert.ok(survey(adapted,false).loss<=survey(empty,false).loss);
        if(raw.loss<a.loss)rawWins++;
        if(b.loss<a.loss)wins++;else same++;
        low+=a.wet;after+=b.wet;baseline+=a.loss;loss+=b.loss;
    }
    assert.deepEqual(memory,before);
}
assert.ok(wins>48&&after<low);
console.log(JSON.stringify({wins,same,rawWins,low,after,baseline:baseline/96,loss:loss/96}));
""")
        print('Sphere144 coast transfer',result.strip())

    def test_island_wave_flux_and_coast_response(self):
        self.run_js(r"""
const {shallowBasin,coastalModes,mooredHull,surfSize:n}=await import('./qml/components/engine/RelationCloudSurf.js');
const depth=new Float32Array(24*24).fill(3);
for(let z=0;z<24;z++)depth[z*24+12]=0;
const {level,advance}=shallowBasin(24,depth);
level[6*24+4]=.08;
for(let i=0;i<2048;i++)advance();
assert.ok(level.every(Number.isFinite));
assert.ok(Math.abs(level.reduce((a,b)=>a+b,0)-.08)<1e-5);
assert.ok(level.some((h,i)=>i%24<12&&h>0&&i!==6*24+4));
assert.ok(level.every((h,i)=>i%24<12||h===0));
assert.throws(()=>shallowBasin(24,depth.fill(3.3)));
const sea=new Float32Array(n*n).fill(1.45);
const open=coastalModes(sea);
for(let z=0;z<n;z++)sea[z*n+n/2]=0;
const coast=coastalModes(sea);
assert.deepEqual(coast,coastalModes(sea));
const near=4*(n*n/2+n/2-2);
assert.notDeepEqual(open.slice(near,near+4),coast.slice(near,near+4));
assert.ok(coast.slice(near+8,near+12).every(v=>v===128));
const pose=mooredHull(coast,.048,-7.82,-3.48,.25);
const original=pose(23.62).slice();
assert.ok(original.every(v=>Number.isFinite(v)&&Math.abs(v)<.25));
assert.ok(pose(24.31).every((v,i)=>Math.abs(v-original[i])>1e-5));
assert.deepEqual(pose(23.62),original); // Frozen and reopened views share phase.
assert.deepEqual(mooredHull(open,0,-7.82,-3.48,.25)(.1).map(Math.abs),new Float32Array(3));
""")

    def test_island_breach_and_reentry(self):
        self.run_js(r"""
const {podAt}=await import('./qml/components/engine/RelationCloudLagoon.js');
for(let i=0;i<2;i++){
    const time=4.8+i*1.03,apex=podAt([],time,i);
    assert.ok(apex[1]>.8);
    const dt=apex[7];
    const up=podAt([],time-dt,i),down=podAt([],time+dt,i);
    assert.ok(Math.abs(up[1])<1e-6&&Math.abs(down[1])<1e-6);
    assert.ok(up[4]>.3&&down[4]<-.3&&up[0]<down[0]);
    assert.ok(podAt([],time+dt+.35,i)[1]<-.28);
    assert.deepEqual(podAt([],time,i),apex);
    let prev=podAt([],0,i);
    for(let j=1;j<=1200;j++){
        const row=podAt([],j/60,i);
        assert.ok(row.every(Number.isFinite));
        assert.ok(Math.hypot(row[0]-prev[0],row[1]-prev[1],row[2]-prev[2])<.13);
        prev=row;
    }
}
""")

    @unittest.skipUnless(os.environ.get('GG_TEST_AQUARIUS')=='1', 'Optional pinned Aquarius installation')
    def test_island_relief_walk_flight_and_steering(self):
        self.run_js(r"""
const {openAquarius}=await import('./qml/components/engine/RelationCloudAquarius.js');
const {walkHeight,islandHeight,sceneNavigation,pier,cottages}=await import('./qml/components/engine/RelationCloudSceneCamera.js');
const {podAt}=await import('./qml/components/engine/RelationCloudLagoon.js');
const world=await openAquarius();
const handlers={};
globalThis.window={addEventListener(){}};
let frame;
globalThis.requestAnimationFrame=callback=>{frame=callback;return 1;};
globalThis.cancelAnimationFrame=()=>{frame=null;};
const nav=sceneNavigation({addEventListener:(name,fn)=>handlers[name]=fn},()=>null,()=>{});
function hold(key,n=6){
    nav.input('key',1,0,key);
    const now=performance.now();
    for(let i=1;i<=n;i++)frame(now+i*50);
    nav.input('key',0,0,key);
    frame(now+(n+1)*50);
}
for(let i=0;i<3;i++){
    const result=await world.resolve('@strand',items=>items[i]??items[0]);
    const camera=result.camera,g=camera.ground,sea=g[17];
    assert.ok(camera.island&&camera.program.length===96&&result.ports>0);
    assert.equal(result.image,undefined,'The live islands must not rasterize a second, generic landscape');
    for(const [x,z] of [[7,-12],[-13,-10],[-7,-24],[-15,12],[-25,-2]])
        assert.ok(islandHeight(g,x,z)>sea+.22);
    assert.equal(walkHeight(camera,-5,pier.z),sea+pier.height);
    for(let animal=0;animal<2;animal++)for(let tick=0;tick<540;tick++){
        const [px,py,pz]=podAt([],tick/60,animal);
        assert.ok(sea+py-islandHeight(g,px,pz)>.10);
    }
    for(const [cx,cz,r] of cottages){
        const centre=islandHeight(g,cx,cz);
        assert.ok(centre>sea);
        for(let j=0;j<16;j++){
            const a=j*Math.PI/8;
            assert.ok(Math.abs(islandHeight(g,cx+r*Math.cos(a),cz+r*Math.sin(a))-centre)<1e-5);
        }
    }
    assert.equal(walkHeight(camera,-5,2),sea);
    nav.set(camera);
    const {x,y,z}=camera.home;
    hold('w');
    assert.ok(nav.view.z<z-.65&&nav.view.prints[3]>.9);
    assert.ok(Math.abs(nav.view.y-walkHeight(camera,nav.view.x,nav.view.z)-1.52)<1e-5);
    hold('space');
    const high=nav.view.y;
    assert.ok(high>y+.8);
    hold('a');
    assert.ok(nav.view.x<x-.6&&Math.abs(nav.view.y-high)<1e-6);
    hold('control',13);
    assert.ok(nav.view.y<y-.6);
    nav.input('reset');
    nav.input('steer',1);
    nav.input('look',400,-200);
    hold('w');
    assert.ok(nav.view.x>x+.48&&nav.view.y>y+.16);
    hold('s');
    assert.ok(Math.hypot(nav.view.x-x,nav.view.z-z)<.003);
    nav.input('reset');
    nav.input('steer',-1);
    nav.input('look',400,-100);
    hold('w');
    assert.ok(Math.abs(nav.view.x-x)<.08&&nav.view.z<z-.65);
    nav.input('key',1,0,'space');
    handlers.blur();
    assert.equal(frame,null);
    nav.input('reset');
    assert.equal(nav.view.y,y);
    assert.ok(!nav.view.prints.some(Boolean));
    hold('space',44);
    hold('w',610);
    assert.ok(nav.view.z < -60 && nav.view.z >= -64);
    nav.input('reset');
}
""")

    @unittest.skipUnless(os.environ.get('GG_TEST_AQUARIUS')=='1', 'Optional pinned Aquarius installation')
    def test_pinned_crystal_sparsity_and_every_distinct_lesson_with_fixed_controls(self):
        self.run_js(r"""
const {openAquarius}=await import('./qml/components/engine/RelationCloudAquarius.js');
const X=await import('./qml/components/engine/RelationCloudContext.js');
const O=await import('./qml/components/engine/RelationCloudOmni.js');
const {info,bytes}=await openAquarius();
assert.deepEqual([info.release,info.files,info.operators,info.valid,info.paths,info.rows.length],[5,1298,419,253,256,676]);
const basePanel=O.causalKnowledgeDataset(O.initSession(),{context:32,examplesPerDomain:4,progressiveStage:0,validationPerDomain:4,anchorValidation:true});
for(const text of info.rows){
    const panel={...basePanel,train:basePanel.train.slice()};
    assert.ok(O.includeAquariusExample(panel,32,{text,tour:0}));
    assert.equal(panel.train.length,basePanel.train.length+1);
}
const pose={centers:new Float32Array(27),frames:new Float32Array(81)};
for(let i=0;i<9;i++)pose.frames.set([1,0,0,0,1,0,0,0,1],9*i);
const blocks=Array.from({length:9},(_,i)=>X.buildBlock(i,bytes,pose));
assert.ok(blocks.slice(6).every(b=>b.rows?.length>65536));
const size=blocks.reduce((n,b)=>n+b.stats.bytes+b.stats.indexBytes,bytes.length);
assert.ok(size<8*1024*1024);
// Values from the direct-page implementation with the same input and pose.
assert.deepEqual(X.projectAll(blocks,pose),{nonzero:18482615553,activeRows:139020,max:3360370726,mass:202669680893});
""")

    def test_sparse_and_direct_sphere_readout_match_matrix_products_after_rotation(self):
        self.run_js(r"""
const X=await import('./qml/components/engine/RelationCloudContext.js');
const F=await import('./qml/components/engine/RelationCloudFactorizedGeometry.js');
const frame=angle=>{
    const centers=new Float32Array(27),frames=new Float32Array(81);
    const c=Math.cos(angle),s=Math.sin(angle);
    for(let i=0;i<9;i++)frames.set([c,s,0,-s,c,0,0,0,1],9*i);
    return {centers,frames};
};
let seed=19;
const random=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return seed&255;};
const input=Uint8Array.from({length:160000},random);
let entries=0,slots=0;
const small=input.slice(0,2000);
for(let i=0;i<10;i++){
    const full=i===9,id=full?8:i,bytes=full?input:small;
    const b=X.buildBlock(id,bytes,frame(.25));
    assert.equal(b.rows===null,full);
    assert.equal(b.cols===null,full);
    const rotated=frame(.8),prefix=bytes.subarray(0,128);
    const r=X.openBlock(b,rotated),hit=r.query(prefix);r.close();
    assert.ok(hit.values[bytes[128]]>0);
    const expected=new Float64Array(256);
    for(let i=0;i<256;i++){
        const row=b.rows?b.rows.indexOf((b.rows[hit.first]&~255)+i):hit.first+i;
        if(row>=0)expected[i]=F.readTile(b.matrix,rotated,{row,column:hit.column,rows:1,columns:1})[0];
    }
    assert.deepEqual(hit.values,expected);
    if(!full){entries+=b.stats.entries;slots+=b.stats.slots;}
}
assert.equal(entries,150000000000000);assert.equal(slots,147000000);
const blocks=Array.from({length:9},(_,i)=>X.buildBlock(i,small.slice(0,12),frame(.25)));
const totals={nonzero:0,activeRows:0,max:0,mass:0};
for(let i=0;i<9;i+=3){
    const h=blocks[i].rows.length,output=new Float64Array(h);
    for(let j=0;j<3;j++){
        const b=blocks[i+j],columns=b.cols.length;
        const tile=F.readTile(b.matrix,frame(.8),{row:0,column:0,rows:h,columns});
        tile.forEach((v,k)=>{output[Math.floor(k/columns)]+=v;totals.nonzero+=Number(v>0);});
    }
    for(const n of output){totals.mass+=n;totals.activeRows+=Number(n>0);totals.max=Math.max(totals.max,n);}
}
assert.deepEqual(X.projectAll(blocks,frame(.8)),totals);
assert.throws(()=>X.buildBlock(0,new Uint8Array(1),frame(0)),/INPUT_INVALID/);
const logits=new Float64Array(258);logits[L.BOS]=30;logits[17]=10;
assert.equal(X.combine([],logits).token,17);
""")

    def test_rank_component_sweep_covers_both_factors_once_without_embedding_or_norm(self):
        self.run_js(r"""
for(const config of [{width:16,layers:4,ffn:190,factorRank:16},{width:16,layers:2,ffn:9,factorRank:13},
                     {width:8,layers:1,ffn:13,factorRank:1}]){
 const map=L.layout(config),seen=new Uint8Array(map.parameterCount),total=L.factorComponentCount(config);
 if(config.layers===4){assert.equal(total,448);assert.equal(map.factorParameterCount,47744);}
 for(let i=0;i<total;i++){
  const mask=L.batchParameterMask(config,{gradientMask:'factor-'+i});
  for(let j=0;j<mask.length;j++)if(mask[j])assert.equal(++seen[j],1);
 }
 for(const block of map.blocks)for(const part of Object.values(block))
  assert.ok(seen.subarray(part.offset,part.offset+part.length).every(n=>n===Number('rank' in part)));
 assert.equal(seen.reduce((a,b)=>a+b),map.factorParameterCount);
 for(const bad of ['factor-'+total,'factor--1','factor-01','factor-1.0','factor-1\n',false,null,{}])
  assert.throws(()=>L.batchParameterMask(config,{gradientMask:bad}),/GRADIENT_MASK_INVALID/);
}
assert.throws(()=>L.batchParameterMask({},{gradientMask:'factor-0'}),/GRADIENT_MASK_INVALID/);
""")

    def test_outer_product_change_count_matches_dense_products_and_cancellations(self):
        self.run_js(r"""
const pairs=[[0,0],[1,0],[0,1],[1,2],[-2,-4],[2,1],[-1,1],[32767,-32768],[-32768,32767],
 [32766,32767],[32765,32766],[2,-3],[-3,2],[5,5]];
for(let rows=1;rows<pairs.length;rows++){
 const a=Int16Array.from(pairs,x=>x[0]),b=Int16Array.from(pairs,x=>x[1]);
 let entries=0;for(let i=0;i<rows;i++)for(let j=rows;j<a.length;j++)entries+=Number(a[i]*a[j]!==b[i]*b[j]);
 assert.deepEqual(L.factorChanges(rows,a,b),{entries,coefficients:pairs.filter(([x,y])=>x!==y).length});
}
assert.deepEqual(L.factorChanges(2,Int16Array.of(1,2,6,8),Int16Array.of(2,4,3,4)),{coefficients:4,entries:0});
""")

    def test_shared_byte_features_and_analytic_gradients_match_finite_differences(self):
        self.run_js(r"""
const width=8,embedding=Int16Array.from({length:258*width},(_,i)=>(i*31%701)-350),
 adapter=Int16Array.from({length:2*width},(_,i)=>i*37-240),
 bytes=[Uint8Array.of(97),Uint8Array.of(195,165),Uint8Array.of(97,97),new Uint8Array()],
 legacy=Float64Array.of(.25,-.5,-.75,.125,.5,.75,-0,0),d=Float64Array.of(.7,-.2,.4,.9,-.6,.3,.2,-.8),
 expected=new Float64Array(legacy);
for(let t=0;t<bytes.length;t++)if(bytes[t].length)for(let axis=0;axis<2;axis++){
 let addition=0;
 for(let k=0;k<width;k++){
  let mean=0;for(const byte of bytes[t])mean+=embedding[byte*width+k]/1024;
  mean/=bytes[t].length;addition+=adapter[axis*width+k]/1024*mean;
 }expected[t*2+axis]+=addition;
}
const actual=L.sharedByteInputFeatures(width,embedding,adapter,bytes,legacy),g=L.sharedByteInputGradients(actual.cache,d);
assert.deepEqual(actual.features,expected);assert.ok(Object.is(actual.features[6],-0));
const loss=(e,b)=>L.sharedByteInputFeatures(width,e,b,bytes,legacy).features.reduce((sum,value,i)=>sum+value*d[i],0),
 epsilon=1/1024,check=(kind,index)=>{
 const plusE=embedding.slice(),minusE=embedding.slice(),plusB=adapter.slice(),minusB=adapter.slice();
 const plus=kind==='adapter'?plusB:plusE,minus=kind==='adapter'?minusB:minusE;plus[index]++;minus[index]--;
 const numeric=(loss(plusE,plusB)-loss(minusE,minusB))/(2*epsilon);
 assert.ok(Math.abs(g[kind][index]-numeric)<1e-10,kind+' finite difference '+index);
};
for(let i=0;i<adapter.length;i++)check('adapter',i);
const used=new Set(bytes.flatMap(row=>Array.from(row)));
for(const byte of used)for(let k=0;k<width;k++)check('embedding',byte*width+k);
for(let byte=0;byte<258;byte++)if(!used.has(byte))for(let k=0;k<width;k++)assert.equal(g.embedding[byte*width+k],0);
const repeated=L.sharedByteInputFeatures(width,embedding,adapter,[Uint8Array.of(97,97)],legacy.slice(0,2)),
 single=L.sharedByteInputFeatures(width,embedding,adapter,[Uint8Array.of(97)],legacy.slice(0,2));
assert.deepEqual(repeated.features,single.features);
assert.deepEqual(L.sharedByteInputGradients(repeated.cache,d.slice(0,2)),L.sharedByteInputGradients(single.cache,d.slice(0,2)));
""")

    def test_zero_shared_adapter_preserves_feature_bits_and_can_learn_a_shared_embedding_connection(self):
        self.run_js(r"""
const width=8,config={width,layers:1,heads:2,ffn:8,context:8},weights=L.initialize(config,42),
 embedding=weights.slice(0,258*width),adapter=new Int16Array(2*width),
 bytes=[Uint8Array.of(97),Uint8Array.of(98)],legacy=Float64Array.of(-0,.25,-.5,-0),
 d=Float64Array.of(1.2,-.5,-.2,.7),first=L.sharedByteInputFeatures(width,embedding,adapter,bytes,legacy),
 firstGradient=L.sharedByteInputGradients(first.cache,d);
assert.deepEqual(new Uint8Array(first.features.buffer),new Uint8Array(legacy.buffer));
assert.ok(firstGradient.adapter.some(value=>value!==0));assert.ok(firstGradient.embedding.every(value=>value===0));
const learned=Int16Array.from(adapter,(value,i)=>Math.round(value-.2*1024*firstGradient.adapter[i]));
assert.ok(learned.some(value=>value!==0));
const connected=L.sharedByteInputFeatures(width,embedding,learned,bytes,legacy),gradient=L.sharedByteInputGradients(connected.cache,d);
assert.ok(connected.features.some((value,i)=>value!==legacy[i]));assert.ok(gradient.embedding.some(value=>value!==0));
const updatedEmbedding=Int16Array.from(embedding,(value,i)=>Math.round(value-.2*1024*gradient.embedding[i])),updated=weights.slice();
assert.ok(updatedEmbedding.some((value,i)=>value!==embedding[i]));updated.set(updatedEmbedding,0);
const tokens=Uint16Array.of(L.BOS,97,98),before=L.forward(config,weights,tokens),after=L.forward(config,updated,tokens);
assert.ok(after.logits.some((value,i)=>value!==before.logits[i]),'primary feature derivative changes the same embedding used by decoder inference');
const decoderUpdated=embedding.slice();decoderUpdated[97*width]+=64;
const primaryAfter=L.sharedByteInputFeatures(width,decoderUpdated,learned,bytes,legacy);
assert.ok(primaryAfter.features.some((value,i)=>value!==connected.features[i]),'decoder embedding changes primary inference features');
const oneAxis=adapter.slice();oneAxis[width]=64;
const axisFeatures=L.sharedByteInputFeatures(width,embedding,oneAxis,bytes,legacy).features;
assert.ok(Object.is(axisFeatures[0],-0));assert.ok(Object.is(axisFeatures[2],legacy[2]));
""")

    def test_shared_byte_feature_cache_owns_inputs_and_returns_independent_gradients(self):
        self.run_js(r"""
const width=8,embedding=Int16Array.from({length:258*width},(_,i)=>i%73-36),
 adapter=Int16Array.from({length:2*width},(_,i)=>i*17-100),row=Uint8Array.of(97,195,165),
 bytes=[row,row],legacy=Float64Array.of(.2,-0,.3,.4),d=Float64Array.of(.5,-.7,.1,.2),
 original={embedding:embedding.slice(),adapter:adapter.slice(),row:row.slice(),legacy:legacy.slice(),d:d.slice()},
 first=L.sharedByteInputFeatures(width,embedding,adapter,bytes,legacy),expected=L.sharedByteInputGradients(first.cache,d);
assert.deepEqual(embedding,original.embedding);assert.deepEqual(adapter,original.adapter);
assert.deepEqual(row,original.row);assert.deepEqual(legacy,original.legacy);assert.deepEqual(d,original.d);
assert.notEqual(first.features.buffer,legacy.buffer);assert.ok(Object.isFrozen(first.cache));assert.deepEqual(Object.keys(first.cache),[]);
embedding.fill(0);adapter.fill(0);row.fill(0);legacy.fill(0);bytes.length=0;first.features.fill(NaN);
assert.deepEqual(L.sharedByteInputGradients(first.cache,d),expected);
const again=L.sharedByteInputGradients(first.cache,d);again.adapter.fill(NaN);again.embedding.fill(NaN);
assert.deepEqual(L.sharedByteInputGradients(first.cache,d),expected);
for(const cache of [null,undefined,{},Object.create(first.cache),structuredClone(first.cache)])
 assert.throws(()=>L.sharedByteInputGradients(cache,d),/SHARED_CACHE_INVALID/);
// Read-only overlapping input views are captured independently; none becomes
// a mutable alias of a returned feature or the operation's private cache.
const buffer=new ArrayBuffer(258*width*2),aliasedE=new Int16Array(buffer),aliasedB=new Int16Array(buffer,0,2*width);
aliasedE.fill(17);const saved=new Uint8Array(buffer).slice(),result=L.sharedByteInputFeatures(width,aliasedE,aliasedB,[Uint8Array.of(97)],Float64Array.of(0,0));
assert.deepEqual(new Uint8Array(buffer),saved);assert.notEqual(result.features.buffer,buffer);
const retained=L.sharedByteInputGradients(result.cache,Float64Array.of(1,1));aliasedE.fill(0);
assert.deepEqual(L.sharedByteInputGradients(result.cache,Float64Array.of(1,1)),retained);
""")

    def test_shared_byte_features_reject_invalid_shapes_nonfinite_values_and_shared_buffers(self):
        self.run_js(r"""
const width=8,e=new Int16Array(258*width),b=new Int16Array(2*width),bytes=[Uint8Array.of(97)],f=Float64Array.of(0,0),
 run=(w=width,embedding=e,adapter=b,tokens=bytes,features=f)=>L.sharedByteInputFeatures(w,embedding,adapter,tokens,features);
for(const value of [0,7,1025,NaN,'8'])assert.throws(()=>run(value),/SHARED_WIDTH_INVALID/);
for(const value of [new Float64Array(e.length),new Int16Array(e.length-1)])assert.throws(()=>run(width,value),/SHARED_EMBEDDING_INVALID/);
for(const value of [new Float64Array(b.length),new Int16Array(b.length-1)])assert.throws(()=>run(width,e,value),/SHARED_ADAPTER_INVALID/);
for(const value of [[],[Uint16Array.of(97)],[new Uint8Array(5)],Array.from({length:17},()=>Uint8Array.of(97))])
 assert.throws(()=>run(width,e,b,value),/SHARED_TOKENS_INVALID/);
for(const value of [new Float64Array(1),Float64Array.of(NaN,0),Float64Array.of(0,Infinity),new Int16Array(2)])
 assert.throws(()=>run(width,e,b,bytes,value),/SHARED_FEATURES_INVALID/);
const cache=run().cache;
for(const value of [new Float64Array(1),Float64Array.of(NaN,0),Float64Array.of(0,Infinity),new Int16Array(2)])
 assert.throws(()=>L.sharedByteInputGradients(cache,value),/SHARED_GRADIENT_INVALID/);
if(typeof SharedArrayBuffer==='function'){
 assert.throws(()=>run(width,new Int16Array(new SharedArrayBuffer(e.byteLength))),/SHARED_EMBEDDING_INVALID/);
 assert.throws(()=>run(width,e,new Int16Array(new SharedArrayBuffer(b.byteLength))),/SHARED_ADAPTER_INVALID/);
 assert.throws(()=>run(width,e,b,[new Uint8Array(new SharedArrayBuffer(1))]),/SHARED_TOKENS_INVALID/);
 assert.throws(()=>run(width,e,b,bytes,new Float64Array(new SharedArrayBuffer(f.byteLength))),/SHARED_FEATURES_INVALID/);
 assert.throws(()=>L.sharedByteInputGradients(cache,new Float64Array(new SharedArrayBuffer(f.byteLength))),/SHARED_GRADIENT_INVALID/);
}
e.fill(32767);b.fill(32767);const large=run().cache;
assert.throws(()=>L.sharedByteInputGradients(large,Float64Array.of(Number.MAX_VALUE,Number.MAX_VALUE)),/SHARED_GRADIENT_INVALID/);
const empty=L.sharedByteInputFeatures(width,e,b,[new Uint8Array()],Float64Array.of(-0,.25));
assert.ok(Object.is(empty.features[0],-0));assert.equal(empty.features[1],.25);
const emptyGradient=L.sharedByteInputGradients(empty.cache,Float64Array.of(1,1));
assert.ok(emptyGradient.adapter.every(value=>value===0));assert.ok(emptyGradient.embedding.every(value=>value===0));
""")

    def test_exact_parameter_layout_is_capacity_without_big_weight_allocation(self):
        self.run_js(r"""
const c=L.config(),m=L.layout(c);
assert.equal(m.parameterCount,6736);
const target=L.layout({width:1024,layers:12,heads:16,ffn:2496,context:256});
assert.equal(target.parameterCount,142633984);assert.ok(target.parameterCount<=144000000);
const parts=[m.embedding,...m.blocks.flatMap(block=>Object.values(block)),m.finalNorm];
let end=0;for(const part of parts){assert.equal(part.offset,end);end+=part.length;assert.equal(part.length,part.rows*part.columns);}
assert.equal(end,m.parameterCount);
assert.throws(()=>L.initialize({width:1024,layers:12,heads:16,ffn:2496,context:256}),/EXECUTION_PARAMETER_LIMIT/);
await assert.rejects(L.generateAsync({width:1024,layers:12,heads:16,ffn:2496,context:256},new Int16Array(0),''),/EXECUTION_PARAMETER_LIMIT/);
assert.throws(()=>L.config({width:1024,layers:24,heads:16,ffn:4096}),/PARAMETER_CAPACITY/);
assert.throws(()=>L.config({width:9,heads:1}),/HEAD_DIMENSION/);
assert.throws(()=>L.config({width:16,secretMode:true}),/CONFIG_INVALID/);
assert.deepEqual(L.initialize(c,42),L.initialize(c,42));assert.notDeepEqual(L.initialize(c,43),L.initialize(c,42));
""")

    def test_execution_capacity_reuses_actual_parameter_and_context_guards_without_allocating_operands(self):
        self.run_js(r"""
const c=L.config({width:16,layers:2,heads:2,ffn:76,context:32,factorRank:16}),initial={...c},
 expected=L.layout(c).parameterCount,Float=globalThis.Float64Array,Half=globalThis.Int16Array;
let allocations=0;
try{
 globalThis.Float64Array=new Proxy(Float,{construct(){allocations++;throw Error('UNEXPECTED_CAPACITY_OPERAND');}});
 globalThis.Int16Array=new Proxy(Half,{construct(){allocations++;throw Error('UNEXPECTED_CAPACITY_WEIGHTS');}});
 const plan=L.causalExecutionCapacity(c,c.context);
 assert.equal(plan.parameterCount,expected);assert.equal(plan.cachedScalars,44096);assert.equal(plan.sequenceLength,32);
 assert.equal(plan.maxExecutionParameters,2000000);assert.equal(plan.maxCachedScalars,8388608);
 assert.equal(L.causalExecutionCapacity(c).sequenceLength,1);
 for(const length of [0,33,-1,1.5,null,'2'])assert.throws(()=>L.causalExecutionCapacity(c,length),/SEQUENCE_LENGTH_INVALID/);
 assert.throws(()=>L.causalExecutionCapacity({width:512,layers:4,heads:8,ffn:512,context:32}),/EXECUTION_PARAMETER_LIMIT/);
 assert.throws(()=>L.causalExecutionCapacity({width:8,layers:24,heads:2,ffn:4095,context:256,factorRank:2},256),/EXECUTION_MEMORY_LIMIT/);
 assert.equal(allocations,0);
}finally{globalThis.Float64Array=Float;globalThis.Int16Array=Half;}
assert.deepEqual(c,initial);
""")

    def test_causal_mask_does_not_read_future_tokens_and_utf8_roundtrip(self):
        self.run_js(r"""
const c=L.config({width:8,layers:2,heads:2,ffn:8,context:8}),w=L.initialize(c,9),
 a=L.forward(c,w,Uint16Array.of(L.BOS,97,98,99)),b=L.forward(c,w,Uint16Array.of(L.BOS,97,102,105));
assert.deepEqual(a.logits.slice(0,2*258),b.logits.slice(0,2*258));
assert.notDeepEqual(a.logits.slice(2*258),b.logits.slice(2*258));
const prefix=L.forward(c,w,Uint16Array.of(L.BOS,97));assert.deepEqual(prefix.logits,a.logits.slice(0,2*258));
assert.equal(L.decode(L.encode('Åäö — svenska 日本語 🌱')),'Åäö — svenska 日本語 🌱');
assert.equal(L.decode(Uint16Array.of(L.BOS,104,101,106,L.EOS)),'hej');
""")

    def test_selected_output_is_the_exact_full_forward_slice_for_dense_and_factor_projections(self):
        self.run_js(r"""
for(const factorRank of [undefined,3]){
 const c=L.config({width:8,layers:2,heads:2,ffn:12,context:8,...(factorRank===undefined?{}:{factorRank})}),
  weights=L.initialize(c,51),tokens=Uint16Array.of(L.BOS,97,98,99,100,101),before=weights.slice(),originalTokens=tokens.slice(),
  full=await L.forwardAsync(c,weights,tokens);
 for(const [targetStart,targetCount] of [[0,6],[0,1],[5,1],[2,2],[1,3]]){
  const actual=await L.forwardSelectedAsync(c,weights,tokens,{targetStart,targetCount});
  assert.deepEqual(Object.keys(actual).sort(),['status','logits','positions','vocabulary'].sort());
  assert.equal(actual.status,'PASS');assert.equal(actual.positions,targetCount);assert.equal(actual.vocabulary,258);
  assert.ok(actual.logits instanceof Float64Array);assert.equal(actual.logits.length,targetCount*258);
  assert.equal(actual.logits.byteOffset,0);assert.equal(actual.logits.buffer.byteLength,actual.logits.byteLength);
  assert.deepEqual(actual.logits,full.logits.slice(targetStart*258,(targetStart+targetCount)*258));
 }
 const defaultRange=await L.forwardSelectedAsync(c,weights,tokens);assert.deepEqual(defaultRange,full);
 assert.deepEqual(weights,before);assert.deepEqual(tokens,originalTokens);
}
""")

    def test_selected_output_preserves_prefix_causality_and_consumes_the_full_geometric_output_read(self):
        self.run_js(r"""
const c=L.config({width:8,layers:2,heads:2,ffn:12,context:8,factorRank:2}),weights=L.initialize(c,17),
 tokens=Uint16Array.of(L.BOS,97,98,99,100),selection={targetStart:2,targetCount:1},
 baseline=await L.forwardSelectedAsync(c,weights,tokens,selection),prefix=tokens.slice(),future=tokens.slice();
prefix[1]=120;future[4]=121;
assert.notDeepEqual((await L.forwardSelectedAsync(c,weights,prefix,selection)).logits,baseline.logits,'earlier tokens remain available to causal attention');
assert.deepEqual((await L.forwardSelectedAsync(c,weights,future,selection)).logits,baseline.logits,'later tokens cannot affect a selected earlier position');
const makeBridge=()=>({events:[],*weights(fallback){return fallback.slice();},*transition(phase,mode,state){
 this.events.push({phase,mode,x:state.x?.length,logits:state.logits?.length});
 if(phase==='OUTPUT'&&mode==='enter')state.x[selection.targetStart*c.width]+=.5;
 yield;return state;
}}),compactBridge=makeBridge(),fullBridge=makeBridge(),
 compact=await L.forwardSelectedAsync(c,weights,tokens,{...selection,geometryBridge:compactBridge}),
 full=await L.forwardAsync(c,weights,tokens,{geometryBridge:fullBridge});
assert.notDeepEqual(compact.logits,baseline.logits,'the final projection consumes the geometric observation');
assert.deepEqual(compact.logits,full.logits.slice(2*258,3*258));
assert.deepEqual(compactBridge.events.map(v=>[v.phase,v.mode]),fullBridge.events.map(v=>[v.phase,v.mode]));
assert.equal(compactBridge.events.find(v=>v.phase==='OUTPUT'&&v.mode==='enter').x,tokens.length*c.width);
assert.equal(compactBridge.events.find(v=>v.phase==='OUTPUT'&&v.mode==='leave').logits,258);
assert.equal(fullBridge.events.find(v=>v.phase==='OUTPUT'&&v.mode==='leave').logits,tokens.length*258);
""")

    def test_selected_output_owns_inputs_and_validates_bounds_before_callbacks_with_safe_cancel_and_budget(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:8,context:8}),weights=L.initialize(c,8),
 tokens=Uint16Array.of(L.BOS,97,98,99),initial=weights.slice(),originalTokens=tokens.slice(),
 selection={targetStart:1,targetCount:2},expected=await L.forwardSelectedAsync(c,weights,tokens,selection);
let mutated=false;
const actual=await L.forwardSelectedAsync(c,weights,tokens,{...selection,shouldCancel:()=>{
 if(!mutated){mutated=true;weights.fill(0);tokens.fill(0);}return false;
}});
assert.ok(mutated);assert.deepEqual(actual,expected);weights.set(initial);tokens.set(originalTokens);
for(const invalid of [{targetStart:-1,targetCount:1},{targetStart:4,targetCount:1},{targetStart:1.5,targetCount:1},
 {targetStart:0,targetCount:0},{targetStart:3,targetCount:2},{targetStart:0,targetCount:NaN},{targetStart:0,targetCount:'1'},
 {targetStart:0,targetCount:1,extra:true}]){
 let callbacks=0;await assert.rejects(L.forwardSelectedAsync(c,weights,tokens,{...invalid,shouldCancel:()=>{callbacks++;return false;}}),
  /CAUSAL_(TARGET_RANGE|FORWARD_OPTIONS)_INVALID/);assert.equal(callbacks,0);
}
await assert.rejects(L.forwardSelectedAsync(c,weights,tokens,{...selection,shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
await assert.rejects(L.forwardSelectedAsync(c,weights,tokens,{...selection,shouldCancel:()=>{throw Error('SELECTED_CALLBACK_FAULT');}}),/SELECTED_CALLBACK_FAULT/);
let entered=false;
const cancellingBridge={*weights(fallback){return fallback;},*transition(phase,mode,state){
 if(phase==='OUTPUT'&&mode==='enter')entered=true;yield;return state;
}};
await assert.rejects(L.forwardSelectedAsync(c,weights,tokens,{...selection,geometryBridge:cancellingBridge,shouldCancel:()=>entered}),/GEOMETRIC_CANCELLED/);
assert.ok(entered);
const originalPerformance=globalThis.performance;let tick=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>++tick}});
try{assert.deepEqual(await L.forwardSelectedAsync(c,weights,tokens,{...selection,budgetMs:1}),
 {status:'BUDGET',logits:null,positions:2,vocabulary:258});}
finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:originalPerformance});}
assert.deepEqual(weights,initial);assert.deepEqual(tokens,originalTokens);
""")

    def test_selected_last_block_matches_full_custom_bridge_gradients_for_all_answer_positions(self):
        self.run_js(r"""
const fullBridge={*transition(phase,mode,state){yield;return state;},*weights(fallback){yield;return fallback;}};
for(const factorRank of [undefined,2])for(const layers of [1,2]){
 const c=L.config({width:8,layers,heads:2,ffn:13,context:16,...(factorRank===undefined?{}:{factorRank})}),weights=L.initialize(c,42),copy=weights.slice(),
  tokens=Uint16Array.of(L.BOS,64,108,58,195,165,61,195,164,33),count=tokens.length-1;
 for(const selection of [{targetStart:0,targetCount:1},{targetStart:1,targetCount:3},{targetStart:3,targetCount:2},
  {targetStart:count-2,targetCount:2},{targetStart:0,targetCount:count}]){
  const rows=[{group:'language',tokens,...selection}],ordinary=await L.gradientBatchAsync(c,weights,rows,{geometryBridge:fullBridge}),
   selected=await L.gradientBatchAsync(c,weights,rows);
  assert.deepEqual(selected,ordinary,'Retain every prefix K/V contribution and absolute RoPE position');
  assert.deepEqual(new Uint8Array(selected.gradients.buffer),new Uint8Array(ordinary.gradients.buffer),'Every derivative bit, including zero signs');
  const options={gradientStrategy:'domain-minnorm',learningRate:.25},fast=await L.trainBatchAsync(c,weights,rows,options),
   full=await L.trainBatchAsync(c,weights,rows,{...options,geometryBridge:fullBridge});
  assert.deepEqual(fast,full);assert.deepEqual(weights,copy);
 }
}
""")

    def test_only_matching_factory_bridge_closures_prune_tape_and_ignore_replaced_bind_methods(self):
        self.run_js(r"""
const {createRegisterBridge,isCoordinateRegisterBridge}=await import('./qml/components/engine/RelationCloudGeometricRegisters.js'),
 c=L.config({width:8,layers:2,heads:2,ffn:13,context:16,factorRank:3}),weights=L.initialize(c,42),
 tokens=Uint16Array.of(L.BOS,64,108,58,97,98,99,61,195,164),rows=[{group:'language',tokens,targetStart:7,targetCount:2}],
 scene=installation(128),pose=G.observeGeometry(scene.geometry,scene.time).pose,bridges=[];
function bridge(){
 const memory=Paged.createMemory({byteLength:16*1024*1024,fixedCloud:0}),writer=Paged.prepareMemory(memory,pose);
 try{Paged.write16Batch(writer,Uint32Array.from(weights,(_,i)=>2*i),Uint16Array.from(weights,v=>v&65535));}
 finally{Paged.releaseMemory(writer);}
 const value=createRegisterBridge({memory,pose,weightOffset:0,weightCount:weights.length,routeScratch:true});bridges.push(value);return value;
}
const a=bridge(),b=bridge(),pair=value=>isCoordinateRegisterBridge(value.transition,value.weights,value.beginScope,value.endScope);
try{
 assert.equal(pair(a),true);assert.equal(pair({...a}),true);
 assert.equal(pair({...a,weights:b.weights}),false);assert.equal(pair({...a,beginScope:b.beginScope,endScope:b.endScope}),false);
 assert.equal(pair({...a,transition:a.transition.bind(a)}),false);assert.equal(pair({...a,beginScope:undefined,endScope:undefined}),false);
 assert.equal(pair({transition(){},weights(){},beginScope(){},endScope(){},coordinateBridge:true}),false);
 let fullQueries=0;
 const wrapper={...b,coordinateBridge:true,coordinateWeights:true,*transition(phase,mode,state){
  if(phase==='BACKWARD'&&mode==='enter')fullQueries=state.cache.blocks.at(-1).att.q.length;
  return yield* b.transition(phase,mode,state);
 }};
 assert.equal(pair(wrapper),false);
 const pruned=await L.gradientBatchAsync(c,weights,rows,{geometryBridge:a}),
  full=await L.gradientBatchAsync(c,weights,rows,{geometryBridge:wrapper});
 assert.deepEqual(pruned,full);assert.equal(fullQueries,(tokens.length-1)*c.width,'Custom closure keeps its original full tape');
 assert.ok(a.stats().writtenCells<b.stats().writtenCells,'The actual geometric tape stores fewer cells');
 assert.ok(a.stats().observedScalars<b.stats().observedScalars);
 const mixed={transition:a.transition,weights:b.weights,beginScope:a.beginScope,endScope:a.endScope,coordinateBridge:true};
 assert.deepEqual(await L.gradientBatchAsync(c,weights,rows,{geometryBridge:mixed}),pruned,'A mixed factory tuple safely follows the full path');
 let substitutions=0;
 for(const name of ['transition','weights','beginScope','endScope'])a[name].bind=()=>{substitutions++;throw Error('REPLACED_BIND');};
 assert.deepEqual(await L.gradientBatchAsync(c,weights,rows,{geometryBridge:a}),pruned);
 assert.equal(substitutions,0,'Verified closures are invoked directly, not through caller-replaceable .bind');
}finally{
 for(const value of bridges){for(const name of ['transition','weights','beginScope','endScope'])delete value[name].bind;value.close();}
}
""")

    def test_full_analytic_gradients_match_finite_differences_in_every_transformer_part(self):
        self.run_js(r"""
const c=L.config({width:8,layers:2,heads:2,ffn:8,context:8}),map=L.layout(c),
 w=Float64Array.from(L.initialize(c,51),value=>value/1024),tokens=Uint16Array.of(L.BOS,97,98,99,97),
 actual=L.lossAndGradients(c,w,tokens),parts=[map.embedding,...map.blocks.flatMap(block=>Object.values(block)),map.finalNorm],
 indices=new Set([97*8,98*8+3,257*8+7]);
for(const p of parts){indices.add(p.offset);indices.add(p.offset+Math.floor(p.length/2));indices.add(p.offset+p.length-1);}
const before=w.slice(),eps=1e-5;let nonzero=0;
for(const index of indices){
 const plus=w.slice(),minus=w.slice();plus[index]+=eps;minus[index]-=eps;
 const numeric=(L.lossAndGradients(c,plus,tokens).loss-L.lossAndGradients(c,minus,tokens).loss)/(2*eps),analytic=actual.gradients[index];
 assert.ok(Math.abs(numeric-analytic)<2e-6+Math.abs(numeric)*2e-4,`gradient ${index}: ${numeric} vs ${analytic}`);
 if(Math.abs(analytic)>1e-7)nonzero++;
}
assert.ok(nonzero>indices.size*.75);assert.deepEqual(w,before);assert.ok(Number.isFinite(actual.gradNorm)&&actual.gradNorm>0);
""")

    def test_selected_training_head_matches_frozen_full_head_gradients_and_updates_bit_for_bit(self):
        self.run_js(FULL_HEAD_REFERENCE+r"""
const {kernel:retired}=await retiredFullHeadKernel(),tokens=Uint16Array.of(L.BOS,...L.encode('aåbcd'),L.EOS),rows=tokens.length-1;
for(const shape of [{width:8},{width:8,factorRank:2},{width:16,factorRank:16}]){
 const c=L.config({layers:2,heads:2,ffn:24,context:16,...shape}),map=L.layout(c);
 for(const adversarial of [false,true]){
  const weights=L.initialize(c,51);
  if(adversarial){
   for(let i=0;i<c.width;i++){weights[map.finalNorm.offset+i]=i%2?-1024:0;
    weights[map.embedding.offset+98*c.width+i]=weights[map.embedding.offset+97*c.width+i];}
  }
  const before=weights.slice(),observed=Float64Array.from(weights,v=>v/L.SCALE);
  if(adversarial)observed[map.finalNorm.offset]=-0;
  for(const selection of [{targetStart:0,targetCount:rows},{targetStart:2,targetCount:2},{targetStart:rows-1,targetCount:1},
   {targetStart:1,targetCount:rows-1}]){
   const actual=L.lossAndGradients(c,observed,tokens,selection),reference=retired.lossAndGradients(c,observed,tokens,selection);
   assert.equal(actual.loss,reference.loss);assert.equal(actual.gradNorm,reference.gradNorm);
   assert.deepEqual(new Uint8Array(actual.gradients.buffer),new Uint8Array(reference.gradients.buffer),'every gradient bit, including signed zeros');
   const options={...selection,learningRate:.25,clipNorm:1},updated=await L.trainStepAsync(c,weights,tokens,options),
    old=await retired.trainStepAsync(c,weights,tokens,options);
   assert.deepEqual(updated,old);assert.deepEqual(L.trainStep(c,weights,tokens,options),old);
  }
  assert.deepEqual(weights,before);
 }
}
""")

    def test_selected_training_head_preserves_utf8_six_group_metrics_and_macro_gradient_rounding(self):
        self.run_js(FULL_HEAD_REFERENCE+r"""
const {kernel:retired}=await retiredFullHeadKernel(),row=(group,input,target)=>({group,
 tokens:Uint16Array.of(L.BOS,...L.encode(input+target)),targetStart:L.encode(input).length,targetCount:L.encode(target).length}),
 examples=[row('language','hej ','å!'),row('arithmetic','1+1=','2'),row('logic','and(1,0)=','0'),
 row('geometry','tri=','3'),row('science','H2O=','vatten'),row('state','on=','off'),row('language','x','yz')];
for(const shape of [{width:8},{width:8,factorRank:2},{width:16,factorRank:16}]){
 const c=L.config({layers:2,heads:2,ffn:24,context:16,...shape}),weights=L.initialize(c,17),original=weights.slice(),
  derivative=await L.gradientBatchAsync(c,weights,examples),reference=await retired.gradientBatchAsync(c,weights,examples);
 for(const key of ['status','before','loss','gradNorm'])assert.deepEqual(derivative[key],reference[key],key);
 assert.deepEqual(new Uint8Array(derivative.gradients.buffer),new Uint8Array(reference.gradients.buffer));
 const options={learningRate:.25},actual=await L.trainBatchAsync(c,weights,examples,options),old=await retired.trainBatchAsync(c,weights,examples,options);
 assert.deepEqual(actual,old);assert.deepEqual(L.trainBatch(c,weights,examples,options),old);
 assert.equal(actual.before.groups.language.examples,2);assert.equal(Object.keys(actual.before.groups).length,6);
 assert.deepEqual(weights,original);
}
""")

    def test_real_quantized_training_reduces_loss_and_generates_learned_sequence(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:16,context:8}),tokens=Uint16Array.of(L.BOS,104,101,106,L.EOS),initial=L.initialize(c,42),before=initial.slice();
let w=initial,first,last;
for(let step=0;step<220;step++){
 const result=L.trainStep(c,w,tokens,{learningRate:.25,clipNorm:1});
 first??=result.loss;last=result.loss;assert.equal(result.status,'PASS');w=result.weights;
}
assert.ok(last<first*.15,`actual training loss ${first} -> ${last}`);assert.deepEqual(initial,before);assert.notDeepEqual(w,initial);
const generated=await L.generateAsync(c,w,'',{maxTokens:8,temperature:0});
assert.equal(generated.status,'PASS');assert.equal(generated.text,'hej');assert.equal(generated.tokens.at(-1),L.EOS);
const repeated=await L.generateAsync(c,w,'',{maxTokens:8,temperature:0});assert.deepEqual(repeated,generated);
console.log(JSON.stringify({scope:'tiny 8-wide one-block UTF8 byte decoder; same-sequence fitting only; no broad language or holdout quality claim',initialLoss:first,finalLoss:last,generated:generated.text,parameters:w.length}));
""")

    def test_async_and_sync_arithmetic_agree_and_source_is_owned_before_callbacks(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:8,context:8}),w=L.initialize(c,8),tokens=Uint16Array.of(L.BOS,97,98,L.EOS),
 original=w.slice(),originalTokens=tokens.slice(),expected=L.trainStep(c,w,tokens,{learningRate:.2}),
 asyncResult=await L.trainStepAsync(c,w,tokens,{learningRate:.2});
assert.deepEqual(asyncResult,expected);
const actual=await L.forwardAsync(c,w,tokens),reference=L.forward(c,w,tokens);assert.deepEqual(actual.logits,reference.logits);
let mutated=false;
const captured=await L.trainStepAsync(c,w,tokens,{learningRate:.2,shouldCancel:()=>{
 if(!mutated){mutated=true;w.fill(0);tokens.fill(0);}return false;
}});
assert.deepEqual(captured,expected);assert.notDeepEqual(w,original);assert.notDeepEqual(tokens,originalTokens);
""")

    def test_budget_cancel_invalid_input_and_faults_leave_source_unchanged(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:8,context:8}),w=L.initialize(c,8),before=w.slice(),tokens=Uint16Array.of(L.BOS,97,98,L.EOS);
await assert.rejects(L.trainStepAsync(c,w,tokens,{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
await assert.rejects(L.generateAsync(c,w,'a',{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
await assert.rejects(L.forwardAsync(c,w,tokens,{shouldCancel:()=>{throw new Error('CALLBACK_FAULT');}}),/CALLBACK_FAULT/);
const actualPerformance=globalThis.performance;let tick=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>++tick}});
try{
 const train=await L.trainStepAsync(c,w,tokens,{budgetMs:1});assert.equal(train.status,'BUDGET');assert.equal(train.weights,null);
 const forward=await L.forwardAsync(c,w,tokens,{budgetMs:1});assert.equal(forward.status,'BUDGET');assert.equal(forward.logits,null);
 const generated=await L.generateAsync(c,w,'a',{budgetMs:1});assert.equal(generated.status,'BUDGET');assert.equal(generated.generatedTokens,0);
}finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:actualPerformance});}
assert.deepEqual(w,before);
assert.throws(()=>L.forward(c,w,Uint16Array.of(258)),/TOKENS_INVALID/);
assert.throws(()=>L.forward(c,w,new Uint16Array(9)),/TOKENS_INVALID/);
assert.throws(()=>L.trainStep(c,w,tokens,{learningRate:0}),/LEARNING_RATE/);
assert.throws(()=>L.initialize({...c,width:3}),/WIDTH_INVALID/);
await assert.rejects(L.generateAsync(c,w,'a',{maxTokens:129}),/GENERATE_LENGTH/);
if(typeof SharedArrayBuffer==='function')assert.throws(()=>L.forward(c,new Int16Array(new SharedArrayBuffer(w.byteLength)),tokens),/WEIGHTS_INVALID/);
""")

    def test_numeric_work_admits_actual_timer_cancellation_before_publishing_update(self):
        self.run_js(r"""
const c=L.config({width:64,layers:2,heads:8,ffn:128,context:32}),weights=L.initialize(c,42),before=weights.slice(),
 tokens=Uint16Array.from({length:33},(_,i)=>i?97+(i%3):L.BOS);
let cancelled=false,turns=0;
const timer=setTimeout(()=>{cancelled=true;turns++;},0);
try{
 await assert.rejects(L.trainStepAsync(c,weights,tokens,{budgetMs:15000,shouldCancel:()=>cancelled}),/GEOMETRIC_CANCELLED/);
 assert.equal(turns,1);assert.deepEqual(weights,before);
}finally{clearTimeout(timer);}
""")

    def test_factorized_projection_loss_matches_independent_dense_expansion_and_both_factor_gradients(self):
        self.run_js(r"""
const c=L.config({width:8,layers:2,heads:2,ffn:12,context:8,factorRank:3}),map=L.layout(c),
 denseConfig=L.config({width:8,layers:2,heads:2,ffn:12,context:8}),denseMap=L.layout(denseConfig),
 w=Float64Array.from(L.initialize(c,51),value=>value/1024),tokens=Uint16Array.of(L.BOS,97,98,99,97),
 expanded=new Float64Array(denseMap.parameterCount),pairs=[[map.embedding,denseMap.embedding],[map.finalNorm,denseMap.finalNorm],
 ...map.blocks.flatMap((block,index)=>Object.keys(block).map(name=>[block[name],denseMap.blocks[index][name]]))];
// Test-only expansion is independent of the production implicit kernels.
for(const [part,dense] of pairs){
 if(!part.rank){expanded.set(w.subarray(part.offset,part.offset+part.length),dense.offset);continue;}
 for(let row=0;row<part.rows;row++)for(let column=0;column<part.columns;column++){
  let value=0;for(let k=0;k<part.rank;k++)value+=w[part.leftOffset+row*part.rank+k]*w[part.rightOffset+column*part.rank+k];
  expanded[dense.offset+row*part.columns+column]=value;
 }
}
const actual=L.lossAndGradients(c,w,tokens),reference=L.lossAndGradients(denseConfig,expanded,tokens);
assert.ok(Math.abs(actual.loss-reference.loss)<1e-13);
assert.equal(map.effectiveParameterCount,denseMap.parameterCount);assert.ok(map.parameterCount<map.effectiveParameterCount);
assert.equal(map.factorParameterCount,map.blocks.flatMap(block=>Object.values(block)).filter(part=>part.rank).reduce((sum,part)=>sum+part.length,0));
const indices=new Set([97*8,98*8+3]);
for(const part of [map.embedding,...map.blocks.flatMap(block=>Object.values(block)),map.finalNorm]){
 indices.add(part.offset);indices.add(part.offset+part.length-1);
 if(part.rank){indices.add(part.rightOffset);indices.add(part.leftOffset+part.rows*part.rank-1);indices.add(part.rightOffset+Math.floor(part.columns/2)*part.rank+1);}
}
const before=w.slice(),eps=1e-5;let nonzeroLeft=0,nonzeroRight=0;
for(const index of indices){
 const plus=w.slice(),minus=w.slice();plus[index]+=eps;minus[index]-=eps;
 const numeric=(L.lossAndGradients(c,plus,tokens).loss-L.lossAndGradients(c,minus,tokens).loss)/(2*eps),analytic=actual.gradients[index];
 assert.ok(Math.abs(numeric-analytic)<2e-6+Math.abs(numeric)*2e-4,`factor gradient ${index}: ${numeric} vs ${analytic}`);
}
for(const part of map.blocks.flatMap(block=>Object.values(block)).filter(part=>part.rank)){
 if(actual.gradients.subarray(part.leftOffset,part.rightOffset).some(value=>Math.abs(value)>1e-10))nonzeroLeft++;
 if(actual.gradients.subarray(part.rightOffset,part.offset+part.length).some(value=>Math.abs(value)>1e-10))nonzeroRight++;
}
assert.equal(nonzeroLeft,14);assert.equal(nonzeroRight,14);assert.deepEqual(w,before);
""")

    def test_full_rank_identity_factorization_preserves_learned_logits_and_owned_conversion(self):
        self.run_js(r"""
for(const shape of [{width:8,ffn:8},{width:8,ffn:12},{width:16,ffn:8},{width:16,ffn:33}]){
 const c=L.config({...shape,layers:2,heads:2,context:8}),tokens=Uint16Array.of(L.BOS,97,98,L.EOS);
 let weights=L.initialize(c,42);for(let n=0;n<3;n++)weights=L.trainStep(c,weights,tokens,{learningRate:.25}).weights;
 const before=weights.slice(),expected=L.factorize(c,weights),actual=await L.factorizeAsync(c,weights),map=L.layout(actual.config);
 assert.equal(actual.config.factorRank,c.width);assert.equal(actual.status,'PASS');assert.deepEqual(actual,expected);
 assert.equal(actual.beforeParameters,weights.length);assert.equal(actual.afterParameters,map.parameterCount);
 for(const ids of [Uint16Array.of(L.BOS),tokens,Uint16Array.of(0,255,13,48,97,L.EOS)])
  assert.deepEqual(L.forward(actual.config,actual.weights,ids).logits,L.forward(c,weights,ids).logits);
 assert.deepEqual(weights,before);
 let called=false;const options={shouldCancel:()=>{
  if(!called){called=true;weights.fill(0);c.width=1024;options.rank=1;}return false;
 }};
 const owned=await L.factorizeAsync(c,weights,options);assert.equal(called,true);assert.deepEqual(owned,expected);
}
const c=L.config(),weights=L.initialize(c,42),before=weights.slice();
assert.throws(()=>L.factorize(c,weights,{rank:2}),/FACTOR_EXACT_RANK_REQUIRED/);
assert.throws(()=>L.factorize({...c,factorRank:2},L.initialize({...c,factorRank:2})),/ALREADY_FACTORIZED/);
await assert.rejects(L.factorizeAsync(c,weights,{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
const actualPerformance=globalThis.performance;let tick=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>++tick}});
try{const result=await L.factorizeAsync(c,weights,{budgetMs:1});assert.equal(result.status,'BUDGET');assert.equal(result.weights,null);}
finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:actualPerformance});}
assert.deepEqual(weights,before);
for(const rank of [0,-1,1.5,17])assert.throws(()=>L.config({...c,factorRank:rank}),/FACTOR_RANK_INVALID/);
""")

    def test_factor_training_uses_both_factor_halves_and_async_owned_updates(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:16,context:8,factorRank:3}),map=L.layout(c),
 tokens=Uint16Array.of(L.BOS,104,101,106,L.EOS),initial=L.initialize(c,42),source=initial.slice(),
 first=L.trainStep(c,initial,tokens,{learningRate:.25}),asyncFirst=await L.trainStepAsync(c,initial,tokens,{learningRate:.25});
assert.deepEqual(first,asyncFirst);
const expected=L.trainStep(c,initial,tokens,{learningRate:.25});let called=false;
const owned=await L.trainStepAsync(c,initial,tokens,{learningRate:.25,shouldCancel:()=>{
 if(!called){called=true;initial.fill(0);tokens.fill(0);}return false;
}});assert.deepEqual(owned,expected);
const sequence=Uint16Array.of(L.BOS,104,101,106,L.EOS);let weights=source,last=first.loss;
for(let n=0;n<220;n++){const result=L.trainStep(c,weights,sequence,{learningRate:.25});weights=result.weights;last=result.loss;}
assert.ok(last<first.loss*.2,`factorized same-sequence training ${first.loss} -> ${last}`);
const parts=map.blocks.flatMap(block=>Object.values(block)).filter(part=>part.rank);
assert.ok(parts.some(part=>weights.subarray(part.leftOffset,part.rightOffset).some((value,i)=>value!==source[part.leftOffset+i])));
assert.ok(parts.some(part=>weights.subarray(part.rightOffset,part.offset+part.length).some((value,i)=>value!==source[part.rightOffset+i])));
const generated=await L.generateAsync(c,weights,'',{maxTokens:8});assert.equal(generated.text,'hej');assert.equal(generated.tokens.at(-1),L.EOS);
const copied=weights.slice();await assert.rejects(L.trainStepAsync(c,weights,sequence,{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);assert.deepEqual(weights,copied);
console.log(JSON.stringify({scope:'tiny rank3 one-block same-sequence fitting, not general knowledge',parameters:weights.length,effectiveParameters:map.effectiveParameterCount,initialLoss:first.loss,finalLoss:last}));
""")

    def test_factor_growth_keeps_existing_function_and_new_zero_output_factors_can_learn(self):
        self.run_js(r"""
for(const shape of [{width:8,ffn:12,factorRank:3},{width:16,ffn:8,factorRank:16}]){
 const c=L.config({...shape,layers:2,heads:2,context:8}),source=L.initialize(c,42),copy=source.slice(),ids=Uint16Array.of(L.BOS,104,101,106,L.EOS);
 for(const kind of ['ffn','layer']){
  const grown=L.grow(c,source,{kind,add:1,seed:77}),asyncGrown=await L.growAsync(c,source,{kind,add:1,seed:77}),map=L.layout(grown.config);
  assert.deepEqual(grown,asyncGrown);assert.deepEqual(source,copy);assert.equal(grown.config.factorRank,c.factorRank);
  for(const tokens of [Uint16Array.of(L.BOS),ids,Uint16Array.of(0,255,33,49,97,L.EOS)])
   assert.deepEqual(L.forward(c,source,tokens).logits,L.forward(grown.config,grown.weights,tokens).logits);
  const gradient=L.lossAndGradients(grown.config,Float64Array.from(grown.weights,value=>value/1024),ids),indices=[];
  if(kind==='layer')for(const name of ['o','down']){
   const part=map.blocks.at(-1)[name];for(let i=part.leftOffset;i<part.rightOffset;i++)indices.push(i);
  }else for(const block of map.blocks){const part=block.down;
   for(let k=0;k<part.rank;k++)indices.push(part.rightOffset+c.ffn*part.rank+k);
  }
  assert.ok(indices.some(index=>Math.abs(gradient.gradients[index])>1e-12));
  let weights=grown.weights;for(let n=0;n<20;n++)weights=L.trainStep(grown.config,weights,ids,{learningRate:.3}).weights;
  assert.ok(indices.some(index=>weights[index]!==grown.weights[index]),'added factor capacity receives a real quantized update');
 }
}
""")

    def test_ordered_gradient_shards_match_serial_macro_batch_for_dense_and_factor_models(self):
        self.run_js(r"""
for(const factorRank of [undefined,2]){
 const shardConfig=L.config({width:8,layers:2,heads:2,ffn:12,context:8,...(factorRank?{factorRank}:{})}),
  shardWeights=L.initialize(shardConfig,53),sourceCopy=shardWeights.slice(),
  batchGroups=['language','science','language','arithmetic','logic','geometry','state','replay'],
  batchRows=batchGroups.map((group,index)=>({group,tokens:Uint16Array.of(L.BOS,97+index,61,48+index,33,L.EOS),targetStart:2,targetCount:3})),
  settings={learningRate:.25,clipNorm:.35},serial=L.trainBatch(shardConfig,shardWeights,batchRows,settings),
  asynchronous=await L.trainBatchAsync(shardConfig,shardWeights,batchRows,settings),shards=[];let roundingDifferences=0;
 assert.deepEqual(asynchronous,serial);
 for(const row of batchRows){
  const derivative=await L.gradientBatchAsync(shardConfig,shardWeights,[row]),
   independent=L.lossAndGradients(shardConfig,Float64Array.from(shardWeights,value=>value/L.SCALE),row.tokens,
    {targetStart:row.targetStart,targetCount:row.targetCount});
  assert.deepEqual(Object.keys(derivative).sort(),['before','gradNorm','gradients','loss','status']);
  assert.equal(derivative.status,'PASS');assert.ok(derivative.gradients instanceof Float64Array);
  assert.deepEqual(derivative.gradients,independent.gradients);assert.equal(derivative.loss,independent.loss);
  assert.equal(derivative.gradNorm,independent.gradNorm);
  if(derivative.loss!==derivative.before.groups[row.group].loss)roundingDifferences++;
  shards.push({group:row.group,gradients:derivative.gradients,loss:derivative.loss,
   answerLoss:derivative.before.groups[row.group].loss,accuracy:derivative.before.groups[row.group].accuracy});
 }
 const reduced=await L.trainBatchFromGradientsAsync(shardConfig,shardWeights,batchRows,shards,settings);
 assert.ok(roundingDifferences>0,'the fixture exercises both distinct one-ulp loss rounding paths');
 assert.deepEqual(reduced,serial);assert.deepEqual(shardWeights,sourceCopy);
 assert.equal(reduced.before.groups.language.examples,2);assert.equal(reduced.before.groups.replay.examples,1);
 if(factorRank){
  const projections=L.layout(shardConfig).blocks.flatMap(block=>Object.values(block)).filter(part=>part.rank);
  assert.ok(projections.some(part=>reduced.weights.subarray(part.leftOffset,part.rightOffset).some((value,i)=>value!==sourceCopy[part.leftOffset+i])));
  assert.ok(projections.some(part=>reduced.weights.subarray(part.rightOffset,part.offset+part.length).some((value,i)=>value!==sourceCopy[part.rightOffset+i])));
 }
}
""")

    def test_shard_reducer_uses_geometric_accumulation_and_one_shared_clip(self):
        self.run_js(r"""
const shardConfig=L.config({width:8,layers:1,heads:2,ffn:8,context:8}),shardWeights=new Int16Array(L.layout(shardConfig).parameterCount),
 batchRows=['language','science'].map(group=>({group,tokens:Uint16Array.of(L.BOS,97,L.EOS),targetStart:1,targetCount:1})),
 positive=new Float64Array(shardWeights.length),negative=new Float64Array(shardWeights.length);
positive[0]=100;negative[0]=-98;negative[1]=2;
const shards=[{group:'language',gradients:positive,loss:2,answerLoss:2,accuracy:0},
 {group:'science',gradients:negative,loss:4,answerLoss:4,accuracy:1}],phases=[],weightObservation=Float64Array.from(shardWeights),
 bridge={*transition(phase,mode,state){phases.push([phase,mode]);yield;return state;},*weights(){yield;return weightObservation.slice();}},
 actual=await L.trainBatchFromGradientsAsync(shardConfig,shardWeights,batchRows,shards,{learningRate:.25,clipNorm:1,geometryBridge:bridge});
assert.equal(actual.gradNorm,Math.sqrt(2));assert.equal(actual.loss,3);assert.equal(actual.before.loss,3);
assert.equal(actual.before.accuracy,.5);assert.equal(actual.weights[0],Math.round(-.25/Math.sqrt(2)*L.SCALE));
assert.equal(actual.weights[1],actual.weights[0]);assert.ok(actual.weights.subarray(2).every(value=>value===0));
assert.deepEqual(phases,[['ACCUMULATE','leave'],['ACCUMULATE','enter'],['ACCUMULATE','leave'],
 ['ACCUMULATE','enter'],['ACCUMULATE','leave'],['ACCUMULATE','enter'],['UPDATE','enter'],['UPDATE','leave']]);
assert.ok(shardWeights.every(value=>value===0));assert.equal(positive[0],100);assert.equal(negative[0],-98);
// The reducer must consume a fresh geometric read, including the last
// ACCUMULATE read. Changing that observation changes the actual update.
let lastEnter=0;
const changedBridge={*transition(phase,mode,state){
 if(phase==='ACCUMULATE'&&mode==='enter'&&++lastEnter===3)state.gradients[0]=0;
 yield;return state;
},*weights(){return weightObservation.slice();}},
 changed=await L.trainBatchFromGradientsAsync(shardConfig,shardWeights,batchRows,shards,{learningRate:.25,clipNorm:1,geometryBridge:changedBridge});
assert.equal(changed.weights[0],0);assert.equal(changed.weights[1],-256);assert.notDeepEqual(changed.weights,actual.weights);
""")

    def test_shard_inputs_are_owned_before_callbacks_and_faults_never_update_source(self):
        self.run_js(r"""
const shardConfig=L.config({width:8,layers:1,heads:2,ffn:8,context:8,factorRank:3}),shardWeights=L.initialize(shardConfig,32),
 original=shardWeights.slice(),batchRows=['language','replay'].map((group,index)=>({group,
  tokens:Uint16Array.of(L.BOS,97+index,98,L.EOS),targetStart:1,targetCount:2})),shards=[];
for(const row of batchRows){const result=await L.gradientBatchAsync(shardConfig,shardWeights,[row]);
 shards.push({group:row.group,gradients:result.gradients,loss:result.loss,answerLoss:result.before.groups[row.group].loss,accuracy:result.before.groups[row.group].accuracy});}
const expected=await L.trainBatchFromGradientsAsync(shardConfig,shardWeights,batchRows,shards),
 gradientExpected=await L.gradientBatchAsync(shardConfig,shardWeights,batchRows),
 ownedGradientRows=batchRows.map(row=>({...row,tokens:row.tokens.slice()})),gradientWeights=shardWeights.slice();let gradientCalled=false;
const gradientOwned=await L.gradientBatchAsync(shardConfig,gradientWeights,ownedGradientRows,{shouldCancel:()=>{
 if(!gradientCalled){gradientCalled=true;gradientWeights.fill(0);for(const row of ownedGradientRows){row.tokens.fill(0);row.group='state';}}return false;
}});assert.equal(gradientCalled,true);assert.deepEqual(gradientOwned,gradientExpected);
let called=false;
const actual=await L.trainBatchFromGradientsAsync(shardConfig,shardWeights,batchRows,shards,{shouldCancel:()=>{
 if(!called){called=true;shardWeights.fill(0);shardConfig.width=1024;
  for(const row of batchRows){row.tokens.fill(0);row.group='state';row.targetCount=1;}
  for(const shard of shards){shard.gradients.fill(NaN);shard.loss=NaN;shard.answerLoss=NaN;shard.group='state';}
 }return false;
}});assert.equal(called,true);assert.deepEqual(actual,expected);
const freshConfig=L.config({width:8,layers:1,heads:2,ffn:8,context:8,factorRank:3}),freshRows=[{group:'language',tokens:Uint16Array.of(L.BOS,97,L.EOS),targetStart:1,targetCount:1}],
 freshGradient=await L.gradientBatchAsync(freshConfig,original,freshRows),freshShards=[{group:'language',gradients:freshGradient.gradients,
  loss:freshGradient.loss,answerLoss:freshGradient.before.groups.language.loss,accuracy:freshGradient.before.groups.language.accuracy}];
await assert.rejects(L.gradientBatchAsync(freshConfig,original,freshRows,{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
await assert.rejects(L.trainBatchFromGradientsAsync(freshConfig,original,freshRows,freshShards,{shouldCancel:()=>true}),/GEOMETRIC_CANCELLED/);
await assert.rejects(L.trainBatchFromGradientsAsync(freshConfig,original,freshRows,freshShards,{shouldCancel:()=>{throw new Error('SHARD_CALLBACK_FAULT');}}),/SHARD_CALLBACK_FAULT/);
const originalCopy=original.slice(),gradientCopy=freshGradient.gradients.slice(),actualPerformance=globalThis.performance;let tick=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>++tick}});
try{
 const derivative=await L.gradientBatchAsync(freshConfig,original,freshRows,{budgetMs:1});
 assert.deepEqual(derivative,{status:'BUDGET',gradients:null,before:null,loss:null,gradNorm:null});
 const trained=await L.trainBatchFromGradientsAsync(freshConfig,original,freshRows,freshShards,{budgetMs:1});
 assert.equal(trained.status,'BUDGET');assert.equal(trained.weights,null);assert.equal(trained.before,null);
}finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:actualPerformance});}
assert.deepEqual(original,originalCopy);assert.deepEqual(freshGradient.gradients,gradientCopy);
""")

    def test_real_register_scopes_keep_batch_outputs_exact_and_workspace_independent_of_row_count(self):
        self.run_js(r"""
const {createRegisterBridge}=await import('./qml/components/engine/RelationCloudGeometricRegisters.js'),
 c=L.config({width:8,layers:2,heads:2,ffn:10,context:8,factorRank:2}),weights=L.initialize(c,42),
 scene=installation(128),shared=G.observeGeometry(scene.geometry,scene.time).pose,
 rows=Array.from({length:24},(_,i)=>({group:['language','arithmetic','logic','geometry','science','state'][i%6],
  tokens:Uint16Array.of(L.BOS,97+i%3,61,48+i%4,33),targetStart:2,targetCount:2}));
async function trial(examples,gradientStrategy,scoped=true,shards=null){
 const memory=Paged.createMemory({byteLength:16*1024*1024,fixedCloud:0}),writer=Paged.prepareMemory(memory,shared);
 try{Paged.write16Batch(writer,Uint32Array.from(weights,(_,i)=>2*i),Uint16Array.from(weights,value=>value&65535));}
 finally{Paged.releaseMemory(writer);}
 const original=memory.pages,bits=original.map(page=>page.cells.slice()),real=createRegisterBridge({memory,pose:shared,
  weightOffset:0,weightCount:weights.length,routeScratch:true,maxCacheBytes:1024*1024}),
  geometryBridge=scoped?real:{transition:real.transition,weights:real.weights};
 try{
  const options={gradientStrategy,geometryBridge},result=shards
   ?await L.trainBatchFromGradientsAsync(c,weights,examples,shards,options)
   :await L.trainBatchAsync(c,weights,examples,options);
  return {result,stats:real.stats()};
 }finally{real.close();assert.equal(memory.pages,original);assert.deepEqual(memory.pages.map(page=>page.cells),bits);}
}
for(const strategy of ['mean','domain-minnorm']){
 const short=await trial(rows.slice(0,6),strategy),scoped=await trial(rows,strategy),unscoped=await trial(rows,strategy,false);
 assert.deepEqual(scoped.result,unscoped.result,'the entire numerical result must remain exact');
 assert.equal(scoped.stats.phaseCount,unscoped.stats.phaseCount);assert.equal(scoped.stats.scopeDepth,0);
 assert.equal(scoped.stats.reservedBytes,short.stats.reservedBytes,'24 rows need only the persistent domains and largest one-row arena');
 assert.ok(unscoped.stats.reservedBytes>scoped.stats.reservedBytes*2,'the retired reference retains every row tape');
 assert.ok(scoped.stats.peakRegisterBytes<unscoped.stats.peakRegisterBytes);
 const shards=[];for(const row of rows){const g=await L.gradientBatchAsync(c,weights,[row]);shards.push({group:row.group,
  gradients:g.gradients,loss:g.loss,answerLoss:g.before.groups[row.group].loss,accuracy:g.before.groups[row.group].accuracy});}
 const reduced=await trial(rows,strategy,true,shards);assert.deepEqual(reduced.result,scoped.result);
 assert.equal(reduced.stats.scopeDepth,0);assert.ok(reduced.stats.reservedBytes<=scoped.stats.reservedBytes);
}
""")

    def test_coordinate_weight_reader_provenance_matches_full_scan_for_real_balanced_core_job(self):
        self.run_js(r"""
const kernelURL=new URL('./qml/components/engine/RelationCloudCausalLanguage.js',import.meta.url),
 coreURL=new URL('./qml/components/engine/RelationCloudGeometricComputer.js',import.meta.url),
 asURL=value=>'data:text/javascript;base64,'+Buffer.from(value).toString('base64');
let oldKernel=await readFile(kernelURL,'utf8');
assert.equal(oldKernel.split('if(bridge.coordinateWeights)return observed;').length,2);
oldKernel=oldKernel.replace('if(bridge.coordinateWeights)return observed;','')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,kernelURL).href));
let oldCore=await readFile(coreURL,'utf8');
oldCore=oldCore.replace("import * as CausalLanguage from './RelationCloudCausalLanguage.js';",'import * as CausalLanguage from '+JSON.stringify(asURL(oldKernel))+';')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,coreURL).href));
const reference=await import(asURL(oldCore)),O=await import('./qml/components/engine/RelationCloudOmni.js'),
 source=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}),
  {width:16,layers:2,heads:2,ffn:42,context:32,factorRank:16})).model,
 original=structuredClone(source),knowledgeData=O.causalKnowledgeDataset(O.initSession(),{round:1,context:32,examplesPerDomain:4}),
 settings={gradientStrategy:'domain-minnorm',validationExamples:knowledgeData.validation},
 actual=await C.trainCausalKnowledgeAsync(source,knowledgeData.train,settings),expected=await reference.trainCausalKnowledgeAsync(source,knowledgeData.train,settings),
 {cpuMs:actualTime,...actualReceipt}=actual,{cpuMs:expectedTime,...expectedReceipt}=expected;
assert.equal(knowledgeData.train.length,24);assert.equal(knowledgeData.validation.length,12);
assert.equal(C.describe(source).language.parameterCount,13872);
assert.deepEqual(actualReceipt,expectedReceipt,'all model coordinates, weights, six-domain metrics and transitions remain exact');
assert.deepEqual(source,original);assert.equal(await C.assertCausalWorkDeltaAsync(source,actual.model),true);
""")

    def test_only_actual_coordinate_weight_closures_skip_duplicate_numeric_scan(self):
        self.run_js(r"""
const {createRegisterBridge,isCoordinateWeightsReader}=await import('./qml/components/engine/RelationCloudGeometricRegisters.js'),
 c=L.config({width:8,layers:1,heads:2,ffn:10,context:8}),weights=L.initialize(c,42),
 tokens=Uint16Array.of(L.BOS,97,61,49),scene=installation(128),shared=G.observeGeometry(scene.geometry,scene.time).pose;
function make(){const memory=Paged.createMemory({byteLength:16*1024*1024,fixedCloud:0}),writer=Paged.prepareMemory(memory,shared);
 try{Paged.write16Batch(writer,Uint32Array.from(weights,(_,i)=>2*i),Uint16Array.from(weights,value=>value&65535));}
 finally{Paged.releaseMemory(writer);}
 return createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:weights.length,routeScratch:true});}
for(const bad of [NaN,Infinity,-Infinity,33,-33])for(const kind of ['custom','wrapped','proxy','bound']){
 const real=make();
 try{
  const rawBad=function*(fallback){yield;const observed=new Float64Array(fallback.length);observed[0]=bad;return observed;},
   wrapped=function*(fallback){const observed=yield* real.weights(fallback);observed[0]=bad;return observed;},
   reader=kind==='custom'?rawBad:kind==='wrapped'?wrapped:kind==='proxy'?new Proxy(real.weights,{apply(){return wrapped(...arguments[2]);}}):rawBad.bind({}),
   bridge={transition:real.transition,weights:reader,coordinateWeights:true};
  assert.equal(isCoordinateWeightsReader(real.weights),true);
  assert.equal(isCoordinateWeightsReader(real.weights.bind(real)),false);
  assert.equal(isCoordinateWeightsReader(reader),false);
  await assert.rejects(L.forwardAsync(c,weights,tokens,{geometryBridge:bridge}),/CAUSAL_GEOMETRY_WEIGHTS_INVALID/);
 }finally{real.close();}
}
for(const malformed of [new Float32Array(weights.length),new Float64Array(weights.length-1)]){
 const bridge={*transition(phase,mode,state){return state;},*weights(){return malformed;},coordinateWeights:true};
 await assert.rejects(L.forwardAsync(c,weights,tokens,{geometryBridge:bridge}),/CAUSAL_GEOMETRY_WEIGHTS_INVALID/);
}
""")

    def test_actual_weight_reader_ignores_a_replaced_bind_property(self):
        self.run_js(r"""
const {createRegisterBridge,isCoordinateWeightsReader}=await import('./qml/components/engine/RelationCloudGeometricRegisters.js'),
 c=L.config({width:8,layers:1,heads:2,ffn:10,context:8}),weights=L.initialize(c,42),
 tokens=Uint16Array.of(L.BOS,97,61,49),scene=installation(128),shared=G.observeGeometry(scene.geometry,scene.time).pose,
 memory=Paged.createMemory({byteLength:16*1024*1024,fixedCloud:0}),writer=Paged.prepareMemory(memory,shared);
try{Paged.write16Batch(writer,Uint32Array.from(weights,(_,i)=>2*i),Uint16Array.from(weights,value=>value&65535));}
finally{Paged.releaseMemory(writer);}
const bridge=createRegisterBridge({memory,pose:shared,weightOffset:0,weightCount:weights.length,routeScratch:true});
let substituted=0;
try{
 const expected=await L.forwardAsync(c,weights,tokens,{geometryBridge:bridge});
 for(const bad of [NaN,33]){
  bridge.weights.bind=()=>{substituted++;return function*(fallback){const result=new Float64Array(fallback.length);result[0]=bad;return result;};};
  assert.equal(isCoordinateWeightsReader(bridge.weights),true);
  const actual=await L.forwardAsync(c,weights,tokens,{geometryBridge:bridge});
  assert.deepEqual(actual,expected,'captured actual closure must not be replaced through its own bind property');
 }
 assert.equal(substituted,0);
}finally{delete bridge.weights.bind;bridge.close();}
""")

    def test_row_scope_finally_runs_when_the_outer_async_guard_cancels(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:10,context:8}),weights=L.initialize(c,42),copy=weights.slice(),
 rows=[{group:'language',tokens:Uint16Array.of(L.BOS,97,61,49),targetStart:2,targetCount:1}];
for(const cleanupThrows of [false,true]){
 let active=false,ended=0;
 const bridge={*transition(phase,mode,state){yield;return state;},*weights(fallback){yield;return fallback;},
  beginScope(){active=true;return {};},endScope(){active=false;ended++;if(cleanupThrows)throw Error('CLEANUP_FAULT');}};
 await assert.rejects(L.trainBatchAsync(c,weights,rows,{geometryBridge:bridge,shouldCancel:()=>active}),/GEOMETRIC_CANCELLED/);
 assert.equal(active,false);assert.equal(ended,1,'an outer guard error closes the suspended row generator');
}
assert.deepEqual(weights,copy);
""")

    def test_domain_minimum_norm_uses_a_convex_training_direction_without_changing_macro_scores(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:8,context:4}),w=new Int16Array(L.layout(c).parameterCount),
 rows=['language','science','language'].map(group=>({group,tokens:Uint16Array.of(L.BOS,97,98),targetStart:1,targetCount:1})),
 g1=new Float64Array(w.length),g2=new Float64Array(w.length);g1[0]=1;g2[1]=2;
const shards=rows.map(row=>({group:row.group,gradients:row.group==='language'?g1:g2,loss:row.group==='language'?2:4,
 answerLoss:row.group==='language'?2:4,accuracy:row.group==='language'?0:1})),coefficients=[],
 bridge={*transition(phase,mode,state){if(phase==='BALANCE'&&mode==='leave')coefficients.push(state.coefficients.slice());yield;return state;},
 *weights(){yield;return Float64Array.from(w);}},settings={learningRate:.25,clipNorm:100},
 mean=await L.trainBatchFromGradientsAsync(c,w,rows,shards,settings),
 balanced=await L.trainBatchFromGradientsAsync(c,w,rows,shards,{...settings,gradientStrategy:'domain-minnorm',geometryBridge:bridge});
// For orthogonal [1,0] and [0,2], the minimum-norm point on their
// connecting segment is [.8,.4], independently of unequal row counts.
assert.equal(mean.weights[0],-128);assert.equal(mean.weights[1],-256);
assert.equal(balanced.weights[0],Math.round(-.25*.8*L.SCALE));
assert.equal(balanced.weights[1],Math.round(-.25*.4*L.SCALE));
assert.ok(Math.abs(balanced.gradNorm-Math.sqrt(.8))<1e-12);
assert.equal(coefficients.length,2);assert.ok(Math.abs(coefficients[1][0]-.8)<1e-12);
assert.ok(Math.abs(coefficients[1][1]-.2)<1e-12);
assert.ok(coefficients[1].every(value=>value>=0&&value<=1));assert.ok(Math.abs(coefficients[1].reduce((a,b)=>a+b,0)-1)<1e-12);
assert.equal(balanced.loss,mean.loss);assert.deepEqual(balanced.before,mean.before);
assert.equal(balanced.before.loss,3);assert.equal(balanced.before.groups.language.examples,2);
assert.ok(w.every(value=>value===0));assert.equal(g1[0],1);assert.equal(g2[1],2);
""")

    def test_masked_domain_balance_uses_the_permitted_training_subspace_before_the_gram_matrix(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:8,context:4}),map=L.layout(c),
 w=new Int16Array(map.parameterCount),mask=L.batchParameterMask(c,{gradientMask:'norm'}),
 active=[...mask.keys()].filter(i=>mask[i]),x=active[0],y=active[1],outside=mask.findIndex(value=>!value),
 rows=['language','science'].map(group=>({group,tokens:Uint16Array.of(L.BOS,97,98),targetStart:1,targetCount:1})),
 g1=new Float64Array(w.length),g2=new Float64Array(w.length);
g1[x]=1;g1[outside]=100;g2[x]=-1;g2[y]=1;
const shards=rows.map((row,i)=>({group:row.group,gradients:i?g2:g1,loss:i+2,answerLoss:i+2,accuracy:0}));
const observations=[],coefficients=[],bridge={
 *weights(){yield;return Float64Array.from(w);},
 *transition(phase,mode,state){
  if(phase==='DOMAIN'&&state.domainGradients)observations.push(state.domainGradients.map(a=>a.slice()));
  if(phase==='BALANCE'&&mode==='leave')coefficients.push(state.coefficients.slice());
  yield;return state;
 }},
 settings={learningRate:.25,clipNorm:100,gradientStrategy:'domain-minnorm'},
 projected=await L.trainBatchFromGradientsAsync(c,w,rows,shards,{...settings,gradientMask:'norm',geometryBridge:bridge}),
 unprojected=await L.trainBatchFromGradientsAsync(c,w,rows,shards,settings),
 mean=await L.trainBatchFromGradientsAsync(c,w,rows,shards,{learningRate:.25,clipNorm:100,gradientMask:'norm'});
// In the actual two-dimensional update subspace, the convex optimum is
// .6*[1,0]+.4*[-1,1]=[.2,.4]. The discarded large coordinate otherwise
// attracts the full-space optimum towards the second, conflicting domain.
const alpha=coefficients.at(-1),direction=[alpha[0]-alpha[1],alpha[1]];
assert.ok(Math.abs(alpha[0]-.6)<1e-12);assert.ok(Math.abs(alpha[1]-.4)<1e-12);
assert.ok(direction[0]>0);assert.ok(-direction[0]+direction[1]>0,
 'Both training-domain first-order dots must be positive in the cells actually updated');
assert.ok(unprojected.weights[x]>0,'The old full-space direction harms the first domain after a norm projection');
assert.equal(projected.weights[x],Math.round(-.25*.2*L.SCALE));
assert.equal(projected.weights[y],Math.round(-.25*.4*L.SCALE));
assert.equal(projected.weights[outside],0);assert.ok(Math.abs(projected.gradNorm-Math.sqrt(.2))<1e-12);
assert.equal(mean.weights[x],0);assert.equal(mean.weights[y],Math.round(-.25*.5*L.SCALE));
assert.deepEqual(projected.before,unprojected.before);assert.deepEqual(projected.before,mean.before);
assert.equal(observations[0][0][outside],0,'Initial DOMAIN allocation is zero');
assert.ok(observations.some(vectors=>vectors[0][outside]===100),'Original full domain means were observed');
assert.ok(observations.at(-1).every(vector=>vector.every((value,i)=>mask[i]||value===0)),
 'Projected means are committed through the existing geometric DOMAIN state');
assert.equal(g1[outside],100);assert.equal(g1[x],1);assert.equal(g2[x],-1);assert.ok(w.every(v=>v===0));
""")

    def test_domain_strategy_keeps_serial_async_and_shard_results_exact_and_owns_callbacks(self):
        self.run_js(r"""
for(const factorRank of [undefined,3]){
 const c=L.config({width:8,layers:1,heads:2,ffn:10,context:8,...(factorRank===undefined?{}:{factorRank})}),w=L.initialize(c,42),
  rows=['language','science','language','arithmetic','geometry','state','logic','replay'].map((group,index)=>({group,
   tokens:Uint16Array.of(L.BOS,97+index,61,48+index,33),targetStart:2,targetCount:2})),
  settings={learningRate:.1,gradientStrategy:'domain-minnorm'},expected=L.trainBatch(c,w,rows,settings),
  asynchronous=await L.trainBatchAsync(c,w,rows,settings),gradient=await L.gradientBatchAsync(c,w,rows,settings),shards=[];
 assert.deepEqual(asynchronous,expected);
 assert.deepEqual(L.trainBatch(c,w,rows),L.trainBatch(c,w,rows,{gradientStrategy:'mean'}));
 for(const row of rows){const g=await L.gradientBatchAsync(c,w,[row]);shards.push({group:row.group,gradients:g.gradients,
  loss:g.loss,answerLoss:g.before.groups[row.group].loss,accuracy:g.before.groups[row.group].accuracy});}
 assert.deepEqual(await L.trainBatchFromGradientsAsync(c,w,rows,shards,settings),expected);
 assert.equal(gradient.loss,expected.loss);assert.equal(gradient.gradNorm,expected.gradNorm);assert.deepEqual(gradient.before,expected.before);
 const ownedWeights=w.slice(),ownedRows=rows.map(row=>({...row,tokens:row.tokens.slice()})),
  ownedShards=shards.map(shard=>({...shard,gradients:shard.gradients.slice()}));let called=false;
 const ownedSettings={...settings,shouldCancel:()=>{
  if(!called){called=true;ownedWeights.fill(0);for(const row of ownedRows){row.tokens.fill(0);row.group='state';}
   for(const shard of ownedShards){shard.gradients.fill(NaN);shard.group='state';}ownedSettings.gradientStrategy='mean';}return false;
 }},captured=await L.trainBatchFromGradientsAsync(c,ownedWeights,ownedRows,ownedShards,ownedSettings);
 assert.ok(called);assert.deepEqual(captured,expected);
}
""")

    def test_domain_vectors_gram_and_final_coefficients_are_observed_before_the_update(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:8,context:4}),w=new Int16Array(L.layout(c).parameterCount),
 rows=['language','science'].map(group=>({group,tokens:Uint16Array.of(L.BOS,97,98),targetStart:1,targetCount:1})),
 gradients=rows.map(()=>new Float64Array(w.length));gradients[0][0]=1;gradients[1][1]=2;
const shards=rows.map((row,i)=>({group:row.group,gradients:gradients[i],loss:2,answerLoss:2,accuracy:0}));
async function trial(change){let enters=0;const bridge={*transition(phase,mode,state){
 if(phase==='BALANCE'&&mode==='enter')enters++;change(phase,mode,state,enters);yield;return state;
},*weights(){yield;return Float64Array.from(w);}};
 return L.trainBatchFromGradientsAsync(c,w,rows,shards,{learningRate:.25,clipNorm:100,gradientStrategy:'domain-minnorm',geometryBridge:bridge});}
const original=await trial(()=>{}),changedDomain=await trial((phase,mode,state)=>{
 if(phase==='DOMAIN'&&mode==='enter'&&state.domainGradients)state.domainGradients[0][0]=2;
}),changedGram=await trial((phase,mode,state,enters)=>{
 if(phase==='BALANCE'&&mode==='enter'&&enters===1){state.gram[0]=4;state.gram[3]=1;}
}),changedCoefficients=await trial((phase,mode,state,enters)=>{
 if(phase==='BALANCE'&&mode==='enter'&&enters===2){state.coefficients[0]=1;state.coefficients[1]=0;}
});
assert.notDeepEqual(changedDomain.weights,original.weights);
assert.equal(changedDomain.weights[0],-256);assert.equal(changedDomain.weights[1],-256);
assert.equal(changedGram.weights[0],Math.round(-.25*.2*L.SCALE));assert.equal(changedGram.weights[1],Math.round(-.25*1.6*L.SCALE));
assert.equal(changedCoefficients.weights[0],-256);assert.equal(changedCoefficients.weights[1],0);
await assert.rejects(trial((phase,mode,state,enters)=>{
 if(phase==='BALANCE'&&mode==='enter'&&enters===2){state.coefficients[0]=2;state.coefficients[1]=-1;}
}),/BATCH_BALANCE_INVALID/);
assert.ok(w.every(value=>value===0));assert.equal(gradients[0][0],1);assert.equal(gradients[1][1],2);
""")

    def test_domain_strategy_rejects_invalid_options_and_large_domain_state_before_observation(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:8,context:4}),w=L.initialize(c,42),copy=w.slice(),
 rows=[{group:'language',tokens:Uint16Array.of(L.BOS,97,98),targetStart:1,targetCount:1}];let callbacks=0;
for(const gradientStrategy of [null,'','other',0,false,{},()=>{}]){
 const settings={gradientStrategy,shouldCancel:()=>{callbacks++;return false;}};
 assert.throws(()=>L.trainBatch(c,w,rows,{gradientStrategy}),/BATCH_GRADIENT_STRATEGY_INVALID/);
 await assert.rejects(L.trainBatchAsync(c,w,rows,settings),/BATCH_GRADIENT_STRATEGY_INVALID/);
 await assert.rejects(L.gradientBatchAsync(c,w,rows,settings),/BATCH_GRADIENT_STRATEGY_INVALID/);
 await assert.rejects(L.trainBatchFromGradientsAsync(c,w,rows,[],settings),/BATCH_GRADIENT_STRATEGY_INVALID/);
}
assert.equal(callbacks,0);assert.throws(()=>L.trainStep(c,w,rows[0].tokens,{gradientStrategy:'domain-minnorm'}),/TRAIN_OPTIONS_INVALID/);
const large=L.config({width:128,layers:2,heads:8,ffn:256,context:2}),n=L.layout(large).parameterCount,
 largeRows=['language','science','arithmetic','logic','geometry','state'].map(group=>({group,tokens:Uint16Array.of(L.BOS,97),targetStart:0,targetCount:1})),
 unobserved=Object.create(Int16Array.prototype);
Object.defineProperty(unobserved,'buffer',{get(){throw new Error('WEIGHT_OBSERVED_TOO_EARLY');}});
assert.ok(n*6*8>16*1024*1024&&n<=L.MAX_EXECUTION_PARAMETERS);
await assert.rejects(L.trainBatchAsync(large,unobserved,largeRows,{gradientStrategy:'domain-minnorm',shouldCancel:()=>{callbacks++;return false;}}),/DOMAIN_BYTE_LIMIT/);
assert.equal(callbacks,0);
let inBalance=false;
const bridge={*transition(phase,mode,state){if(phase==='BALANCE'&&mode==='enter')inBalance=true;yield;return state;},
 *weights(fallback){return fallback;}};
await assert.rejects(L.trainBatchAsync(c,w,rows,{gradientStrategy:'domain-minnorm',geometryBridge:bridge,shouldCancel:()=>inBalance}),/GEOMETRIC_CANCELLED/);
const performanceBefore=globalThis.performance;let tick=0;
Object.defineProperty(globalThis,'performance',{configurable:true,value:{now:()=>++tick}});
try{const result=await L.gradientBatchAsync(c,w,rows,{gradientStrategy:'domain-minnorm',budgetMs:1});
 assert.deepEqual(result,{status:'BUDGET',gradients:null,before:null,loss:null,gradNorm:null});
}finally{Object.defineProperty(globalThis,'performance',{configurable:true,value:performanceBefore});}
assert.deepEqual(w,copy);
""")

    def test_readonly_parameter_masks_match_real_batch_updates_and_return_independent_buffers(self):
        self.run_js(r"""
for(const factorRank of [undefined,2])for(const kind of ['all','norm','ffn','layer']){
 const growth=kind==='ffn'||kind==='layer',base=Object.freeze({ffn:8,layers:1}),
  c=Object.freeze(L.config({width:8,layers:kind==='layer'?2:1,heads:2,ffn:kind==='ffn'?9:8,context:4,...(factorRank===undefined?{}:{factorRank})})),
  settings=Object.freeze({gradientMask:growth?'norm-growth':kind,...(growth?{growthBase:base}:{})}),original=JSON.stringify({c,settings}),
  count=L.layout(c).parameterCount,w=new Int16Array(count),copy=w.slice(),gradient=new Float64Array(count).fill(1),
  row={group:'language',tokens:Uint16Array.of(L.BOS,97,49),targetStart:1,targetCount:1},
  shard={group:'language',gradients:gradient,loss:2,answerLoss:2,accuracy:0},mask=L.batchParameterMask(c,settings),
  result=await L.trainBatchFromGradientsAsync(c,w,[row],[shard],{...settings,learningRate:.001,clipNorm:100});
 assert.equal(mask===null,kind==='all');
 if(mask){assert.ok(mask instanceof Uint8Array);assert.equal(mask.length,count);assert.ok(mask.every(value=>value===0||value===1));}
 for(let i=0;i<count;i++)assert.equal(result.weights[i],!mask||mask[i]?-1:0,'Planner and existing batch path must permit the same coefficient');
 assert.deepEqual(w,copy);assert.ok(gradient.every(value=>value===1));assert.equal(JSON.stringify({c,settings}),original);
 if(mask){const retained=mask.slice();mask.fill(7);const next=L.batchParameterMask(c,settings);
  assert.notEqual(next.buffer,mask.buffer);assert.deepEqual(next,retained);}
}
assert.equal(L.batchParameterMask(),null);
""")

    def test_parameter_mask_planning_rejects_malformed_options_and_unsupported_execution_before_allocation(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:10,context:4});
for(const options of [null,[],0,()=>{},{secret:true},{gradientMask:'bad'},{gradientMask:null},
 {gradientMask:'norm',growthBase:{ffn:9,layers:1}},{gradientMask:'norm-growth'},
 {gradientMask:'norm-growth',growthBase:{ffn:10,layers:1}},{gradientMask:'norm-growth',growthBase:{ffn:11,layers:1}},
 {gradientMask:'norm-growth',growthBase:{ffn:9,layers:1,secret:0}}])
 assert.throws(()=>L.batchParameterMask(c,options),/CAUSAL_BATCH_/);
assert.throws(()=>L.batchParameterMask({...c,unknown:1}),/CAUSAL_CONFIG_INVALID/);
const large=L.config({width:1024,layers:24,heads:16,ffn:4096,context:4,factorRank:16}),actual=globalThis.Uint8Array;let allocations=0;
try{
 globalThis.Uint8Array=new Proxy(actual,{construct(target,args){allocations++;return Reflect.construct(target,args);}});
 assert.throws(()=>L.batchParameterMask(large,{gradientMask:'norm'}),/CAUSAL_EXECUTION_PARAMETER_LIMIT/);
 assert.equal(allocations,0,'The same execution bound runs before allocating a native mask');
}finally{globalThis.Uint8Array=actual;}
""")

    def test_gradient_mask_follows_projected_training_balance_and_geometric_commit_before_clipping(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:8,context:4}),map=L.layout(c),w=new Int16Array(map.parameterCount),
 rows=['language','science'].map(group=>({group,tokens:Uint16Array.of(L.BOS,97,49),targetStart:1,targetCount:1})),
 first=new Float64Array(w.length),second=new Float64Array(w.length),at=map.finalNorm.offset;
first[0]=1;first[at]=2;second[1]=2;second[at]=1;
const shards=rows.map((row,i)=>({group:row.group,gradients:i?second:first,loss:2+i,answerLoss:2+i,accuracy:0})),
 settings={learningRate:.25,clipNorm:100,gradientStrategy:'domain-minnorm'},
 all=await L.trainBatchFromGradientsAsync(c,w,rows,shards,settings),
 masked=await L.trainBatchFromGradientsAsync(c,w,rows,shards,{...settings,gradientMask:'norm'});
// Full gradients [1,0,2] and [0,2,1] have equal squared norm5 and
// dot product2: their full-space minimum-norm combination is exactly1/2.
// The permitted one-dimensional subspace has gradients2 and1, so its
// actual constrained minimum-norm direction chooses norm-gradient1.
assert.equal(all.weights[0],-128);assert.equal(all.weights[1],-256);
assert.equal(masked.weights[at],-256);assert.equal(masked.gradNorm,1);
assert.deepEqual(masked.before,all.before);assert.equal(masked.loss,all.loss);
for(let i=0;i<w.length;i++)if(i!==at)assert.equal(masked.weights[i],0);
assert.deepEqual(await L.trainBatchFromGradientsAsync(c,w,rows,shards,{...settings,gradientMask:'all'}),all);
let committed=null,read=false,updated=false;
const bridge={*transition(phase,mode,state){
 if(phase==='ACCUMULATE'&&mode==='leave'&&state.gradients[at]===1&&state.gradients[0]===0&&state.gradients[1]===0)
  committed=state.gradients.slice();
 if(phase==='ACCUMULATE'&&mode==='enter'&&committed){read=true;state={gradients:committed.slice()};state.gradients[at]=3;}
 if(phase==='UPDATE'&&mode==='enter'){updated=true;assert.ok(read);assert.equal(state.gradients[at],3);}
 yield;return state;
},*weights(fallback){yield;return fallback;}};
const observed=await L.trainBatchFromGradientsAsync(c,w,rows,shards,{...settings,gradientMask:'norm',geometryBridge:bridge});
assert.ok(committed&&read&&updated);assert.equal(observed.gradNorm,3);assert.equal(observed.weights[at],-768);
const clipped=await L.trainBatchFromGradientsAsync(c,w,rows,shards,{...settings,gradientMask:'norm',clipNorm:.5});
assert.equal(clipped.weights[at],-128,'clip uses only the actual selected gradient norm');
assert.ok(w.every(value=>value===0));assert.equal(first[0],1);assert.equal(second[1],2);
""")

    def test_trained_feature_growth_and_mask_activate_actual_new_outputs_without_changing_other_weights(self):
        self.run_js(r"""
for(const factorRank of [undefined,2]){
 const c=L.config({width:8,layers:1,heads:2,ffn:8,context:8,...(factorRank===undefined?{}:{factorRank})}),
  tokens=Uint16Array.of(L.BOS,97,98,99),rows=['language','arithmetic','logic','geometry','science','state'].map((group,i)=>
   i%2?{group,tokens:Uint16Array.of(L.BOS,49,50),targetStart:1,targetCount:1}:{group,tokens,targetStart:1,targetCount:2});
 let w=L.initialize(c,42);w=L.trainBatch(c,w,rows,{learningRate:.1}).weights;
 const original=w.slice(),grown=L.grow(c,w,{kind:'ffn',add:1,seed:42,featureRow:0}),map=L.layout(grown.config),
  oldMap=L.layout(c),input=tokens.subarray(0,tokens.length-1);
 assert.deepEqual(L.forward(grown.config,grown.weights,input).logits,L.forward(c,w,input).logits);
 for(const name of ['gate','up']){
  const old=oldMap.blocks[0][name],part=map.blocks[0][name],columns=old.rank??old.columns;
  for(let k=0;k<columns;k++)assert.equal(grown.weights[(part.leftOffset??part.offset)+c.ffn*(part.rank??part.columns)+k],
   w[(old.leftOffset??old.offset)+k]);
 }
 const allowed=new Set(),include=part=>{for(let i=part.offset;i<part.offset+part.length;i++)allowed.add(i);};
 include(map.finalNorm);for(const block of map.blocks){include(block.attentionNorm);include(block.ffnNorm);}
 const down=map.blocks[0].down,newOutputs=[];
 if(down.rank!==undefined)for(let k=0;k<down.rank;k++)newOutputs.push(down.rightOffset+c.ffn*down.rank+k);
 else for(let row=0;row<down.rows;row++)newOutputs.push(down.offset+row*down.columns+c.ffn);
 for(const i of newOutputs){assert.equal(grown.weights[i],0);allowed.add(i);}
 const settings={learningRate:1,gradientStrategy:'domain-minnorm',gradientMask:'norm-growth',growthBase:{ffn:c.ffn,layers:c.layers}},
  result=L.trainBatch(grown.config,grown.weights,rows,settings),asynchronous=await L.trainBatchAsync(grown.config,grown.weights,rows,settings);
 assert.deepEqual(asynchronous,result);assert.ok(newOutputs.some(i=>result.weights[i]!==0),'new output coefficients actually learn');
 for(let i=0;i<grown.weights.length;i++)if(!allowed.has(i))assert.equal(result.weights[i],grown.weights[i]);
 assert.ok(map.parameterCount>oldMap.parameterCount);assert.deepEqual(w,original);
}
""")

    def test_gradient_mask_and_feature_growth_validate_and_own_options_before_callbacks(self):
        self.run_js(r"""
const c=L.config({width:8,layers:1,heads:2,ffn:10,context:8,factorRank:3}),w=L.initialize(c,42),
 rows=[{group:'language',tokens:Uint16Array.of(L.BOS,97,61,49),targetStart:2,targetCount:1}];let callbacks=0;
for(const gradientMask of [null,'','other',0,false,{},()=>{}])
 await assert.rejects(L.trainBatchAsync(c,w,rows,{gradientMask,shouldCancel:()=>{callbacks++;return false;}}),/GRADIENT_MASK_INVALID/);
for(const settings of [{gradientMask:'norm-growth'},{gradientMask:'norm',growthBase:{ffn:9,layers:1}},
 {gradientMask:'norm-growth',growthBase:{ffn:10,layers:1}},{gradientMask:'norm-growth',growthBase:{ffn:11,layers:1}},
 {gradientMask:'norm-growth',growthBase:{ffn:9,layers:0}},{gradientMask:'norm-growth',growthBase:{ffn:9,layers:1,secret:true}}])
 await assert.rejects(L.trainBatchAsync(c,w,rows,{...settings,shouldCancel:()=>{callbacks++;return false;}}),/GROWTH_BASE_INVALID/);
for(const featureRow of [-1,10,NaN,null,'0'])assert.throws(()=>L.grow(c,w,{featureRow}),/FEATURE_ROW_INVALID/);
assert.throws(()=>L.grow(c,w,{kind:'layer',featureRow:0}),/FEATURE_ROW_INVALID/);assert.equal(callbacks,0);
const grown=L.grow(c,w,{featureRow:0}),base={ffn:c.ffn,layers:c.layers},settings={gradientMask:'norm-growth',growthBase:base},
 expected=L.trainBatch(grown.config,grown.weights,rows,settings);let called=false;
const owned={...settings,shouldCancel:()=>{if(!called){called=true;base.ffn=999;owned.gradientMask='all';}return false;}},
 captured=await L.trainBatchAsync(grown.config,grown.weights,rows,owned);
assert.ok(called);assert.deepEqual(captured,expected);
const asyncSettings={featureRow:0,shouldCancel:()=>{asyncSettings.featureRow=9;return false;}},
 asyncGrowth=await L.growAsync(c,w,asyncSettings);
assert.deepEqual(asyncGrowth,grown);
""")

    def test_shard_reducer_rejects_order_shape_nonfinite_and_byte_budget_before_callbacks(self):
        self.run_js(r"""
const shardConfig=L.config({width:8,layers:1,heads:2,ffn:8,context:8}),shardWeights=L.initialize(shardConfig,42),sourceCopy=shardWeights.slice(),
 batchRows=['language','science'].map(group=>({group,tokens:Uint16Array.of(L.BOS,97,L.EOS),targetStart:1,targetCount:1})),
 baseShards=batchRows.map(row=>({group:row.group,gradients:new Float64Array(shardWeights.length),loss:1,answerLoss:1,accuracy:0}));
let callbacks=0;const settings={shouldCancel:()=>{callbacks++;return false;}},
 reject=async(shards,pattern)=>{await assert.rejects(L.trainBatchFromGradientsAsync(shardConfig,shardWeights,batchRows,shards,settings),pattern);assert.equal(callbacks,0);};
await reject(baseShards.slice(0,1),/SHARDS_INVALID/);await reject([...baseShards].reverse(),/SHARD_ORDER_INVALID/);
await reject([{...baseShards[0],extra:true},baseShards[1]],/SHARD_INVALID/);
await reject([{...baseShards[0],gradients:new Float32Array(shardWeights.length)},baseShards[1]],/SHARD_GRADIENTS_INVALID/);
await reject([{...baseShards[0],gradients:new Float64Array(shardWeights.length-1)},baseShards[1]],/SHARD_GRADIENTS_INVALID/);
for(const value of [NaN,Infinity,-Infinity]){
 const gradients=baseShards[0].gradients.slice();gradients[7]=value;
 await reject([{...baseShards[0],gradients},baseShards[1]],/NUMERICAL_NONFINITE/);
 await reject([{...baseShards[0],loss:value},baseShards[1]],/SHARD_SCORE_INVALID/);
 await reject([{...baseShards[0],answerLoss:value},baseShards[1]],/SHARD_SCORE_INVALID/);
}
for(const value of [-1,.5,2,NaN])await reject([{...baseShards[0],accuracy:value},baseShards[1]],/SHARD_SCORE_INVALID/);
if(typeof SharedArrayBuffer==='function')await reject([{...baseShards[0],gradients:new Float64Array(new SharedArrayBuffer(shardWeights.length*8))},baseShards[1]],/SHARD_GRADIENTS_INVALID/);
await assert.rejects(L.gradientBatchAsync(shardConfig,shardWeights,Array.from({length:33},()=>batchRows[0])),/BATCH_EXAMPLES_INVALID/);
// Reusing one input buffer still counts every row against the receipt budget:
// the reducer would otherwise allocate 32 owned copies of it.
const larger=L.config({width:64,layers:1,heads:8,ffn:256,context:2}),largerCount=L.layout(larger).parameterCount,
 largerWeights=new Int16Array(largerCount),largerGradient=new Float64Array(largerCount),
 largerRows=Array.from({length:32},()=>({group:'language',tokens:Uint16Array.of(L.BOS,97),targetStart:0,targetCount:1})),
 largerShards=largerRows.map(()=>({group:'language',gradients:largerGradient,loss:1,answerLoss:1,accuracy:0}));
assert.ok(largerGradient.byteLength*32>16*1024*1024);
await assert.rejects(L.trainBatchFromGradientsAsync(larger,largerWeights,largerRows,largerShards,settings),/SHARD_BYTE_LIMIT/);
assert.equal(callbacks,0);assert.deepEqual(shardWeights,sourceCopy);
""")


if __name__=='__main__':
    unittest.main()
