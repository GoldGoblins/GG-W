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

    def test_planet_fleets_relics_and_voluntary_affiliations(self):
        self.run_js(r"""
const {chronicle}=await import('./qml/components/engine/RelationCloudCities.js');
const {visit,localSite,remoteGround,siteOffset}=await import('./qml/components/engine/RelationCloudPlanet.js');
const {nearby}=await import('./qml/components/engine/RelationCloudEncounters.js');
const {harbours,fleets,harbour}=await import('./qml/components/engine/RelationCloudFleet.js');
const {legends,relic}=await import('./qml/components/engine/RelationCloudLegends.js');
const {model}=await import('./qml/components/engine/RelationCloudBiomeModels.js');
const {propose}=await import('./qml/components/engine/RelationCloudGuilds.js');
const {includeAquariusExample}=await import('./qml/components/engine/RelationCloudOmni.js');
const socialModel=await import('./qml/components/engine/RelationCloudCausalLanguage.js');
function interact(key){
    const v=visit(key);assert.ok(v,key);
    v.y=v.lift+remoteGround(v.frame[1]);
    const e=nearby(v,0,1.25,null);
    assert.ok(e,key);return e;
}
const targets=harbours.concat(legends);
for(const q of targets){
    assert.equal(interact(q.key).id,q.id??q.key,q.key);
    if(q.model)assert.equal(localSite(visit(q.key).frame[1]).name,q.site);
}
assert.equal(interact('jollyroger').id,harbour('pirater').id);
for(const kind of [...fleets.map(f=>'ship-'+f.id),'ship-chest','ship-treasure','kit-blackbeard','kit-tricorn','kit-kerchief',
        ...legends.map(e=>'legend-'+e.model)]){
    const mesh=model(kind);assert.ok(mesh.index.count>60,kind);
    for(const a of Object.values(mesh.attributes))assert.ok(a.array.every(Number.isFinite),kind);
    mesh.dispose();
}
const goal=relic('tidvatten'),to=siteOffset(goal.owner,goal.x,goal.z);
for(const key of ['janus','isis','athena','melqart']){
    const r=relic(key),e=r.owner.east.reduce((s,n,i)=>s+n*to[i],0),b=r.owner.south.reduce((s,n,i)=>s+n*to[i],0);
    assert.ok(Math.cos(Math.atan2(e,b)-r.angle)>.999999,key);
}
const story=chronicle(),crew=story.fleet,t=story.tales;
for(const key of ['skattkammarön','pirater','pirater','tempelriddare','skattkammarön'])crew.meet(interact(key).id);
assert.equal(crew.items().length,2);assert.ok(!crew.opened());
crew.meet(interact('morgan').id);crew.meet(interact('skattkammarön').id);crew.meet(interact('skattkammarön').id);
assert.ok(crew.opened());assert.equal(crew.items().length,4);
t.hear('tidvatten');assert.deepEqual(t.items(),[]);
for(const r of legends)t.hear(r.key);
assert.equal(t.items().length,3);assert.equal(story.items().length,7);
assert.equal(story.next(),'nürnberg');
const s=story.society;
assert.ok(s.info().list.every(r=>!r.score&&!r.member));
assert.equal(s.action('take',100),false);
const stale=s.offer();
assert.ok(s.action('take',0));assert.equal(s.action('take',1),false);
assert.ok(!s.action('share',0));assert.ok(!s.action('back',0));
s.visit('england');assert.equal(s.target(),'morgan');
s.visit('morgan');s.visit('england');
assert.ok(!s.action('share',0));assert.ok(s.action('rival',0));assert.ok(!s.action('rival',0));
assert.equal(s.info().list[0].score,-1);assert.equal(s.info().list[1].score,2);
assert.match(s.visit('morgan'),/Vi minns/);
assert.ok(!s.advise(stale,new Float32Array(258)));
const offer=s.offer(),config=socialModel.config({context:32}),weights=socialModel.initialize(config);
const scores=await propose(offer,{config,weights});
assert.ok(scores&&scores.length===258);
assert.ok(s.advise(offer,scores));assert.ok(offer.eligible.includes(s.info().suggestion));
assert.equal(await propose(offer,{config,weights},()=>true),null);
const sample={tour:0,text:s.lesson(),guild:true},batch={train:[]};
assert.ok(includeAquariusExample(batch,32,sample));
assert.equal(batch.train[0].input,stale.input);
assert.ok(!includeAquariusExample({train:[]},32,{...sample,text:'lag 6361=9'}));
assert.ok(!s.lesson());
for(let i=0;i<6;i++)assert.ok(s.action('join',i));
assert.ok(s.info().list.every(r=>r.member));
for(let i=0;i<6;i++){
    while(s.info().list[i].job){
        assert.ok(s.action('take',i));
        for(let j=0;j<2;j++){
            const key=s.target(),e=interact(key);
            assert.equal(e.clue??(e.kind==='fleet'?harbours[e.id].key:e.id),key);
            assert.ok(s.visit(key));
        }
        assert.ok(s.action('share',i));
    }
}
assert.equal(s.offer(),null);assert.equal(s.journal().length,12);
const reputation=s.info().list.map(r=>r.score);
for(let i=0;i<6;i++)assert.ok(s.action('leave',i));
assert.deepEqual(s.info().list.map(r=>r.score),reputation);
assert.ok(s.info().list.every(r=>!r.member));
assert.deepEqual(chronicle().items(),[]);
""")

    def test_planet_profiled_animals_and_landmarks(self):
        self.run_js(r"""
const {model}=await import('./qml/components/engine/RelationCloudBiomeModels.js');
const {profileKinds}=await import('./qml/components/engine/RelationCloudWildlife.js');
for(const kind of [...profileKinds,'cathedral','woodcut','starslab','portal','bough','visitor','racer','citizen','merlin','broom','cow']){
    const m=model(kind);
    assert.ok(m.index.count>60,kind);
    for(const a of Object.values(m.attributes))assert.ok(a.array.every(Number.isFinite),kind);
    if(profileKinds.includes(kind))assert.ok(m.attributes.uv.array.some(x=>x<0),kind);
    m.dispose();
}
""")

    def test_planet_neighbours_equipment_and_local_chart(self):
        self.run_js(r"""
const {townsfolk,neighbourhood,tale,chronicle,costumes}=await import('./qml/components/engine/RelationCloudCities.js');
const {visit,settlements}=await import('./qml/components/engine/RelationCloudPlanet.js');
const {model}=await import('./qml/components/engine/RelationCloudBiomeModels.js');
const {equipment}=await import('./qml/components/engine/RelationCloudEquipment.js');
const {instruments}=await import('./qml/components/engine/RelationCloudAdventure.js');
assert.equal(new Set(costumes).size,24);assert.equal(equipment.length,24);
for(const [i,row] of equipment.entries()){
    const [x,y,a,b]=row.slice(5);
    assert.ok(x-a>=0&&x+a<=512&&y-b>=0&&y+b<=512);
    for(const kind of ['shield','craft','weapon']){
        const m=model('kit-'+kind+'-'+i);
        assert.ok(m.index.count>0);
        for(const [key,v] of Object.entries(m.attributes)){
            assert.ok(v.array.every(Number.isFinite),[i,kind,key].join(' '));
        }
        m.dispose();
    }
}
for(const s of settlements){
    const crowd=[];
    neighbourhood(s,0,15,12,null,p=>crowd.push(p));
    assert.ok(crowd.length>=15&&crowd.length<48);
    assert.equal(new Set(crowd.map(p=>p.id)).size,crowd.length);
    assert.ok(new Set(crowd.map(p=>p.dye)).size>=4);
    for(const p of crowd){
        assert.equal(p.dye,townsfolk(p.id,312,s).dye);
        assert.equal(p.outfit%24,costumes.indexOf(s.name));
        assert.deepEqual(townsfolk(p.id,12,s),p);
    }
    const p=townsfolk(1,8,s);
    const talk=tale(s,p.x+.23,p.z,8);
    assert.equal(talk.id,1);
    const pause=townsfolk(1,11,s,talk);
    assert.equal(pause.speed,0);assert.equal(pause.z,p.z);
    assert.equal(pause.yaw,0);
    assert.deepEqual(townsfolk(1,26,s,talk),townsfolk(1,26,s));
    assert.deepEqual(townsfolk(1,6,s,talk),townsfolk(1,6,s));
    const village=[];
    neighbourhood(s,491,260,11,null,q=>village.push(q));
    assert.ok(village.length>0&&village.every(q=>q.id>=100));
}
const site=settlements[0],story=chronicle();
const speak=id=>{
    const p=townsfolk(id,8,site);
    const e=tale(site,p.x,p.z,8);
    assert.equal(e.id,id);
    return story.meet(e);
};
assert.match(speak(5),/smeden/);
assert.match(speak(4),/vakt/);
assert.match(speak(1),/brickan/);
assert.match(speak(1),/Fri passage/);
assert.equal(story.items().length,1);
assert.match(story.journal(),/Nattpasset/);
const v={...visit('nürnberg'),yaw:0,actor:{}},packets=[];
await new Promise(ok=>{
    const hud=instruments(raw=>{
        const packet=JSON.parse(raw);
        packets.push(packet);
        if(packet.world)ok();
    },()=>v,()=>({island:true,ground:new Float32Array(20)}),story);
    hud.action('panel','m');
});
assert.equal(packets[0].pixels.length,63*63);
const dial=[];
instruments(raw=>dial.push(JSON.parse(raw)),()=>({...visit('torget'),yaw:0,actor:{}}),
    ()=>({island:true,ground:new Float32Array(20)}),story).paint(true);
assert.equal(dial[0].area,'Forum');
assert.ok(dial[0].pixels.includes('8')&&dial[0].pixels.includes('3'));
assert.ok(packets[0].pixels.includes('8'));
assert.equal(packets[1].gear.length,24);
assert.equal(packets[2].world.length,480*240);
assert.ok(packets[1].destinations.some(o=>o.id==='sommaräng'));
const shelf=[];
instruments(raw=>shelf.push(JSON.parse(raw)),()=>v,()=>({island:true,ground:new Float32Array(20)}),story).action('panel','l');
const guide=shelf.at(-1),labels=new Set();
assert.ok(JSON.stringify(guide).length<65536);
assert.equal(guide.fieldGuide.length,10);
for(const [title,rows] of guide.fieldGuide){
    assert.equal(rows.length,12,title);
    for(const [name,id,note] of rows){
        assert.ok(note&&visit(id)&&guide.destinations.some(d=>d.id===id),name);
        labels.add(name);
    }
}
assert.equal(labels.size,120);
""")

    def test_planet_walk_ride_and_thirteenth_bell(self):
        self.run_js(r"""
const {openAquarius}=await import('./qml/components/engine/RelationCloudAquarius.js');
const {sceneNavigation}=await import('./qml/components/engine/RelationCloudSceneCamera.js');
const {visit,localSite,remoteGround,settlements}=await import('./qml/components/engine/RelationCloudPlanet.js');
const {nearby}=await import('./qml/components/engine/RelationCloudEncounters.js');
const {chronicle,cityBlocks}=await import('./qml/components/engine/RelationCloudCities.js');
const {bodies,au,ly,relative,starFor}=await import('./qml/components/engine/RelationCloudCosmos.js');
const {camera}=await (await openAquarius()).resolve('@strand',items=>items[0]);
globalThis.window={addEventListener(){}};
let now=5000,frame;
Object.defineProperty(performance,'now',{value:()=>now});
globalThis.requestAnimationFrame=f=>{frame=f;return 1;};
globalThis.cancelAnimationFrame=()=>{frame=null;};
const nav=sceneNavigation({addEventListener(){}},()=>null,()=>{});
nav.set(camera);
const key=(name,v=1)=>nav.input('key',v,0,name);
const tap=name=>{key(name);key(name,0);};
function run(n){for(let i=0;i<n;i++){now+=40;const f=frame;frame=null;f?.(now);}}
// Same start, two inputs. The boat does not start on its own.
function take(board){
    assert.ok(nav.visit('båt'));
    const {x,z}=nav.view;
    if(board)tap('e');
    key('w');run(26);key('w',0);run(10);
    return [x,z,nav.view.actor.ride,nav.view.x,nav.view.z];
}
const first=take(true),second=take(false);
assert.deepEqual(first.slice(0,2),second.slice(0,2));
assert.equal(first[2],'boat');assert.equal(second[2],undefined);
assert.notDeepEqual(first.slice(-2),second.slice(-2));
assert.deepEqual(take(true),first);
assert.ok(nav.visit('barnen'));
const lights=nearby(nav.view,camera.ground[17],12);
assert.equal(lights.kind,'lanterns');
const {lanterns}=await import('./qml/components/engine/RelationCloudEncounters.js');
assert.deepEqual(lanterns(12,lights),lanterns(11,lights));
assert.ok(lanterns(17,lights).walking);
assert.ok(nav.visit('grottan'));
const {localXZ}=await import('./qml/components/engine/RelationCloudPlanet.js');
const [gx,gz]=localXZ(localSite(nav.view.frame[1]),nav.view.frame[1]),end=lanterns(31,lights);
assert.ok(!end.walking&&Math.hypot(gx-end.x,gz-end.z)<1.5);
const branch=chronicle();branch.followLights();branch.inspect('grottan');
assert.match(branch.journal(),/handavtryck/);assert.match(branch.journal(),/1\/5/);
assert.ok(nav.visit('torget'));tap('g');
assert.equal(nav.view.actor.merlin,true);
const base=nav.view.y;
for(const [name,value] of [['shield',true],['outfit',69],['tool',7],['tint',6]]){
    nav.input('gear',Number(value),0,name);assert.equal(nav.view.actor[name],value);
}
assert.equal(nav.view.actor.merlin,false);nav.input('gear',1,0,'merlin');
tap('space');run(10);assert.ok(nav.view.y>base+1);run(25);
assert.equal(nav.view.actor.jumps,0);assert.ok(Math.abs(nav.view.y-base)<1e-4);
tap('space');run(7);key('space');run(18);assert.equal(nav.view.actor.jumps,2);
run(9);key('space',0);assert.equal(nav.view.actor.flight,true);assert.ok(nav.view.actor.merlin);
tap('space');run(3);tap('space');run(70);assert.equal(nav.view.actor.flight,false);assert.equal(nav.view.actor.jumps,0);
for(const [place,toggle,ride] of [['passet','p','racer'],['båt','e','boat']]){
    assert.ok(nav.visit(place));tap(toggle);assert.equal(nav.view.actor.ride,ride);
    const {x,z}=nav.view;key('w');run(26);key('w',0);run(50);
    assert.ok(Math.hypot(nav.view.x-x,nav.view.z-z)>.65,ride+' moved');
    tap(toggle);assert.equal(nav.view.actor.ride,null);
}
// Leave the old 68 m patch from the actual berth, then keep sailing.
assert.ok(nav.visit('båt'));tap('e');key('w');run(900);key('w',0);
assert.ok(Math.hypot(nav.view.x,nav.view.z)>155&&nav.view.actor.velocity>4);
key('shift');key('w');run(15000);key('w',0);key('shift',0);
assert.ok(Math.hypot(nav.view.x,nav.view.z)>5300&&nav.view.actor.velocity>8);
assert.equal(nav.view.actor.ride,'boat');
assert.ok(nav.visit('sommaräng'));tap('p');key('space');key('w');
run(60);const cruise=nav.view.actor.velocity;
assert.ok(cruise>40&&cruise<59);
key('d');key('shift');run(24);
assert.ok(nav.view.actor.velocity>cruise+30&&nav.view.actor.boost);
assert.ok(nav.view.yaw>0&&nav.view.actor.bank>0&&nav.view.actor.climb>0);
assert.equal(nav.view.actor.trim,0,'racer lift keeps the chosen aim');
for(const k of ['shift','space','d','w'])key(k,0);
for(const body of ['solen','månen','jorden']){
    assert.ok(nav.visit(body));tap('g');assert.ok(nav.view.space&&nav.view.actor?.flight,body);
    const pilot=nav.view.actor,d=pilot.distance;
    nav.input('steer',1);nav.input('look',83,-17);nav.input('steer',0);
    assert.equal(pilot.yaw,nav.view.yaw);assert.equal(pilot.trim,nav.view.pitch);
    const bearing=pilot.yaw;
    nav.input('steer',-1);nav.input('look',-60,5);
    assert.notEqual(nav.view.yaw,bearing);assert.equal(pilot.yaw,bearing);
    nav.input('wheel',0,1);assert.ok(pilot.distance<d);nav.input('steer',0);
    key('d');run(2);key('d',0);
    assert.ok(Math.abs(pilot.yaw-nav.view.yaw-Math.PI/2)<1e-6);
    const trim=pilot.trim;
    key('space');run(2);key('space',0);assert.equal(pilot.trim,trim,'lift must preserve broom aim');
    tap('f');assert.equal(pilot.yaw,0);assert.equal(pilot.trim,0);
}
const {townPlan,planAt}=await import('./qml/components/engine/RelationCloudCities.js');
for(const s of settlements){
    assert.equal(localSite(visit(s.name).frame[1]),s);
    const plan=townPlan(s.city);
    assert.ok(s.name==='nördlingen'||plan.stops.length>=3);
    for(const [x,z] of plan.stops)assert.ok(planAt(plan,x,z)>150);
    assert.equal(planAt(plan,3200,0),0);
    assert.ok(Math.abs(remoteGround(s.up)-11)<.01);
    let houses=0;
    cityBlocks(s,0,0,k=>{if(k.startsWith('distant-'))houses++;});
    assert.ok(houses>700,s.name);
}
const journal=chronicle(),read=place=>{
    assert.ok(nav.visit(place),place);
    const clue=nearby(nav.view,camera.ground[17],5.95)?.clue;
    assert.equal(clue,place);
    return journal.inspect(clue);
};
read('grottan');read('nürnberg');read('kyrkan');read('kyrkan');
assert.match(journal.journal(),/3\/5/);
assert.ok(nav.visit('porten'));tap('e');assert.ok(nav.view.inside);
read('agartha');
// Walk 13.63 m back from the weavers to the exit ring.
key('s');run(145);key('s',0);tap('e');
assert.ok(!nav.view.inside,'leave the shell');
assert.ok(nav.visit('zeta'));
const star=bodies[nav.view.space.anchor];assert.equal(star.name,'zeta2');
assert.ok(Math.abs(Math.hypot(...star.p)/ly-39)<1);
const z1=bodies.find(o=>o.name==='zeta1'),sol=bodies[1];
const binary=Math.hypot(...relative(z1,{anchor:nav.view.space.anchor,delta:[0,0,0]}))/au;
const range=o=>Math.hypot(...o.p.map((x,i)=>x-sol.p[i]));
// The old 12 pc shell captured only the projected separation. Keep that
// check and check both distinct radii in the HYG snapshot as well.
const depth=(range(star)-range(z1))/au;
const projected=Math.sqrt(binary**2-depth**2);
assert.ok(projected>3600&&projected<3900);
assert.ok(binary>6200&&binary<6350);
assert.ok(nav.visit('nara'));assert.equal(starFor(bodies[nav.view.space.anchor]),star);
tap('e');assert.equal(nav.view.nara,true);
read('lyshamn');assert.match(read('kyrkan'),/Else/);
assert.match(journal.journal(),/tryckarens ställe/);
assert.doesNotMatch(chronicle().journal(),/tryckarens ställe/);
for(const key of ['passet','stup','glaciär','krater','vulkan','djungel','öar','ravin','savann'])
    assert.ok(Number.isFinite(remoteGround(visit(key).frame[1])));
""")

    def test_planet_motion_fits_only_measured_transitions_and_drives_hunters(self):
        self.run_js(r"""
const {motionLearner,motionSampler,tracks}=await import('./qml/components/engine/RelationCloudMotion.js');
const O=await import('./qml/components/engine/RelationCloudOmni.js');
const {flock}=await import('./qml/components/engine/RelationCloudFlock.js');
const sampler=motionSampler(),learner=motionLearner();
// Two independent decelerations with twelve predictions each. After
// one long decay the samples below the motion floor must not count.
for(let j=0;j<26;j++)sampler.observe(0,j*.2,1-Math.pow(.5,j),2,3);
assert.equal(sampler.flush()[11],6);
sampler.reset();
for(let s=0;s<2;s++)for(let j=0;j<14;j++)for(let i=0;i<tracks.length;i++)
    sampler.observe(i,s*3+j*.2,1-Math.pow(.5,j),2,3,s);
const evidence=sampler.flush();
assert.equal(sampler.flush(),undefined);
const reversed=evidence.slice();
reversed[6]=1000;
assert.ok(!learner.learn(reversed));
assert.equal(learner.stats.intervals,0);
const opposed=evidence.slice();
opposed.set([8,2,0,2,8],6);
assert.ok(learner.learn(opposed));
assert.equal(learner.memory[0],2); // control disagrees
assert.equal(learner.memory[1],1);
assert.ok(learner.learn(evidence));
assert.ok(learner.memory.every(n=>n===1));
const memory=learner.memory,session=O.withMotion(O.initSession(),memory);
const copy=O.cloneSession(session);
assert.notEqual(copy.motion,memory);
assert.deepEqual(JSON.parse(O.serializeSession(copy)),session);
for(const bad of [memory.slice(1),[true,...memory.slice(1)],memory.map(()=>5),memory.map(()=>1.2)])
    assert.throws(()=>O.cloneSession({...session,motion:bad}),/OMNI_MOTION/);
const full=O.initSession();
full.materials.push({kind:'text',value:'a'.repeat(4096)},{kind:'text',value:'b'});
full.materials[1].value+='c'.repeat(O.MAX_SESSION_BYTES-O.sessionBytes(full));
assert.equal(O.withMotion(full,memory),null);
assert.equal(O.sessionBytes(full),O.MAX_SESSION_BYTES);
const panel={train:[]},sample={text:learner.lesson(),tour:0,motion:true};
assert.ok(O.includeAquariusExample(panel,32,sample));
assert.deepEqual(panel.train,[{group:'replay',input:'@r:move 00=',target:'1'}]);
assert.ok(!O.includeAquariusExample(panel,32,sample));
assert.ok(!O.includeAquariusExample({train:[]},32,{...sample,text:'move 15=5'}));
const hunt=(policy,player)=>{
    const f=flock(11,1,737,{flat:true,speed:.24});
    for(let i=0;i<20;i++)f.advance(i/30,{policy},0,player);
    return f;
};
const control=hunt(),trained=hunt(memory);
const stopped=trained.pos.slice();
trained.advance(30,{frozen:true});trained.advance(5,{frozen:true});
assert.deepEqual(trained.pos,stopped);
assert.notDeepEqual(trained.pos.slice(-3),control.pos.slice(-3));
const eye={w:12,d:8,x:0,z:0,y:0,h:0,range:5.5};
assert.notDeepEqual(hunt(memory,eye).panic,trained.panic);
assert.deepEqual(hunt(memory,{...eye,visible:()=>false}).pos,trained.pos);
sampler.observe(0,100,0,0,0,'a');
sampler.observe(0,100.2,0,0,0,'a');
sampler.observe(0,100.4,190,20,20,'b');
assert.equal(sampler.flush(),undefined);
""")

    def test_planet_rewind_and_branch_across_schedules_and_contact_poses(self):
        result=self.run_js(r"""
const {guide,nearby,resident,shiftTick}=await import('./qml/components/engine/RelationCloudEncounters.js');
const {visit,localSite,remoteGround,siteOffset,localXZ}=await import('./qml/components/engine/RelationCloudPlanet.js');
const {podAt,gullAt,fishAt}=await import('./qml/components/engine/RelationCloudLagoon.js');
const {mooredHull,surfSize}=await import('./qml/components/engine/RelationCloudSurf.js');
const {reliefDepth}=await import('./qml/components/engine/RelationCloudIsland.js');
const bedBytes=new Uint8Array(2*768*768),lagoonDepth=(x,z)=>reliefDepth(bedBytes,0,x,z);
const swell=new Uint8Array(surfSize*surfSize*4).fill(128);
assert.equal(lagoonDepth(-72,-72),4);
for(const [x,z] of [[-72.001,0],[72,0],[0,72],[0,-72.001],[250,120],[-4764,-2543]]){
    assert.equal(lagoonDepth(x,z),3);
    const motion=mooredHull(swell,.05,x,z,-1.08,2.4,lagoonDepth);
    for(const seconds of [0,5.95,600])assert.ok(motion(seconds).every(Number.isFinite));
}
const {worldLighting}=await import('./qml/components/engine/RelationCloudWeather.js');
const lighting=worldLighting(),wind=lighting.uniforms.windTrack.value;
const anchor=visit('varg'),up=anchor.frame[1],site=localSite(up);
const view={...anchor,y:remoteGround(up)+.8};
const right=nearby(view,0,1.25,null),left={...right,side:-1};
assert.equal(right.kind,'forest');
assert.equal(nearby({...view,y:view.y+5},0,1.25,null),null);
assert.equal(nearby({...view,space:{}},0,1.25,null),null);
const town=visit('torget'),market=localSite(town.frame[1]);
for(let i=0;i<60;i++){
    const meeting=nearby({...town,y:remoteGround(town.frame[1])+town.lift},0,i,null);
    assert.equal(meeting?.kind,'roman');
}
const p=resident(0,5),pos=siteOffset(market,p.x,p.z);
const talk=nearby({frame:[null,pos],y:12.62},0,5,null);
assert.equal(talk.id,0);
assert.equal(resident(0,7,talk).activity,'pratar');
assert.equal(resident(0,7,talk).z,p.z);
assert.deepEqual(resident(0,12,talk),resident(0,6));
const later=nearby(view,0,12,talk);
assert.deepEqual(resident(0,12,later),resident(0,12,talk));
const boat=mooredHull(new Uint8Array(surfSize*surfSize*4).fill(128),.05,-6,-2,.25);
function sample(tick,command){
    const t=1.25+tick/60;
    const g=guide(t,command),h=resident(0,t,talk);
    lighting.update({x:0,y:0},'regn',0,false,t);
    return new Float64Array([g.x,g.z,g.yaw,g.gait,h.x,h.z,h.yaw,h.gait,
        ...podAt([],t,0),...fishAt([],t,0,()=>1),...gullAt([],t,0),...boat(t),...wind.toArray()]);
}
const original=sample(215,right);
assert.notDeepEqual(original,sample(215,left));
assert.deepEqual(original,sample(215,right));
assert.deepEqual(sample(841,left),sample(841,right));
for(let i=0;i<841;i++){
    const g=guide(1.25+i/60,left);
    assert.ok(remoteGround(siteOffset(site,g.x,g.z))>.4);
}
// Only this oracle records samples. Re-evaluate the entire path in reverse.
const path=Array.from({length:841},(_,i)=>new Uint8Array(sample(i,right).buffer));
for(let t=840;t>0;){
    t=shiftTick(t,-1);
    assert.deepEqual(new Uint8Array(sample(t,right).buffer),path[t]);
}
let tick=215;
for(let i=0;i<1000000;i++)tick=shiftTick(tick,1);
for(let i=0;i<1000000;i++)tick=shiftTick(tick,-1);
assert.deepEqual(new Uint8Array(sample(tick,right).buffer),new Uint8Array(original.buffer));
assert.equal(tick,215);
for(const x of [-216,.5,NaN,Number.MAX_SAFE_INTEGER])assert.throws(()=>shiftTick(215,x));
let sum=0;
const start=performance.now();
for(let i=0;i<100000;i++)sum+=guide(1.25+i%840/60,i%2?left:right).z;
assert.ok(sum>0);
console.log('ticks',tick,'bytes compared',original.byteLength,'100k evaluations ms',(performance.now()-start).toFixed(2));
""")
        print(result.strip())

    def test_planet_habitats_hunts_and_bands(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {places,visit,terrain,seaFloor,localSite,remoteGround}=await import('./qml/components/engine/RelationCloudPlanet.js');
const {tilesFor}=await import('./qml/components/engine/RelationCloudPlanetTerrain.js');
const {flock}=await import('./qml/components/engine/RelationCloudFlock.js');
const {outerWave}=await import('./qml/components/engine/RelationCloudSurf.js');
const {baitBall}=await import('./qml/components/engine/RelationCloudBaitBall.js');
assert.equal(new Set(places.map(p=>p.name)).size,15);
for(const p of places){
    const view=visit(p.name),u=view.frame[1],climate=[0,0,0,0];
    assert.equal(localSite(u),p);
    const h=terrain(p.up,climate);
    assert.ok(climate.every(a=>a>=0&&a<=1));
    assert.ok(p.kind==='fjord'?h<0:h>0);
    assert.ok(Math.abs(seaFloor(u)-terrain(u))<.32);
    const tiles=tilesFor(new T.Vector3(...u),view.lift);
    assert.ok(tiles.length<1100&&tiles.some(t=>t.mask));
    assert.ok(tiles.some(t=>t.step===1||view.lift>=34&&t.step===2));
}
assert.ok(outerWave(7,0,2,3)===0&&outerWave(20,21,2,0)===0);
assert.ok(Math.abs(outerWave(27,30,3,3)-outerWave(27,30,1,3))>.01);
const scene=new T.Scene(),tick={value:0};
const update= baitBall(scene,{clockS:tick});
update({position:new T.Vector3(16,0,32)});
assert.deepEqual(scene.children.map(c=>c.geometry.instanceCount),[20000,3]);
update({position:new T.Vector3(0,100,0)});
assert.ok(scene.children.every(c=>!c.visible));
const deep=new T.Scene(),v=visit('fjord');
const fish=baitBall(deep,{clockS:tick,seaLevel:{value:.2},chartOrigin:{value:new T.Vector3(...v.frame[1]).multiplyScalar(6371000)}},true);
fish({position:new T.Vector3(0,0,0)},v);
assert.deepEqual(deep.children.map(c=>c.geometry.instanceCount),[576,3]);
for(const mesh of deep.children)assert.ok(mesh.geometry.attributes.origin.array.every(Number.isFinite));
for(const flat of [false,true]){
    const f=flock(120,2,271,{flat,habitat:(x,z)=>x<.58});
    let alarm=false,idle=false,chase=false;
    for(let i=0;i<420;i++){
        f.advance(i/30);
        alarm||=f.panic.some(x=>x>.18);
        idle||=f.targets[0]<0&&i>10;
        chase||=f.targets[0]>=0;
        for(let j=0;j<f.pos.length;j+=3){
            assert.ok(f.pos[j]<.581&&Math.hypot(f.pos[j],f.pos[j+2])<=1.00001);
            assert.ok(Math.abs(f.pos[j+1])<.87);
            if(flat)assert.equal(f.pos[j+1],0);
        }
    }
    assert.ok(alarm&&idle&&chase);
    const same=f.pos.slice();f.advance(419/30);assert.deepEqual(f.pos,same);
}
""")

    def test_planet_image_volumes_and_rider_joints(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {pointFigure,poseFigure,castSprites}=await import('./qml/components/engine/RelationCloudSprite.js');
const {reconstruct,imageWorld}=await import('./qml/components/engine/RelationCloudRelief.js');
const width=64,image={data:new Uint8Array(24*width*width*4).fill(255),width};
const street=new T.Scene(),relief=imageWorld(street,{reliefMaps:{value:{image}}});
const cart=new T.Object3D(),lens=new T.PerspectiveCamera(60,1,.1,100);
cart.position.z=-4;relief.add(11,cart);lens.updateMatrixWorld();relief.update(lens,true);
const volume=street.getObjectByName('Image volume 11');
assert.ok(volume&&volume.visible&&volume.material.depthTest&&volume.material.depthWrite);
assert.ok(!volume.material.transparent&&volume.geometry.attributes.mu.count>0);
assert.ok(!volume.userData.sort);
const shape=reconstruct(16,image);
assert.ok(shape.length>0&&shape.length%14===0&&shape.every(Number.isFinite));
assert.ok(reconstruct(16,image,true).length>shape.length*2);
assert.deepEqual(new Set(shape.filter((_,k)=>k%14===8)),new Set([16,17,18,19]));
const g=pointFigure(image,72,.009),joints=Array.from({length:11},()=>new T.Matrix4());
assert.equal(g.index,null);
const {partInfo:attrib,binding}=g.attributes,links=new Set(),blended=new Set();
const layers=new Set(),hands=new Set();
assert.ok(binding.data.array.every(Number.isFinite));
for(let i=0;i<attrib.count;i++){
    const cloth=g.attributes.surface.getW(i);
    layers.add(cloth);
    if(cloth===8){
        const r=Math.hypot(binding.getZ(i)-.315,binding.getW(i)-1.341);
        assert.ok(r>=.0229&&r<.112);
        if(r<.025)hands.add(Math.sign(g.attributes.position.getZ(i)));
    }
    assert.ok(attrib.getW(i)>0&&attrib.getX(i)>=0&&attrib.getX(i)<=1);
    const w=binding.getY(i),bone=binding.getX(i);
    assert.ok(w>=0&&w<=1&&Number.isInteger(bone)&&bone>=0&&bone<11);
    if(w<1)links.add(attrib.getZ(i));
    if(w>0)links.add(bone);
    if(w>0&&w<1)blended.add(bone);
}
assert.equal(links.size,11);
assert.equal(hands.size,2);
for(const layer of [4,5,6,8,9,11])assert.ok(layers.has(layer),String(layer));
const hood=pointFigure(image,53,.009).attributes.surface;
assert.ok(Array.from({length:hood.count},(_,i)=>hood.getW(i)).includes(10));
for(const joint of [4,6,7,9])assert.ok(blended.has(joint));
poseFigure(joints,[0,0,-5],5,'broom');
const seat=joints.map(m=>m.toArray());
const point=(i,x,y,z)=>new T.Vector3(x,y,z).applyMatrix4(joints[i]);
for(const [leg,arm,s] of [[8,4,-1],[10,6,1]]){
    assert.ok(point(leg,.05,0,.134*s).distanceTo(new T.Vector3(.351,.43,.205*s))<.055);
    assert.ok(point(arm,0,.72,.26*s).distanceTo(new T.Vector3(.315,1.341,.248*s))<.05);
    assert.ok(point(arm,0,1.012,0).distanceTo(point(arm-1,0,1.012,0))<1e-6);
}
poseFigure(joints,[1.34,.9,1],11,'citizen');
assert.notDeepEqual(joints.map(m=>m.toArray()),seat);
poseFigure(joints,[0,0,-5],5,'broom');assert.deepEqual(joints.map(m=>m.toArray()),seat);
const scene=new T.Scene(),camera=new T.PerspectiveCamera(),uniforms={clockS:{value:0},portraits:[]},
    cast=castSprites(scene,uniforms),at=new T.Object3D();
cast.begin(camera,false);
assert.equal(cast.draw('merlin',at,[0,0,0]),false);
uniforms.portraits[9]={image};camera.position.z=12;
for(let i=0;i<2;i++)assert.equal(cast.draw('merlin',at,[0,0,0]),true);
const [a,b]=cast.root.children;
assert.ok(a.isPoints&&a.geometry===b.geometry&&a.material!==b.material);
cast.begin(camera,true);assert.ok(!a.visible&&!b.visible&&!cast.root.visible);
assert.ok(cast.draw('broom',at,[0,0,-5])&&a.visible&&!cast.root.visible);
camera.position.z=1.6;
const live=()=>{
    cast.begin(camera,false,true);
    assert.ok(cast.draw('merlin',at,[0,0,0]));
    return a.geometry;
};
const coarse=live();
let detail=coarse;
for(let frame=0;frame<500&&detail===coarse;frame++)detail=live();
assert.ok(detail.attributes.position.count>coarse.attributes.position.count*6);
assert.equal(detail,live());
const shadow={render(root){
    assert.equal(root,cast.root);
    assert.ok(a.geometry.attributes.position.count<coarse.attributes.position.count);
    throw new Error('test interrupted shadow pass');
}};
assert.throws(()=>cast.castShadows(shadow,new T.OrthographicCamera()),/interrupted shadow/);
assert.equal(a.geometry,detail);
cast.begin(camera,false);
assert.ok(cast.draw('broom',at,[0,0,-5]));
assert.equal(a.geometry,detail);
camera.position.z=3.3;
cast.begin(camera,true,true);
assert.ok(cast.draw('broom',at,[0,0,-5]));
assert.equal(a.geometry.attributes.position.count,g.attributes.position.count);
camera.position.z=1.6;
cast.begin(camera,true,true);
assert.ok(cast.draw('broom',at,[0,0,-5]));
assert.equal(a.geometry,detail);
""")

    def test_planet_resident_skins_and_surface_atlas(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {wardrobe,residentFace}=await import('./qml/components/engine/RelationCloudCitizen.js');
const {surfaceLayers}=await import('./qml/components/engine/RelationCloudFoliage.js');
const {castSprites}=await import('./qml/components/engine/RelationCloudSprite.js');
const {model}=await import('./qml/components/engine/RelationCloudBiomeModels.js');
const {readFileSync}=await import('node:fs');
for(const plate of ['Citizens','Swatches','WoodlandFauna']){
    const b=readFileSync('./qml/components/engine/RelationCloud'+plate+'.png');
    assert.equal(b.toString('ascii',1,4),'PNG');
    assert.equal(b.readUInt32BE(16),b.readUInt32BE(20));assert.ok(b.readUInt32BE(16)>=1024);
}
const n=6,size=n+8,area=4*n*n,src=new Uint8Array(4*(4*size)**2),plants=new Uint8Array(34*area).fill(107);
for(let k=0;k<16;k++)for(let y=0;y<n;y++){
    const p=4*((Math.floor(k/4)*size+4+y)*4*size+(k%4)*size+4);
    src.fill(k+1,p,p+4*n);
}
assert.equal(surfaceLayers(n,plants,null),plants);
const tex=surfaceLayers(n,plants,src);
assert.equal(tex.length,50*area);
assert.deepEqual(tex.slice(0,plants.length),plants);
for(let k=0;k<16;k++)assert.ok(tex.subarray((34+k)*area,(35+k)*area).every(c=>c===k+1));
const at=new T.Object3D(),lens=new T.PerspectiveCamera();
const u={clockS:{value:0},portraits:Array.from({length:15},()=>new T.Texture())};
const cast=castSprites(new T.Scene(),u),seen=new Set(),faces=new Set();
for(let id=0;id<72;id++){
    const {shape,measure,cuff}=wardrobe(id);
    assert.ok(cuff>=.73&&cuff<=1.21);
    assert.ok(measure[0]<measure[1]&&measure[2]>0&&measure[2]<.85);
    faces.add(measure[3]);
    lens.position.z=2;
    cast.begin(lens,false,true);
    assert.ok(cast.draw('citizen',at,[.32,.64,.82,id+144]));
    const [m]=cast.root.children;
    assert.ok(m.isMesh&&m.material.depthWrite&&m.visible);
    assert.equal(m.geometry,shape);
    assert.deepEqual(m.material.uniforms.measure.value.toArray(),[...measure.slice(0,3),residentFace(id,measure[3],2)]);
    assert.equal(m.material.uniforms.cuff.value,cuff);
    assert.equal(m.material.uniforms.portrait.value,u.portraits[id>>3]);
    assert.equal(m.material.uniforms.closeup.value,u.portraits[14]);
    if(seen.has(shape))continue;
    seen.add(shape);
    const {position,partInfo,binding}=shape.attributes;
    for(const a of Object.values(shape.attributes)){
        assert.equal(a.count,position.count);assert.ok(a.array.every(Number.isFinite));
    }
    const links=new Set();
    for(let i=0;i<position.count;i++){
        links.add(partInfo.getZ(i));links.add(binding.getX(i));
        assert.ok(binding.getY(i)>=0&&binding.getY(i)<=1);
    }
    assert.deepEqual(links,new Set(Array.from({length:11},(_,i)=>i)));
    assert.ok(shape.index.array.every(i=>i<position.count));
    assert.throws(()=>cast.castShadows({render(){
        assert.ok(m.geometry.index.count<shape.index.count);
        assert.equal(m.geometry.attributes.position,position);
        throw Error('depth check');
    }},new T.OrthographicCamera()),/depth check/);
    assert.equal(m.geometry,shape);
    lens.position.z=12;cast.begin(lens,false);
    assert.ok(cast.draw('citizen',at,[0,0,0,id]));
    assert.ok(m.geometry.index.count<shape.index.count);
}
assert.ok(seen.size>6&&seen.size<=24);
assert.equal(faces.size,17);
assert.equal(cast.root.children.length,1);
cast.begin(lens,false);assert.ok(!cast.root.children[0].visible);
for(const [kind,id] of [['wolf',4],['sheep',5],['hawk',6],['pig',0]]){
    const attrs=model(kind).attributes;
    assert.equal(attrs.botanical.count,attrs.position.count);
    assert.ok(attrs.botanical.array.includes(id));
    if(kind==='wolf'){
        for(let i=0;i<attrs.position.count;i++){
            if(attrs.motionType.getX(i)===15)assert.equal(attrs.botanical.getX(i),14);
            if(attrs.motionType.getX(i)===14)assert.equal(attrs.uv.getX(i),-2);
        }
    }
}
const structures={
    'block-hall-2':[20,21,24,27],'block-terrace-3':[20,21,24,27],'hall-dome':[20,21,24,27],
    hellas:[20,21,24,27],palace:[20,24,27,37],pyramid:[20,24,27,37],
    'legend-athena':[20,21,27],'legend-janus':[20,21,27],
    'legend-isis':[20,21,27],'legend-melqart':[20,21,27],sprigs:[]
};
for(const [name,materials] of Object.entries(structures)){
    const g=model(name),a=g.attributes;
    for(const p of Object.values(a))assert.ok(p.array.every(Number.isFinite));
    assert.ok(g.index.array.every(i=>i<a.position.count));
    for(const role of materials)assert.ok(a.motionType.array.includes(role),name+' missing material '+role);
}
""")

    def test_planet_astronomer_costume_and_mount(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {astronomerSkin,contactKey,eyelids}=await import('./qml/components/engine/RelationCloudAstronomer.js');
assert.equal(eyelids(0),0);
assert.equal(eyelids(2.435),1);
assert.equal(eyelids(7.22),1);
assert.equal(eyelids(2.435),1);
assert.equal(eyelids(-13.7+2.435),1);
assert.equal(eyelids(2.65),0);
const {castSprites}=await import('./qml/components/engine/RelationCloudSprite.js');
const {readFileSync}=await import('node:fs');
const bakedBytes=readFileSync('./qml/components/engine/RelationCloudStargazerContact.bin');
const bake=new Uint8Array(bakedBytes).buffer;
const g=astronomerSkin(bake),{position,partInfo,surface,binding,occlusion}=g.attributes;
assert.equal(bakedBytes.length,position.count+16);
assert.equal(bakedBytes.readUInt32LE(8),g.index.count);
const rest=astronomerSkin(),original=rest.attributes.occlusion.array;
assert.equal(bakedBytes.readUInt32LE(12),contactKey(rest));
// A two-millimetre edit keeps both counts but invalidates the old bake.
rest.attributes.position.array[0]+=.002;
const stale=bake.slice(0);
new DataView(stale).setUint32(12,contactKey(rest),true);
assert.deepEqual(astronomerSkin(stale).attributes.occlusion.array,original);
const corrupt=bake.slice(0);
new DataView(corrupt).setUint32(4,0,true);
assert.deepEqual(astronomerSkin(corrupt).attributes.occlusion.array,original);
assert.deepEqual(astronomerSkin(bake.slice(0,9)).attributes.occlusion.array,original);
assert.ok(occlusion.array.some((v,i)=>v < .75*original[i]));
assert.ok(occlusion.array.every((v,i)=>v > .57*original[i]&&v<=original[i]));
g.computeBoundingBox();
assert.ok(g.boundingBox.min.y>=-1e-4&&g.boundingBox.max.y>1.82&&g.boundingBox.max.y<1.98);
for(const a of Object.values(g.attributes)){
    assert.equal(a.count,position.count);assert.ok(a.array.every(Number.isFinite));
}
assert.ok(g.index.array.every(i=>i<position.count));
const nodes=new Set(),contact=new Set(),lids=new Set();
for(let i=0;i<position.count;i++){
    const n=Math.hypot(surface.getX(i),surface.getY(i),surface.getZ(i));
    assert.ok(Math.abs(n-1)<1e-4);
    nodes.add(partInfo.getZ(i));nodes.add(binding.getX(i));
    assert.ok(binding.getY(i)>=0&&binding.getY(i)<=1);
    if(surface.getW(i)===12){
        assert.equal(partInfo.getZ(i),2);
        const drop=position.getY(i)-binding.getW(i);
        assert.ok(drop>=0&&drop<.01);
        if(drop>.009)lids.add(Math.sign(position.getZ(i)));
    }
    if(surface.getW(i)===8){
        const r=Math.hypot(binding.getZ(i)-.315,binding.getW(i)-1.341);
        assert.ok(r>.0229&&r<.112);
        if(r<.025)contact.add(Math.sign(position.getZ(i)));
    }
}
assert.deepEqual(nodes,new Set(Array.from({length:11},(_,i)=>i)));
assert.equal(contact.size,2);
assert.equal(lids.size,2);
const scene=new T.Scene(),lens=new T.PerspectiveCamera(),at=new T.Object3D();
const u={clockS:{value:0},portraits:[],astronomer:g};
for(const i of [9,10,12,13])u.portraits[i]=new T.Texture();
const cast=castSprites(scene,u);
function draw(kind,stride,speed,wave,air){
    cast.begin(lens,air,true);
    assert.ok(cast.draw(kind,at,[stride,speed,wave,72]));
    const active=cast.root.children.filter(item=>item.visible);
    assert.equal(active.length,1);assert.equal(cast.root.visible,!air);
    const item=active[0];
    assert.ok(item.isMesh&&item.geometry===g&&item.material.depthWrite);
    assert.equal(item.material.uniforms.materials.value,u.portraits[13]);
    return item.material.uniforms.joints.value.map(m=>m.toArray());
}
const walk=draw('merlin',1.2,1,0,false),jump=draw('merlin',0,0,-.76,false);
const seated=draw('broom',0,0,-5,true);
assert.notDeepEqual(walk,jump);assert.notDeepEqual(jump,seated);
cast.castShadows({render(root){assert.equal(root.children[0].geometry,g);}},new T.OrthographicCamera());
lens.position.z=3.4;
cast.begin(lens,true,true);
assert.ok(cast.draw('broom',at,[0,0,-5,72]));
const far=cast.root.children[0].geometry;
assert.ok(far.index.count>0&&far.index.count<g.index.count*.55);
assert.equal(far.attributes.position,position);
assert.equal(far.attributes.occlusion,occlusion);
assert.ok(far.index.array.every(i=>i<position.count));
function atDistance(d){
    lens.position.z=d;
    cast.begin(lens,true,true);
    cast.draw('broom',at,[0,0,-5,72]);
    return cast.root.children[0].geometry;
}
assert.equal(atDistance(2.72),far);
assert.equal(atDistance(2.59),g);
assert.equal(atDistance(2.72),g);
assert.equal(atDistance(2.85),far);
lens.position.z=0;
assert.deepEqual(draw('merlin',1.2,1,0,false),walk);
cast.begin(lens,false);
assert.ok(!cast.root.children.some(item=>item.visible));
""")

    def test_planet_volume_and_camera_sorted_captures(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {materialVolume}=await import('./qml/components/engine/RelationCloudVolume.js');
const {capture}=await import('./qml/components/engine/RelationCloudSplats.js');
const library=await import('./qml/components/engine/RelationCloudCaptured.js');
const {visit}=await import('./qml/components/engine/RelationCloudPlanet.js');
const volume=materialVolume();
assert.equal(volume.image.data.length,64**3*4);
assert.ok(volume.isData3DTexture && volume.generateMipmaps);
assert.ok([volume.wrapS,volume.wrapT,volume.wrapR].every(x=>x===T.RepeatWrapping));
assert.ok(new Set(volume.image.data.subarray(0,2000)).size>40);
assert.deepEqual(volume.image.data,materialVolume().image.data);
const camera=new T.PerspectiveCamera();
for(const [id,n] of Object.entries({shell:44508,plant:41991,demosthenes:40021})){
    const mesh=capture(library[id]);
    assert.equal(mesh.geometry.instanceCount,n);
    assert.ok(mesh.material.depthTest&&!mesh.material.depthWrite);
    for(const sign of [1,-1]){
        camera.rotation.y=sign===1?0:Math.PI;
        mesh.userData.sort(camera);
        const a=mesh.geometry.attributes.mu.data.array;
        assert.ok(a.every(Number.isFinite));
        for(let i=0;i<a.length;i+=14){
            assert.ok(a[i+3]>0&&a[i+4]>0&&a[i+5]>0);
            if(i)assert.ok(sign*(a[i+2]-a[i-12])>-.001);
        }
    }
}
for(const name of ['snäcka','byst','växt'])assert.ok(visit(name).frame.flat().every(Number.isFinite));
""")

    def test_planet_camera_batches_and_rain_targets(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {vegetationView}=await import('./qml/components/engine/RelationCloudBiosphere.js');
const {cloudViews}=await import('./qml/components/engine/RelationCloudIslandClouds.js');
const {lightPass}=await import('./qml/components/engine/RelationCloudLightPass.js');
const scene=new T.Scene(),world=new T.Scene(),camera=new T.PerspectiveCamera(60,1,.05,200);
const pine=new T.InstancedMesh(new T.BoxGeometry(1,2,1),new T.MeshBasicMaterial(),40);
pine.name='pine';
world.add(pine);
for(let i=0;i<40;i++)pine.setMatrixAt(i,new T.Matrix4().makeTranslation(0,0,i<13?-20:20));
const cull=vegetationView(scene,world);
cull(camera);
const trees=scene.getObjectByName('View pine');
assert.equal(trees.count,13);
assert.equal(pine.count,40);
assert.ok(pine.layers.isEnabled(1)&&!camera.layers.test(pine.layers));
const version=trees.instanceMatrix.version;
cull(camera);
assert.equal(trees.instanceMatrix.version,version);
camera.rotation.y=Math.PI;
cull(camera);
assert.equal(trees.count,27);
pine.visible=false;cull(camera);assert.equal(trees.count,0);
cull(null);assert.equal(trees.parent.visible,false);
const uniforms={clockS:{value:0},phase:{value:new T.Vector2()},reflected:{value:false},rainCloud:{value:1}};
const sky=cloudViews(uniforms,''),buffer=[];
const renderer={setRenderTarget(t){buffer.push(t?[t.width,t.height]:null)},render(){}};
sky.project(renderer,camera,true);
assert.deepEqual(buffer,[[384,216],[192,108],null]);
uniforms.rainCloud.value=0;buffer.length=0;sky.project(renderer,camera,true);
assert.deepEqual(buffer,[[576,324],[288,162],null]);
const light=lightPass(321,181,0),weather=new T.Vector2(1,0);
scene.userData.weatherFX=weather;
scene.userData.atmosphere={field:{value:{}},volume:{value:{}},clock:uniforms.clockS,phase:uniforms.phase,offset:4096};
buffer.length=0;light.draw(renderer,scene,camera,null);
assert.deepEqual(buffer,[[321,181],[161,91],[161,91],null]);
weather.set(0,0);buffer.length=0;light.draw(renderer,scene,camera,null);
assert.deepEqual(buffer,[[321,181],[161,91],null]);
""")

    def test_planet_wolf_capture_and_storm_cache(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {visit,atlasText,remoteGround}=await import('./qml/components/engine/RelationCloudPlanet.js');
const {planetaryView}=await import('./qml/components/engine/RelationCloudPlanetView.js');
const {loadWolf}=await import('./qml/components/engine/RelationCloudWolf.js');
const {cloudViews}=await import('./qml/components/engine/RelationCloudIslandClouds.js');
const {count,xyz,words}=await loadWolf();
assert.ok(count>100000&&count<=500000);
assert.equal(xyz.length,6*count);
assert.equal(words.length,3*count);
let eyes=0,left=0,right=0,largestZ=0,guards=0;
for(let i=0;i<count;i++){
    const code=words[3*i+2]>>>24,role=8+((code>>>4)&7);
    const y=xyz[6*i+1]/25600,z=xyz[6*i+2]/25600;
    assert.ok(code&15);
    if(role===15){eyes++;if(z<0)left++;else right++;}
    if(role===8||role===14)assert.ok(y>.34,'a paw was joined to the chest');
    if(code>=128)guards++;
    largestZ=Math.max(largestZ,Math.abs(z));
}
assert.ok(left>40&&right>40&&eyes<3000&&guards>1000&&largestZ>.12&&largestZ<.30);
const site=visit('varg');
assert.ok(atlasText.includes('@varg')&&site.frame.flat().every(Number.isFinite));
const uniforms={observer:{value:new T.Vector4()},p:{value:new Float32Array(96)},clockS:{value:3.55},
    phase:{value:new T.Vector2()},rainCloud:{value:0}};
const scene=new T.Scene(),camera=new T.PerspectiveCamera();
scene.add(new T.Group());
const place=planetaryView(scene,uniforms,'');
const at=(s,lift=s.lift)=>place(camera,{frame:s.frame,y:remoteGround(s.frame[1])+lift,pitch:s.pitch,yaw:0});
at(site);
await new Promise(r=>setTimeout(r,0));
at(site);
const proxy=scene.getObjectByName('wolf');
const pool=scene.children.filter(m=>m.name==='Wolf splats'&&m.visible);
assert.equal(pool.length,proxy.count);
assert.ok(!camera.layers.test(proxy.layers));
const model=pool.find(m=>m.material.uniforms.motion.value.x<0);
assert.ok(model&&model.geometry.instanceCount>=count/2);
const attr=model.geometry.getAttribute('record');
assert.equal(attr.gpuType,T.IntType);
assert.ok(model.children[0].material.depthWrite&&!model.material.depthWrite);
const old=attr.version;
at(site);
assert.equal(attr.version,old);
at({...site,frame:[site.frame[0].map(x=>-x),site.frame[1],site.frame[2].map(x=>-x)]});
assert.ok(attr.version>old);
at(site,42);
assert.ok(model.geometry.instanceCount<count/10);
at(site,200);
assert.ok(pool.every(m=>!m.visible));
let draws=0;
uniforms.reflected={value:false};
const clouds=cloudViews(uniforms,'');
const renderer={setRenderTarget(){},render(){draws++;}};
clouds.project(renderer,camera,false);
clouds.project(renderer,camera,false);
assert.equal(draws,1);
uniforms.rainCloud.value=1;
clouds.project(renderer,camera,false);
assert.equal(draws,2);
clouds.project(renderer,camera,true);
assert.equal(draws,4);
assert.ok(!uniforms.reflected.value);
""")

    def test_planet_wildlife_coats_distant_canopy_and_forum(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {model}=await import('./qml/components/engine/RelationCloudBiomeModels.js');
const {coatGeometry,closeCoats}=await import('./qml/components/engine/RelationCloudWildlife.js');
const {visit,remoteGround}=await import('./qml/components/engine/RelationCloudPlanet.js');
const {planetaryView}=await import('./qml/components/engine/RelationCloudPlanetView.js');
const species={};
for(const kind of ['wolf','doe','deer','bird','hawk']){
    const g=species[kind]=model(kind),roles=new Set(g.attributes.motionType.array);
    assert.ok(roles.has(15));
    assert.ok(kind==='bird'||kind==='hawk'?roles.has(2):roles.has(11)&&roles.has(12));
    const coat=coatGeometry(g,kind);
    assert.ok(coat.instanceCount>100&&coat.instanceCount<30000);
    for(const obj of [g,coat]){
        for(const a of Object.values(obj.attributes))assert.ok(a.array.every(Number.isFinite));
        assert.ok(obj.index.array.every(i=>i<obj.attributes.position.count));
    }
}
assert.ok(species.deer.attributes.position.count>species.doe.attributes.position.count);
assert.notDeepEqual(species.bird.attributes.position.array,species.hawk.attributes.position.array);
const uniforms={observer:{value:new T.Vector4()},p:{value:new Float32Array(96)},clockS:{value:1.25},phase:{value:new T.Vector2()}};
const camera=new T.PerspectiveCamera(),scene=new T.Scene();
scene.add(new T.Group());
const place=planetaryView(scene,uniforms,'');
function at(name,lift){
    const v=visit(name);
    place(camera,{frame:v.frame,y:remoteGround(v.frame[1])+lift,pitch:v.pitch,yaw:0});
}
at('skog',145);
assert.ok(scene.getObjectByName('crown-pine').count>0);
uniforms.samplesReady={value:1};
at('skog',3);
const carpet=scene.getObjectByName('Forest litter');
assert.ok(carpet.visible&&carpet.geometry.instanceCount>100&&carpet.geometry.instanceCount<=24576);
assert.ok(carpet.geometry.attributes.seeded.array.every(Number.isFinite));
assert.ok(scene.getObjectByName('fern').count>0);
assert.ok(scene.getObjectByName('thicket').count>0);
const tuftCount=scene.getObjectByName('tuft')?.count??0;
assert.ok(tuftCount+(scene.getObjectByName('rush')?.count??0)>100);
assert.ok(scene.getObjectByName('wolf').instanceColor);
assert.ok(scene.getObjectByName('insect').instanceMatrix.array.every(Number.isFinite));
assert.ok(uniforms.herdCount.value>0&&uniforms.herdFootprint.value.every(Number.isFinite));
const pool=new T.Scene(),group=new T.Group(),update=closeCoats(pool,uniforms);
const herd=new T.InstancedMesh(species.deer,new T.MeshBasicMaterial(),6);
herd.name='deer';
group.add(herd);
for(let i=0;i<6;i++)herd.setMatrixAt(i,new T.Matrix4().makeTranslation(i*.5,0,0));
camera.position.set(0,1,1);update(group,camera);
assert.equal(pool.children.filter(m=>m.visible).length,4);
camera.position.z=12;update(group,camera);
assert.ok(pool.children.every(m=>!m.visible));
at('rom',12);
assert.ok(!carpet.visible);
// The same contact-shadow buffer now includes the six walkers.
assert.equal(scene.getObjectByName('citizen').count,6);
assert.equal(scene.getObjectByName('deer')?.count??0,0);
assert.equal(uniforms.herdCount.value,6);
assert.ok(uniforms.herdFootprint.value.every(Number.isFinite));
assert.equal(scene.getObjectByName('civic-bay').count,30);
for(const kind of ['civic-pavement','civic-temple','civic-insula','arches','pavers','urns'])assert.ok(scene.getObjectByName(kind).count>0);
// Check the actual world-space tops, including the spherical placement
// and terrain slope. A small amount of sand may cover a desert road.
const {radius,places,localXZ}=await import('./qml/components/engine/RelationCloudPlanet.js');
const slab=new T.Matrix4(),point=new T.Vector3();
for(const name of ['rom','grekland','amazonas','aggraba','öken']){
    at(name,12);
    const mesh=scene.getObjectByName('pavers'),pos=mesh.geometry.attributes.position;
    assert.ok(mesh.count>0);
    for(let i=0;i<mesh.count;i++){
        mesh.getMatrixAt(i,slab);
        let lo=Infinity,hi=-Infinity;
        for(let j=0;j<pos.count;j++)if(pos.getY(j)>0){
            point.fromBufferAttribute(pos,j).applyMatrix4(slab);
            point.add(uniforms.chartOrigin.value);
            const clearance=point.length()-radius-remoteGround(point.normalize().toArray());
            lo=Math.min(lo,clearance);hi=Math.max(hi,clearance);
        }
        assert.ok(lo>(name==='öken'?-.06:0)&&hi<.23,name+' '+lo+' '+hi);
    }
    const grass=scene.getObjectByName('sward'),site=places.find(p=>p.name===name);
    if(grass)for(let i=0;i<grass.count;i++){
        grass.getMatrixAt(i,slab);
        point.setFromMatrixPosition(slab);point.add(uniforms.chartOrigin.value);
        const [x,z]=localXZ(site,point.toArray());
        if(z>7&&z<56)assert.ok(Math.abs(x)>1.62+1.90*slab.getMaxScaleOnAxis(),name);
    }
}
""")

    def test_planet_camera_shutter_and_light_atlas(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {lightPass}=await import('./qml/components/engine/RelationCloudLightPass.js');
const {model}=await import('./qml/components/engine/RelationCloudBiomeModels.js');
const camera=new T.PerspectiveCamera(54,16/9,.025,9200),scene=new T.Scene();
const targets=[],renderer={setRenderTarget:t=>targets.push(t),render(){}};
const pass=lightPass(1280,720,2,T.HalfFloatType);
scene.userData.optics={air:1};
const sun={projection:new T.Matrix4(),depth:new T.DepthTexture(2,2),flux:new T.Texture(),span:122,energy:1.3};
scene.userData.incident=sun;
const u=pass.materials[0].uniforms;
function render(x,t){
    camera.position.set(x,0,0);camera.updateMatrixWorld();
    targets.length=0;pass.draw(renderer,scene,camera,null,null,t);
}
render(0,0);
assert.deepEqual(targets.map(t=>t?[t.width,t.height]:null),[[1280,720],[1,1],[320,180],[320,180],[640,360],null]);
assert.equal(u.shutter.value,0);
assert.equal(u.shade.value,sun.depth);assert.equal(u.fluxMap.value,sun.flux);
assert.equal(u.sunSpan.value,122);
render(.05,16);assert.ok(u.shutter.value>0&&u.shutter.value<=.46);
render(22,32);assert.equal(u.shutter.value,0);
render(22,null);assert.equal(u.shutter.value,0);
delete scene.userData.incident;
render(22,48);assert.equal(u.sunSpan.value,0);assert.equal(u.fluxMap.value,null);
const sky=new T.Scene();pass.draw(renderer,sky,camera,null);
assert.equal(u.film.value,0);assert.equal(u.shutter.value,0);
for(const kind of ['tuft','straw','rush','thicket','pebbles','frost','scree','urns','pavers','relic','obelisk']){
    const g=model(kind),p=g.attributes.position;
    assert.ok(g.index.count>0&&g.attributes.skyAccess.count===p.count,kind);
    const a=new T.Vector3(),b=new T.Vector3(),c=new T.Vector3();
    for(let i=0;i<g.index.count;i+=3){
        a.fromBufferAttribute(p,g.index.getX(i));b.fromBufferAttribute(p,g.index.getX(i+1));
        c.fromBufferAttribute(p,g.index.getX(i+2));
        assert.ok(b.sub(a).cross(c.sub(a)).lengthSq()>1e-18,kind);
    }
}
""")

    def test_planet_hdr_vine_and_runoff(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {lightPass,lightFormat}=await import('./qml/components/engine/RelationCloudLightPass.js');
const {model}=await import('./qml/components/engine/RelationCloudBiomeModels.js');
const {runoff}=await import('./qml/components/engine/RelationCloudLagoon.js');
const {coatGeometry}=await import('./qml/components/engine/RelationCloudWildlife.js');
const gl={RGBA16F:1,DEPTH_COMPONENT24:2,getExtension:()=>true,
    getInternalformatParameter:(r,f)=>f===1?[8,4,2]:[4,2]};
assert.deepEqual(lightFormat(gl,8),{type:T.HalfFloatType,samples:4});
assert.equal(lightFormat(gl,1).samples,0);
assert.equal(lightFormat({getExtension:()=>null},2).type,T.UnsignedByteType);
const camera=new T.PerspectiveCamera(),scene=new T.Scene(),targets=[];
const pass=lightPass(321,181,2,T.HalfFloatType);
scene.userData.weatherFX=new T.Vector2(1,0);
pass.draw({setRenderTarget:t=>targets.push(t),render(){}},scene,camera,null);
assert.deepEqual(targets.map(t=>t?[t.width,t.height]:null),[[321,181],[81,46],[81,46],[161,91],null]);
assert.ok(targets.slice(0,4).every(t=>t.texture.type===T.HalfFloatType));
assert.equal(pass.materials[0].uniforms.weatherFX.value.x,1);
let prev=0;
for(const name of ['vine-far','vine-mid','vine']){
    const g=model(name),a=g.attributes;
    assert.ok(g.index.count>prev&&g.index.count<=600000);prev=g.index.count;
    assert.ok(a.skyAccess.normalized&&a.skyAccess.count===a.position.count);
    assert.ok(a.position.array.every(Number.isFinite));
    if(name==='vine')for(const role of [30,31,32])assert.ok(a.motionType.array.includes(role));
}
const drops=new Float32Array(4*144*3),other=drops.slice();
for(const name of ['bear','cow','penguin','deer','doe','wolf','bird','hawk']){
    const coat=coatGeometry(model(name),name);
    assert.ok(coat.instanceCount>100&&coat.instanceCount<90000,name);
    assert.ok(coat.attributes.root.array.every(Number.isFinite));
}
assert.equal(runoff(drops,0,2),0);
const n=runoff(drops,4.8,2);
assert.ok(n>20&&n<144);
assert.equal(runoff(other,4.8,2),n);assert.deepEqual(drops,other);
for(let i=0;i<3*n;i++)assert.ok(Number.isFinite(drops[i])&&(i%3!==1||drops[i]>2));
""")

    def test_planet_distance_atlas_and_flight(self):
        self.run_js(r"""
{
const cosmos=await import('./qml/components/engine/RelationCloudCosmos.js');
const {installSurvey}=await import('./qml/components/engine/RelationCloudSurvey.js');
const {gunzipSync}=await import('node:zlib');
const bytes=gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin'));
const data=installSurvey(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),true);
assert.equal(data.n,401979);
assert.ok(data.profile.buffer===data.f.buffer,'the owned loader retained a second atlas image');
assert.equal(Object.keys(data.systems).length,4149);
assert.equal(data.planets.size,5595);
assert.ok(data.alpha.some(v=>v>0)&&data.gamma.some(v=>v>0));
for(const [n] of data.planets){
    const p=cosmos.lookup(n);
    assert.ok(p?.host&&p.p.every(Number.isFinite)&&p.radius>0,n);
}
const eye=[15,-34,521],f=data.f;
let nearest=Infinity,hit=-1,stars=0,gaia=0;
for(let i=0,k=0;i<data.n;i++,k+=7){
    const row=data.read(i);
    const d=Math.hypot(...row.xyz);
    assert.ok(row.radius>0&&Number.isFinite(row.radius)&&d>0&&d<=cosmos.horizon/cosmos.ly);
    // Exact selectors also work for aliases obscured by a planet or a local name.
    const view=cosmos.approach('post '+row.name.toLowerCase());
    assert.equal(view.space.anchor,row.index,row.name);
    assert.ok(view.frame.flat().every(Number.isFinite)&&view.space.delta.every(Number.isFinite));
    if(row.type===1)stars++;
    if(row.name.startsWith('Gaia DR3'))gaia++;
    const dist=Math.hypot(f[k]-eye[0],f[k+1]-eye[1],f[k+2]-eye[2]);
    if(dist<nearest){nearest=dist;hit=i;}
}
assert.equal(stars,206739);assert.equal(gaia,100817);
const result=data.query(eye,Infinity);
assert.equal(result.hit,hit);assert.ok(Math.abs(result.distance-nearest)<1e-8);
for(const n of cosmos.calendar)assert.ok(cosmos.approach(n)?.space,n);
for(const [n,span] of [['pelarna',4.72],['m77 centrum',2.13],['irs3',2.48],['orion a',6.69],['klipporna',7.29]]){
    const o=cosmos.lookup(n);
    assert.ok(Math.abs(2*Math.atan(o.radius/cosmos.ly/Math.hypot(...o.xyz))*10800/Math.PI-span)<1e-5,n);
}
assert.equal(cosmos.lookup('ESO056-115').index,cosmos.lookup('LMC').index);
assert.equal(cosmos.lookup('NGC292').index,cosmos.lookup('SMC').index);
assert.ok(Math.abs(Math.hypot(...cosmos.lookup('IC1613').xyz)-2384660)<2);
const mag=cosmos.approach('magnetar');
assert.match(cosmos.neighbours(mag,true),/PSR J1808-2024/);
assert.equal(cosmos.neighbours(mag,true,1).index,mag.space.anchor);
const first=cosmos.approach('ESO 480-G11');
const sn=cosmos.neighbours(first,false,1);
assert.equal(sn.name,'SN 2023ono');
assert.ok(cosmos.aim(first.space,sn));
assert.ok(Math.hypot(...cosmos.lookup('Förgrund ESO 480-G11').xyz)<2300);
for(const name of ['cartwheel','frb','taffy','andromeda','pelarna','skattkistan','bet pic d',
                    'TRAPPIST-1 e','m57','magnetar','proxima cen b','sgr','SN 2023ono']){
    const {space}=cosmos.approach('nätet'),frame=cosmos.aim(space,name);
    let i=0;
    for(;i<5200;i++){
        if(Math.hypot(...cosmos.relative(space.course,space))/space.course.radius<3.2)break;
        const step=cosmos.flightScale(space)*9.4/30;
        cosmos.fly(space,frame[2].map(x=>-x*step));
    }
    assert.ok(i<5200,name);
}
}
""")

    def test_planet_outer_survey_to_photosphere(self):
        self.run_js(r"""
{
const C=await import('./qml/components/engine/RelationCloudCosmos.js');
const {fitLight,integratedLight}=await import('./qml/components/engine/RelationCloudModelStars.js');
const {installSurvey}=await import('./qml/components/engine/RelationCloudSurvey.js');
const {gunzipSync}=await import('node:zlib');
const bytes=gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin'));
const data=installSurvey(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength));
const {local,luminous}=fitLight(data,C.sources);
const totals=integratedLight(data,C.sources);
assert.equal(totals.groups.reduce((n,count)=>n+BigInt(count)*10n**15n,0n),10n**24n);
assert.ok(totals.power.every(L=>L>0&&Number.isFinite(L))&&totals.power.some(L=>L!==totals.power[0]));
assert.equal(local.n,2970);
assert.equal(luminous.n,1865);
assert.ok(local.bandwidth.every(x=>x>0&&Number.isFinite(x)));
const range=(o,s)=>Math.hypot(...C.relative(o,s));
const dot=(x,y)=>x[0]*y[0]+x[1]*y[1]+x[2]*y[2];
function screen(view,o){
    const ray=C.relative(o,view.space),[x,y,z]=view.frame.map(axis=>dot(ray,axis));
    assert.ok(z<0);
    return [-x/z/.55*9/16,-y/z/.55];
}
const {openAquarius}=await import('./qml/components/engine/RelationCloudAquarius.js');
const {sceneNavigation}=await import('./qml/components/engine/RelationCloudSceneCamera.js');
const {camera}=await (await openAquarius()).resolve('@strand',items=>items[0]);
globalThis.window={addEventListener(){}};
let now=5000,frame;
Object.defineProperty(performance,'now',{value:()=>now});
globalThis.requestAnimationFrame=f=>{frame=f;return 1;};
globalThis.cancelAnimationFrame=()=>{frame=null;};
const nav=sceneNavigation({addEventListener(){}},()=>null,()=>{});
nav.set(camera);
const key=(name,v=1)=>nav.input('key',v,0,name);
const tick=()=>{now+=32;const f=frame;frame=null;f?.(now);};
function clickFlight(start,o,skim=false){
    assert.ok(nav.visit(start),start);
    key('g');key('g',0);
    const v=nav.view,s=v.space;
    const [x,y]=screen(v,o);
    assert.ok(Math.max(Math.abs(x),Math.abs(y))<1);
    nav.input('pick',x,y);
    assert.equal(s.course?.index,o.index,o.name);
    const before=range(o,s);
    key('w');key('shift');
    for(let i=0;i<320&&range(o,s)>1.0031*o.radius;i++)tick();
    assert.ok(range(o,s)<before&&range(o,s)<=1.0031*o.radius,o.name);
    assert.equal(C.current(s).index,o.index);
    key('w',0);key('shift',0);tick();
    if(skim){
        assert.ok(s.skimming&&range(o,s)>o.radius);
        const landed=range(o,s);
        key('s');for(let i=0;i<16;i++)tick();key('s',0);
        assert.ok(!s.skimming&&range(o,s)>landed);
    }
    assert.ok(nav.visit(start));
    assert.equal(C.pickLight(nav.view,x,y).index,o.index);
}
// All catalogue centres fit from all six bearings. Choose the most
// off-axis quasar from the data itself and actually fly there and back.
for(const orientation of ['0 0','90 0','180 0','270 0','0 90','0 -90']){
    const start='nätet '+orientation,v=C.approach(start);
    const axes=v.frame.map(row=>[0,1,2].map(j=>row[0]*C.equator[0][j]+row[1]*C.equator[1][j]+row[2]*C.equator[2][j]));
    let edge=-1,r=0;
    for(let i=0,k=0;i<data.n;i++,k+=7){
        const p=data.f.subarray(k,k+3);
        const depth=68e9-dot(p,axes[2]),x=dot(p,axes[0])/depth,y=dot(p,axes[1])/depth;
        assert.ok(depth>0&&Math.abs(x)<.55*16/9&&Math.abs(y)<.55);
        if((data.words[k+5]&255)===9&&x*x+y*y>r){r=x*x+y*y;edge=i;}
    }
    assert.ok(r>.1);
    clickFlight(start,C.observed(edge));
}
for(const [name,count] of [['andromeda',368765],['triangeln',145704]]){
    const f=C.localFields(C.approach(name).space).find(x=>x.o.name===name).field;
    assert.equal(f.count,count);
    assert.ok(f.lggs&&f.pos.every(Number.isFinite)&&f.light.every(x=>Number.isFinite(x)&&x>0));
    const set=new Set();
    for(let i=0;i<count;i++){
        const o=f.point(i);
        set.add(o.name);
        if(i%128===0){
            assert.equal(C.lookup(o.name).index,o.index);
            const d=C.relative(o,{anchor:1,delta:[0,0,0]}),a=o.ra*Math.PI/180,b=o.dec*Math.PI/180;
            const forward=C.world([Math.cos(a)*Math.cos(b),Math.sin(a)*Math.cos(b),Math.sin(b)]);
            assert.ok(dot(forward,d)/Math.hypot(...d)>1-1e-13);
        }
    }
    assert.equal(set.size,count);
    clickFlight(name,f.point(7847),true);
}
const last=10n**24n;
assert.equal(C.lookup('modellstjärna '+(last+1n)),undefined);
assert.equal(C.lookup('stjärna 18').index,C.sources[18].index);
const names=['1','9007199254740992','9007199254740993',String(last)];
const stars=names.map(n=>C.lookup('modellstjärna '+n));
assert.equal(new Set(stars.map(o=>o.index)).size,4);
for(const o of stars){
    const s=C.approach(o.name).space;
    const fields=C.localFields(s).filter(f=>f.field.model);
    assert.equal(fields.length,5);
    assert.deepEqual(fields.at(-1).field.point(o.slot),o);
    const {power,hydrogen,modelGravity}=C.localPhysics(s);
    assert.ok(power>0&&hydrogen>0&&modelGravity>0);
    assert.ok(Math.abs(hydrogen*.007*C.lightSpeed**2/power-1)<1e-12);
    assert.equal(C.starlight(o,2*o.radius)/C.starlight(o,o.radius),.25);
    assert.equal(C.pickLight(C.approach(o.name),0,0).index,o.index);
}
assert.ok(nav.visit('nätet'));
assert.ok(nav.aim(stars.at(-1).name));
key('g');key('g',0);key('w');key('shift');
for(let i=0;i<320&&!nav.view.space.skimming;i++)tick();
assert.equal(nav.view.space.anchor,stars.at(-1).index);
assert.ok(nav.view.space.skimming);
assert.deepEqual(C.lookup(stars[0].name),stars[0]);
// The model disc must share the volume shader's inclination and two
// spiral arms. Reproject the light positions into its physical axes.
const gal=C.lookup('modellgalax 842835001');
assert.equal(gal.type,6);
const axis=C.observationFrame(gal),disc=C.localFields(C.approach(gal.name).space).find(x=>x.o.index===gal.index);
let aligned=0;
for(let i=0;i<disc.field.count;i++){
    const p=disc.field.pos.subarray(i*3,i*3+3),[x,y,z]=axis.map(a=>dot(a,p));
    const s=gal.value/1000,c=Math.sqrt(1-s*s),u=Math.cos(gal.angle),v=Math.sin(gal.angle);
    const X=x*u-y*v,Y=c*(x*v+y*u)-s*z,Z=s*(x*v+y*u)+c*z;
    const phase=Math.atan2(Z,X)+4.8*Math.log(.15+Math.hypot(X,Z));
    if(Math.abs(Y)<.08&&Math.cos(2*phase)>0)aligned++;
}
assert.ok(aligned>7800,aligned);
// End to end: choose visible, off-axis lights from each active layer.
// No name-based travel or direct camera reposition between selections.
assert.ok(nav.visit('nätet 55 0'));key('g');key('g',0);
const v=nav.view,s=v.space;
function project(o){
 const ray=C.relative(o,s),[x,y,z]=v.frame.map(axis=>axis.reduce((sum,n,i)=>sum+ray[i]*n,0));
 return [-x/z/.55*9/16,-y/z/.55,z];
}
let o=C.lookup('3c 279');
for(let depth=0;depth<6;depth++){
 if(depth){
    const target=C.localFields(s).find(f=>f.field.model&&f.o.index===(depth===1?'sector'+data.ordinal[-o.index-1]:o.index));
    assert.ok(target,'missing branch '+depth);
    const previous=o;
    for(let i=0;i<target.field.count;i++){
       let newO=target.field.point(i);const [x,y,z]=project(newO);
       if(z<0&&Math.abs(x)<.95&&Math.abs(y)<.95&&Math.hypot(x,y)>.09){o=newO;break;}
    }
    assert.notEqual(o,previous);
 }
 const [x,y]=project(o);
 nav.input('pick',x,y);
 const dest=s.course;
 assert.equal(dest?.index,o.index);
 key('w');key('shift');
 let i=0;const limit=depth===0?2e8*C.ly:depth<5?1.32*o.radius:1.0031*o.radius;
 for(;i<520&&Math.hypot(...C.relative(o,s))>limit;i++){tick();}
 assert.ok(range(o,s)<=limit,o.name);
 key('shift',0);key('w',0);tick();
}
assert.ok(s.skimming&&o.type===1&&o.address.length===24);
assert.equal(C.current(s).index,C.lookup(o.name).index);
}
""", timeout=120)

    def test_planet_steered_flight_from_coast_to_distant_star(self):
        self.run_js(r"""
{
const C=await import('./qml/components/engine/RelationCloudCosmos.js');
const {installSurvey}=await import('./qml/components/engine/RelationCloudSurvey.js');
const {gunzipSync}=await import('node:zlib');
const bytes=gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin'));
const data=installSurvey(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength));
const range=(o,s)=>Math.hypot(...C.relative(o,s));
const {openAquarius}=await import('./qml/components/engine/RelationCloudAquarius.js');
const {sceneNavigation}=await import('./qml/components/engine/RelationCloudSceneCamera.js');
const {camera}=await(await openAquarius()).resolve('@strand',items=>items[0]);
globalThis.window={addEventListener(){}};
let now=5000,frame;
Object.defineProperty(performance,'now',{value:()=>now});
globalThis.requestAnimationFrame=f=>{frame=f;return 1;};
globalThis.cancelAnimationFrame=()=>{frame=null;};
const nav=sceneNavigation({addEventListener(){}},()=>null,()=>{});
const key=(name,v=1)=>nav.input('key',v,0,name);
const tick=()=>{now+=32;const f=frame;frame=null;f?.(now);};
function pointAt(o,steps=1){
    const v=nav.view,s=v.space;
    for(let n=steps;n>0;n--){
        const offset=C.relative(o,s);
        const [x,y,z]=v.frame.map(axis=>axis.reduce((sum,a,i)=>sum+offset[i]*a,0));
        const yaw=Math.atan2(x,-z)-v.yaw,pitch=Math.atan2(y,Math.hypot(x,z));
        const turn=Math.atan2(Math.sin(yaw),Math.cos(yaw));
        nav.input('look',Math.round(turn*180/Math.PI/.225/n),Math.round((v.pitch-pitch)*180/Math.PI/.15/n));
        if(n>1)tick();
    }
}

const {instruments}=await import('./qml/components/engine/RelationCloudAdventure.js');
const {spaceView}=await import('./qml/components/engine/RelationCloudSpaceView.js');
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const sky=spaceView({value:null},()=>{},{width:1280,height:720,type:T.HalfFloatType});
let report;
const hud=instruments(m=>report=JSON.parse(m),()=>nav.view,()=>camera,{});
function disc(v){
    sky.update(structuredClone(v),1);
    const star=C.current(v.space);
    return sky.scene.children.find(m=>m.visible&&m.userData.id===star.index&&m.material.uniforms.kind.value===1);
}
const sun=disc(C.approach('sol'));
assert.ok(sun);
function reachStar(s,galaxy,control){
    let renderedHost=false;
    let last=null,stages=[],diameters=[];
    for(let i=0;i<420&&!s.skimming;i++){
        if(control)control(i);
        else nav.input('look',i%2?1:-1,0);
        tick();
        const o=s.guide;
        if(!o)continue;
        if(o.index!==last?.index){
            last=o;stages.push(o);
            hud.paint(true);
            assert.ok(report.sight&&Number.isFinite(report.aimX+report.aimY));
            assert.equal(report.area,o.name);
            assert.ok(Math.hypot(report.aimX*640,report.aimY*360)<22);
        }
        if(galaxy&&!renderedHost&&range(galaxy,s)<galaxy.radius*3){
            sky.update(structuredClone(nav.view),1);
            renderedHost=sky.scene.children.some(m=>m.visible&&m.userData.id===galaxy.index&&
                m.material.uniforms.gas?.value?.isTexture);
        }
        if(o.type!==1)continue;
        const r=range(o,s)/o.radius;
        if(r<120&&r>2.1){
            const m=disc(nav.view);
            assert.equal(m,sun);
            assert.equal(m.userData.id,o.index);
            const d=m.material.uniforms.centre.value.length();
            assert.ok(Math.abs(d-r)<1e-6);
            const diameter=720/(.55*Math.sqrt(d*d-1));
            if(diameters.length)assert.ok(diameter>diameters.at(-1));
            diameters.push(diameter);
        }
    }
    assert.ok(s.skimming&&last?.type===1);
    if(galaxy)assert.ok(renderedHost);
    assert.equal(C.current(s).index,last.index);
    assert.ok(diameters.length>10&&diameters.at(-1)>500);
    assert.ok(Math.abs(range(last,s)/last.radius-1.003)<1e-8);
    key('w',0);key('shift',0);key('s');
    for(let i=0;i<14;i++)tick();
    key('s',0);
    assert.ok(!s.skimming&&range(last,s)>1.003*last.radius);
    return stages;
}
const tap=k=>{key(k);key(k,0);};
// Keep fine movements in the low part of a sector coordinate. Test
// actual displacement, including release and re-press without releasing W.
{
    nav.set(camera);
    nav.visit('nätet');tap('g');
    nav.input('steer',1);nav.input('look',100,0);tick();
    const s=nav.view.space,target=s.preview;
    assert.ok(target);
    function travelMetres(){
        const {anchor,delta,remainder}=s;
        const previous=range(target,s);
        now+=50;const f=frame;frame=null;f(now);
        assert.equal(s.guide?.index,target.index);
        // At full speed one frame may switch coordinate origins.
        if(s.anchor!==anchor)return previous-range(target,s);
        return Math.hypot(...s.delta.map((x,i)=>
            (x-delta[i])+((s.remainder?.[i]??0)-(remainder?.[i]??0))));
    }
    key('w');
    for(let i=0;i<20;i++)assert.ok(Math.abs(travelMetres()-.1175)<1e-5);
    key('shift');
    let step=0;
    for(let i=1;i<=70;i++){
        const d=travelMetres();
        assert.ok(d>step);
        if(i===40){
            // Keep W down. The cruise rate freezes part-way up the ramp.
            key('shift',0);
            const saved=s.boostProgress;
            for(let j=0;j<5;j++)assert.ok(Math.abs(travelMetres()-d)<1e-4);
            key('alt');
            for(let j=0;j<6;j++)assert.ok(Math.abs(travelMetres()-.1175)<1e-5);
            hud.paint(true);
            assert.ok(report.route.includes('Alt')&&report.area===target.name);
            key('shift'); // Alt overrides even a held accelerator.
            assert.ok(Math.abs(travelMetres()-.1175)<1e-5);
            key('shift',0);key('alt',0);
            assert.ok(Math.abs(travelMetres()-d)<1e-4);
            assert.equal(s.boostProgress,saved);
            key('shift');
        }
        if(i===20)assert.ok(d<1);
        if(i===50)assert.ok(d<C.au);
        if(i===60)assert.ok(d>C.ly);
        step=d;
    }
    assert.ok(step>1e9*C.ly);
    key('shift',0);
    assert.ok(travelMetres()>1e9*C.ly);
    key('alt');
    for(let i=0;i<10;i++)assert.ok(Math.abs(travelMetres()-.1175)<1e-5);
    key('alt',0);
    assert.ok(travelMetres()>1e9*C.ly);
    key('w',0);tick();
    assert.equal(s.boostProgress,0);
    const yaw=nav.view.yaw;
    key('alt');nav.input('look',4,0);
    assert.ok(Math.abs(nav.view.yaw-yaw-.225*Math.PI/180)<1e-9);
    key('w');tick();
    assert.ok(s.fine&&!s.boostProgress);
    nav.stop();
    assert.ok(!s.fine&&!s.boostProgress);
}
// Repeat with a continuous turn. The moving eye then puts a burst
// at the rim instead of the quasar from the quick turn.
for(const [turn,aim,kind] of [[1,1,9],[24,9,9],[36,9,21]]){
    nav.set(camera);
    // A single uninterrupted right drag and W+Shift from the lagoon.
    // Turn back towards the cones using only integer mouse input.
    tap('g');nav.input('steer',1);nav.input('look',0,-470);
    tap('space');tick();key('space');for(let i=0;i<34;i++)tick();key('space',0);
    key('shift');key('w');
    let coasting=false;
    for(let i=0;i<1800;i++){
        tick();
        const space=nav.view.space;
        if(!space)continue;
        // Releasing Shift alone must not engage tracking on a straight
        // outbound climb. Keep coasting through the turn and the arrival.
        if(turn===24&&space.boostProgress===1&&!coasting){
            key('shift',0);coasting=true;
        }
        if(coasting)assert.ok(space.boostProgress===1&&!space.guide&&!space.tracking);
        if(Math.hypot(...C.surveyEye(space))>6.7e10)break;
    }
    if(turn===24)assert.ok(coasting);
    const v=nav.view,s=v.space;
    assert.ok(s?.steering&&Math.hypot(...C.surveyEye(s))>6.7e10);
    function edgeOfMap(){
     const eye=C.surveyEye(s),r=Math.hypot(...eye);
     // At the outer vantage point the centre line goes back to the Sun.
     // Maximise angular separation over all catalogue rows, independent of type.
     let edge=-1,best=1;
     for(let j=0,k=0;j<data.n;j++,k+=7){
        const x=eye[0]-data.f[k],y=eye[1]-data.f[k+1],z=eye[2]-data.f[k+2];
        const cos=(eye[0]*x+eye[1]*y+eye[2]*z)/(r*Math.hypot(x,y,z));
        if(cos<best){best=cos;edge=j;}
     }
     return C.observed(edge);
    }
    pointAt(C.lookup('sol'),turn);
    const outer=edgeOfMap();
    const host=C.modelHost(outer);
    assert.ok(host);
    assert.equal(outer.type,kind);
    pointAt(outer,aim);
    assert.equal(C.guide(v).index,outer.index);
    const route=reachStar(s,host);
    assert.equal(route[0].index,outer.index);
    assert.equal(route.at(-1).root.index,outer.index);
    assert.equal(route.at(-1).fieldIndex,host.index);
    assert.ok(Math.hypot(...C.surveyEye(s))>1e9);
}
// Coarse hand steering from the overview. No catalogue bearings or
// pointAt. The nearest light here is about 24 pixels off axis at 720p.
for(const release of [false,true]){
    nav.visit('nätet');tap('g');
    const s=nav.view.space;
    nav.input('steer',1);nav.input('look',100,0);
    key('w');key('shift');tick();
    assert.ok(s.guide);
    const first=s.guide,host=C.modelHost(first);
    hud.paint(true);
    const offset=Math.hypot(report.aimX*640,report.aimY*360);
    assert.ok(host&&offset>20&&offset<report.aperture*360/.55);
    if(release)nav.input('steer',0);
    for(let i=0;i<8;i++)tick();
    assert.equal(s.guide.index,first.index);
    assert.equal(!!s.steering,!release);
    hud.paint(true);
    assert.ok(report.sight&&report.area===first.name);
    const path=reachStar(s,host,()=>{});
    assert.equal(path.at(-1).fieldIndex,host.index);
}
// Brake in the sparse red/blue field, aim by eye at a different light,
// release the button before applying thrust. Do not retain the old root.
nav.visit('nätet');tap('g');
const sector=nav.view.space;
nav.input('steer',1);nav.input('look',100,0);nav.input('steer',0);
key('w');key('shift');
for(let i=0;i<200;i++){
    tick();
    if(C.localFields(sector).some(f=>f.o.sector&&f.d<.38))break;
}
const field=C.localFields(sector).find(f=>f.o.sector&&f.d<.38);
assert.ok(field);
key('w',0);key('shift',0);tick();
assert.ok(!sector.tracking&&!sector.guide);
nav.input('steer',1);nav.input('look',13,8);nav.input('steer',0);
key('shift');key('w');
const descent=reachStar(sector,null,()=>{});
assert.equal(descent[0].fieldIndex,field.o.index);
assert.deepEqual(descent.map(o=>o.type===22?6:o.type),[14,6,12,13,1]);
for(let i=1;i<descent.length;i++)assert.equal(descent[i].fieldIndex,descent[i-1].index);
// Steer between the adjoining fields that appear next to S3399.
nav.visit('vintergatan / s3399');tap('g');
const f=C.localFields(nav.view.space).find(i=>i.o.name==='Sagittarius');
nav.input('steer',1);pointAt(f.field.point(7847));key('w');key('shift');
const local=reachStar(nav.view.space);
assert.equal(local.at(-1).fieldIndex,f.o.index);
// The nested model should descend without needing a series of clicks.
nav.visit('modellgalax 842835001');tap('g');
nav.input('steer',1);key('w');key('shift');
const model=reachStar(nav.view.space);
assert.equal(model.at(-1).address.length,24);
assert.ok(model.some(o=>o.type===13));
nav.visit('nätet');nav.input('steer',1);key('w');tick();
assert.ok(nav.view.space.guide);
nav.input('look',80,0);
assert.ok(!nav.view.space.guide);
nav.stop();
assert.ok(!nav.view.space.steering);
}
""", timeout=120)

    def test_planet_deep_galaxy_flight(self):
        self.run_js(r"""
{
const C=await import('./qml/components/engine/RelationCloudCosmos.js');
const {installSurvey}=await import('./qml/components/engine/RelationCloudSurvey.js');
const {spaceView}=await import('./qml/components/engine/RelationCloudSpaceView.js');
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {gunzipSync}=await import('node:zlib');
const bytes=gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin'));
const data=installSurvey(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength));
const sky=spaceView({value:null},()=>{},{width:1280,height:720,type:T.HalfFloatType});
const {openAquarius}=await import('./qml/components/engine/RelationCloudAquarius.js');
const {sceneNavigation}=await import('./qml/components/engine/RelationCloudSceneCamera.js');
const {camera}=await (await openAquarius()).resolve('@strand',items=>items[0]);
globalThis.window={addEventListener(){}};
let now=5000,frame;
Object.defineProperty(performance,'now',{value:()=>now});
globalThis.requestAnimationFrame=f=>{frame=f;return 1;};
globalThis.cancelAnimationFrame=()=>{frame=null;};
const nav=sceneNavigation({addEventListener(){}},()=>null,()=>{});
nav.set(camera);
const key=(name,v=1)=>nav.input('key',v,0,name);
const tick=()=>{now+=32;const f=frame;frame=null;f?.(now);};
assert.ok(nav.visit('nätet'));
key('g');key('g',0);
const v=nav.view,s=v.space;
assert.ok(v.actor.flight);
assert.equal(C.guide(v).name,'vintergatan');
const range=o=>Math.hypot(...C.relative(o,s));
function approach(o,distance){
    // Use mouse look and forward input only. Round the bearing slightly,
    // just as when pointing at a spot on a finite resolution screen.
    const delta=C.relative(o,s);
    const [x,y,z]=v.frame.map(axis=>axis.reduce((sum,c,j)=>sum+c*delta[j],0));
    const yaw=Math.atan2(x,-z),pitch=Math.atan2(y,Math.hypot(x,z));
    nav.input('look',(yaw-v.yaw+.00001)*180/Math.PI/.225,(v.pitch-pitch)*180/Math.PI/.15);
    key('shift');key('arrowup');tick();
    assert.equal(s.guide?.index,o.index,o.name);
    assert.ok(!s.course);
    for(let i=0;i<5000&&range(o)>distance;i++)tick();
    assert.ok(range(o)<=distance,o.name+' / '+range(o)/distance);
    key('arrowup',0);key('shift',0);tick();
    assert.ok(!s.guide);
}
const q=C.lookup('3C 279'),host=C.modelHost(q);
assert.ok(host.radius>20000*C.ly&&q.radius<C.ly*.001);
assert.equal(C.modelHost(C.lookup('SN 2023ono')),null);
const sample=data.hosts.reduce((n,r)=>n+Number(r>0),0);
assert.ok(sample>170000);
approach(q,host.radius*.47);
const entry=C.localFields(s).find(i=>i.o.index===host.index);
assert.ok(entry&&entry.field.count>20000);
sky.update(structuredClone(v),1);
const cloud=sky.scene.children.find(m=>m.visible&&m.userData.parentIndex===host.index);
assert.ok(cloud&&cloud.isPoints);
const star=entry.field.point(37);
assert.equal(C.lookup(star.name).index,star.index);
assert.match(C.describe(star),/modellstjärna/);
const pos=cloud.geometry.attributes.position;
for(let j=0;j<3;j++)
    assert.equal(star.local[j],pos.array[37*3+j]*host.radius);
approach(star,3.2*star.radius);
assert.equal(C.current(s).index,star.index);
assert.equal(C.neighbours(v,true,1).index,star.index);
sky.update(structuredClone(v),2);
assert.equal(cloud.material.uniforms.focus.value,37);
assert.ok(sky.scene.children.some(m=>m.visible&&m.userData.id===star.index&&m.material.uniforms.kind.value===1));
assert.ok(range(star)>star.radius);
const a=C.relative(star,s);
C.fly(s,[.01,0,0]);
assert.ok(Math.abs(C.relative(star,s)[0]-a[0]+.01)<.00001);
const nearby=C.neighbours(v,false,1);
assert.ok(nearby.type===1&&nearby.index!==star.index);
const offset=C.relative(nearby,s);
C.fly(s,[1e7,-1e7,0]);
assert.ok(Math.abs(C.relative(nearby,s)[0]-offset[0]+1e7)<1e4);
// Cluster marker -> member galaxy -> photosphere, with stable IDs
// even after both workers have evicted every earlier field.
const member=C.lookup('abell2744 / g45'),child=C.lookup(member.name+' / S190');
const group=C.localFields(C.approach('abell2744').space)[0].field;
assert.equal(group.point(44).index,member.index);
assert.equal(group.count,128);
assert.equal(member.root.index,child.root.index);
assert.equal(child.fieldIndex,member.index);
for(const label of ['abell2744 / g45 / s190','cartwheel / s10','m13 / s28']){
    const {space}=C.approach('nätet'),direction=C.aim(space,label)[2],target=space.course;
    for(let i=0;i<5200&&Math.hypot(...C.relative(target,space))>3.2*target.radius;i++){
        const step=C.flightScale(space)*9.4/30;
        C.fly(space,direction.map(x=>-x*step));
    }
    assert.equal(C.current(space).index,target.index,label);
    assert.ok(Math.hypot(...C.relative(target,space))<=3.2*target.radius,label);
}
for(let i=1;i<18;i++)C.lookup('abell2744 / g'+i+' / s1');
assert.deepEqual(C.lookup(child.name),child);
assert.equal(C.lookup('abell2744 / g129'),null);
assert.equal(C.lookup('m13 / s0'),null);
assert.equal(C.lookup('m51 / s30000'),null);
assert.equal(C.localFields(C.approach('sol').space).length,0);
s.band=1;
sky.update(v,3);
assert.ok(!sky.scene.children.some(m=>m.visible&&m.userData.parentIndex!==undefined));
// Revisit fields of very different sizes. Released layers must be
// reused, with no stale tail of points from a larger population.
let peak=1,capacity=0;
for(let pass=0;pass<3;pass++){
    for(const name of ['abell2744','abell2744 / g45','andromeda','triangeln','m87 galax','vintergatan','nätet']){
        const next=C.approach(name);
        sky.update(next,4);
        const fields=C.localFields(next.space);
        const slots=sky.scene.children.filter(m=>m.isPoints&&m.userData.parentIndex!==undefined);
        peak=Math.max(peak,fields.length);
        assert.ok(slots.length<=peak);
        assert.equal(slots.filter(m=>m.visible).length,fields.length);
        for(const {o,field} of fields){
            const g=slots.find(m=>m.visible&&m.userData.parentIndex===o.index).geometry;
            assert.equal(g.drawRange.count,field.count);
            for(const attr of [g.attributes.position,g.attributes.light]){
                assert.ok(attr.count>=field.count);
                assert.equal(attr.updateRanges[0].count,field.count*3);
            }
        }
    }
    const bytes=sky.scene.children.filter(m=>m.isPoints&&m.userData.parentIndex!==undefined)
        .reduce((n,m)=>n+m.geometry.attributes.position.array.byteLength*2,0);
    if(pass)assert.equal(bytes,capacity);
    capacity=bytes;
}
}
""")

    def test_planet_gaussian_field_registration(self):
        self.run_js(r"""
{
const {projection,fieldSamples}=await import('./qml/components/engine/RelationCloudSkySplats.js');
const {installSurvey}=await import('./qml/components/engine/RelationCloudSurvey.js');
const {gunzipSync}=await import('node:zlib');
const cosmos=await import('./qml/components/engine/RelationCloudCosmos.js');
const {decodeSurvey}=await import('./qml/components/engine/RelationCloudSurvey.js');
const raw=gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin')).buffer;
const reference=decodeSurvey(raw);
const data=installSurvey(raw,true);
assert.ok(reference.profile.buffer!==raw&&data.profile.buffer===raw);
assert.ok(Buffer.from(reference.profile.buffer).equals(Buffer.from(raw,data.profile.byteOffset,data.profile.byteLength)));
for(let f=0;f<64;f++){
    const plate=[.5,.5,.49,-.49],project=projection(f,plate);
    const points=fieldSamples({type:7},data.profile,f,plate);
    assert.ok(points.length>=100&&points.every(Number.isFinite),'field '+f);
    let lo=Infinity,hi=-Infinity;
    for(let i=0;i<points.length;i+=170){
        const x=points[i],y=points[i+1],z=points[i+2];
        lo=Math.min(lo,z);hi=Math.max(hi,z);
        const [u,v]=project.uv(x,y,z);
        assert.ok(Math.abs(u*384-.5-Math.round(u*384-.5))<.001);
        assert.ok(Math.abs(v*320-.5-Math.round(v*320-.5))<.001);
        assert.ok(points[i+3]>0&&points[i+4]>0);
    }
    assert.ok(hi-lo>.001,'no depth '+f);
}
const galaxy=cosmos.lookup('ESO 480-G11'),sn=cosmos.lookup('SN 2023ono');
const [x,y]=cosmos.observationFrame(galaxy).map(axis=>
    axis.reduce((s,v,i)=>s+v*(sn.p[i]-galaxy.p[i])/galaxy.radius,0));
const [u,v]=projection(55,[.5011,.47665,.3783,-.4287]).uv(x,y,0);
assert.ok(Math.hypot(13+899*u-477,16+793*v-431)<1);
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {spaceView}=await import('./qml/components/engine/RelationCloudSpaceView.js');
const sky=spaceView({value:null},()=>{},{width:1280,height:720,type:T.HalfFloatType});
const view={...cosmos.approach('nätet'),yaw:0};
sky.update(view,0);
const points=sky.scene.children.find(m=>m.isPoints&&m.geometry.attributes.info).geometry;
assert.equal(points.drawRange.count,data.n);
assert.equal(new Set(points.index.array).size,data.n);
sky.update({...cosmos.approach('sol'),yaw:0},1);
assert.ok(points.drawRange.count<data.n&&points.drawRange.count>0);
const pillars={...cosmos.approach('pelarna'),yaw:0};
sky.update(pillars,2);
assert.ok(sky.scene.children.some(m=>m.visible&&m.geometry.isInstancedBufferGeometry&&m.geometry.instanceCount>10000));
const ray=sky.scene.children.find(m=>m.userData.id===pillars.space.anchor);
assert.ok(ray.visible);
pillars.space.splats=true;
sky.update(pillars,3);
assert.equal(ray.visible,false);
}
""")

    def test_planet_cosmos_ranges_and_observations(self):
        self.run_js(r"""
const {visit}=await import('./qml/components/engine/RelationCloudPlanet.js');
const cosmos=await import('./qml/components/engine/RelationCloudCosmos.js');
const get=name=>cosmos.bodies.find(o=>o.name===name);
const sep=(a,b)=>Math.hypot(...get(a).p.map((x,i)=>x-get(b).p[i]));
assert.ok(Math.abs(sep('sol','jorden')/cosmos.au-.9833)<.001);
assert.ok(Math.abs(sep('sol','neptunus')/cosmos.au-30)<.5);
assert.ok(Math.abs(sep('sol','andromeda')/cosmos.ly-2540000)<1);
assert.ok(Math.abs(cosmos.schwarzschild(1)-2953)<2);
assert.ok(Math.abs(cosmos.comoving(1)/cosmos.pc/1e6-3400)<10);
assert.equal(visit('horisont').space.delta[2]/cosmos.ly,46.5e9);
assert.equal(visit('okänd'),null);
for(const o of cosmos.bodies.slice(1)){
    const {space,frame}=visit(o.name);
    const a=cosmos.relative(o,space);
    assert.ok(Math.hypot(...a)>o.radius);
    assert.ok(frame.flat().every(Number.isFinite));
    assert.ok(Math.hypot(...a.map((x,i)=>x/Math.hypot(...a)+frame[2][i]))<1e-10);
    cosmos.fly(space,frame[2].map(x=>-.15*cosmos.flightScale(space)*x));
    assert.ok(Math.hypot(...cosmos.relative(o,space))<Math.hypot(...a));
}
const space=visit('kvasar').space;
cosmos.fly(space,[.01,0,0]);assert.equal(cosmos.relative(get('kvasar'),space)[0],-.01);
for(const [name,n] of [['StarData',6805*20],['Nuclei',33661*12],['Microwave',1024*512],['Infrared',512*256],['Ultraviolet',512*256]]){
    const {data}=await import('./qml/components/engine/RelationCloud'+name+'.js');
    const bytes=Buffer.from(data,'base64');
    assert.equal(bytes.length,n);
    if(name==='Infrared'||name==='Ultraviolet')assert.ok(bytes.includes(0)&&bytes.includes(255));
    if(name==='Microwave'){
        let diff=0;
        for(let i=1;i<n;i++)diff+=Math.abs(bytes[i]-bytes[i-1]);
        assert.ok(diff/n<10&&diff/n>2);
    }
}
""")

    def test_planet_stellar_positions_and_constellation_flight(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {spaceView}=await import('./qml/components/engine/RelationCloudSpaceView.js');
const {bodies,landmarks,sources,relative,world,pc,ly,flightScale,fly,location}=await import('./qml/components/engine/RelationCloudCosmos.js');
const {visit}=await import('./qml/components/engine/RelationCloudPlanet.js');
const {cities}=await import('./qml/components/engine/RelationCloudCities.js');
const sky=spaceView({value:null},()=>{},{width:1280,height:720,type:T.HalfFloatType});
const points=sky.scene.children.find(m=>m.isPoints);
const buffer=points.geometry.attributes.position;
assert.ok(sky.scene.children.length<=landmarks.length+2);
assert.equal(sources.length,6805); // 6805 HYG rows, one unresolved pair, plus the Sun
assert.equal(new Set(sources.map(o=>o.p.join(','))).size,sources.length);
assert.equal(buffer.count,sources.length);
for(const o of sources){
    const xyz=new T.Vector3().fromBufferAttribute(buffer,o.point).toArray();
    assert.ok(o.radius>0&&Number.isFinite(o.radius));
    assert.equal(bodies[o.index],o);
    for(let i=0;i<3;i++)assert.equal(xyz[i],Math.fround((o.p[i]-bodies[1].p[i])/pc));
}
const star=name=>sources.find(o=>o.name===name);
const axis=world([0,0,1]),dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
for(const name of [...cities.slice(0,12).map(c=>c.sign.toLowerCase()),'orions bälte','karlavagnen','lilla björnen']){
    const {space,frame}=visit(name);
    assert.equal(bodies[space.anchor].name,'jorden');
    assert.equal(space.field,name);
    assert.ok(dot(frame[1],axis)>0);
    const target=star(location(space).split('@').at(-1));
    const ray=relative(target,space);
    assert.ok(dot(frame[2],ray)/Math.hypot(...ray)<-.999999999);
}
const belt=visit('orions bälte'),{space,frame}=belt;
const [left,centre,right]=['alnitak','alnilam','mintaka'].map(star);
assert.ok(dot(frame[0],relative(left,space))<0);
assert.ok(dot(frame[0],relative(right,space))>0);
for(const [o,ra,dec] of [[left,85.19,-1.943],[centre,84.053,-1.202],[right,83.002,-.299],
    [star('sirius'),101.287,-16.716],[star('zeta1'),49.442,-62.575],[star('zeta2'),49.553,-62.506]]){
    const a=ra*Math.PI/180,b=dec*Math.PI/180;
    const dir=world([Math.cos(a)*Math.cos(b),Math.sin(a)*Math.cos(b),Math.sin(b)]);
    const ray=relative(o,space);
    assert.ok(dot(dir,ray)/Math.hypot(...ray)>Math.cos(.002*Math.PI/180),o.name);
}
// Follow the centre star through the changing foreground with Shift+Up at 60 Hz.
const range=()=>Math.hypot(...relative(centre,space));
const initial=range();
assert.ok(initial/ly>1900&&initial/ly<2000);
for(let i=0;i<4000&&range()>3*centre.radius;i++){
    const step=flightScale(space)*4*2.35/60;
    fly(space,frame[2].map(x=>-x*step));
}
assert.equal(bodies[space.anchor],centre);
assert.ok(range()>centre.radius&&range()<=3*centre.radius);
assert.ok(dot(frame[2],relative(left,space))>0&&dot(frame[2],relative(right,space))>0);
sky.update({...belt,yaw:0},1);
assert.equal(points.material.uniforms.resolved.value,centre.point);
assert.equal(points.material.uniforms.blend.value,1);
assert.equal(sky.scene.children.filter(m=>m.visible&&m.material.uniforms.kind?.value===1).length,1);
assert.equal(buffer.version,0);
""")

    def test_planet_flight_controls_moon_shapes_and_boost(self):
        self.run_js(r"""
{
const C=await import('./qml/components/engine/RelationCloudCosmos.js');
const {installSurvey}=await import('./qml/components/engine/RelationCloudSurvey.js');
const {gunzipSync}=await import('node:zlib');
const bytes=gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin'));
installSurvey(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength));
const {openAquarius}=await import('./qml/components/engine/RelationCloudAquarius.js');
const {sceneNavigation}=await import('./qml/components/engine/RelationCloudSceneCamera.js');
const {camera}=await(await openAquarius()).resolve('@strand',xs=>xs[0]);
globalThis.window={addEventListener(){}};
let frame;
globalThis.requestAnimationFrame=callback=>{frame=callback;return 1;};
globalThis.cancelAnimationFrame=()=>{frame=null;};
const nav=sceneNavigation({addEventListener(){}},()=>null,()=>{});
nav.set({...camera,island:true});
const key=(name,x=1)=>nav.input('key',x,0,name);
const range=()=>Math.hypot(...nav.view.space.delta)/C.current(nav.view.space).radius;
function hold(name,n){
    key(name);
    const now=performance.now();
    for(let i=1;i<=n;i++)frame(now+i*50);
    key(name,0);frame(now+(n+1)*50);
}

const norm=v=>Math.hypot(...v);
const height=()=>{const s=nav.view.space;return norm(s.delta)-C.surfaceRadius(C.current(s),s.delta,s);};
const tap=k=>{key(k);key(k,0);};
assert.equal(C.moons.length,66);
assert.equal(new Set(C.moons.map(m=>m.naif)).size,66);
assert.match(C.moonList('jupiter'),/@europa/);
assert.equal(C.lookup('atlas').type,1);
assert.equal(C.lookup('saturnus atlas').naif,615);
for(const m of C.moons){
    assert.equal(C.lookup(m.name),m);
    assert.ok(C.approach(m.name));
    assert.ok(nav.visit(m.name)&&C.current(nav.view.space)===m,m.name);
    for(const days of [0,20,-90,0]){
        const space={anchor:m.parentIndex,days,delta:[0,0,0]};
        assert.ok(norm(C.relative(m,space))>C.current(space).radius+m.radius,m.name);
        if(m.semiaxes)for(const [j,axis] of C.bodyFrame(m,space).entries())
            assert.ok(Math.abs(C.surfaceRadius(m,axis,space)-m.semiaxes[j])<.001);
    }
}
assert.deepEqual(C.lookup('phobos').semiaxes,[13000,9100,11400]);
assert.ok(Math.abs(norm(C.relative(C.lookup('europa'),{anchor:5,delta:[0,0,0]}))/1000-671100)<7000);
for(const n of ['sol','sirius','trappist-1','cartwheel / s10','jupiter','saturnus','phobos']){
    assert.ok(nav.visit(n),n);
    const target=C.current(nav.view.space);
    tap('g');key('shift');hold('w',130);
    const s=nav.view.space;
    assert.equal(C.current(s).index,target.index,n);
    assert.ok(s.skimming&&height()>0,n);
    const initial=s.delta.slice();
    // A fresh Shift run now ramps up from walking speed.
    hold('w',75);
    assert.ok(norm(s.delta.map((x,i)=>x-initial[i]))>.01*target.radius);
    assert.ok(Math.abs(height()/norm(s.delta)-.003/1.003)<1e-8);
    const departure=s.delta.slice();
    key('shift',0);hold('arrowdown',35);
    const retreat=norm(s.delta.map((x,i)=>x-departure[i]));
    assert.ok(!s.skimming&&retreat>3.9&&retreat<4.2,n+' '+retreat);
    key('shift');hold('arrowdown',100);key('shift',0);
    assert.ok(height()>.03*target.radius,n);
    nav.visit(n);
    hold('w',370);
    assert.ok(height()>=.99,n);
    hold('s',30);assert.ok(height()>.04*target.radius,n);
}
function inputDistance(pressed){
    nav.visit('sol');tap('g');nav.input('look',0,-70);
    const v=nav.view,xyz=v.space.delta.slice(),pitch=v.pitch;
    for(const k of pressed)key(k);
    const now=performance.now();frame(now+50);
    for(const k of pressed)key(k,0);
    assert.equal(v.pitch,pitch);
    if(!pressed.includes('w'))assert.equal(v.actor.trim,0);
    return norm(v.space.delta.map((x,i)=>x-xyz[i]));
}
const forward=inputDistance(['shift','w']);
// First step is now centimetres at a billion-metre solar offset.
assert.ok(Math.abs(forward-2.35*.05)<.00005);
assert.ok(Math.abs(inputDistance(['shift','space','w'])-forward)<.000001);
assert.ok(Math.abs(inputDistance(['shift','space'])-forward)<.000001);
nav.visit('omloppsbana');tap('p');
assert.equal(nav.view.actor.ride,'racer');
key('shift');key('w');
const now=performance.now();
let last=0;
for(let i=1;i<=3700;i++){
    frame(now+i*50);
    const speed=nav.view.actor.velocity;
    assert.ok(speed>last&&Number.isFinite(speed));last=speed;
    if(i===1)assert.ok(Math.abs(speed/.05-3*19)<.1);
    if(i===600)assert.ok(Math.abs(speed*3.6-12000)<.001);
    if(i<3600)assert.ok(speed<C.lightSpeed);
    if(i===3600)assert.ok(Math.abs(speed-C.lightSpeed)<.01);
    assert.ok(Math.abs(height()-400000)<.01);
}
assert.ok(last>C.lightSpeed);
const end=nav.view.space.delta.slice();
key('shift',0);frame(now+185050);
assert.ok(nav.view.actor.velocity<last);
key('w',0);tap('p');assert.ok(!nav.view.actor.ride);
// Uneven frames cross both thresholds inside a step. Position and speed
// must match, even after hundreds of orbits.
nav.visit('omloppsbana');tap('p');key('shift');key('arrowup');
const epoch=performance.now();
frame(epoch+50);
for(let ms=50;ms<185000;){
    ms=Math.min(185000,ms+37);frame(epoch+ms);
}
assert.ok(Math.abs(nav.view.actor.velocity-last)<.01);
assert.ok(norm(nav.view.space.delta.map((x,i)=>x-end[i]))<.01);
key('shift',0);key('arrowup',0);tap('p');
}
""", timeout=110)

    def test_planet_light_gravity_and_reversible_orbits(self):
        self.run_js(r"""
{
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {spaceView}=await import('./qml/components/engine/RelationCloudSpaceView.js');
const C=await import('./qml/components/engine/RelationCloudCosmos.js');
const {au,bodies,relative,localPhysics,starlight,positionAt,approach,setOrbitTick}=C;
const sun=bodies[1],earth=C.lookup('jorden'),space={anchor:0,band:0,delta:[0,0,1.3e7]};
const length=v=>Math.hypot(...v);
assert.equal(starlight(sun,au),1);
assert.equal(starlight(sun,2*au),.25);
assert.ok(starlight(C.lookup('sirius'),au)>20);
assert.equal(starlight({radius:2*sun.radius,value:5772},2*au),1);
assert.ok(Math.abs(au/299792458-499.004783836)<1e-8);
const sky=spaceView({value:null},()=>{},{width:1280,height:720,type:T.HalfFloatType});
const view={space,frame:C.faceSun(space),yaw:-.073,pitch:-.177};
function expose(v){
    sky.update(v,3);
    return sky.scene.children.find(m=>m.isPoints).material.uniforms.skyGain.value;
}
const home=expose(view);
assert.ok(home>0&&home<.003);
const halo=sky.scene.children.find(m=>m.material.uniforms.beam);
assert.ok(halo.visible);
assert.equal(expose({...view,yaw:Math.PI}),1);
assert.ok(!halo.visible);
assert.equal(expose({...view,space:{...space,band:1}}),1);
// Pan in 1 mrad increments (about one pixel at the edge). Test a limb
// several hundred pixels wide as well as an unresolved sun. This catches
// a screen-edge cutoff even if a centre-of-frame flux test passes.
for(const radii of [1.003,3.2,5.5,215,2150]){
    const s={anchor:1,band:0,delta:[0,0,radii*sun.radius]},frame=C.faceSun(s);
    const limb=Math.atan(.55*16/9)+Math.asin(1/radii);
    let last=0,steps=0;
    for(let i=-150;i<=460;i++){
        const yaw=limb+i*.001;
        const gain=expose({space:s,frame,yaw,pitch:0});
        if(i>-150)assert.ok(gain>=last-1e-10&&gain-last<.025,[radii,i,gain,last].join(' '));
        if(i<=0&&radii<6)assert.ok(gain>0&&gain<.001);
        if(gain>.05&&gain<.95)steps++;
        last=gain;
    }
    assert.ok(steps>=60&&last>.9999);
}
const away={...view,space:{anchor:1,band:0,delta:view.frame[2].map(x=>x*100*au)}};
assert.ok(expose(away)>.9);
globalThis.XMLHttpRequest=class {open(){} send(){}}; // No texture I/O for the geometry test.
const eclipse={anchor:earth.index,band:0,delta:relative(earth,{anchor:1,delta:[0,0,0]}).map(x=>x*.0002)};
assert.equal(expose({...view,space:eclipse,frame:C.faceSun(eclipse)}),1);
assert.equal(halo.visible,false);
// Sum of vector accelerations around the Sun and the static clock ratio.
const sample=mul=>localPhysics({anchor:1,band:0,delta:[0,0,sun.radius*mul]});
const g=sample(2).gravity;
assert.ok(g[2]<-68&&Math.abs(g[0])<1e-4);
assert.ok(Math.abs(length(g)/length(sample(4).gravity)-4)<1e-6);
assert.ok(sample(2).clock<sample(4).clock);
assert.ok(Math.abs(localPhysics(approach('sgr').space).clock-Math.sqrt(18/19))<1e-10);
const planets=bodies.filter(o=>o.elements);
assert.equal(planets.length,8);
const original=planets.map(o=>o.p.slice());
const epoch=()=>planets.map(o=>relative(o,space));
const start=epoch(),firstSun=relative(sun,space);
assert.ok(setOrbitTick(space,91*60));
const quarter=epoch();
assert.ok(length(relative(sun,space).map((x,i)=>x-firstSun[i]))>1.3*au);
assert.ok(length(relative(earth,space))<1.9e9);
assert.ok(length(relative(C.lookup('månen'),{...space,anchor:earth.index,delta:[0,0,0]}))<4.1e8);
assert.ok(setOrbitTick(space,-365*60));
for(const p of planets)assert.ok(length(positionAt(p,space).map((x,i)=>x-p.p[i]))>1e8);
assert.ok(setOrbitTick(space,91*60));assert.deepEqual(epoch(),quarter);
assert.ok(!setOrbitTick(space,20000*60));assert.deepEqual(epoch(),quarter);
const observer={...space,anchor:1,delta:relative(earth,{...space,anchor:1,delta:[0,0,0]})};
observer.delta[0]+=3*earth.radius;
const before=relative(sun,observer);
C.fly(observer,[0,0,0]);
assert.equal(observer.anchor,earth.index);
assert.ok(length(relative(sun,observer).map((v,i)=>v-before[i]))<.001);
assert.ok(setOrbitTick(space,0));
assert.deepEqual(epoch(),start);assert.equal(expose(view),home);
assert.deepEqual(planets.map(o=>o.p),original);
}
""")

    def test_planet_continuous_space_and_gas_reuse(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {spaceView}=await import('./qml/components/engine/RelationCloudSpaceView.js');
const {bodies,transfer,faceSun,relative}=await import('./qml/components/engine/RelationCloudCosmos.js');
const {planetFrame}=await import('./qml/components/engine/RelationCloudPlanet.js');
const sky=spaceView({value:null},()=>{},{width:1280,height:720,type:T.HalfFloatType});
const space={anchor:0,band:0,delta:[0,transfer-2,0]};
const view={space,frame:planetFrame(0,0),pitch:.48,yaw:-.514};
const c=new T.PerspectiveCamera();
c.rotation.set(view.pitch,-view.yaw,0,'YXZ');
const sun=new T.Vector3(...bodies[1].p).normalize();
let work=0;
const renderer={setRenderTarget(){},render(m){if(m!==sky.scene)work++;}};
sky.update(view,0,c,sun);sky.render(renderer);
const seen=sky.camera.quaternion.clone();
const initial=work;
assert.ok(initial>0,'the gas field is visible before the orbital handoff');
space.delta[1]+=4;
assert.equal(sky.update(view,1),false);
sky.render(renderer);
assert.ok(seen.angleTo(sky.camera.quaternion)<1e-6);
assert.equal(work,initial,'reuse the same projections across the origin change');
const star=sky.scene.children.find(m=>m.isPoints);
assert.equal(star.geometry.attributes.position.version,0);
const disk=sky.scene.children.find(m=>m.material.uniforms.kind?.value===1&&m.visible);
assert.ok(disk&&disk.material.uniforms.rect.value.z<.02,'bound solar fragments to the corona');
view.pitch=-1.52;
assert.equal(sky.update(view,2),true,'retain the actual terrain on return');
sky.render(renderer);assert.ok(work>initial,'turning refreshes rays');
space.band=1;
assert.equal(sky.update(view,3),false);assert.equal(star.visible,false);
const target=relative(bodies[1],space),frame=faceSun(space);
assert.ok(frame[2].every((v,i)=>Math.abs(v+target[i]/Math.hypot(...target))<1e-9));
""")

    def test_planet_light_pass_and_baked_sky(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {lightPass}=await import('./qml/components/engine/RelationCloudLightPass.js');
const {bakeSky,model}=await import('./qml/components/engine/RelationCloudBiomeModels.js');
const {flock}=await import('./qml/components/engine/RelationCloudFlock.js');
const pass=lightPass(1280,720,2),scene=new T.Scene(),camera=new T.PerspectiveCamera(57,16/9,.025,9200);
const targets=[],renders=[];
const renderer={setRenderTarget:t=>targets.push(t),render:m=>renders.push(m)};
camera.position.set(1,2,-3);camera.updateMatrixWorld();
pass.draw(renderer,scene,camera,{night:0});
assert.deepEqual(targets.map(t=>t?[t.width,t.height]:null),[[1280,720],[640,360],null]);
assert.ok(targets[0].depthTexture.isDepthTexture);
assert.equal(targets[0].samples,2);
assert.equal(renders[0],scene);assert.equal(renders[1].material.defines.GROVE,undefined);
scene.userData.canopy={sun:new T.Vector3(1,0,0),pv:new T.Matrix4(),offset:4095,
    shadow:new T.DepthTexture(2,2),mist:1,haze:.5,volume:{value:new T.Data3DTexture()},clock:{value:3}};
camera.near=.1;camera.updateProjectionMatrix();pass.draw(renderer,scene,camera,{night:.25});
assert.equal(renders[4].material.defines.GROVE,1);
assert.deepEqual([targets[5].width,targets[5].height],[640,360]);
assert.equal(renders[6].material.defines.HIGHLAND,1);
assert.equal(renders[6].material.uniforms.veilMap.value,targets[5].texture);
assert.equal(renders[6].material.uniforms.hasVeil.value,true);
const u=renders[4].material.uniforms;
assert.deepEqual(u.clipRange.value.toArray(),[.1,9200]);
assert.equal(u.viewToSun.value.elements[13],4097);
assert.equal(u.shade.value,scene.userData.canopy.shadow);
assert.equal(u.daylight.value,.75);
pass.draw(renderer,scene,camera,{night:1});
assert.equal(renders[8],renders[1]);
const planes=new T.BufferGeometry();
planes.setAttribute('position',new T.Float32BufferAttribute([
    -.1,0,-.1, .1,0,-.1, .1,0,.1, -.1,0,.1, -2,.25,-2, 2,.25,-2, 2,.25,2, -2,.25,2],3));
planes.setAttribute('paint',new T.Float32BufferAttribute(new Float32Array(24).fill(1),3));
planes.setIndex([0,2,1,0,3,2,4,6,5,4,7,6]);planes.computeVertexNormals();
bakeSky(planes);
assert.ok(planes.attributes.paint.getX(0)<.8);
assert.equal(planes.attributes.paint.getX(4),1);
// The eleven textured rachises replace thousands of individually modelled
// pinnae. Check curvature, atlas registration and the vertex budget together.
const fern=model('fern'),sprays=fern.userData.sprays;
assert.equal(sprays.length,11);
assert.ok(sprays.every(s=>s.steps>=7&&s.cols===3&&s.layer===9));
assert.ok(fern.attributes.position.count<=300);
for(const s of sprays){
    const p=fern.attributes.position,i=s.first+1;
    assert.ok(p.getY(i+3*s.cols)>.5*(p.getY(i)+p.getY(i+s.steps*s.cols)));
    assert.equal(fern.attributes.botanical.getX(i),10);
    assert.equal(fern.attributes.uv.getY(i),0);
    assert.equal(fern.attributes.uv.getY(i+s.steps*s.cols),1);
}
for(const kind of ['pine','broad','palm','poplar','jungle','sorrel','rosette','tuft','oats','flowers','crown-pine','crown-broad']){
    const g=model(kind),a=g.attributes;
    assert.ok(g.userData.sprays.length>0,kind);
    assert.ok(a.position.array.every(Number.isFinite)&&a.normal.array.every(Number.isFinite));
    assert.equal(a.botanical.count,a.position.count);
    assert.ok(a.botanical.array.every(x=>x<=13));
    assert.ok(g.index.array.every(i=>i<a.position.count));
}
assert.equal(model('crown-pine').index.count/3,16);
assert.ok(model('tuft').index.count/3<=12);
const roles=new Set(model('civic-stall').attributes.motionType.array);
for(const id of [24,26,27,28,29])assert.ok(roles.has(id));
const herd=flock(14,1,16,{speed:.24,flat:true,spacing:1.28}),p=herd.pos;
for(let t=0;t<300;t++){
    herd.advance(t/30);
    for(let i=0;i<p.length;i+=3)for(let j=0;j<i;j+=3)
        assert.ok(Math.hypot((p[i]-p[j])*12,(p[i+2]-p[j+2])*8)>1.24);
}
""")

    def test_planet_geodesics_relief_and_camera(self):
        self.run_js(r"""
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {radius,divisions,travel,pace,planetFrame,planetVertex,remoteGround}=await import('./qml/components/engine/RelationCloudPlanet.js');
const {planetaryView}=await import('./qml/components/engine/RelationCloudPlanetView.js');
const initial=planetFrame(0,0);
for(const altitude of [0,80,480,100000]){
    assert.equal(pace(altitude,true),4*pace(altitude,false));
    let frame=initial;
    for(let i=0;i<720;i++){
        frame=travel(frame,0,Math.PI*(radius+altitude)/360,altitude);
        for(let a=0;a<3;a++){
            assert.ok(Math.abs(Math.hypot(...frame[a])-1)<1e-10);
            assert.ok(Math.abs(frame[a].reduce((s,c,k)=>s+c*frame[(a+1)%3][k],0))<1e-10);
        }
        if(i===359)assert.ok(frame[1][1]<-.99999);
    }
    assert.ok(Math.abs(frame[1][2])<1e-10 && frame[1][1]>.99999);
}
assert.ok(pace(380,false)>pace(17,false));
assert.equal(pace(1e8,true),pace(1e7,true));
for(const pole of [radius,-radius])assert.ok(planetFrame(0,pole).flat().every(Number.isFinite));
const scene=new T.Scene(),camera=new T.PerspectiveCamera(),coast=new T.Group();
scene.add(new T.Group(),coast);
const uniforms={observer:{value:new T.Vector4()},p:{value:new Float32Array(96)}};
const place=planetaryView(scene,uniforms,'');
const pose={frame:initial,x:0,y:1.52,z:0,pitch:-Math.PI/2,yaw:0};
for(const y of [1.52,110,210,12000,50000,23]){
    place(camera,{...pose,y});
    assert.ok(camera.near>0 && camera.near<y && camera.far>y+2*radius);
    assert.ok(Math.abs(camera.position.y-y)<1e-9);
    assert.ok(camera.getWorldDirection(new T.Vector3()).y<-.999);
    assert.equal(coast.visible,y<12000);
}
let dry=0;
for(let a=0;a<3;a++)for(const sign of [-1,1])for(let i=0;i<=divisions;i+=6){
    const p=planetVertex(a,sign,i,42).slice(0,3);
    const len=Math.hypot(...p),alt=remoteGround(p.map(x=>x/len));
    assert.ok(Math.abs(alt-Math.max(0,len-radius))<1e-6);
    if(alt>1)dry++;
}
assert.ok(dry>5);
assert.equal(remoteGround(initial[1]),0);
// Leave the local cap, cross a streaming boundary, then revisit the
// very same slope. Anchors are stable in globe space even after unloading.
const visit=frame=>place(camera,{...pose,frame,y:remoteGround(frame[1])+3.8});
const P=await import('./qml/components/engine/RelationCloudPlanet.js');
assert.equal(radius,6371000);
assert.ok(Math.abs(2*Math.PI*radius-40030000)<1000);
assert.ok(Math.abs(Math.sqrt(1.7*(2*radius+1.7))-4654)<1);
assert.ok(2*radius/(divisions*P.finest)<.51);
assert.ok(P.nearLagoon(planetFrame(81.99,0)[1]));
assert.ok(!P.nearLagoon(planetFrame(82.01,0)[1]));
// Cross an 8192 m chart boundary without reloading the same piece of land.
function sampleChart(x){
    const frame=planetFrame(x,0);
    const y=remoteGround(frame[1])+6;
    place(camera,{...pose,frame,y});
    const origin=uniforms.chartOrigin.value.clone();
    const expected=new T.Vector3(...frame[1]).multiplyScalar(radius+y);
    assert.ok(camera.position.clone().add(origin).distanceTo(expected)<1e-7);
    const tiles=scene.getObjectByName('Planet').children;
    return {origin,tiles:new Map(tiles.map(tile=>[tile.name,{
        mesh:tile,
        vertex:new T.Vector3().fromBufferAttribute(tile.geometry.attributes.position,0)
            .add(tile.position).add(origin)
    }]))};
}
const left=sampleChart(12287.98),right=sampleChart(12288.02);
assert.equal(right.origin.x-left.origin.x,8192);
let reused=0;
for(const [id,value] of left.tiles){
    const next=right.tiles.get(id);
    if(!next)continue;
    assert.equal(value.mesh,next.mesh);
    assert.ok(value.vertex.distanceTo(next.vertex)<1e-6);
    reused++;
}
assert.ok(reused>0);
const ridge=P.visit('stäpp').frame;
visit(ridge);
// The only separate field is mineral. Plants stream with the biosphere.
const cover=[scene.userData.rockField,scene.getObjectByName('straw')];
assert.equal(cover[1].parent.parent.name,'Biosphere');
const locations=()=>cover.map(mesh=>{
    assert.ok(mesh.visible&&mesh.count>0&&mesh.count<=mesh.instanceMatrix.count);
    const data=mesh.instanceMatrix.array.slice(0,mesh.count*16);
    assert.ok(data.every(Number.isFinite));
    return data;
});
const saved=locations();
visit(travel(ridge,18,0,0));
const nearby=locations();
for(let j=0;j<2;j++){
    const next=new Set();
    for(let i=12;i<nearby[j].length;i+=16)next.add(nearby[j][i]);
    let shared=0;
    for(let i=12;i<saved[j].length;i+=16)shared+=next.has(saved[j][i]);
    assert.ok(shared>saved[j].length/32);
}
visit(initial);
assert.ok(!cover[0].visible&&!scene.getObjectByName('Biosphere').visible);
visit(ridge);
assert.deepEqual(locations(),saved);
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
const chunks=root=>root.children.filter(m=>m.geometry?.attributes.pigment);
const birds=root=>root.children.find(m=>m.isGroup).children;
assert.deepEqual(birds(scene).map(m=>m.count),[43,1]);
for(let i=0;i<2;i++)assert.equal(birds(scene)[i].instanceMatrix,birds(mirror)[i].instanceMatrix);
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
// The sloop now travels independently of the buoy/bird batch.
assert.equal(moving,2);
assert.equal(tiles.at(-1),scene.userData.sloop);
assert.equal(scene.userData.sloop.frustumCulled,false);
assert.equal(tiles.at(-2).frustumCulled,false);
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

    def test_island_water_column_transport_and_shore_memory(self):
        self.run_js(r"""
const {shallowBasin,waterColumn,wakeSize:n,columnSize:w,columnLayers, surfSize, wakeField}
    =await import('./qml/components/engine/RelationCloudSurf.js');
const depth=new Float32Array(n*n).fill(1.48),foam=new Float32Array(n*n);
const modes=new Uint8ClampedArray(4*surfSize*surfSize).fill(128);
const centre=(n+1)*n/2,k=(w+1)*w/2;
for(let z=0;z<n;z++)depth[z*n+n/2+2]=0;
const basin=shallowBasin(n,depth);
const v=waterColumn(basin,depth,modes,0,foam,()=>-.08);
assert.equal(v.packed.length,w*w*columnLayers*4);
v.advance(0);assert.ok(v.packed.every(x=>x===0));
foam[centre]=1;basin.level[centre]=.1;basin.east[centre]=1;
v.advance(1/12);
assert.ok(v.packed[k*4]>0&&v.packed[k*4+2]===255);
foam[centre]=basin.level[centre]=0;
v.advance(2/12);
assert.ok(v.packed[(k+1)*4]>0,'current carries bubbles east');
assert.ok(v.packed[k*4+2]<255&&v.packed[k*4+2]>225,'exposed sand retains moisture');
assert.ok(v.packed[(k+3*w*w)*4+1]>0,'bed shear lifts sediment');
assert.ok(v.packed[(k+4*w*w)*4+1]===0,'no sediment through bottom');
assert.equal(v.packed[(k+2)*4],0,'dry face');
assert.equal(v.packed[(k+3)*4],0);
v.reset();assert.ok(v.packed.every(x=>x===0));
const a=wakeField(depth,modes,0,()=>1),b=wakeField(depth,modes,0,()=>1);
const emit=(t,touch)=>touch(1,.17,.15*Math.sin(7*t),.17,.23,.17);
a.update(4,emit);const rev=a.column.revision;
assert.equal(a.update(4,emit),false);assert.equal(a.column.revision,rev);
a.update(4.5,emit);for(let t=4;t<=4.5;t+=.125)b.update(t,emit);
assert.deepEqual(a.column.packed,b.column.packed);
assert.ok(a.column.packed.some((x,i)=>i%4===0&&x>0));
""")

    def test_planet_single_weather_and_reflection_budget(self):
        self.run_js(r"""
const {worldLighting,precipitation}=await import('./qml/components/engine/RelationCloudWeather.js');
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const lighting=worldLighting(),u=lighting.uniforms;
const group=new T.Group(),rain=precipitation(group,u),drops=group.children[0];
lighting.update({x:0,y:.3},'regn',1135,false,17);
const drift=u.windTrack.value.clone();
lighting.update({x:0,y:.3},'regn',1135,false,17.001);
assert.ok(Math.abs((u.windTrack.value.x-drift.x)*1000-drift.z)<.001);
assert.ok(Math.abs((u.windTrack.value.y-drift.y)*1000-drift.w)<.001);
assert.ok(u.solarVector.value.equals(u.shoreKey.value));
rain(u.weatherFX.value.x);assert.equal(drops.geometry.instanceCount,2048);
lighting.update({x:1,y:0},'regn',-1,true);
rain(u.weatherFX.value.x);assert.ok(!drops.visible);
assert.equal(u.rainCloud.value,1);
assert.ok(u.solarVector.value.y<0&&u.shoreKey.value.y>0);
const here=z=>lighting.coast({position:{x:0,y:1,z}},1,true);
assert.ok(here(0));assert.equal(u.coastDetail.value,1);
assert.ok(here(132));assert.equal(u.coastDetail.value,.5);
assert.ok(!here(180));assert.equal(u.coastDetail.value,0);
assert.ok(!lighting.coast({position:{x:0,y:0,z:0}},0,false));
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
// Validate both the quiet-cell fast path and the crest on the original
// 8-bit transfer function, including wet faces against a dry boundary.
for(let i=0;i<w.level.length;i++){
    assert.equal(w.packed[i*4+1],Math.max(0,Math.min(255,Math.round(128+768*w.level[i]))));
    assert.equal(w.packed[i*4+3],Math.round(255*w.foam[i]));
}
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
    assert.ok(nav.view.z < -64,'no old wall over the outer reefs');
    nav.input('reset');
    nav.input('key',1,0,'shift');
    hold('w',4);
    assert.ok(z-nav.view.z>1.75,'sprint from the beach');
    hold('space',78);
    assert.ok(nav.view.y-sea>904 && nav.view.y-sea<2544,'inside cloud shell');
    const cloud=nav.view.y;
    hold('space',50);
    assert.ok(nav.view.y-sea>30000,'free flight through the stratosphere');
    nav.input('look',0,800);
    assert.ok(nav.view.pitch<-1.56,'look straight down');
    hold('control',58);
    assert.ok(nav.view.y<cloud && nav.view.y>=sea,'return through atmosphere');
    nav.input('key',0,0,'shift');
    assert.ok(nav.visit('stim')&&nav.view.diving);
    hold('space',17);assert.ok(nav.view.y>sea&&!nav.view.diving);
    hold('control',34);
    assert.ok(nav.view.y<sea-.5&&nav.view.diving);
    assert.ok(nav.view.y>=islandHeight(g,nav.view.x,nav.view.z)+.17);
    hold('w',5);assert.ok(nav.view.z<36.4&&nav.view.diving);
    assert.ok(nav.visit('öken')&&!nav.view.diving);
    hold('control',110);assert.ok(nav.view.y>sea);
    assert.ok(nav.visit('fjord'));
    hold('control',160);
    assert.ok(nav.view.diving&&nav.view.y<sea);
    hold('space',110);
    assert.ok(!nav.view.diving&&nav.view.y>sea);
    nav.input('reset');
    nav.input('key',1,0,'shift');
    // At the transition the reference is still home. Once the flight
    // passes Earth the floating origin can move to a nearer body.
    const cosmos=await import('./qml/components/engine/RelationCloudCosmos.js');
    const initialUp=nav.view.frame[1].slice();
    hold('space',184);
    assert.equal(nav.view.space.anchor,0);
    assert.ok(Math.hypot(...nav.view.space.delta)>cosmos.transfer);
    hold('space',110);
    const home=cosmos.relative(cosmos.bodies[0],nav.view.space);
    const distance=Math.hypot(...home);
    assert.ok(distance>cosmos.au);
    assert.ok(Math.hypot(...home.map((x,j)=>x/distance+initialUp[j]))<1e-8);
    hold('control',190);
    assert.ok(!nav.view.space&&nav.view.y>sea);
    nav.input('key',0,0,'shift');
    assert.ok(nav.visit('sol'));
    const range=Math.hypot(...nav.view.space.delta);
    hold('w',14);
    assert.ok(Math.hypot(...nav.view.space.delta)<range);
    nav.input('key',1,0,'shift');
    hold('arrowright',5);
    hold('space',5);
    const at=nav.view.space.delta.slice();
    nav.input('key',1,0,'f');
    assert.deepEqual(nav.view.space.delta,at);
    nav.input('key',1,0,'shift');
    nav.input('key',1,0,'arrowup');
    frame(performance.now()+350);
    const remaining=Math.hypot(...nav.view.space.delta);
    assert.ok(remaining<Math.hypot(...at)&&remaining>.92*Math.hypot(...at),
        'a delayed sprint frame still approaches the Sun in a small step');
    nav.stop();
    assert.ok(nav.visit('delfin')&&!nav.view.diving&&!nav.view.space);
    assert.ok(nav.visit('uv')&&nav.view.space.band===3);
    nav.input('reset');assert.ok(!nav.view.space);
    handlers.blur();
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
