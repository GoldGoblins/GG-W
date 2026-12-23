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

    def test_qwen4_full_trit_codec_and_sparse_window(self):
        import importlib.util
        if not importlib.util.find_spec('numpy'):
            self.skipTest('NumPy required by the offline weight converter')
        from tools.world.import_qwen4_xyz import encode, decode, np
        # Exact bits including both signed zeros. Unsupported magnitudes
        # must fail closed instead of silently turning into other values.
        data=np.arange(65536,dtype="<u2")
        words=data[((data.astype("u4") & 32767)*2+(data>>15)) < 243**2]
        raw=words.tobytes()
        packed=encode(raw)
        self.assertEqual(decode(packed)[:len(words)].tobytes(),raw)
        self.assertEqual(decode(packed[2048:4096],1).tobytes(),raw[4096:8192])
        with self.assertRaises(ValueError):
            encode(b"\xff\xff")
        self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const Q=await gg('Qwen4Full'),{position}=await gg('TritMemory');
const stage=async b=>structuredClone(b,{transfer:[b]});
const mem=Q.qwen4Vault([0,1,3],stage);
const t=1_000_000_000_000,items=Array.from({length:3001},(_,i)=>i*191%248320);
items[3000]=248319;
await mem.save(t-3000,items);
assert.deepEqual(await mem.recall(t-3000),items);
assert.deepEqual(await mem.recall(t),[248319]);
await assert.rejects(mem.save(t,[1]));
await assert.rejects(mem.save(0,[1]));
await assert.rejects(mem.save(t+1,[1]));
await assert.rejects(mem.recall(12));
const window=Q.qwen4Window();
for(let i=0;i<5000;i++)window.append(i,i,i);
assert.equal(window.active().length,2112);
window.append(t-1,17,19);
assert.equal(window.active().length,65);
assert.equal(window.active().at(-1).value,19);
assert.equal(window.coordinate(t-1),4159);
assert.equal(window.coordinate(0),0);
assert.throws(()=>window.append(t-1,0,0));
const old=Q.qwen4Window(),key=new Float32Array(128).fill(1);
old.append(77,new Float32Array([1]),new Float32Array([5]),key);
old.append(t-1,key,key,key);
assert.equal(old.active().length,1);
assert.equal(old.active(new Float32Array(512).fill(1))[0].value[0],5);
assert.ok(old.coordinate(77)>64&&old.coordinate(77)<2112);
const buf=new Uint16Array(2048*17);
for(let i=0;i<buf.length;i++){
    const word=i%2===0?0x3f80:0xc000;
    const u=(word&32767)*2+(word>>15);
    buf[(i&~2047)+position(i&2047,i>>11)]=u%243+Math.floor(u/243)*256;
}
const part={format:'gg.xyz.qwen4.t10.v1',revision:'c93e56b88723044caa5fb44d752795e41f7a0cc8',
    file:'1.xyz',size:buf.byteLength,weights:{tiny:{offset:0,shape:[17,2048],dtype:'BF16',bytes:buf.byteLength}}};
const files={'1.json':new TextEncoder().encode(JSON.stringify(part)).buffer,'1.xyz':buf.buffer};
const io=(name,at,size)=>files[name].slice(at,at+size);
io.size=name=>files[name]?.byteLength||0;
const book=Q.qwen4Reader(io,position,[0,1,3]);
assert.deepEqual([...book.vector('tiny',32767,2)],[-2,1]);
assert.deepEqual([...book.mul('tiny',new Float32Array(2048).fill(1))],Array(17).fill(-1024));
assert.throws(()=>book.vector('tiny',buf.length-1,2));
assert.throws(()=>Q.qwen4Reader(io,position,[0,1,2]));
}
""")

    @unittest.skipUnless(os.environ.get('GG_TEST_AQUARIUS')=='1', 'Optional pinned Aquarius installation')
    def test_qwen4_xyz_router_and_replay(self):
        self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const {createOmni}=await gg('OmniBrain'),{qwen4Layers}=await gg('Qwen4Data');
const {position,logical}=await gg('TritMemory'),{omniSamples}=await gg('OmniSamples');
const {wasm}=await gg('Kernels'),K=await gg('Colony');
const ref=createOmni(),fast=createOmni();
assert.ok(await K.createColonyTools(wasm,null,null,await gg('OmniBrain')).start(fast));
assert.ok(fast.stats().routing.pbit&&fast.stats().routing.qbit);
assert.equal(qwen4Layers.length,40);
const original=fast.checkpoint(),volume=fast.checkVolume();
for(let layer=0;layer<40;layer++){
    const bytes=Uint8Array.from(atob(qwen4Layers[layer]),c=>c.charCodeAt(0));
    assert.equal(bytes.length,1024);
    for(let i=0;i<4096;i++){
        const page=layer*2+(i>>11),j=position(i&2047,page);
        assert.equal(logical(j,page),i&2047);
        assert.notEqual((bytes[(i>>11)*512+(j>>2)]>>(2*(j&3)))&3,3);
    }
    for(let l=0;l<6;l++){
        const start=64*(layer+1);
        const order=m=>Array.from({length:64},(_,i)=>m.router.schedule(l,start+i));
        const plan=order(fast);assert.deepEqual(plan,order(ref));
        assert.equal(new Set(plan).size,64);
        assert.ok(plan.every(i=>i>=0&&i<64));
    }
}
assert.equal(fast.qwen4('prov'),ref.qwen4('prov'));
assert.match(fast.qwen4('prov'),/88\/96 rätt/);
assert.match(fast.qwen4('vind 4 -2'),/40 projicerade lager · Öst–väst/);
assert.match(fast.qwen4('licens'),/Apache License/);
assert.match(fast.answer('Vad gör Qwen4?'),/Pbit · Qbit/);
assert.equal(fast.checkVolume().writes,volume.writes);
assert.deepEqual(fast.checkpoint(),original);
for(let i=0;i<817;i++)fast.step();
const state=fast.checkpoint();ref.restore(state);
for(let i=0;i<712;i++){fast.step();ref.step();assert.deepEqual(fast.activity,ref.activity);}
assert.deepEqual(fast.checkpoint(),ref.checkpoint());
assert.equal(fast.stats().routing.served,1529-384);
assert.ok(fast.stats().routing.ranked>0);
assert.equal(fast.audit(),ref.audit());
const broken=createOmni();
broken.restore(state);
broken.router.installVolume({put:src=>src.slice(1),stats:()=>({bytes:0})});
assert.throws(()=>broken.step(),/ROUTER_PBIT/);
assert.deepEqual(broken.checkpoint(),state);
const inputs=omniSamples.map(d=>d.slice(80).map(r=>[999,...r.slice(1)]));
assert.deepEqual(fast.router.predict(inputs),ref.router.predict(omniSamples.map(d=>d.slice(80))));
}
""")

    def test_colony_omni_rails_softspace_and_instruments(self):
        self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const K=await gg('Colony'),{wasm}=await gg('Kernels'),M=await gg('OmniBrain');
const q=await wasm('qbit'),p=await wasm('pbitNext'),shell=await wasm('softshell');
for(let n=2;n<=7;n++)for(const bit of [0,1]){
    const state=K.exactCircuit(q,n,K.paritySequence(n),bit);
    assert.ok(K.verifyParity(state).includes('paritet '+bit));
}
const bell=K.exactCircuit(q,2,['h@0','cx@0,1']);
assert.ok(bell.restored);
assert.deepEqual(bell.rows.map(r=>[r.bits,r.p]),[['00',.5],['11',.5]]);
for(const g of ['x','y','z','s','sdg','t','tdg','h','cx','cz','swap']){
    const token=['cx','cz','swap'].includes(g)?g+'@0,1':g+'@0';
    assert.ok(K.exactCircuit(q,2,['h@0',token],1).restored);
}
assert.deepEqual(K.exactCircuit(q,1,['h@0','z@0','h@0']).rows.map(r=>r.bits),['1']);
assert.throws(()=>K.exactCircuit(q,2,['cx@1,1']));
assert.throws(()=>K.exactCircuit(q,8,[]));
for(const [kind,args] of [['run',['1'+'0'.repeat(30),'x@7','s@4','prefix@6']],
    ['pair',['8,8','a.x@1','link@0,0','tick@4']],['packed',['10,10','mesh@3,5']]]){
    const c=K.sparseCircuit(q,kind,args);
    assert.ok(c.restored);assert.equal(c.probs.reduce((x,y)=>x+y),1);
}
assert.throws(()=>K.sparseCircuit(q,'run',['12','x@12']));
assert.equal(K.journal(p,shell,Array.from({length:128},(_,i)=>BigInt(i))).count,128);
const vol=K.pbitVolume(p),payload=Uint8Array.from({length:4096},(_,i)=>i&255);
assert.deepEqual(vol.put(payload),payload);
assert.throws(()=>vol.put(Uint8Array.of(7,8,9),()=>{throw Error('rejected')}),/rejected/);
assert.deepEqual(vol.read(),payload);
assert.throws(()=>vol.put(new Uint8Array(4097)));vol.clear();
const book=K.softspaceBook(vol);
book.save('Jord 🌍\nÅäö');book.save('@pi 8193');
assert.throws(()=>book.save('å'.repeat(2048)));
assert.deepEqual(book.read(),['@pi 8193','Jord 🌍\nÅäö']);
book.undo();assert.equal(book.read()[0],'Jord 🌍\nÅäö');book.clear();
assert.deepEqual(book.read(),['','']);
const max=3n**2048n;
for(const n of [1n,2n,8193n,20481n,57n*10n**42n,max-1n,max]){
    const x=vol.put(M.addressPage(n));
    assert.equal(x.length,512);assert.equal(M.pageAddress(x),n);
    const y=M.relatePage(x);
    assert.equal(y.total,Number((n-1n)%3n));assert.deepEqual(M.relatePage(y.page,true).page,x);
}
assert.throws(()=>M.addressPage(max+1n));assert.throws(()=>M.addressPage(0n));
assert.throws(()=>M.pageAddress(new Uint8Array(512).fill(255)));
vol.clear();
const ref=M.createOmni(),fast=M.createOmni(),geom=installation(736).geometry;
ref.bind(geom);fast.bind(geom);
const tools=K.createColonyTools(wasm,null,null,M);
assert.ok(await tools.start(fast));assert.ok(fast.stats().qbit);
for(let i=0;i<1000;i++){
    assert.equal(fast.step(),ref.step());
    for(const k of ['input','h','response','feature','values','scores','pred','ref','win'])
        assert.deepEqual(fast.signal[k],ref.signal[k]);
}
assert.deepEqual(fast.field.values,ref.field.values);
assert.deepEqual(fast.checkpoint(),ref.checkpoint());
const s=fast.checkVolume();
assert.equal(s.length,768+fast.stats().xyzBytes);
for(let i=0;i<s.weightPages;i++){
    const row=fast.weightPage(i);
    assert.deepEqual(M.addressPage(row.rank),row.page);
    const mixed=M.relatePage(row.page),back=M.relatePage(mixed.page,true);
    assert.equal(mixed.total,back.first);assert.deepEqual(back.page,row.page);
}
const saved=ref.checkpoint();fast.step();fast.restore(saved);
assert.deepEqual(fast.checkpoint(),saved);
const classic=M.createOmni();classic.restore(fast.checkpoint());
assert.deepEqual(classic.checkpoint(),saved);
const {omniSamples}=await gg('OmniSamples');
for(const [l,deck] of omniSamples.entries())for(const row of deck){
    const a=fast.evaluate(l,row),b=classic.evaluate(l,row);
    assert.deepEqual(a.values,b.values);assert.deepEqual(a.scores,b.scores);
}
const missing=K.createColonyTools(async()=>{throw Error('offline')});
assert.equal(await missing.start(classic),false);assert.equal(classic.stats().qbit,false);
assert.deepEqual(classic.checkpoint(),saved);
const w=K.simulateWater(await wasm('droplets'),8);assert.ok(w.divergence<1e-8);
assert.equal(w.points.length,2048);
for(const img of [K.renderLight(await wasm('liquidlight')),K.renderBrot(await wasm('brot'),'julia')]){
    assert.equal(img.pixels.length,img.w*img.h*4);
    assert.ok(new Set(new Uint32Array(img.pixels.buffer)).size>12);
}
}
""")

    @unittest.skipUnless(os.environ.get('GG_BENCH_OMNI')=='1', 'Optional local Omni timing')
    def test_omni_rails_timing(self):
        print(self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const K=await gg('Colony'),{wasm}=await gg('Kernels'),M=await gg('OmniBrain');
const codes=K.qbitRails(await wasm('qbit')),p=await wasm('pbitNext');
const train=[[],[],[]],predict=[[],[],[]],geom=installation(736).geometry;
const median=series=>series.slice().sort((x,y)=>x-y)[Math.floor(series.length/2)];
for(let r=0;r<14;r++){
    let saved,values;
    for(const mode of [r%3,(r+1)%3,(r+2)%3]){
        const net=M.createOmni();
        net.bind(geom);
        if(mode)net.installVolume(K.pbitVolume(p));
        if(mode===2)net.installRails(codes);
        let t=performance.now();
        for(let i=0;i<1000;i++)net.step();
        if(r>=3)train[mode].push(performance.now()-t);
        if(saved){
            assert.deepEqual(net.checkpoint(),saved);
            assert.deepEqual(net.field.values,values);
        }
        saved=net.checkpoint();values=net.field.values.slice();
        t=performance.now();
        for(let i=0;i<4000;i++)net.evaluate(0,[-1,i,27]);
        if(r>=3)predict[mode].push(performance.now()-t);
    }
}
console.log(JSON.stringify({runtime:process.version,modes:['XYZ','XYZ+Pbit','XYZ+Pbit+rails'],
    train1000ms:train.map(median),predict4000ms:predict.map(median)}));
}
"""))

    def test_omni_shared_hyperspace_and_growth(self):
        self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const {createOmni,fusion}=await gg('OmniBrain'),{omniSamples:decks}=await gg('OmniSamples');
const {studentPage,studentResponse}=await gg('Brain');
const {labMemory}=await gg('LabMemory');
const model=C.createModel(installation(128),vocab,{hidden:5,seed:42}),copy=structuredClone(model);
const store=labMemory(model);
const net=createOmni(),portable=createOmni(),x=Int8Array.from({length:16},(_,i)=>i%7-3),g=fusion(x);
assert.deepEqual(studentPage(),net.fixed.slice(0,2048));
for(let i=0;i<3;i++){
 const y=studentResponse(net.fixed.subarray(1024*i),0,x);
 assert.deepEqual([...g.response.slice(i*16,i*16+16)],[...y.out]);
 assert.ok(y.out.some(v=>v!==0));
}
for(const [i,d] of decks.entries()){
 assert.equal(d.length,96);assert.equal(new Set(d.map(row=>row.slice(1).join())).size,96);
 for(const row of d.slice(64))assert.equal(net.observe(i,row),false);
}
function held(){
 return decks.map((d,i)=>d.slice(80).filter(row=>{const y=net.evaluate(i,row);return y.pred===y.ref;}).length);
}
const before=held(),initial=net.stats();
const check=createOmni(),start=check.checkpoint();
assert.match(check.findProgram('waterAt'),/Thermodynamics/);
assert.match(check.findProgram('WATERAT'),/Thermodynamics/);
assert.equal(check.findProgram('missing_api_xyz').split(' ')[0],'0');
check.query('vind 4 -2');
check.answer('fri text',true);
assert.equal(check.stats().pendingAnswers,0);
const hidden=decks[0][65];
check.query('vind '+(hidden[1]/100)+' '+(hidden[2]/100),true);
assert.equal(check.stats().pendingAnswers,0);
for(let n=0;n<3;n++)check.answer('vind 4 -2',true);
assert.equal(check.stats().pendingAnswers,1);
assert.deepEqual(check.checkpoint(),start);
for(let n=0;n<4;n++){
 const changed=check.step(),a=check.activity;
 assert.equal(['added','replaced'].includes(a.outcome),changed);
 assert.ok(a.file.startsWith('RelationCloud'));
}
const score=check.stats();
assert.equal(score.pendingAnswers,0);
assert.equal(score.reviewed,1);
assert.equal(score.lastReview.ref,'Öst–väst');
assert.ok(score.elapsed>=0);
assert.equal(score.domains.reduce((n,d)=>n+d.correct,0),score.correct);
assert.ok(score.domains.every(d=>d.total===16));
for(let i=0;i<32;i++)check.query('gaia prov '+i,true);
assert.equal(check.stats().pendingAnswers,8);
check.clearReviews();
assert.equal(check.stats().pendingAnswers,0);
check.restore(start);
assert.equal(check.stats().reviewed,0);
assert.equal(check.activity,null);
net.attach(store);
net.train(false,0);assert.equal(net.stats().trials,0);
let best=initial.correct;
for(let i=0;i<768;i++){
 const accepted=net.step();
 assert.equal(accepted,portable.step());
 if(!accepted)continue;
 const s=net.stats();
 assert.ok(s.correct>=best);best=s.correct;
 assert.ok(s.xyzBytes<=32768&&s.cloudBytes>0);
 assert.deepEqual(net.units,portable.units);
}
assert.deepEqual(model,copy);
const after=held(),sum=list=>list.reduce((a,b)=>a+b,0);
assert.ok(sum(after)>sum(before)&&best>initial.correct);
assert.ok(net.stats().neurons>initial.neurons&&net.stats().domains.every(d=>d.added));
assert.equal(store.stats().writes,net.stats().version+1);
const result=store.read();assert.ok(store.undo());assert.notDeepEqual(store.read(),result);
assert.equal(net.observe(0,[0,NaN,15]),false);
assert.equal(net.observe(0,[-1,4217,2901]),true);
net.train(true,1);net.train(true,330);net.train(false,660);
assert.equal(net.stats().trials,770);assert.equal(net.stats().playing,false);
assert.match(net.query('vind 4 -2'),/Öst–väst/);assert.equal(net.query('vad är klockan'),null);
assert.match(net.query('vatten 293 101 0'),/Flytande vatten/);
assert.throws(()=>net.query('vatten 293 0 0'),RangeError);
const studio=(await gg('LabStudio')).createLabStudio({head:()=>model,enabled:()=>({checked:true}),fileSize:()=>0,active:()=>true});
assert.match(studio.catalogueQuestion('gaia cell 123'),/123 \/ 124/);
assert.match(studio.catalogueQuestion('bana 2 100'),/Jorden · dag -15300/);
assert.match(studio.catalogueQuestion('bana 0 4096'),/4095/);
assert.match(studio.quick('vind 4 -2').answer,/Öst–väst/);
assert.match(await studio.command('omni vatten 293 101 0'),/Vatten/);
console.log('OMNI',before,after,best);
}
""")

    def test_text_workers_start_without_terrain_and_camera(self):
        # Follow static relative imports only. Loading a scene later is allowed.
        import re
        from pathlib import Path
        engine = Path(__file__).resolve().parents[1] / "qml/components/engine"
        pending = [engine / ("RelationCloud" + name + ".js") for name in ("ContextWorker", "Aquarius")]
        loaded = set()
        imports = re.compile(r"""^\s*(?:import|export)\s+(?:(?:[^;'"\x60]*?)\bfrom\s*)?['"](\.[^'"]+)['"]""", re.M)
        while pending:
            module = pending.pop()
            if module in loaded:
                continue
            loaded.add(module)
            self.assertNotIn(module.name, {"RelationCloudSceneCamera.js", "RelationCloudCoast.js",
                                           "RelationCloudSwedenData.js", "RelationCloudReliefData.js"})
            if module.is_file():
                text = module.read_text(encoding="utf-8")
                pending.extend((module.parent / name).resolve() for name in imports.findall(text))
        self.assertIn(engine / "RelationCloudContext.js", loaded)

    def test_omni_in_place_cloud_compares_every_point_and_reloads(self):
        self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const THREE=await import('./qml/knowledge-cell/vendor/three.module.js');
const {omni,createOmni}=await gg('OmniBrain'),reference=createOmni();
const {createCloudLight}=await gg('OmniLight'),scene=installation(736),g=scene.geometry;
const {positions}= (await gg('Geometry')).observeGeometry(g,scene.time);
const original=positions.slice(),group=new THREE.Group(),caption={};
const points=new THREE.BufferGeometry(),view=createCloudLight(THREE,group,caption);
points.setAttribute('position',new THREE.BufferAttribute(positions,3));
points.setAttribute('color',new THREE.BufferAttribute(new Float32Array(positions.length),3));
view.setPoints(points);
const update=(on=true,links=true)=>view.update(g,on,links,()=>0xffffff);
update();
const field=omni.field,ids=field.ids;
assert.equal(new Set(ids).size,365);
assert.equal(field.positions,positions);
assert.equal(view.status().points,6624);
for(let i=0;i<6624;i++)assert.equal(field.point(field.slot(i)),i);
for(let i=0;i<16;i++)assert.equal(Math.floor(ids[i]/736),g.centerCloud);
const seed=omni.checkpoint();
const bank=(await gg('LabMemory')).labMemory({scene});
const prefix=Uint8Array.of(11,22,33,44);
bank.put(prefix);omni.attach(bank,true);
for(let r=0;r<768;r++){
    assert.equal(omni.step(),reference.step());
    const a=omni.signal,b=reference.signal;
    assert.equal(a.pred,b.pred);
    assert.deepEqual(a.response,b.response);
    assert.deepEqual(a.scores,b.scores);
    for(let i=0;i<a.values.length;i++)assert.equal(field.values[ids[160+i]],a.values[i]);
    if(r%8===0)update();
}
update();
assert.deepEqual(omni.checkpoint(),reference.checkpoint());
assert.deepEqual(bank.read().slice(0,prefix.length),prefix);
const trained=omni.checkpoint(),stats=omni.stats(),light=points.attributes.neuron;
assert.ok(stats.trits>6624);
let neurons=0;
for(let i=0;i<6624;i++)neurons+=+(light.getX(i)>0);
assert.equal(neurons,stats.neurons);
assert.equal(view.status().trits,stats.trits);
const expected=new Set(),cells=new Set();
for(let i=0;i<stats.trits;i++){
 const index=field.point(i);
 assert.equal(i,field.slot(index)+Math.floor(i/g.count)*g.count);
 cells.add(index);
}
assert.equal(cells.size,6624);
omni.links((a,b,w,slot)=>{
 assert.ok(ids[a]!==ids[b]&&ids[b]<6624);
 if(slot>=0)assert.equal(field.trits[slot],w);
 if(a===160||b===160)expected.add(ids[a===160?b:a]);
});
view.select(ids[160]);update();
assert.equal(view.status().connections,expected.size);
assert.equal(view.status().drawnLinks,expected.size);
assert.ok(caption.textContent.includes('N160'));
const ribbons=group.children[0];
assert.ok(ribbons.isMesh&&ribbons.geometry.isInstancedBufferGeometry);
assert.equal(ribbons.geometry.instanceCount,expected.size);
const vertices=ribbons.geometry.attributes.sourcePos.data;
assert.equal(ribbons.geometry.attributes.targetPos.data,vertices);
assert.equal(ribbons.geometry.attributes.targetPos.offset,3);
const ends=new Set([...expected].map(i=>positions.slice(i*3,i*3+3).join()));
for(let i=0;i<expected.size;i++){
 const pair=[0,1].map(k=>vertices.array.slice(i*6+k*3,i*6+k*3+3).join());
 assert.ok(pair.includes(positions.slice(ids[160]*3,ids[160]*3+3).join()));
 assert.ok(pair.some(x=>ends.delete(x)));
}
assert.equal(ends.size,0);
const pulse=ribbons.geometry.attributes.pulse,staticEnds=vertices.array.slice(),endpointVersion=vertices.version;
view.advance(1000,true);
const t=pulse.getX(0),arc=pulse.getY(0);
assert.ok(Math.abs(arc)>.09&&Math.abs(arc)<.30);
view.advance(1050,true);
assert.notEqual(pulse.getX(0),t);
assert.equal(pulse.getY(0),arc);
assert.deepEqual(vertices.array,staticEnds);
assert.equal(vertices.version,endpointVersion);
const held=pulse.getX(0);
view.advance(1070,false);view.advance(9900,false);
assert.equal(pulse.getX(0),held);
view.advance(12000,true);assert.equal(pulse.getX(0),held);
assert.deepEqual(omni.checkpoint(),trained);
const flow=(await gg('OmniLight')).createPulseFlow();
let path=new Map();
const sample=t=>{path.clear();flow.frame(t,true,(a,b,phase,bend,power)=>path.set(a,{b,phase,bend,power}));};
flow.begin();flow.add(11,21,1,.8);flow.finish();sample(0);
flow.begin();flow.add(12,22,-1,.6);flow.finish();sample(95);
assert.equal(path.get(11).b,21);assert.equal(path.get(12).b,22);
assert.ok(path.get(11).power>0&&path.get(11).power<.8);
assert.ok(path.get(12).power<0&&path.get(12).power>-.6);
for(let t=195;t<=495;t+=100)sample(t);
assert.equal(path.size,1);assert.equal(path.get(12).power,-.6);
update(true,false);assert.equal(view.status().drawnLinks,0);
omni.restore(seed);update();assert.equal(view.status().neurons,186);
omni.restore(trained);assert.ok(view.changed());update();
assert.equal(view.status().neurons,stats.neurons);
assert.ok([...light.array].every(Number.isFinite));
assert.equal(view.status().trits,stats.trits);
assert.deepEqual(positions,original);
update(false);assert.equal(view.status(),null);
assert.ok(caption.hidden);
}
""")

    def test_omni_precision_replay_audit_and_failed_commit(self):
        self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const {createOmni}=await gg('OmniBrain'),{omniSamples}=await gg('OmniSamples');
const {waterAt,phaseDiagram}=await gg('Thermodynamics'),{programLinks,programRows}=await gg('ProgramData');
assert.equal(programRows.length,programLinks.length);
for(const edges of programLinks)for(const [to,...calls] of edges){
    assert.ok(programRows[to]);for(const idx of calls)assert.ok(idx>0&&programRows[to][idx]);
}
const m=createOmni(),copy=createOmni();
m.installRails([0,1,3]);
assert.match(m.answer('Vad gör waterAt?'),/OmniBrain/);
assert.match(m.answer('Är vattnet flytande vid 274 K och 101 kPa?'),/Vattenfysik · Flytande vatten/);
assert.equal(m.answer('okänt meddelande'),null);
for(let n=0;n<1000;n++){
    m.step();
    if(n===410){
        const partial=m.checkpoint();
        copy.restore(partial);
        assert.deepEqual(copy.stats().precision,m.stats().precision);
        assert.equal(copy.audit(),m.audit());
    }else if(n>410)copy.step();
}
assert.equal(m.stats().precision.active,6);
assert.equal(m.stats().precision.water,3);
const pair=m.stats().precision.comparison;
assert.ok(pair.after<pair.before);
for(let i=0;i<1000;i++){
    const p=5+i*73%196,s=i*17%41,d=phaseDiagram(p*1000,s);
    for(const boundary of [d.freeze,d.boil])for(const offset of [-.01,-.001,.001,.01]){
        const t=boundary+offset,st=waterAt(t,p*1000,s);
        assert.equal(m.evaluate(1,[-1,t,p,s]).pred,st.ice?2:st.vapour?4:3);
    }
}
const checkpoint=m.checkpoint(),signal=m.signal,stats=m.stats();
assert.deepEqual(copy.checkpoint(),checkpoint);
assert.equal(copy.audit(),m.audit());
assert.match(m.audit(),/96 rätt av 96 .*0 tappade/);
assert.deepEqual(m.stats(),stats);assert.equal(m.signal,signal);
assert.deepEqual(m.checkpoint(),checkpoint);
for(const [lane,rows] of omniSamples.entries())for(const row of rows.slice(80)){
    const r=m.evaluate(lane,row);assert.equal(r.pred,r.ref);
    if(lane===1)assert.equal(m.evaluate(1,[(row[0]+1)%3,...row.slice(1)]).pred,r.pred);
}
for(let i=100;i<=10000;i+=100){
    assert.equal(m.evaluate(0,[-1,i,i+1]).pred,1);
    assert.equal(m.evaluate(0,[-1,i+1,i]).pred,0);
}
assert.match(m.answer('Vilken vindkomponent är störst, 4 öst eller 4,01 nord?'),/Omni · Nord–syd/);
const hot=m.bytes();m.play(false);
assert.equal(hot-m.bytes(),m.stats().foldedBytes);assert.ok(m.bytes()<hot);
assert.equal(copy.audit(),m.audit());m.play(true);assert.equal(m.bytes(),hot);
assert.deepEqual(m.checkpoint(),checkpoint);
let bad=0,total=0;
const used=new Set(omniSamples[1].map(r=>r.slice(1).join()));
for(const s of [0,20,40])for(let p=5;p<=200;p++)for(let t=150;t<=470;t++){
    if(used.has([t,p,s].join()))continue;
    const st=waterAt(t,p*1000,s),label=st.ice?0:st.vapour?2:1;
    const r=m.evaluate(1,[label,t,p,s]);total++;
    if(r.pred!==r.ref){
        bad++;assert.ok(m.query('vatten '+t+' '+p+' '+s).includes('Vattenfysik · '+m.labels[r.ref]));
    }
}
assert.equal(total,188734);assert.ok(bad<total*.001);
const broken=createOmni();let bytes=new Uint8Array(),fail=false;
broken.attach({read:()=>bytes.slice(),put:b=>{bytes=b.slice();if(fail){fail=false;bytes[0]^=1;}}});
let caught=false;
for(let i=0;i<100&&!caught;i++){
    const old=bytes.slice(),record=broken.checkpoint();fail=true;
    try{broken.step();}catch(e){
        assert.match(e.message,/återläsning/);
        assert.deepEqual(bytes,old);assert.deepEqual(broken.checkpoint(),record);
        assert.ok(broken.step());caught=true;
    }
}
assert.ok(caught);
}
""")

    def test_omni_keeps_learning_at_capacity(self):
        self.run_js(r"""
{
const {createOmni}=await import('./qml/components/engine/RelationCloudOmniBrain.js');
const {omniSamples}=await import('./qml/components/engine/RelationCloudOmniSamples.js');
const net=createOmni(),raw=new Uint8Array(179*17);
for(let i=0;i<179;i++){
 raw[i*17]=[0,2,5,7,9,11][i%6];
 let n=i+1;
 for(let j=0;j<6;j++){raw[17*i+1+(j>>2)]|=(n%3)<<((j&3)*2);n=Math.floor(n/3);}
}
const full={v:1,trials:Array(6).fill(30),replay:Array(6).fill(0),centres:btoa(String.fromCharCode(...raw))};
net.restore(full);
const start=net.stats();
const guards=()=>omniSamples.flatMap((rows,i)=>rows.slice(64,80).map(r=>{
 const y=net.evaluate(i,r);return y.pred===y.ref;
}));
let kept=guards();
for(let i=0;i<768;i++){
 if(!net.step())continue;
 const next=guards();assert.ok(next.every((v,k)=>v||!kept[k]));kept=next;
}
assert.equal(net.units.length,192);
assert.equal(net.stats().version,start.version);
assert.ok(net.stats().revision>start.revision);
assert.notEqual(net.checkpoint().centres,full.centres);
const copy=createOmni();copy.restore(net.checkpoint());
assert.deepEqual(copy.checkpoint(),net.checkpoint());
assert.equal(copy.stats().correct,net.stats().correct);
}
""")

    def run_live_omni(self, experiment):
        result=self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const bytes=(await import('node:zlib')).gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin'));
const atlas=(await gg('Survey')).installSurvey(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),true);
const scene=installation(736),O=await gg('Omni'),P=await gg('TrainingPolicy');
const model=(await C.enableCausalLanguageAsync(C.createModel(scene,vocab,{hidden:5,seed:42}),
 {width:16,layers:2,heads:2,ffn:42,context:32,factorRank:16,seed:42})).model;
const studio=(await gg('LabStudio')).createLabStudio({head:()=>model,
 enabled:()=>({checked:true}),fileSize:()=>0,active:()=>true});
const {omni}=await gg('OmniBrain'),{omniSamples:d}=await gg('OmniSamples');
const session=O.initSession();
const final=()=>d.map((rows,i)=>rows.slice(80).filter(row=>{const y=omni.evaluate(i,row);return y.pred===y.ref}).length);
const initial=final();
assert.equal(await studio.warmStudent(),true);
assert.ok(studio.fits());
"""+experiment+r"""
}
""",timeout=145)
        print(result.strip())

    def test_omni_live_hyperspace_lessons(self):
        self.run_live_omni(r"""
let work=0,max=0;
for(let round=0;round<768;round++){
 const batch=O.causalKnowledgeDataset(session,{round,context:32,examplesPerDomain:4,validationPerDomain:4,trainingSelection:'spread',anchorValidation:true});
 const finish=studio.include(batch,32);
 const t=performance.now();omni.step();const ms=performance.now()-t; work+=ms;max=Math.max(ms,max);
 finish?.(null,false);
}
assert.ok(studio.fits());
const end=final(),total=a=>a.reduce((n,x)=>n+x,0);
assert.ok(total(end)>total(initial));
console.log(JSON.stringify({initial,end,stats:omni.stats(),trainingMs:work,maxMs:max}));
assert.match(studio.catalogueQuestion('desi cell 85'),/DESI|Båda/);
assert.equal(omni.views.size,6);
assert.ok(omni.stats().cloudBytes>0);
""")

    def test_omni_continuous_course_and_large_cursor(self):
        self.run_live_omni(r"""
const rounds=studio.trainingRounds();
assert.ok(rounds.count>10_000_000_000n);
studio.begin();
let previous=studio.progressState();const sources=new Set();
for(let round=0;round<1024;round++){
 const context=round<512?16:32;
 const batch=O.causalKnowledgeDataset(session,{round,context:32,examplesPerDomain:4,validationPerDomain:4,trainingSelection:'spread',anchorValidation:true});
 const finish=studio.include(batch,context);
 finish?.(null,false);
 studio.practice();
 assert.ok(batch.train.length<=32);
 for(const row of batch.train){
    const pair=/^@u:(-?\d+),(-?\d+)=$/.exec(row.input);
    if(pair)assert.equal(Math.sign(Number(pair[1])-Number(pair[2])),Number(row.target));
    if(pair||row.input.startsWith('@f:'))assert.ok(row.input.length+row.target.length+1<=context);
 }
 const info=studio.progressState();
 if(info.paired>previous.paired)sources.add(info.lastSource);
 assert.ok(info.correct>=previous.correct);previous=info;
 if(round===254)assert.ok(info.due);
}
const info=studio.progressState();
assert.equal(info.trials,1025);
assert.equal(info.course,1025);
assert.ok(info.domains.every(d=>d.trials>0));
assert.equal(sources.size,22);
assert.equal(info.coverage.length,sources.size);
assert.equal(info.coverage.reduce((n,d)=>n+d.count,0),info.paired);
assert.ok(info.coverage.every(d=>Math.sign(d.a-d.b)===d.answer));
assert.ok(info.rehearsed>0);
assert.equal(info.fileCount,info.files);
assert.ok(info.fileHits>0&&info.paired>0&&info.fileRows>0);
assert.match(omni.query('fil waterAt'),/Thermodynamics/);
assert.ok(studio.fits());
const snap=studio.snapshot(),end=final();
studio.remember(snap);assert.ok(!studio.progressState().dirty);
studio.practice();studio.resume(snap);
assert.deepEqual(studio.snapshot(),snap);
assert.deepEqual(final(),end);
assert.ok(end.reduce((a,b)=>a+b)>initial.reduce((a,b)=>a+b));
assert.equal(studio.progressState().fileHits,info.fileHits);
assert.equal(studio.progressState().correct,info.correct);
assert.match(omni.query('fil waterAt'),/Thermodynamics/);
// Boundary fixture only. We did not execute ten billion iterations.
studio.resume({...snap,course:9999999999,turn:40000000000});
studio.practice();studio.practice();
assert.equal(studio.progressState().course,10000000001);
studio.end();studio.practice();assert.equal(studio.progressState().course,10000000001);
console.log(JSON.stringify({initial,end,info,sources:sources.size}));
""")

    def test_omni_gaia_texture_sample_parity(self):
        self.run_js(r"""
{
const {skyIndex,projectSky}=await import('./qml/components/engine/RelationCloudSkyStudy.js');
const {gaiaCounts}=await import('./qml/components/engine/RelationCloudGaiaCounts.js');
const pixels=Uint32Array.from(gaiaCounts,(_,i)=>i);
for(const [w,h] of [[1152,576],[17,9]]){
 const out=projectSky(pixels,new Uint32Array(w*h),w,h);
 for(let y=0;y<h;y++)for(let x=0;x<w;x++)
    assert.equal(out[y*w+x],skyIndex((x+.5)*360/w,(y+.5)*180/h-90));
}
}
""")

    def test_brain_xyz_registers_and_trits(self):
        import base64
        import json
        from tools.world import trit_student as S
        import numpy as np
        import re
        from pathlib import Path
        data=Path('qml/components/engine/RelationCloudBrainData.js').read_text('utf-8')
        raw=base64.b64decode(re.search(r"student512='([A-Za-z0-9+/=]+)'",data).group(1),validate=True)
        weights=S.unpack(raw)
        self.assertEqual(len(raw),512)
        self.assertEqual(S.pack(weights),raw)
        probes=np.random.default_rng(42).integers(-3,4,(8,16),dtype=np.int32)
        refs=[S.channels(probes,a,b).tolist() for a,b in weights]
        self.run_js(r"""
const {studentPage,stepBrain,laneInfo,shiftPage,studentResponse}=await import('./qml/components/engine/RelationCloudBrain.js');
const {logical}=await import('./qml/components/engine/RelationCloudTritMemory.js');
const w=studentPage(),end=3n**2048n;
const [probes,refs]="""+json.dumps([probes.tolist(),refs])+r""";
for(let side=0;side<2;side++)for(const [i,x] of probes.entries())
    assert.deepEqual([...studentResponse(w,side,x).out],refs[side][i]);
const positions=new Set();
for(let i=0;i<2048;i++){
    const {xyz,from,to,at}=laneInfo(i);
    assert.equal(xyz[0]+16*xyz[1]+256*xyz[2],at);
    assert.equal(logical(at,0),i);
    assert.ok(from>=0&&from<to&&to<128);
    positions.add(at);
}
assert.equal(positions.size,2048);
for(const offset of [0n,1n,10n**93n,end-1n]){
    const v=shiftPage(w,offset);
    assert.deepEqual(shiftPage(v,offset,-1),w);
    if(offset)assert.notDeepEqual(v,w);
    const regs=Int32Array.from({length:48},(_,i)=>(i+1)*2147483647);
    const before=regs.slice();
    for(let i=0;i<250;i++)stepBrain(v,regs,1);
    assert.notDeepEqual(regs,before);
    const restored=regs.slice();
    for(let i=0;i<250;i++)stepBrain(v,restored,-1);
    assert.deepEqual(restored,before);
}
assert.throws(()=>shiftPage(w,end));
assert.throws(()=>studentPage(btoa('\xff'.repeat(512))));
assert.throws(()=>laneInfo(2048));
""")

    def test_compact_network_tile_regeneration(self):
        from tools.world import trit_network as N
        from tools.world import trit_student as S
        import numpy as np
        import io
        rng=np.random.default_rng(42)
        tensor=rng.normal(size=(128,256)).astype('f4')
        x=rng.normal(size=(4,256)).astype('f4')
        raw,restored=N.fit_tiles(tensor)
        self.assertEqual(len(raw),16*N.PAGE)
        self.assertLess(float(np.linalg.norm(tensor-restored)),.5*float(np.linalg.norm(tensor)))
        np.testing.assert_allclose(S.project(io.BytesIO(raw),x,128),x@restored.T,atol=1e-4)
        altered=bytearray(raw)
        altered[42]^=1
        self.assertRaises(ValueError,N.unpack_tiles,altered)
        self.assertRaises(ValueError,S.project,io.BytesIO(raw[:-1]),x,128)
        self.assertRaises(ValueError,S.unpack,b'\xff'*512)

    def test_xyz_streaming_fp8_matrix(self):
        import json
        import struct
        from unittest.mock import patch
        from tools.world import weight_pages as P
        n=129
        name='model.layers.0.proj.weight'
        # Constant FP8 1.0, four independently scaled tiles on both sides
        # of the 128-row and 128-column boundaries.
        header={name:{'shape':[n,n],'dtype':'F8_E4M3','data_offsets':[0,n*n]},
                name+'_scale_inv':{'shape':[2,2],'dtype':'F32','data_offsets':[n*n,n*n+16]}}
        payload=bytes([56])*(n*n)+struct.pack('<4f',1.,2.,3.,4.)
        def source(url,size,offset,total):
            if offset==8:
                return json.dumps(header).encode().ljust(size)
            start=offset-(total-len(payload))
            return payload[start:start+size]
        book={'deepseek':{'revision':'a'*40,'rows':[[1032+len(payload),1032]]}}
        with patch.object(P,'OUT') as out,patch.object(P,'fetch',side_effect=source):
            out.read_text.return_value='export const weights='+json.dumps(book)+';'
            head,chunk=P.matrix_chunks('deepseek',1,name,127,2)
            self.assertEqual(head['first'],127)
            self.assertAlmostEqual(chunk['scales'][0],1+1/n)
            self.assertAlmostEqual(chunk['scales'][1],3+1/n)
            self.assertRaises(ValueError,list,P.matrix_chunks('deepseek',1,name,128,2))
            del header[name+'_scale_inv']
            self.assertRaises(ValueError,list,P.matrix_chunks('deepseek',1,name,0,1))
        self.run_js(r"""
const {inspectMatrix}=await import('./qml/components/engine/RelationCloudWeightView.js');
const [header,part]="""+json.dumps([head,chunk])+r""";
const file=(...lines)=>new Blob(lines.map(v=>JSON.stringify(v)+'\n'));
const r=await inspectMatrix(file(header,part));
assert.equal(r.rows,2);assert.equal(r.width,129);assert.equal(r.top,127);
await assert.rejects(inspectMatrix(file(header)));
await assert.rejects(inspectMatrix(file(header,{...part,first:0})));
await assert.rejects(inspectMatrix(file(header,{...part,pages:['bad']})));
await assert.rejects(inspectMatrix(file(header,part,part)));
""")

    def test_weight_map_lossless_blocks_and_ternary_projection(self):
        self.run_js(r"""
const mod=n=>import('./qml/components/engine/RelationCloud'+n+'.js');
const {weights}=await mod('WeightPages');
const {locateBlock,unpackWeightPage,runProjection}=await mod('WeightView');
const {checkPage}=await mod('TritMemory');
const {gates}=await mod('GateData');
const {applyGate}=await mod('WeightView');
for(const [key,h,w] of [['deepseek',256,7168],['qwen',128,4096]]){
    const g=gates[key];assert.equal(g.height,h);assert.equal(g.width,w);
    assert.equal(g.scales.length,h);assert.equal(g.pages.length,Math.ceil(h*w/2032));
    g.pages.forEach((s,i)=>checkPage(i,s));
    const input=Int8Array.from({length:w},(_,i)=>(i%3)-1),out=new Int32Array(h).fill(83);
    applyGate(g,input,out,1);
    assert.ok(out.some(x=>x!==83));
    applyGate(g,input,out,-1);assert.ok(out.every(x=>x===83));
}
const input=Int8Array.from({length:2032},(_,i)=>(i%3)-1);
for(const [model,expected] of [['qwen',118],['deepseek',163]]){
    const rows=weights[model].rows;
    assert.equal(rows.length,expected);
    for(let i=0;i<rows.length;i++){
        const [total,begin,start,name,dtype,original,fit,scale,error,sizes]=rows[i];
        assert.ok(start>=0&&start+400<=total-begin&&name.endsWith('.weight'));
        assert.equal(begin+(sizes.F8_E4M3??0)+2*(sizes.BF16??0)+4*(sizes.F32??0),total);
        assert.equal(locateBlock(model,i+1,0).offset,begin);
        const count=Math.ceil((total-begin)/400),last=locateBlock(model,i+1,count-1);
        assert.equal(last.offset+last.length,total);
        assert.throws(()=>locateBlock(model,i+1,count));
        assert.equal(unpackWeightPage(original,i+1).length,400);
        checkPage(i+1,fit);
        assert.ok(scale>0&&error>0&&error<1);
        const value=runProjection(rows[i],i+1,input,19,1);
        assert.equal(runProjection(rows[i],i+1,input,value,-1),19);
    }
}
""")

    def test_xyz_teachers_roundtrip_and_digit_network(self):
        self.run_js(r"""
const mod=n=>import('./qml/components/engine/RelationCloud'+n+'.js');
const {tritPages,trainCount,tutorQuiz}=await mod('TutorData');
const {position,logical,applyCell,tritBytes,eachTeacher,tritAnswer,predictDigits,checkPage}=await mod('TritMemory');
assert.equal(trainCount,5431);assert.equal(tritBytes,106*512);
for(let p=0;p<tritPages.length;p++){
    for(let i=0;i<2048;i++)assert.equal(logical(position(i,p),p),i);
    checkPage(p);
}
const corrupt=atob(tritPages[1]);
assert.throws(()=>checkPage(1,btoa(String.fromCharCode(corrupt.charCodeAt(0)^1)+corrupt.slice(1))));
let active=0,net=0,all=0;
const w=atob(tritPages[0]),read=i=>{const k=position(i,0);return w.charCodeAt(k>>2)>>((k&3)*2)&3;};
for(let i=0;i<400;i++){
    const r=Uint8Array.of(2,0,1);
    if(applyCell(read,i,r,1)){
        active++;
        assert.ok(applyCell(read,i,r,-1));
    }
    assert.deepEqual([...r],[2,0,1]);
}
assert.equal(active,385);
const held=(a,b,op)=>(Math.min(a,b)*43+Math.max(a,b)*19+op*7)%23===0;
eachTeacher(({a,b,op,y,mask},i)=>{
    assert.ok(!held(a,b,op)&&mask>=1&&mask<=3);
    const match=tritAnswer(a+'+-*/'[op]+b);
    assert.equal(match.page,1+Math.floor(i/52));
    assert.equal(+match.answer,y);assert.equal([a+b,a-b,a*b,a/b][op],y);
    if(op<2){assert.equal(predictDigits(a,op,b),y);net++;}
    all++;
});
assert.equal(all,trainCount);assert.equal(net,2937);
const bytes=new DataView(Uint8Array.from(atob(tutorQuiz),c=>c.charCodeAt(0)).buffer);
let solved=0,unknown=0;
for(let i=0;i<bytes.byteLength;i+=9){
    const op=bytes.getUint8(i)&3,a=bytes.getUint16(i+1,true),b=bytes.getUint16(i+3,true);
    assert.ok(held(a,b,op));
    const reply=tritAnswer(a+'+-*/'[op]+b);
    assert.ok(!reply||reply.page===0);
    if(op>=2)continue;
    if(!reply){unknown++;continue;}
    assert.equal(+reply.answer,bytes.getInt32(i+5,true));solved++;
}
assert.deepEqual([solved,unknown],[162,4]);
assert.equal(tritAnswer('1/0'),null);assert.equal(tritAnswer('0-12').answer,'-12');
""")

    def test_vehicle_finishes_and_bike_control(self):
        self.run_js(r"""
const mod=n=>import('./qml/components/engine/RelationCloud'+n+'.js');
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const {vehicleFilm,fitPanel}=await mod('VehicleFinish');
const {panels}=await mod('PaintSamples');
const {vehicle,gearbox}=await mod('Motors');
const {model}=await mod('BiomeModels');
for(const [id,p] of Object.entries(panels)){
    const m=fitPanel(p);
    for(let i=0;i<80;i++){
        const old=m.report().loss;
        if(!m.learn())break;
        assert.ok(m.report().loss<old);
    }
    const {steps,loss,before,done}=m.report();
    assert.ok(done&&steps>0&&loss<before,id);
}
const scene=new T.Scene(),camera=new T.PerspectiveCamera(),pose=new T.Object3D();
const film=vehicleFilm(scene);
camera.position.z=5;
for(const code of ['focus','yaris','rally:19','tuner:83','motorcykel:1','cross:17']){
    const c=vehicle(code),uniforms={life:{frozen:true}};
    const step=t=>film.update(c,pose,camera,uniforms,t);
    step(0);step(1);
    assert.ok(film.report().every(m=>m.steps===0));
    const mesh=scene.children[0];
    assert.equal(scene.children.length,1);
    const color=mesh.geometry.attributes.rgba.data;
    const before=color.array.slice();
    assert.ok(before.every(Number.isFinite));
    uniforms.life.frozen=false;step(2);
    assert.ok(film.report().every(m=>m.steps===1));
    assert.notDeepEqual(before,color.array);
    pose.position.x+=.1;pose.rotateY(.21);step(3);
    assert.ok(mesh.position.equals(pose.position)&&mesh.quaternion.equals(pose.quaternion));
    camera.position.z=50;step(4);assert.ok(!mesh.visible);
    camera.position.z=5;
}
film.update(vehicle('lastbil:2'),pose,camera,{},0);
assert.equal(scene.children.length,0);
film.update(vehicle('focus'),pose,camera,{},0);
assert.ok(film.report()[0].steps>0);
film.release();assert.equal(scene.children.length,0);
for(const type of ['motorcykel','cross']){
    const c=vehicle(type+':1'),a={velocity:0,steer:0,bank:0,stride:0,trim:0,slip:0,gear:1,cut:0,turbo:0};
    const run=(turn,gas,brake,frames)=>{
        for(let i=0;i<frames;i++)gearbox(a,c,1/180,turn,gas,brake,'asfalt',0);
    };
    run(0,1,false,760);assert.ok(a.velocity>10&&a.gear>1);
    run(.72,0,false,150);
    assert.ok(a.bank>.1&&a.bank<=1.01&&a.spin>0&&Math.abs(a.stride)<2*Math.PI);
    run(0,0,true,1800);
    assert.ok(a.velocity===0&&Math.abs(a.bank)<.001);
    const g=model('motor-'+c.code);
    assert.ok(g.attributes.motionType.array.some(v=>v===60));
    g.dispose();
}
""")

    def test_seeded_vehicle_garage_and_ground_control(self):
        self.run_js(r"""
const mod=n=>import('./qml/components/engine/RelationCloud'+n+'.js');
const {garage,families,vehicle,gearbox}=await mod('Motors');
const {model}=await mod('BiomeModels');
const {openAquarius}=await mod('Aquarius');
const {sceneNavigation}=await mod('SceneCamera');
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
const codes=garage.map(c=>c.id);
for(const type of families){
    const c=vehicle(type+':781');
    assert.deepEqual(c,vehicle(c.code));
    assert.notEqual(c.paint,vehicle(type+':782').paint);
    codes.push(c.code);
}
for(const code of codes){
    const g=model('motor-'+code);
    assert.ok(g.index.count>60,code);
    for(const a of Object.values(g.attributes))assert.ok(a.array.every(Number.isFinite),code);
    assert.ok(g.index.array.every(v=>v<g.attributes.position.count));
    g.dispose();
}
const attributes=seed=>model('motor-tuner:'+seed).attributes.position.array;
assert.deepEqual(attributes(72),attributes(72));
assert.notDeepEqual(attributes(72),attributes(73));
function launch(surface){
    const car=vehicle('focus'),a={velocity:0,steer:0,spin:0,slip:0,trim:0,bank:0,stride:0,gear:1,cut:0,turbo:0};
    for(let i=0;i<320;i++)gearbox(a,car,.01,0,1,false,surface,0);
    return a.velocity;
}
assert.ok(launch('asfalt')>launch('sand'));
assert.ok(nav.visit('öken'));
tap('k');
assert.equal(nav.view.actor.car.code,'focus');
const before=nav.view.frame[1].slice();
key('w');run(34);
assert.ok(nav.view.actor.velocity>1);
assert.notDeepEqual(nav.view.frame[1],before);
const yaw=nav.view.actor.yaw;
key('a');run(5);key('a',0);
assert.notEqual(nav.view.actor.yaw,yaw);
key('w',0);key('space');run(48);key('space',0);
assert.equal(nav.view.actor.velocity,0);
tap('k');assert.equal(nav.view.actor.car.code,'ds3');
tap('i');assert.equal(nav.view.actor.car.kind,'rally');
tap('p');assert.equal(nav.view.actor.ride,'racer');
tap('g');assert.ok(!nav.view.actor);
nav.summon('motorcykel:84');assert.equal(nav.view.actor.car.kind,'motorcykel');
nav.summon('glidare:54');assert.equal(nav.view.actor.ride,'racer');
tap('g');
// Serve only the packaged map byte ranges, including the end-of-file check.
const {open}=await import('node:fs/promises');
globalThis.XMLHttpRequest=class{
    open(method,url){this.url=new URL(url);}
    setRequestHeader(_,v){this.range=v.slice(6).split('-').map(Number);}
    async send(){
        if(!/RelationCloud(Towns|Streets|CityWater|CityParks)[0-7]\.bin$/.test(this.url.pathname)){
            this.onerror();return;
        }
        const file=await open(this.url,'r');
        try{
            const [a,b]=this.range,buf=Buffer.alloc(b-a+1);
            const {bytesRead}=await file.read(buf,0,buf.length,a);
            this.response=new Blob([buf.subarray(0,bytesRead)]);this.status=206;this.onload();
        }finally{await file.close();}
    }
};
assert.ok(nav.visit('jorden stockholm'));
nav.summon('focus');
for(let i=0;i<200&&nav.view.actor.pendingRoad;i++)await new Promise(r=>setTimeout(r,25));
assert.equal(nav.view.actor.pendingRoad,false);
const origin=nav.view.space.delta.slice();
key('w');run(10);key('w',0);
assert.equal(nav.view.actor.surface,'asfalt');
assert.ok(nav.view.actor.velocity>0);
assert.notDeepEqual(nav.view.space.delta,origin);
tap('g');assert.ok(!nav.view.actor);
""")

    def test_street_traffic_from_real_stockholm_tiles(self):
        self.run_js(r"""
const {unpackCity,latTile,localTown}=await import('./qml/components/engine/RelationCloudBuiltAtlas.js');
const {network,rides,pedestrians}=await import('./qml/components/engine/RelationCloudTraffic.js');
const {gunzipSync}=await import('node:zlib');
for(const [city,lat,lon] of [['Stockholm',59.33,18.06],['Los Angeles',34.05,-118.24],
    ['Tokyo',35.68,139.69],['Sydney',-33.87,151.21],['Nairobi',-1.29,36.82],['São Paulo',-23.55,-46.63]]){
const n=16384,b=lat*Math.PI/180,a=lon*Math.PI/180;
const frame=localTown([-Math.cos(b)*Math.cos(a),Math.sin(b),Math.cos(b)*Math.sin(a)],6371000);
const tx=Math.floor((lon+180)/360*n),ty=Math.floor(latTile(lat,n)),tiles=[];
const bytes=await readFile('./qml/components/engine/RelationCloudStreets'+Math.floor(tx/2048)+'.bin');
for(let i=0;i<bytes.readUInt32LE(8);i++){
    const k=12+12*i,id=bytes.readUInt32LE(k),x=id%n,y=Math.floor(id/n);
    if(Math.abs(x-tx)>1||Math.abs(y-ty)>1)continue;
    const pos=bytes.readUInt32LE(k+4);
    const raw=gunzipSync(bytes.subarray(pos,pos+bytes.readUInt32LE(k+8)));
    tiles.push({n,x,y,layer:1,...unpackCity(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength))});
}
assert.ok(tiles.length);
const {lines,contact,walks}=network(tiles,frame,1050);
if(city==='Stockholm')assert.ok(lines.some(l=>l.k===12));
const traffic=t=>{const cars=[];rides(lines,t,0,0,c=>cars.push(c));return cars;};
const cars=traffic(5);
assert.ok(cars.length>3&&cars.length<=72,city);
const walkers=[];
pedestrians(walks,5,0,0,cars,null,p=>walkers.push(p));
assert.ok(walkers.length>0&&walkers.length<=48,city);
assert.deepEqual(traffic(5),cars);
assert.notDeepEqual(traffic(6),cars);
for(const c of cars){
    if(c.fleet!==4)assert.ok(contact(c.x,c.z,c.fleet===3).on,city);
    assert.equal(c.fleet===3,c.e.k===12);
}
}
""")

    def test_regional_drivers_and_generated_district(self):
        self.run_js(r"""
{
const {regionalNetwork,deckHeight,rides,pedestrians}=await import('./qml/components/engine/RelationCloudTraffic.js');
const {districts}=await import('./qml/components/engine/RelationCloudDistricts.js');
const C=await import('./qml/components/engine/RelationCloudCosmos.js');
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const route=regionalNetwork([[0,0,100,0,10,5,8],[100,0,200,0,15,5,8]]);
assert.equal(route.lines.length,1);
assert.equal(route.walks.length,0);
for(const c of rides(route.lines,4,0,0,()=>{})){
    assert.ok(Math.abs(deckHeight(c.e,c.x,c.z)-(10.45+c.x*.05))<1e-8);
}
const {space}=C.approach('jorden kairo');
const o=C.current(space),frame=C.geoFrame(o,space,31.23,30.04);
const up=new T.Vector3(...frame[1]),axes=new T.Matrix3().set(...C.bodyFrame(o,space).flat());
space.delta=frame[1].map(x=>(o.radius+4)*x);
let cars=[],people=[];
const {roadUsers}=await import('./qml/components/engine/RelationCloudCityView.js');
const layer=new T.Group(),draw=roadUsers(layer);
const view=districts(()=>{},()=>false,()=> (g,t,x,z)=>{
    draw(g,t,x,z,4,null);
    people=[];
    cars=g?rides(g.lines,t,x,z,()=>{}):[];
    if(g)pedestrians(g.walks,t,x,z,cars,null,p=>people.push(p));
});
space.districtSketch=true;
view.update(o,space,5,axes,up,up,0,4);
assert.ok(cars.length>0&&people.length>0);
assert.ok(layer.children.filter(m=>m.visible).length>=2);
for(const mesh of layer.children){
    assert.ok(mesh.count<=mesh.instanceMatrix.count);
    assert.ok(mesh.instanceMatrix.array.every(Number.isFinite));
}
space.districtSketch=false;
view.update(o,space,5,axes,up,up,0,4);
assert.equal(people.length,0);
}
""")

    def test_driver_camera_and_local_population(self):
        self.run_js(r"""
const mod=n=>import('./qml/components/engine/RelationCloud'+n+'.js');
const {pedestrians,attend,rides,townRoutes,townContact,dispatch}=await mod('Traffic');
const {motionSampler}=await mod('Motion');
const {followView}=await mod('SceneCamera');
const {openAquarius}=await mod('Aquarius');
const {planetFrame}=await mod('Planet');
const {model}=await mod('BiomeModels');
const {camera}=await (await openAquarius()).resolve('@strand',items=>items[0]);
const view={...camera.home,actor:{ride:'car',car:{},velocity:0,distance:4.65},pitch:-.105};
view.frame=planetFrame(view.x,view.z);
const result=followView(view,camera.ground,()=>true);
assert.ok(result.y>view.y+3,'view outside body when a palm is in the way');
const plan={links:[{a:[0,0],b:[160,0],main:true}],lots:[{x:12,z:25,size:1,angle:0}]};
assert.ok(townContact(plan,12,25).blocked);
assert.ok(townContact(plan,12,0).street);
const all=rides(townRoutes(plan),12,5,0,()=>{});
assert.ok(all.length>=1);
const service=dispatch(),routes=townRoutes(plan);
const parked={fleet:0,x:24,z:2.07};
const ahead=t=>service(routes,t,0,0,parked,()=>{}).find(c=>c.index===0);
let held=ahead(0);
for(let n=1;n<=60;n++){
    held=ahead(n/10);
    assert.ok(held&&held.x<21,'stopped truck stays in its own lane during oncoming traffic');
}
assert.ok(held.x<21&&held.speed<.5);
assert.equal(ahead(0).x,0);
function approach(value){
    const traffic=dispatch(),policy=Array(15).fill(value);
    const crossing={fleet:0,x:20,z:17.07,vx:0,vz:-10};
    traffic(routes,0,0,0,crossing,()=>{},policy);
    return traffic(routes,.1,0,0,crossing,()=>{},policy)[0].speed;
}
assert.ok(approach(2)<approach(0),'driver anticipates a crossing from the right');
for(const label of ['bil','tuner','lastbil']){
    const g=model('commuter-'+label+':1');
    assert.ok(g.index.count>60);
    assert.ok(g.attributes.position.array.every(Number.isFinite));
    g.dispose();
}
const policy=Array(15).fill(2),samples=motionSampler();
const paths=[{id:'east',k:11,x:0,z:0,dx:1,dz:0,d:22}];
function people(t,traffic=[]){
    const group=[];
    pedestrians(paths,t,0,0,traffic,{policy,samples},p=>group.push(p));
    return group;
}
for(let t=0;t<3;t+=.2)assert.equal(people(t).length,1);
assert.ok(samples.flush()[13*12+5]>0);
const p=people(3)[0];
const veh=[{fleet:1,x:p.x-12,z:p.z+.3,vx:12,vz:0}];
const alert=people(3,veh)[0];
assert.ok(alert.attention>.8&&alert.z!==p.z);
policy[13]=0;
assert.equal(people(3,veh)[0].attention,0);
const resident={yaw:0,x:0,z:0,speed:1};
attend(resident,[{x:0,z:1,vx:0,vz:0}],policy);
assert.ok(resident.wave>0&&resident.yaw<0&&resident.speed<1);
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
assert.equal(learner.checks[0].before,learner.checks[0].after);
assert.equal(learner.checks[7].track,'waves');
assert.ok(learner.checks[7].before>learner.checks[7].after);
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
uniforms.observer={value:new T.Vector4(0,1,0,1120)};
camera.position.y=1120;buffer.length=0;sky.project(renderer,camera,true);
assert.deepEqual(buffer,[[960,540],[288,162],null]);
uniforms.phase.value.y=1;buffer.length=0;sky.project(renderer,camera,false);
assert.deepEqual(buffer,[[960,540],null]);
buffer.length=0;sky.project(renderer,camera,false);
assert.deepEqual(buffer,[]);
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
assert.equal(data.baseCount,401979);
assert.equal(data.n,660038);
assert.equal(data.redshifts.measurements,321315);
assert.deepEqual([...data.redshifts.counts],[0,47864,142913,45283,14999,7000]);
assert.equal(data.nuclei.length,167510);
assert.ok((await readFile('./qml/components/engine/RelationCloudSurvey.bin')).length<=32*2**20);
const dual=cosmos.lookup('DESI 39628096101421346');
assert.equal(dual.index,cosmos.lookup('SDSS DR17 832119513150416896').index);
assert.match(cosmos.describe(dual),/katalogmatchning.*0\.1327148.*0\.1327273/);
const triple=cosmos.lookup('CF4 PGC 2060513');
assert.equal(triple.index,cosmos.lookup('DESI 39632986429194364').index);
assert.equal(triple.index,cosmos.lookup('SDSS DR17 1558408526030727168').index);
assert.ok(!cosmos.lookup('DESI 39628096101421347'));
const eu=cosmos.lookup('Euclid -677035577532834546');
assert.match(eu.name,/\(trolig\)/);
assert.equal(cosmos.lookup(eu.name).index,eu.index);
assert.ok(!cosmos.lookup('Euclid 17769708496176717070'));
for(const [obj,ra,dec,z] of [[dual,338.9709871720597,12.677321184206422,.1327147658026742],
        [eu,67.70355773792649,-53.28345467686916,1.4255306720733643]]){
    const [x,y,t]=obj.xyz;
    assert.ok(Math.abs((Math.atan2(y,x)*180/Math.PI+360)%360-ra)<.00001);
    assert.ok(Math.abs(Math.atan2(t,Math.hypot(x,y))*180/Math.PI-dec)<.00001);
    let distance=0;
    for(let i=0;i<4096;i++)distance+=1/Math.sqrt(.315*(1+z*(i+.5)/4096)**3+.685);
    distance*=299792.458/67.4*3261563.777*z/4096;
    assert.ok(Math.abs(Math.hypot(x,y,t)/distance-1)<1e-7);
    assert.equal(data.query(obj.xyz,100).hit,-obj.index-1);
}
assert.equal(cosmos.lookup('CF4 PGC 17223').index,cosmos.lookup('LMC').index);
assert.equal(cosmos.lookup('CF4 PGC 3085').index,cosmos.lookup('SMC').index);
assert.equal(cosmos.lookup('CF4 PGC 2557').index,cosmos.lookup('M31').index);
assert.equal(cosmos.lookup('CF4 PGC 5818').index,cosmos.lookup('M33').index);
assert.equal(cosmos.lookup('CF4 PGC 46957').index,cosmos.lookup('NGC5128').index);
const dr=data.dr1;
assert.equal(dr.total,20415123);
assert.equal(dr.direct.length,173224);
assert.equal(new Set(dr.direct).size,dr.direct.length);
assert.deepEqual([0,64,112,128,129,130].map(i=>dr.prefix[i*dr.stride]),[173224,14136154,15762446,19070265,19140532,20415123]);
for(let t=0;t+1<dr.prefix.length;t++){
    if(dr.prefix[t]===dr.prefix[t+1])continue;
    assert.equal(dr.tileOf(dr.prefix[t]+1),t);
    assert.equal(dr.tileOf(dr.prefix[t+1]),t);
}
assert.ok(!cosmos.lookup('DR1 0')&&!cosmos.lookup('DR1 20415124'));
assert.equal(cosmos.lookup('DR1 1').index,-1-data.baseCount-dr.direct[0]);
const star=cosmos.lookup('DESI 39627077367893298');
assert.match(star.info,/parallax/);
assert.ok(Math.abs(Math.hypot(...star.xyz)-3261.563777/1.1785277128219604)<.001);
assert.equal(star.type,1);
for(const [rank,type] of [[173225,6],[3000000,6],[15000000,9],[18000000,1],[19070266,6],[20415123,1]]){
    const o=cosmos.lookup('DR1 '+rank);
    assert.equal(o.type,type);
    assert.match(o.name,/trolig/);
    assert.ok(o.p.every(Number.isFinite)&&o.radius>0);
    assert.deepEqual(cosmos.lookup(o.name),o);
    if(rank>19070265)assert.match(o.info,/djup saknas/);
}
const {densityGrid}=await import('./qml/components/engine/RelationCloudSpaceView.js');
const drGas=densityGrid(data,5e9,32);
assert.ok(drGas.some(v=>v>0));
assert.notDeepEqual(drGas,densityGrid({...data,dr1:null},5e9,32));
for(const name of ['desi','sdss','euclid','cf4']){
    const lines=cosmos.catalogue(name).split('\n');
    assert.equal(lines.length,10);
    for(const line of lines)assert.ok(cosmos.lookup(line.slice(1).split(' · ')[0]));
}
let matched=0,companions=0;
for(let i=data.baseCount;i<data.n;i++){
    const row=data.read(i),extra=row.names.split('|').slice(1);
    if(row.name.endsWith(' (trolig)'))assert.equal(row.name,extra[0]+' (trolig)');
    else{matched++;companions+=extra.length;}
    for(const alias of extra)assert.equal(cosmos.lookup(alias).index,row.index);
}
assert.equal(matched,53356);
assert.equal(companions,63256);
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
assert.equal(stars,213739);assert.equal(gaia,100817);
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
function clickFlight(start,o,skim=false,free=false){
    assert.ok(nav.visit(start),start);
    key('g');key('g',0);
    const v=nav.view,s=v.space;
    const positionEye=v=>{
        if(!free)return;
        const s=v.space;
        // Move the eye only, without selecting the destination or
        // retaining an anchor in its cell. Acquire it from the sky.
        v.frame=C.approach(o.name).frame;v.yaw=0;v.pitch=0;
        s.anchor=1;delete s.deep;
        s.delta=o.p.map((p,j)=>p+v.frame[2][j]*(o.type===1?10:1e7)*C.ly);
        assert.ok(!s.course&&!s.guide);
        const tile=C.localFields(s).find(f=>f.tile===o.tile);
        assert.ok(tile&&tile.weight>0);
        assert.deepEqual(tile.field.point(o.slot),o);
    };
    positionEye(v);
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
    positionEye(nav.view);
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
// The same catalogue ray is pickable from outside and resolves into
// a local stellar population. Fly to a photosphere and back away.
for(const name of ['DESI 39628096101421346','Euclid -677035577532834546','CF4 PGC 2060513']){
    const o=C.lookup(name);
    clickFlight('nätet 55 0',o);
    const star=C.lookup(name+' / S10');
    assert.equal(star.type,1);
    assert.equal(star.root.index,o.index);
    assert.equal(C.lookup(star.name).index,star.index);
    clickFlight(name,star,true);
}
// DR1 cells use the existing light picker, renderer and steering.
for(const rank of [3000000,15000000,18000000,20415123]){
    const target=C.lookup('DR1 '+rank);
    clickFlight('nätet',target,target.type===1,true);
}
for(const name of ['DR1 3000000','DR1 15000000 / värd']){
    const star=C.lookup(name+' / S10');
    assert.equal(star.type,1);
    clickFlight(name,star,true);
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
// The old screen coordinate now resolves a closer angular match in DR1.
// Fly it through the host first, then test the original SDSS sector too.
const direct=nav.view.space;
nav.input('steer',1);nav.input('look',100,0);nav.input('steer',0);
key('w');key('shift');
const fresh=reachStar(direct,null,()=>{});
assert.match(fresh[0].name,/^DESI /);
assert.equal(fresh.at(-1).root.index,fresh[0].index);
key('w',0);key('shift',0);tick();
nav.visit('nätet');tap('g');
const sector=nav.view.space,quasar=C.lookup('SDSS J17234+2620');
nav.input('steer',1);
const [sx,sy,sz]=nav.view.frame.map(axis=>axis.reduce((sum,a,i)=>sum+C.relative(quasar,sector)[i]*a,0));
nav.input('look',Math.atan2(sx,-sz)*180/Math.PI/.225,-Math.atan2(sy,Math.hypot(sx,sz))*180/Math.PI/.15);
nav.input('steer',0);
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

    def test_planet_participating_matter(self):
        self.run_js(r"""
{
const {liftCondensate}=await import('./qml/components/engine/RelationCloudIslandClouds.js');
const {visit}=await import('./qml/components/engine/RelationCloudPlanet.js');
const side=visit('moln'),rim=visit('molnkant');
assert.ok(side.lift>900&&rim.lift>900&&side.yaw!==rim.yaw);
assert.notDeepEqual(side.frame[1],rim.frame[1]);
const {mediumVolume,resolution:n}=await import('./qml/components/engine/RelationCloudSkySplats.js');
const {collapse}=await import('./qml/components/engine/RelationCloudNebula.js');
const plane=128*128,water=new Float32Array(24*plane);
liftCondensate(water);
assert.ok(!water.some(Boolean));
water[5*plane]=1;
liftCondensate(water);
let mass=0,height=0;
water.forEach((v,i)=>{mass+=v;height+=v*Math.floor(i/plane);});
assert.ok(Math.abs(mass-1)<1e-6&&height>5&&water.every(v=>v>=0&&v<=1));
assert.ok(water[5*plane+127]>0&&water[5*plane+127*128]>0);
assert.equal(collapse(15,1e4,.2).dispersion,2*collapse(15,1e4,.1).dispersion);
const volume=new Uint8Array(4*n**3);
const cell={x:0,y:0,z:0,a:.31,b:.17,h:.28,cs:1,sn:0,shear:.3,rgb:[1,.8,.6]};
mediumVolume([cell],null,null,volume);
const saved=volume.slice(),mid=n/2;
for(const step of [1,n,n*n]){
    const center=mid*(1+n+n*n);
    for(const dir of [-1,1])assert.ok(volume[4*(center+dir*step*4)+3]>0);
}
const matrix={elements:[1,0,0,0,1,0,0,0,1]};
for(const dir of [-1,1]){
    mediumVolume([],{pos:[dir*.45,0,0],light:[1,.8,1],count:1},matrix,volume);
    const at=volume.findIndex(v=>v>0);
    assert.ok(at>=0&&dir*((at>>2)%n-mid)>0);
}
mediumVolume([cell],null,null,volume);
assert.deepEqual(saved,volume);
}
""")

    def test_planet_gaussian_field_registration(self):
        self.run_js(r"""
{
const {projection,fieldSamples}=await import('./qml/components/engine/RelationCloudSkySplats.js');
const {complexes}=await import('./qml/components/engine/RelationCloudSkySplats.js');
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
    const cells=complexes(data.profile,[f,...plate],[]);
    assert.ok(cells.length>0&&cells.length<=32&&cells.every(c=>c.a>0&&c.b>0&&c.h>0&&Number.isFinite(c.z)));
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
// In matter mode the reconstructed field replaces distant survey tracers.
// The catalogue mode is the view that must submit every row exactly once.
assert.ok(points.drawRange.count>0&&points.drawRange.count<data.n);
view.space.physics={web:1};sky.update(view,0);
assert.equal(points.drawRange.count,data.n);
assert.equal(new Set(points.index.array).size,data.n);
const solar={...cosmos.approach('sol'),yaw:0};
sky.update(solar,1);
assert.ok(points.drawRange.count<data.n&&points.drawRange.count>0);
const {info,position}=points.attributes;
assert.equal(info.itemSize,3);
const initial=points.drawRange.count;
for(let i=0,k=0;i<data.n;i++,k+=7){
 const code=data.words[k+5],type=code&255;
 assert.equal(info.getX(i),type===1?-(1+(code>>>16)):data.hosts[i]);
 assert.equal(Math.abs(info.getY(i)),Math.fround(data.f[k+3]/cosmos.ly));
 assert.equal(info.getY(i)<0,type===18);
 for(let c=0;c<3;c++)assert.equal(position.array[i*3+c],data.f[k+c]);
}
solar.space.labOrder=0;
for(let i=0;i<60;i++)sky.update(solar,2+i/60);
const saved=sky.reduction(),eye=cosmos.surveyEye(solar.space);
assert.ok(saved>0&&points.drawRange.count===initial-saved);
const order=points.index.array;
let cursor=data.n;
for(let j=0;j<initial;j++){
 const i=order[j];
 if(order[cursor]===i){cursor++;continue;}
 const k=i*7,code=data.words[k+5],type=code&255;
 const r=Math.hypot(data.f[k]-eye[0],data.f[k+1]-eye[1],data.f[k+2]-eye[2])-1;
 const amplitude=1.4e8*data.f[k+3]/cosmos.ly/r*((code>>>16)/5772)**2;
 const power=type===1?1.035*Math.min(6,amplitude)/(1+.003*r):
     Math.min(.62,66*data.f[k+3]/cosmos.ly/r)+.24/(1+.007*r)+Math.min(.96,65*data.hosts[i]/r);
 assert.ok(r>0&&power<.001&&(type!==18||r>1e6),'visible marker '+i);
}
assert.equal(cursor,data.n+points.drawRange.count);
solar.space.delta[0]+=2*cosmos.ly;sky.update(solar,4);
assert.equal(sky.reduction(),0);assert.equal(points.drawRange.count,initial);
console.log('catalogue',initial,saved,info.count*4);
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
const height=()=>{const s=nav.view.space,o=C.current(s);return norm(s.delta)-
    (nav.view.actor?.ride?C.surfaceRadius:C.groundRadius)(o,s.delta,s);};
const tap=k=>{key(k);key(k,0);};
assert.equal(C.moons.length,456);
assert.equal(new Set(C.moons.map(m=>m.name)).size,456);
assert.equal(new Set(C.moons.map(m=>m.naif).filter(Boolean)).size,455);
for(const [planet,count] of [['jupiter',115],['saturnus',293],['uranus',29],['neptunus',16]]){
    const members=C.moons.filter(o=>o.parentIndex===C.lookup(planet).index);
    assert.equal(members.length,count);
    assert.ok(members.some(o=>o.inclination>90));
    assert.ok(members.some(o=>o.eccentricity>.1));
}
assert.equal(C.lookup('S/2009 S1').naif,null);
assert.match(C.lookup('S/2009 S 1').info,/modellbana/);
assert.equal(C.lookup('S2025_U_1').naif,75052);
assert.equal(C.lookup('S/2023 S 63').naif,65303);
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
    assert.ok(s.skimming&&norm(s.delta)>C.groundRadius(target,s.delta,s),n);
    const initial=s.delta.slice();
    // A fresh Shift run now ramps up from walking speed.
    hold('w',75);
    assert.ok(norm(s.delta.map((x,i)=>x-initial[i]))>.01*target.radius);
    if(n==='phobos'){
        assert.ok(Math.abs(norm(s.delta)-C.groundRadius(target,s.delta,s)-2.4)<1e-6);
    }else assert.ok(Math.abs(height()/norm(s.delta)-.003/1.003)<1e-8);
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
for(const n of ['jorden','månen','mars','ceres','vesta','trappist-1 e']){
    assert.ok(nav.visit(n),n);
    const target=C.current(nav.view.space);
    tap('g');key('shift');hold('w',130);
    key('shift',0);
    const s=nav.view.space;
    assert.equal(C.current(s).index,target.index,n);
    assert.ok(s.skimming&&Math.abs(height()-2.4)<.001,n+' altitude '+height());
    hold('space',30);
    assert.ok(!s.skimming&&height()>4,n);
}
assert.ok(nav.visit('sgr'));tap('g');key('shift');hold('w',130);
assert.ok(nav.view.space.captured);
key('shift',0);hold('s',5);
assert.ok(!nav.view.space.captured&&range()>=8);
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

    def test_planet_fuel_and_cloud_water(self):
        self.run_js(r"""
{
const {combustion}=await import('./qml/components/engine/RelationCloudMatter.js');
const {weatherVolume,cloudVolume,fairAir}=await import('./qml/components/engine/RelationCloudIslandClouds.js');
const fire=combustion(),damp=combustion({moisture:54}),half=combustion({},fire.duration/2);
assert.ok(fire.watts>damp.watts&&damp.watts>0);
assert.ok(fire.oxygenUsed>0&&fire.smoke>0&&fire.watts>half.watts);
assert.ok(Math.abs(half.energy-fire.net*.875)<1e-6);
assert.equal(combustion({},fire.duration).watts,0);
assert.equal(combustion({oxygen:0}).energy,0);
assert.equal(combustion({oxygen:0}).watts,0);
assert.equal(combustion({moisture:100}).watts,0);
assert.ok(combustion({oxygen:6}).watts<fire.watts);
assert.notEqual(combustion({fuel:'kol'}).smoke,fire.smoke);
assert.throws(()=>combustion({fuel:'x'}));
const u={},update=weatherVolume(u),first=u.cloudField.value;
const sum=m=>m.image.data.reduce((s,x,i)=>i%4===0?s+x:s,0);
const amount=sum(first);
assert.ok(amount>0&&first.generateMipmaps);
update('klart');assert.equal(u.cloudField.value,first);
update('regn',{...fairAir,rh:0});assert.equal(sum(u.cloudField.value),0);
update('regn');assert.ok(sum(u.cloudField.value)>amount);
update('klart');assert.deepEqual(u.cloudField.value.image.data,first.image.data);
assert.notEqual(sum(cloudVolume({...fairAir,T:304})),amount);
assert.notEqual(sum(cloudVolume({...fairAir,low:930})),amount);
}
""", timeout=45)

    def test_planet_electric_weather_and_corona(self):
        self.run_js(r"""
{
const {stormColumn,discharge,fieldEnergy,coronaState,mu0,e}=await import('./qml/components/engine/RelationCloudFields.js');
const {approach}=await import('./qml/components/engine/RelationCloudCosmos.js');
const {chop,windHeight}=await import('./qml/components/engine/RelationCloudSurf.js');
const {modes}=await import('./qml/components/engine/RelationCloudSeaSpectrum.js');
const dry=stormColumn(1020,995,0),calm=stormColumn(1020,1020,95),cell=stormColumn();
assert.equal(dry.period,0);assert.equal(calm.period,0);
assert.equal(discharge(dry,11).pulse,0);
assert.equal(dry.wind,cell.wind);
assert.ok(cell.mixed>0&&cell.updraft>0&&cell.period>1);
assert.ok(cell.extinction.length===25&&cell.extinction.some(x=>x>0));
assert.ok(dry.extinction.every(x=>x===0));
assert.equal(discharge(cell,0).pulse,0);
assert.equal(discharge({...cell,start:24},24+cell.period*.5).pulse,0);
assert.throws(()=>stormColumn(995,1020,50));
const before=discharge(cell,cell.period-1e-5),strike=discharge(cell,cell.period);
assert.equal(strike.lower+strike.upper,0);
assert.ok(before.field>5*strike.field&&strike.energy>0&&strike.pulse>.1);
assert.deepEqual(discharge(cell,cell.period),strike);
const sun=coronaState();
assert.ok(Math.abs(sun.current-sun.ne*e*sun.drift)<1e-15);
assert.ok(Math.abs(.5*sun.rho*sun.outflow**2-sun.release)<1e-12);
assert.ok(Math.abs(fieldEnergy(0,sun.B)-.5*sun.B**2/mu0)<1e-12);
assert.ok(sun.outflow<sun.alfven&&sun.alfven>1e6);
assert.ok(Math.abs(sun.current*mu0*sun.length/sun.B-sun.shear)<1e-12);
assert.throws(()=>coronaState(1,1,1,1));
assert.ok(approach('solstorm').space.solarStorm);
assert.equal(new Set(modes.map(m=>m.phase)).size,modes.length);
assert.equal(new Set(chop.map(m=>m.kz/m.kx)).size,6);
assert.equal(windHeight(4,8,-2),windHeight(4,8,-2));
assert.notEqual(windHeight(4,8,2),windHeight(4,8,10));
}
""")

    def test_planet_geology_lens_and_moving_sediment(self):
        self.run_js(r"""
{
const C=await import('./qml/components/engine/RelationCloudCosmos.js');
const {scaleLabel,scaleMode,planckLength}=await import('./qml/components/engine/RelationCloudScale.js');
const {sand,sweref,substrate}=await import('./qml/components/engine/RelationCloudGeology.js');
const {makeBed,scoop,sampleBed,distribute,advanceBed,impactDiameter,crater}=await import('./qml/components/engine/RelationCloudSediment.js');
const {microRelief}=await import('./qml/components/engine/RelationCloudSurface.js');
const {waterSample}=await import('./qml/components/engine/RelationCloudBonds.js');
const {points,world,cover,bed}=await import('./qml/components/engine/RelationCloudGeologyData.js');
assert.equal(atob(points).length/8,24262);
assert.deepEqual(sweref(15,0),[500000,0]);
const [e,n]=sweref(18.06,59.33);
assert.ok(e>673000&&e<676000&&n>6578000&&n<6582000);
for(const [rows,want] of [[world,720],[cover,800],[bed,800]])for(const row of rows){
    if(row){
        const encoded=atob(row);
        let x=0;
        for(let i=0;i<encoded.length;i+=2)x+=encoded.charCodeAt(i);
        assert.equal(x,want);
    }
}
const kiruna=C.approach('jorden 67.84 20.22');
assert.match(C.geologyLabel(kiruna.space),/SGU.*Ryolit.*Morän.*\n.*\n.*apatite/);
assert.match(C.geologyLabel(null,'57,63 18,3'),/Kalksten/);
assert.match(C.geologyLabel(null,'65.1 -17.5'),/Basisk vulkanit/);
assert.equal(substrate('jorden',0,.5),substrate('jorden',1,.5));
assert.notEqual(microRelief(1,2,3,111),microRelief(1.00001,2,3,111));
assert.equal(microRelief(1,2,3,111,.3),0);
const {space:sea}=C.approach('yta jorden');
for(const [w,mode] of [['1 m','sea'],['1,0 µm','sea'],['1e-9 m','pair'],['100 pm','orbital'],['planck','ruler']]){
    scaleLabel(sea,w);assert.equal(scaleMode(sea),mode);
}
for(const bad of ['-2','0 km','nan','1e320 km','1 cubic m']){
    scaleLabel(sea,bad);assert.equal(sea.span,planckLength);
}
assert.equal(waterSample(277,false).stride,18);
const sample=waterSample(277,true);
assert.equal(sample.stride,24);
assert.equal(sample.duration,30);
assert.ok(sample.positions.every(Number.isFinite));
assert.notDeepEqual(sample.positions,waterSample(301,true).positions);
const sum=b=>b.change.reduce((a,x)=>a+x,0)*b.step*b.step;
const pile=()=>makeBed(0,0,.125,sand,9.81,(x,z)=>.03*x);
const dry=pile(),mud=pile();
assert.ok(scoop(dry,0,0)&&Math.abs(sum(dry)+dry.held)<1e-12);
assert.ok(scoop(dry,1,1,true)&&Math.abs(sum(dry))<1e-12);
const grit=pile();
mud.wet=true;
for(const b of [grit,mud]){
    distribute(b,0,0,1,.42);b.remaining=2;
    advanceBed(b,2);
    assert.ok(Math.abs(sum(b)-1)<1e-10);
}
assert.ok(Math.max(...mud.change)<Math.max(...grit.change));
assert.ok(impactDiameter(sand,1.62,20,20000)>impactDiameter(sand,9.81,20,20000));
const site=makeBed(0,0,20,sand,9.81,()=>0);
const hit=crater(site,20,20000);
assert.ok(hit.energy>5e14&&sampleBed(site,0,0)<0&&Math.abs(sum(site))<1e-7);
const {openAquarius}=await import('./qml/components/engine/RelationCloudAquarius.js');
const {sceneNavigation,islandHeight,walkHeight}=await import('./qml/components/engine/RelationCloudSceneCamera.js');
const {camera}=await(await openAquarius()).resolve('@strand',xs=>xs[0]);
globalThis.window={addEventListener(){}};
let frame;
globalThis.requestAnimationFrame=callback=>{frame=callback;return 1;};
globalThis.cancelAnimationFrame=()=>{frame=null;};
const nav=sceneNavigation({addEventListener(){}},()=>null,()=>{});
const scene={...camera,island:true};
nav.set(scene);
function play(){
    let now=performance.now();
    for(let i=0;i<140&&frame;i++){const f=frame;frame=null;f(now+=50);}
}
assert.ok(nav.earthwork('gräv').includes('kg'));
const b=nav.view.soil;
assert.ok(sampleBed(b,b.x,b.z)<0);
assert.ok(walkHeight(scene,b.x,b.z)<islandHeight(scene.ground,b.x,b.z));
nav.earthwork('släpp');play();
assert.ok(Math.abs(sum(b))<1e-10);
nav.earthwork('sten');play();
nav.earthwork('kasta');play();
assert.equal(b.fractures,1);
assert.ok(Math.abs(sum(b)*sand.density+b.stones.reduce((a,p)=>a+p.mass,0)-b.added)<1e-6);
assert.ok(nav.visit('yta månen'));
const s=nav.view.space,o=C.current(s),start=s.delta.slice();
const height=()=>C.groundRadius(o,s.delta,s);
const h=height();
scaleLabel(s,'1 mm');
nav.input('wheel',0,1);assert.equal(s.span,.0005);
nav.input('wheel',0,-1);assert.equal(s.span,.001);
s.ultra=true;assert.equal(s.span,.001);
scaleLabel(s,'8 m');
nav.input('pick',0,0);assert.ok(height()<h);
nav.input('pick',.3,.3);assert.ok(Math.abs(sum(s.soil))<1e-10);
nav.earthwork('återställ mark');
assert.equal(height(),h);
assert.match(nav.earthwork('komet','20 20'),/initial krater/);
assert.ok(height()<h-100);
assert.match(nav.earthwork('sten'),/Kraterprov/);
scaleLabel(s,'av');assert.equal(s.span,undefined);assert.deepEqual(s.delta,start);
}
""", timeout=60)

    def test_planet_matter_exchange_and_energy(self):
        self.run_js(r"""
{
const M=await import('./qml/components/engine/RelationCloudMatter.js');
const {simulateBonds,bondLabel}=await import('./qml/components/engine/RelationCloudBonds.js');
const {ppChain,fieldMode}=await import('./qml/components/engine/RelationCloudPlasma.js');
const {climate}=await import('./qml/components/engine/RelationCloudClimate.js');
const C=await import('./qml/components/engine/RelationCloudCosmos.js');
const {settleGas}=await import('./qml/components/engine/RelationCloudGravity.js');
const near=(x,y,tol)=>assert.ok(Math.abs(x-y)<tol,[x,y,tol].join(' '));
const fresh=M.water(20,0),salt=M.water(20,35);
near(salt.density,1024.763,.002);
near(fresh.tension,.07274,.0001);
near(fresh.viscosity,.001002,.000002);
assert.ok(salt.index>fresh.index&&salt.tension>fresh.tension);
assert.throws(()=>M.water(-1,34),RangeError);
assert.ok(M.wave(200,20,M.water(3,35)).decay>M.wave(200,20,salt).decay);
near(M.wave(2,20,salt,.5).omega-M.wave(2,20,salt,-.5).omega,2,1e-12);
assert.ok(M.wave(180,4,salt).omega>Math.sqrt(9.81*180));
assert.ok(M.wave(.2,1,salt).omega<M.wave(.2,100,salt).omega);
const moon=c=>M.tide(4.9049e12,6371e3,384400e3,c);
near(moon(-1),moon(1),1e-14);
near(moon(0),-.5*moon(1),1e-14);
near(moon(1),.357,.002);
assert.equal(M.thermalWind(290,0,.7).along,0);
assert.ok(M.thermalWind(290,-2,.7).along<0);
const air=climate('jorden',.4,.15,1,0,.8);
assert.ok(air.wind>0&&climate('jorden',.4,.15,1,0,-.8).wind<0);
assert.ok(air.direct>0&&air.direct<.8*M.sunAtOneAU);
assert.equal(M.ocean().velocity[0],0);
const current=input=>M.ocean(input).velocity[0];
assert.ok(current({deltaT:3})*current({deltaT:-3})<0);
assert.ok(current({deltaS:.5})*current({deltaT:3})<0);
assert.ok(Math.abs(current({bottomHeat:10}))>1e-8);
assert.ok(current({wind:5})>0);
for(const T of [0,5,20,30,35])for(const S of [0,35,40]){
    const r=M.ocean({T,S,air,deltaT:2,wind:4,lat:.7,deltaS:.2,solar:400,bottomHeat:.09});
    near(r.heatError,0,.0001);near(r.saltError,0,1e-9);
    for(const v of [r.velocity,r.cross])near(12*v[0]+48*v[1]+140*v[2],0,1e-10);
}
const cloud=M.parcel(278,85000,.012);
assert.ok(cloud.T>278&&cloud.extinction>0);
near(cloud.condensed+cloud.vapour,.012,1e-12);
near(1005*(cloud.T-278),2.45e6*cloud.condensed,1e-8);
assert.equal(M.parcel(295,101325,.003).liquid,0);
const cold=M.ocean({air,wind:4,T:5}),hot=M.ocean({air,wind:4,T:30});
assert.ok(cold.atmosphere[0].freshwater<0&&hot.atmosphere[0].freshwater>0);
assert.ok(hot.liquid.T<30&&hot.atmosphere[0].temperature>air.temperature);
const v=C.approach('yta jorden').space,normal=C.earthSea(v);
assert.ok(normal.offshore);
assert.match(C.oceanLabel(v,'4 35'),/tre skikt/);
const low=C.earthSea(v);
assert.match(C.oceanLabel(v,'30 35'),/Nettoavdunstning/);
const warm=C.earthSea(v);
assert.ok(warm.evaporation>low.evaporation);
assert.ok(warm.clouds.some((cell,i)=>cell.extinction!==low.clouds[i].extinction));
assert.match(C.oceanLabel(v,'90 21'),/0–35/);assert.deepEqual(v.water,[30,35]);
C.oceanLabel(v,'auto');assert.deepEqual(C.earthSea(v),normal);
assert.equal(C.earthSea(C.approach('jorden london').space).offshore,false);

// Uniform density, hotter central cell, no stellar source. Pressure
// drives a conservative outward flux across the shared faces.
const box={centre:[0,0,0],step:.04,size:[9,9,9]};
const gas=new Float64Array(729).fill(1),cs2=new Float64Array(729).fill(.04);
const ref=settleGas(box,gas,[],null,10000,.2);
cs2[364]=.09;
const hotGas=settleGas(box,gas,[],null,10000,cs2);
assert.ok(hotGas.moved[364]<ref.moved[364]&&hotGas.moved[365]>ref.moved[365]);
near(hotGas.stats.before,hotGas.stats.after,1e-12);
near(M.irradiance(10,1)/M.irradiance(10,2),4,1e-12);
near(M.irradiance(10,1,Math.log(2))/M.irradiance(10,1),.5,1e-12);
near(M.radiation(5772).peak*1e9,502,.1);
near(M.radiation(4000).flux/M.radiation(2000).flux,16,1e-12);
const sun=ppChain();
near(sun.MeV,26.731,.001);
near((sun.heat+sun.neutrinos)/(sun.defect*299792458**2),1,1e-14);
assert.equal(sun.weak,2*sun.helium);
for(const hz of [1e9,100e9,5e14]){
    const mode=fieldMode(1e19,hz);
    near(mode.error/mode.initial,0,1e-12);
    assert.ok(mode.heat>0&&mode.heat<mode.initial);
    assert.equal(fieldMode(0,hz).heat,0);assert.equal(fieldMode(1e19,hz,0).heat,0);
}
for(const T of [250,293,350]){
    const cases=simulateBonds(T);
    assert.ok(cases.salt.initial.hBonds>0&&cases.cu.last.potential<0);
    for(const r of Object.values(cases)){
        assert.ok(r.maxError<.0001&&r.moved>0);
        near(r.charge,0,1e-12);
        for(const key of ['momentum','angular'])for(let i=0;i<3;i++)
            near(r.initial[key][i],r.last[key][i],1e-11);
    }
}
assert.match(bondLabel(),/Cu₄/);
assert.match(bondLabel(900),/250–350 K/);
}
""", timeout=60)

    def test_planet_compression_work_mass_and_replay(self):
        self.run_js(r"""
{
const {pressCycle,pressureCurve}=await import('./qml/components/engine/RelationCloudCompression.js');
const {marineDensity}=await import('./qml/components/engine/RelationCloudOceanAtlas.js');
const close=(x,y,tol)=>assert.ok(Math.abs(x-y)<=tol,`${x} vs ${y}, tolerance ${tol}`);
// Independent force-displacement integral. Stop at contact loss to resolve
// the short elastic rebound of the hardened copper.
function integrate(at,start,end){
    let a=at(start),sum=0;
    for(let i=1;i<=1024;i++){
        const b=at(start+(end-start)*i/1024);
        sum+=.5*(a.force+b.force)*(a.gap-b.gap);a=b;
    }
    return sum;
}
const V0=Math.PI*.0005**2*.001;
for(const [type,name,pct,max,rho,mpa] of [
    ['copper','koppar',15,35,8940,255.733],['quartz','kvarts',.05,.1,2648,51.585],
    ['water','vatten',2,3.5,marineDensity(20,0),46.664],['sea','havsvatten',2,3.5,marineDensity(20,35),50.329]
]){
    const curve=pressureCurve('kurva tryckprov '+name+' '+String(pct).replace('.',',')+' %');
    assert.equal(curve.values.length,301);assert.equal(curve.unit,'MPa');
    assert.equal(curve.selected,150);assert.equal(curve.message,curve.at(150));
    assert.equal(curve.values[0],0);assert.equal(curve.values[300],0);
    close(curve.values[150],mpa,.0005);
    assert.throws(()=>pressCycle(type,max+.0001),RangeError);
    for(const peak of [pct,max]){
        const {at,contactEnd}=pressCycle(type,peak);
        const load=at(15),rest=at(30);
        assert.ok(load.force>0&&load.work>0&&load.elastic>0);
        close(load.h,.001*(1-peak/100),1e-18);
        const fwd=integrate(at,0,15),rev=integrate(at,15,contactEnd);
        close(fwd,load.work,2e-5*load.work);
        close(rev,rest.work-load.work,1e-7*load.work);
        assert.equal(rest.force,0);
        const times=[0,.031,7.625,14.999,15,15.01,contactEnd,21.7,30];
        const states=times.map(at);
        for(let i=times.length-1;i>=0;i--){
            const a=at(times[i]);
            assert.deepEqual(a,states[i]);
            close(a.mass,rho*V0,1e-19);
            close(a.rho*Math.PI*a.r*a.r*a.h,a.mass,1e-19);
            close(a.force,a.pressure*Math.PI*a.r*a.r,1e-11);
            close(a.work,a.elastic+a.defects+a.heat+a.toolHeat,1e-15);
            assert.ok(a.h<=a.gap+1e-18&&a.force>=0&&a.heat>=0&&a.toolHeat>=0);
            if(type==='water'||type==='sea'){
                close(a.rho,marineDensity(20,type==='sea'?35:0,a.pressure),1e-9);
                assert.equal(a.temperature,293.15);
            }
        }
        if(type==='copper'){
            assert.ok(contactEnd>15&&contactEnd<16);
            assert.ok(load.h<rest.h&&rest.h<.001&&rest.r>.0005);
            close(rest.rho,rho,1e-10);
            assert.ok(rest.temperature>rest.toolTemperature&&rest.toolTemperature>293.15);
            close(rest.heat+rest.toolHeat,.9*rest.work,1e-15);
            close(rest.heat,rest.mass*385*(rest.temperature-293.15),1e-15);
            close(rest.toolHeat,4*rest.mass*385*(rest.toolTemperature-293.15),1e-15);
            assert.equal(at(contactEnd).toolHeat,rest.toolHeat);
        }else{
            assert.equal(rest.work,0);assert.equal(rest.h,.001);
        }
    }
}
const elastic=pressCycle('copper',.05);
assert.equal(elastic.at(15).plastic,0);assert.equal(elastic.at(30).work,0);
assert.throws(()=>elastic.at(NaN),RangeError);
assert.throws(()=>pressCycle('invalid'),RangeError);
for(const bad of [0,-1,'15',NaN,Infinity])assert.throws(()=>pressCycle('copper',bad),RangeError);
for(const bad of ['tryckprov kvarts 1','tryckprov guld','tryckprov koppar -1','tryckprov vatten 0']){
    const result=pressureCurve(bad);
    assert.ok(result.message&&!result.values);
}
assert.equal(pressureCurve('kurva tryck'),undefined);
}
""")

    def test_planet_seawater_column_and_local_ice(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const o=await gg('OceanAtlas');const observed=[0,35].flatMap(s=>[0,30].flatMap(t=>[0,1e8].map(p=>o.marineDensity(t/1.00024,s,p))));
const ref=[999.842594,1045.33710972,995.65113374,1036.03148891,1028.10633141,1070.95838408,1021.72863949,1060.55058771];
assert.ok(Math.max(...ref.map((x,i)=>Math.abs(x-observed[i])))<5e-8);
assert.equal(o.marineDensity(5,35,110e6),null);
const C=await gg('Cosmos'),M=await gg('Matter'),T=await gg('Trajectories');
const baltic=C.approach('jorden 57 20').space,atlantic=C.approach('jorden 36 -26').space;
const a=C.earthSea(baltic),b=C.earthSea(atlantic);
assert.ok(a.reach.site.normal&&b.reach.site.normal);
assert.ok(a.liquid.S>5&&a.liquid.S<10&&b.liquid.S>34&&b.liquid.S<39);
assert.ok(a.reach.material.diagram.freeze>b.reach.material.diagram.freeze+1);
const column=o.depthColumn(-26,36);
assert.equal(o.atDepth(column,6000),null);
assert.equal(o.atDepth(o.depthColumn(20,57),1000),null);
assert.deepEqual(o.seaNormal(180,0,66),o.seaNormal(-180,0,66));
assert.equal(o.seaNormal(12,48,0),null);
const top={T:19,S:35,p:101325};
assert.equal(o.oceanPressure(column,0,top).pressure,top.p);
const pressure=o.oceanPressure(column,1000,top);
assert.ok(pressure.pressure>1e7&&pressure.pressure<1.035e7&&pressure.covered===1000);
const missing=o.oceanPressure(o.depthColumn(20,57),1000,top);
assert.equal(missing.sample,null);assert.ok(missing.covered<1000);
for(const space of [baltic,atlantic]){
    const r=T.depthCurve(space,'tryck');
    assert.ok(r.values.filter(Number.isFinite).length>20);
    const v=r.values.filter(Number.isFinite);
    assert.ok(v.slice(1).every((x,i)=>x>v[i]));
    assert.match(C.waterLabel(space,'vattentryck','30'),/WOA23/);
    assert.match(C.waterLabel(space,'vattentryck','16000'),/Djup i meter/);
}
for(const depth of [.25,1.5,30,85,200,6000]){
    const q=M.ocean({T:15,S:32,depth,column:d=>o.atDepth(column,d),wind:17,lat:.6,solar:430,deltaT:1});
    const sum=f=>q.section[0].reduce((s,l,i)=>s+l.h*f(i),0);
    assert.ok(Math.abs(sum(()=>1)-Math.min(depth,200))<1e-10);
    for(const k of ['velocity','cross'])assert.ok(Math.abs(sum(i=>q[k][i]))<1e-8);
    assert.ok(Math.abs(q.saltError)<1e-9&&Math.abs(q.heatError)<.0001);
}
}
""", timeout=60)

    def test_planet_glast_surface_prior_and_replay(self):
        self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const {openAsBlob}=await import('node:fs');
let fault=true,reads=0,bytes=0;
globalThis.XMLHttpRequest=class{
    open(method,path){this.file=new URL(path);}
    setRequestHeader(k,v){
        assert.equal(k,'Range');
        this.range=v.match(/^bytes=(\d+)-(\d+)$/).slice(1).map(Number);
    }
    async send(){
        try{
            const [a,b]=this.range;
            const source=await openAsBlob(this.file);
            this.response=source.slice(a,b+1);this.status=200;
            if(this.file.pathname.endsWith('RelationCloudLakeTemperature.bin')){
                if(fault)this.response=new Blob([Uint8Array.of(0),this.response.slice(1)]);
                else{reads++;bytes+=this.response.size;}
            }
            await this.onload();
        }catch(e){this.onerror();}
    }
};
const G=await gg('LakeTemperature'),C=await gg('Cosmos'),E=await gg('Ephemeris');
const P=await gg('EarthMap'),J=await gg('Trajectories'),H=await gg('Hydrosphere');
await assert.rejects(G.prepareLakeTemperature(105),/GLAST header/);
fault=false;
await P.prepareWater(null,'vatten vänern');
const v=C.approach('vatten vänern'),s=v.space,d=E.dayOf('2019-07-14');
const move=t=>assert.ok(C.setTimeSeconds(s,(d+t)*86400,v));
move(0);
const p=C.earthWater(s);
assert.equal(p.source,'SMHI SVAR');assert.equal(p.hylak,105);
assert.equal(p.thermal.value,15.7);
assert.ok(Math.abs(C.earthSea(s).reach.material.T-288.85)<1e-10);
assert.match(P.mapPoint(p,s),/GLAST/);
assert.equal(reads,3);assert.ok(bytes<2000000); // directory, size check, one day series
const curve=J.trajectory(s,'sjötemperatur 2019');
assert.equal(curve.times[curve.selected],d);assert.equal(curve.values[curve.selected],15.7);
assert.equal(J.trajectory(s,'glast 1981 2020').times.length,480);
assert.equal(J.trajectory(s,'glast 2000').times.length,366);
assert.ok(!J.trajectory(s,'glast 2024').times);
const issued={from:d-1,dates:[d-1,d+1],values:[{water:20},{water:21}],lon:p.lon,lat:p.lat};
assert.equal(H.lakeReference(p,d,issued),null);
for(const label of ['1980-12-31','1981-01-01','2000-02-29','2019-07-14','2020-12-31','2021-01-01','2024-02-29']){
    const t=E.dayOf(label),dt=1e-5,at=f=>G.lakeTemperature(p,t+f);
    const rate=(at(dt).value-at(-dt).value)/(2*dt*24);
    assert.ok(Math.abs(at(0).rate-rate)<1e-5,label);
    const x=at(0).value,y=at(1).value;
    for(const f of [.25,.5,.75])assert.ok((at(f).value-x)*(at(f).value-y)<=1e-10,label);
}
// An intervention follows the heat balance. Reading other lakes must
// not change the stored launch on rewind, even after cache eviction.
C.waterLabel(s,'värme','50');move(2);
const after=C.earthSea(s).reach.material;
assert.ok(after.T>288.85);
move(0);
for(let id=1;id<=38;id++)await G.prepareLakeTemperature(id);
assert.equal(G.lakeTemperature(p,d),null);
move(2);assert.deepEqual(C.earthSea(s).reach.material,after);
await P.prepareWater(null,'vatten vänern');
C.waterLabel(s,'vatten','auto');
C.setTimeSeconds(s,E.dayOf('2024-07-14')*86400,v);
assert.ok(Math.abs(C.earthWater(s).thermal.value-15.109)<.001);
assert.equal(C.earthWater(s).thermal.daily,false);
for(const [q,expected] of [['saimaa',14.05],['baikal',2.4],['kaspiska havet',20.9],['mälaren',undefined]]){
    const target='vatten '+q;
    await P.prepareWater(null,target);
    const w=C.approach(target);
    C.setTimeSeconds(w.space,d*86400,w);
    assert.equal(C.earthWater(w.space).thermal?.value,expected,q);
}
}
""", timeout=60)

    def test_planet_shared_water_archive_and_reverse_flow(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const C=await gg("Cosmos"),W=await gg("Waterways"),H=await gg("History"),E=await gg("Ephemeris"),P=await gg("EarthMap");
const root=C.approach("vatten vänern");
const t=86400*E.dayOf("1981-07-26 12:00");
const q=root.space;
C.setTimeSeconds(q,t,root);C.waterLabel(q,"värme","40");
for(const [name,temperature,flow] of [["Klarälven",18,124],["Göta älv",17,134],
    ["Nordre älv",null,100.5],["Göteborgsgrenen",17,33.5]]){
    const v=C.approach("vatten "+name.toLowerCase()),space=v.space;
    space.physics=q.physics;
    C.setTimeSeconds(space,t,v);
    const r=C.earthSea(space).reach;
    assert.equal(r.site.name,name);assert.equal(r.flow,flow);
    if(temperature!=null){
        assert.ok(Math.abs(r.material.T-273.15-temperature)<1e-8);
        assert.equal(C.forecastRequest(space,"vattentemperatur").basin,name);
    }
    const p=P.profile(space,"längs "+name);
    assert.ok(p.position[0]===0&&p.position.at(-1)===1);
    assert.ok(p.position.slice(1).every((x,i)=>x>p.position[i]));
    assert.ok(p.values.every((x,j)=>x<p.compare[j]));
    assert.ok(p.compare[0]>p.compare.at(-1));
}
assert.ok(!H.gauge("Ringsjön",E.dayOf("2024-09-30")));
assert.ok(H.gauge("Ringsjön",E.dayOf("2024-09-27")).level>50);
for(const key of ["Ångermanälven","Torneälven","Dalälven","Emån","Ljungan","Lule älv",
    "Ume älv","Ljusnan","Båven","Hjälmaren","Storsjön","Ringsjön","Siljan"]){
    const s=W.findWater(key),r=W.waterSite(s.lon,s.lat);
    assert.equal(r.key,s.key);assert.equal(W.gaugeFor(r),key);
}
const move=x=>C.setTimeSeconds(q,t+86400*x,root);
move(2);
const run=q.physics.water[0],end=structuredClone(run.now);
for(const dt of [-1,.33,1.9,1,2])move(dt);
assert.deepEqual(run.now,end);
const b=C.earthSea(q).reach;
assert.ok(Math.abs(b.residual.volume)<.002);
assert.ok(Math.abs(b.residual.heat)<1e-13*Math.abs(end.start.heat));
assert.ok(Math.abs(b.residual.salt)<1e-9*Math.max(1,end.budget.saltIn));
const v=C.approach('vatten mälaren'),s=v.space;
const reverse=sec=>C.setTimeSeconds(s,-32043*86400+sec,v);
reverse(0);
const before=C.earthSea(s).reach.flow;
assert.ok(before<0);
C.waterLabel(s,'värme','50');
assert.equal(C.earthSea(s).reach.flow,before);
reverse(1);
assert.ok(Math.abs(C.earthSea(s).reach.flow-before)<1);
reverse(86400);
assert.ok(s.physics.water[0].now.budget.tide>0);
for(const x of [0,.001,4,150])for(const a of [null,0,500])for(const b of [null,0,100]){
    let sum=0;
    for(let i=0;i<24;i++)sum+=H.rainRate(a,x,b,i/24,1/24)/24;
    assert.ok(Math.abs(sum-x)<1e-10);
}
}
""", timeout=60)

    def test_planet_geodesy_relief_and_river_profiles(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const G=await gg("Geodesy"),F=await gg("EarthHeights"),P=await gg("EarthMap"),W=await gg("Waterways");
const g=G.geodesic({lon:174.81,lat:-41.32},{lon:-5.5,lat:40.96});
assert.ok(Math.abs(g.distance-19959679.267356)<.01);
const across=G.geodesic({lon:179.99,lat:0},{lon:-179.99,lat:0});
assert.ok(Math.abs(across.distance-2226.3898)<.001);
const pole=G.geodesic({lon:0,lat:90},{lon:180,lat:-90});
assert.ok(Math.abs(pole.distance-20003931.458625)<.01);
for(const lat of [-90,-87,-45,0,45,57.5,89,90]){
    assert.equal(F.heightAt(-180,lat),F.heightAt(180,lat));
    if(Math.abs(lat)===90)assert.equal(F.heightAt(0,lat),F.heightAt(-154,lat));
    assert.ok(Math.abs(F.heightAt(-180+1e-10,lat)-F.heightAt(180-1e-10,lat))<1e-5);
}
assert.ok(F.heightAt(-26,36)<-500);
assert.ok(F.heightAt(87,28)>3700);
assert.ok(F.heightAt(20,57)<0);
assert.equal(F.heightAt(0,91),null);
for(const lon of [4,4+1/120,4+8.5/60,32-8.5/60,32]){
    assert.ok(Math.abs(F.heightAt(lon+1e-9,54)-F.heightAt(lon-1e-9,54))<.001);
}
const p=P.profile(null,"Vänern → Göteborg");
assert.ok(p.points.length>100&&p.values.every(Number.isFinite));
assert.ok(p.compare.some(Number.isFinite)&&p.compare.some(x=>x==null));
const {waters}=await gg("Hydrography");
let count=0,named=0;
for(let k=1;k<waters.length;k++){
    const [,name,,,,,,width]=waters[k];if(!width)continue;
    const r=W.channelLine(k);count++;
    assert.ok(r.length>=2&&r.every(x=>Number.isFinite(x.lon+x.lat+x.level)));
    assert.ok(!r.some((x,i)=>i&&x.level>r[i-1].level+.01));
    if(!name)continue;
    // Exercise every original Natural Earth landing even under SVAR.
    const p=W.findWater(name,false);
    if(p?.key!==k)continue;
    named++;
    assert.equal(W.waterSite(p.lon,p.lat,undefined,false)?.key,k);
    const actual=W.findWater(name);
    assert.ok(actual);
    assert.equal(W.waterSite(actual.lon,actual.lat)?.key,actual.key,name);
}
assert.ok(count>=9474&&named>=2846);
}
""", timeout=60)

    @unittest.skipUnless(os.environ.get('GG_TEST_AQUARIUS')=='1', 'Optional pinned Aquarius installation')
    def test_planet_aquarius_wave_through_real_bed(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const A=await gg("Aquarius"),M=await gg("Matter"),C=await gg("Cosmos"),W=await gg("Hydrosphere");
const wasm=await A.wasm("glass"),shape=await A.waveProfile();
assert.equal(shape.length,12);
assert.ok(Math.abs(shape.reduce((s,x)=>x+s))<1e-12);
for(let i=1;i<=128;i++){
    const R=.13+i*.04,H=.04+(i%13)*.38,U=.01+(i%7)*.09;
    const c=M.circulation(M.coastWater,R,H,U),{density,viscosity}=M.coastWater;
    const t=.1*i,x=R*Math.cos(t),y=H*Math.sin(t);
    const a=c.at(x,y,0);
    assert.ok(Math.abs(a.psi)<1e-14&&Math.abs(a.velocity[0]*x/R**2+a.velocity[1]*y/H**2)<1e-12);
    const p=wasm.ss_a4_pressure(x,y,0,R,H,U,density,viscosity);
    assert.ok(Math.abs(p-a.pressure)<1e-7);
    assert.ok(Math.abs(c.at(c.split,0,0).pressure-c.minimum)<1e-7);
    assert.equal(c.flux+c.returnFlux,0);
}
for(const place of ["göta älv","vänern","östersjön","hav","emån"]){
    const v=C.approach("vatten "+place),s=v.space,start=7870*86400;
    const go=t=>C.setTimeSeconds(s,t+start,v);
    go(0);
    assert.match(C.waterLabel(s,"våg","0.2",shape),/Aquarius/);
    const q=s.physics.wave;
    assert.ok(Math.abs(q.disturbance.reduce((s,x)=>s+x))<1e-11);
    assert.ok(q.bottom.every(Number.isFinite));
    const at=t=>W.wavePatch(q,t+start);
    assert.equal(at(-1),null);assert.equal(at(121),null);
    const zero=at(0);
    go(2);
    assert.match(C.waterLabel(s),/Långvåg vid mitten/);
    const p=at(2);assert.notDeepEqual(p.pixel,zero.pixel);
    for(const t of [5,1,0,2]){
        go(t);
        const a=at(t);
        assert.ok(a.pixel.every(Number.isFinite));
        assert.ok(Math.abs(a.error.volume)<1e-6&&Math.abs(a.error.salt)<1e-5);
        if(t===0)assert.deepEqual(a,zero);
        if(t===2)assert.deepEqual(a,p);
    }
    C.waterLabel(s,"temperatur","0 K");
    assert.doesNotMatch(C.waterLabel(s,"våg","0.1",shape),/Aquarius/);
}
}
""", timeout=60)

    def test_planet_sweref_lake_outlets_and_branch_profiles(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const P=await gg("EarthMap"),W=await gg("Waterways"),S=await gg("Sweref");
const D=await gg('SwedenData');
for(const [lon,lat,x,y] of [[12.75,55,356083.438,6097106.672],[14.25,55,452024.069,6095048.642],[12.75,57,363331.554,6319636.937],[19.5,57,773251.054,6326392.707],[11.25,59,284626.066,6546096.724],[19.5,59,758410.519,6548757.206],[12.75,61,378323.44,6764877.311],[18.75,61,702745.127,6768593.345],[12,63,348083.148,6989134.048],[19.5,63,727798.671,6993565.63],[13.5,65,429270.201,7209293.753],[21.75,65,817833.405,7225449.115],[16.5,67,565398.458,7432168.174],[24,67,891298.142,7459745.672],[21,69,739639.195,7666089.698]]){
    const p=S.toGrid(lon,lat),r=S.fromGrid(p.x,p.y);
    assert.ok(Math.hypot(p.x-x,p.y-y)<.001);
    assert.ok(Math.hypot(r.lon-lon,r.lat-lat)<1e-10);
}
const sea=W.findWater("Vänern"),v=W.drainage(sea),n=W.drainage(sea,"Nordre älv");
assert.ok(v.sea&&n.sea&&!v.loop&&!n.loop);
assert.equal(W.waterSite(v.mouth.lon,v.mouth.lat).name,"Rivö fjord");
assert.equal(W.waterSite(n.mouth.lon,n.mouth.lat).name,"Nordre Älvs fjord");
assert.equal(n.selected,true);
assert.equal(v.forks.filter(f=>f.choices.includes('Nordre älv')).length,1);
assert.ok(v.points[0].lat>58.34&&v.points[0].lat<58.4);
assert.ok(Math.abs(v.points[0].level-44.33)<.00001);
const shared=v.forks.find(f=>f.choices.includes('Nordre älv')).index+1;
assert.deepEqual(v.points.slice(0,shared),n.points.slice(0,shared));
assert.ok(!P.drainageProfile(null,"Vänern via Dalälven").points);
for(const [name,target] of [['Vänern','Göta älv'],['Vättern','Motala ström'],['Mälaren','Norrström'],
    ['Hjälmaren','Mälaren'],['Klarälven','Vänern'],['Fyrisån','Mälaren'],['Båven','Nyköpingsån'],
    ['Ringsjön','Rönne å'],['Storsjön','Indalsälven'],['Siljan','Dalälven']]){
    const site=W.findWater(name),path=W.drainage(site);
    assert.ok(path.sea&&path.names.includes(target),name);
    assert.ok(path.points.every((p,i,a)=>Number.isFinite(p.level+p.lat+p.lon)&&(!i||p.level<=a[i-1].level+.001)));
    const m=P.drainageMap(null,name,true);
    assert.ok(m.centre&&P.mapPoint(m.centre,null).includes("SMHI SVAR"));
}
const used={};
let sampled=0,stops=0;
for(let i=1;i<D.features.length;i++){
    const [kind,name,,,,size,,,,ref]=D.features[i];
    if(!size||!ref||!['lake','river','canal'].includes(kind))continue;
    if(kind!=='lake'){
        const points=W.channelLine(1000000+i);
        assert.ok(points.length&&points.every((p,j,a)=>Number.isFinite(p.level+p.lat+p.lon)&&(!j||p.level<=a[j-1].level+.001)));
        sampled++;
    }
    if(i%599===0&&name){
        const s=W.findWater(name);
        assert.equal(W.waterSite(s.lon,s.lat)?.key,s.key);
        const t=W.drainage(s);
        if(t&&!t.sea)stops++;
    }
}
assert.ok(sampled>=28919);
for(const name of ["Göta älv","Nordre älv","Emån","Klarälven"]){
    const f=W.findWater(name),q=W.waterSite(f.lon,f.lat);
    const t=W.drainage(q);
    assert.ok(Math.hypot(t.points[0].lon-f.lon,t.points[0].lat-f.lat)<.00002);
    assert.ok(Math.abs(Math.hypot(q.east,q.north)-1)<1e-10);
    W.locateWater(f.lon,f.lat,used);
    W.locateWater(-26,36,used);
    assert.equal(used.key,-1);assert.equal(used.streamNode,0);assert.equal(used.regional,false);
}
}
""", timeout=70)

    def test_planet_coastal_history_and_estuary_tracers(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const C=await gg("Cosmos"),W=await gg("Waterways"),S=await gg('Surface'),E=await gg('Ephemeris'),J=await gg('CoastalHistory'),B=await gg('Catchment'),L=await gg("Trajectories");
const d=E.dayOf("2025-10-12 12:00"),base=C.approach("vatten vänern");C.setTimeSeconds(base.space,d*86400,base);C.waterLabel(base.space,"regn","4");
const run=base.space.physics.water[0];

const P=await gg("EarthMap"),M=await gg("EarthHeights"),A=await gg("Shark");
const at=day=>C.setTimeSeconds(base.space,Math.round((d+day)*86400),base);
const initial=structuredClone(run.now);
assert.deepEqual(Object.keys(initial.mouths),["north","south"]);
for(const [zone,m] of Object.entries(initial.mouths)){
 const v=C.approach("jorden "+m.lat+" "+m.lon),s=v.space;s.physics=base.space.physics;
 C.setTimeSeconds(s,d*86400,v);
 const state=C.earthSea(s),r=state.reach,bed=S.earthLevel(m.lon,m.lat,s);
 const info=P.seaPoint(m.lon,m.lat,s);
 assert.ok(r.plume.weight>.999&&r.depth>0&&bed.key<0);
 assert.ok(Math.abs(r.depth-bed.depth)<1e-8&&Math.abs(r.stage-bed.level)<1e-8);
 assert.ok(Math.abs(info.T+273.15-r.material.T)<1e-7&&Math.abs(info.S-r.material.diagram.S)<1e-8);
 assert.ok(Math.abs(J.tideHeight(m.lon,m.lat,d)-(state.lunar+state.sunTide))<1e-10);
 assert.equal(r.site.levelSource.name,zone==="north"?"Marstrand":"Göteborg-Tångudden");
 assert.ok(r.site.levelSource.hourly&&r.site.levelSource.good);
 assert.equal(J.coastReading(m.lon,m.lat,d,6,false,{from:d,dates:[d,d+1]}),null);
 assert.ok(m.prior.last<d&&m.prior.fit.test===15&&m.prior.fit.mae>0);
 const salt=L.trajectory(s,"salthalt"),oc=L.trajectory(s,"nivå 2018 2025");
 assert.equal(oc.values.length,96);assert.ok(oc.test.n>=16);
 assert.equal(salt.values.length,84);assert.equal(salt.compare.filter(Number.isFinite).length,84);
 assert.equal(salt.position.at(-1),1);assert.ok(salt.position.every((v,i)=>!i||v>salt.position[i-1]));
 assert.ok(salt.message.includes(m.prior.name));
 if(zone==="north"){
   assert.equal(r.site.msl,960);
   assert.ok(Math.abs(M.chartDepth(m.lon,m.lat).depth-5.9)<1e-6);
   assert.equal(J.coastReading(m.lon,m.lat,d,4,true),null);
 }else{
   assert.equal(r.site.msl,0);
   assert.equal(J.coastReading(m.lon,m.lat,d,4,false),null);
   assert.ok(L.trajectory(s,"djupsalt").message.includes("16 m"));
 }
 const q=A.localSamples(m.lon,m.lat,-Infinity,d,"SP",32,true);
 const past=A.coastalPrior(m.lon,m.lat,d-365,"Vänern",m.share);
 assert.ok(past.last<d-365);
 const v1=A.fitExchange(q.rows,"Vänern",m.share);
 const later=q.rows.findLastIndex(x=>x.flags===3);
 const rows=structuredClone(q.rows);
 rows[later].SP=39;
 const v2=A.fitExchange(rows,"Vänern",m.share);
 assert.equal(v1.train,v2.train);assert.notEqual(v1.mae,v2.mae);
}
at(7);
const end=structuredClone(run.now),err=B.catchmentError(end);
assert.ok(Math.abs(err.volume)<.001);
assert.ok(Math.abs(err.salt)<1e-12*(end.budget.saltIn+end.start.salt));
assert.ok(Math.abs(err.heat)<1e-12*end.start.heat);
for(const [zone,m] of Object.entries(end.mouths))assert.ok(m.salt>0&&m.salt<initial.mouths[zone].salt);
at(-1);assert.equal(run.now,null);at(.33);at(4);at(7);assert.deepEqual(run.now,end);
at(0);assert.deepEqual(run.now,initial);
assert.equal(M.chartDepth(0,0),null);

}
""", timeout=60)

    def test_planet_stellar_evolution_irradiance_and_replay(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const S=await gg('Solar'),L=await gg('StellarEvolution'),U=await gg('Cosmology');
const E=await gg('Ephemeris'),C=await gg('Cosmos'),A=await gg('Matter');
const scores=S.solarScores();
assert.equal(scores.length,6);
assert.equal(scores[0].code,'GS98');
assert.ok(scores[0].check<.002&&scores[0].density<.005);
for(const {code} of scores){
    const c=S.solarInterior(0,code),t=S.solarInterior(1,code);
    assert.ok(c.T>15e6&&c.T<16e6&&c.rho>138000&&c.rho<165000&&c.g===0&&c.count===0);
    assert.ok(Math.abs((t.power+t.neutrinos)/(t.count*1.602176634e-13)-26.730968425/2)<1e-10);
    assert.ok(t.cno>0&&t.pp>t.cno&&Math.abs(t.power/A.solarPower-1)<.01);
    let count=0;
    for(let i=0;i<=2000;i++){
        const s=S.solarInterior(i/2000,code);
        assert.ok(s.count>=count*(1-1e-12)&&s.c>0&&s.P>0&&s.T>0&&s.rho>0&&s.g>=0);
        count=s.count;
    }
}
assert.throws(()=>S.solarInterior(-.01),RangeError);
assert.equal(S.sunlight(E.dayOf('2018-01-10')).source,'SORCE');
assert.equal(S.sunlight(E.dayOf('2040-01-01')).source,'nominal');
const d=E.dayOf('2020-03-07');
assert.equal(S.sunlight(d+2,{from:d}).value,S.sunlight(d-1).value);
assert.equal(S.sunlight(d+4,{from:d}).value,S.sunlight(d-1).value);
const earth=C.lookup('jorden'),sun=C.lookup('sol');
let count=0,err=0;
for(let d=E.dayOf('2003-01-01');d<=E.dayOf('2026-11-30');d++){
    const q=S.timDay(d,'TSIS')??S.timDay(d,'SORCE');
    if(!q)continue;
    // Game coordinates use the home island origin, not heliocentric zero.
    const at={days:q.centroid},centre=C.positionAt(sun,at);
    const offset=C.positionAt(earth,at).map((x,i)=>x-centre[i]);
    const flux=C.starlight(sun,Math.hypot(...offset),{days:d})*A.sunAtOneAU;
    err+=Math.abs(flux-q.earth);count++;
}
assert.ok(count>7900&&err/count<.01);
assert.ok(C.luminosity(C.lookup('proxima'))>.0014);
assert.ok(C.starProperties(C.lookup('sirius')).mass===2.063);
assert.equal(await L.openTracks(),196);
const {evolutionaryTracks:tracks}=await gg('StellarTracks');
let total=0;
for(let i=0;i<tracks.length;i++){
    const m=tracks[i].mass;
    for(const mass of i?[m,Math.sqrt(m*tracks[i-1].mass)]:[m]){
        const t=L.stellarTrack(mass);
        let last=mass;
        for(let j=0;j<t.n;j++){
            const q=L.evolveStar(mass,t.ages[j]);
            assert.ok(q.stage&&q.mass<=last+1e-13&&q.lost>=0&&q.h+q.he+q.carbon+q.oxygen<=1.00001);
            assert.ok(q.coreT>0&&q.rho>0&&q.pp>=0&&q.cno>=0&&q.triple>=0);
            assert.ok(Math.abs(q.power/A.solarPower/(q.radius/sun.radius)**2/(q.T/5772)**4-1)<.00015);
            last=q.mass;total++;
        }
    }
}
assert.equal(total,515184);
assert.equal(L.stellarTrack(.09),null);
const ref=L.identifyTrack('sol'),space={days:0,physics:{stellar:ref}};
const start=L.starNow(space);
assert.ok(Math.abs(start.power/A.solarPower-S.sunlight(0).value/A.sunAtOneAU)<1e-12);
assert.ok(start.pp>start.cno&&start.stage==='huvudserien');
assert.ok(U.setEpoch(space,1)&&L.starNow(space)===null);
assert.ok(U.setEpoch(space,L.starEpoch(ref,5e9))&&L.starNow(space).h<start.h);
assert.ok(U.setEpoch(space,U.today()));
assert.deepEqual(L.starNow(space),start);
const ages=L.stellarCurve(ref,'fusion').times;
assert.ok(ages.every((t,i)=>t>0&&(!i||t>ages[i-1])));
assert.match(L.stellarValidation(),/78 undanhållna/);
}
""", timeout=75)

    def test_planet_particle_tables_time_and_sum_rules(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const A=await gg('Atoms'),Q=await gg('Quarks'),M=await gg('Micro'),S=await gg('Scale'),C=await gg('Cosmos');
const {activityLabel,microReadout}=await gg('MicroReadout');
const {nuclides,ionSteps}=await gg('AtomicData'),{bjorken,scales,packed}=await gg('QuarkData');
const close=(a,b,tol=1e-12)=>assert.ok(Math.abs(a-b)<tol,[a,b]);
let tables=0;
for(const [z,n,s,m,dm,estimated,b,r,dr,ab,jp,stable,t,limit] of nuclides){
    if(!z)continue;
    const atom=A.nuclide(s+'-'+(z+n));assert.equal(atom.n,n);assert.equal(atom.z,z);
    assert.equal(atom.mass,m==null?null:m/1e6);
    if(stable)assert.equal(A.decayFraction(atom,1e15),1);
    else if(t>0&&(!limit||limit==='AP'))close(A.decayFraction(atom,t),.5);
    else assert.equal(A.decayFraction(atom,1),null);
    if(r){
        let sum=0,square=0;
        for(let i=0;i<200;i++){
            const h=r/32,x=(i+.5)*h,d=4*Math.PI*x*x*M.chargeDensity(atom,x)*h;
            sum+=d;square+=d*x*x;
        }
        close(sum,z,1e-9);close(Math.sqrt(square/sum),r,1e-9);
    }
}
const elements=Array.from({length:119},(_,z)=>nuclides.find(t=>t[0]===z)[2]);
for(const [z,q,,,,E] of ionSteps)assert.equal(A.ionStep(elements[z],q).energy,E);
for(const el of elements.slice(1)){
    let last=-1;
    for(const T of [0,10,2500,6000,1e4,3e4,2e5,1e6,1e8]){
        const sample=A.ionBalance(el,T,1e18);
        if(!sample)break;
        tables++;
        close(sample.fractions.reduce((a,b)=>a+b),1);assert.ok(sample.charge>=last-1e-12);
        last=sample.charge;
    }
}
assert.ok(tables>=58*9);
assert.equal(A.nuclide('syre').id,'O-16');assert.equal(A.nuclide('uran-238').z,92);
assert.equal(A.nuclide('Neutron').a,1);assert.equal(A.nuclide('deuterium').n,1);
assert.equal(A.nuclide('Kväve').z,7);
assert.equal(A.nuclide('Og294').estimated,true);assert.equal(A.nuclide('Og294').r,null);
assert.equal(A.nuclide('C199'),null);
close(A.hydrogenQ,26.730968425,2e-8);close(A.tripleAlphaQ,7.274748,2e-6);
close((await gg('Plasma')).ppChain().MeV,A.hydrogenQ);
const nH=1e22;
for(const T of [1500,3000,4000,6000,1e4,1e5,1e8]){
    const x=A.hydrogenIon(T,nH);
    close(A.ionBalance('h',T,nH*x).fractions[1],x);
}
assert.equal(A.hydrogenIon(0,nH),0);assert.equal(A.hydrogenIon(-1,nH),null);
assert.equal(A.ionStep('H').energy,13.598434599702);
assert.equal(A.ionStep('H').weight,2);assert.equal(A.ionStep('Fe').weight,9);
assert.equal(A.ionStep('Fe',12).energy,361);
const p=new Float32Array(Uint8Array.from(atob(packed),c=>c.charCodeAt(0)).buffer);
let count=0;
for(let j=0;j<scales.length;j++)for(const Q2 of [scales[j],Math.sqrt(scales[j]*scales[j+1])]){
    if(!Number.isFinite(Q2))continue;
    const budget=Q.protonBudget(Q2);
    close(budget.up,2,.002);close(budget.down,1,.002);close(budget.momentum,1,.009);
    for(const [i,t] of bjorken.entries()){
        const a=Q.proton(t,Q2);
        assert.ok(Object.values(a).every(x=>Number.isFinite(x)&&x>=0));
        if(Q2===scales[j]){
            const k=11*(scales.length*i+j);
            assert.equal(a.g,p[k+10]);assert.equal(a.d,p[k+5]);assert.equal(a.barU,p[k+3]);
        }
        count++;
    }
}
assert.equal(count,32100);assert.equal(Q.proton(0,10),null);assert.equal(Q.proton(.1,1),null);
close(Q.coupling(91.1876),.135,.00001);close(Q.proton(.1,10).F2,.409,.001);
for(let i=0;i<300;i++){
    const s=i*.019,t=i*.058,{p,tangent:d,velocity:v}=M.stringAt(s,t);
    const dot=(x,y)=>x.reduce((sum,z,k)=>sum+z*y[k],0);
    close(dot(v,d),0);close(dot(d,d)+dot(v,v),1);
    for(let k=0;k<3;k++){
        close(M.stringAt(s+2*Math.PI,t).p[k],p[k]);
        const h=.003;
        close(M.stringAt(s,t+h).p[k]+M.stringAt(s,t-h).p[k],
            M.stringAt(s+h,t).p[k]+M.stringAt(s-h,t).p[k]);
    }
}
const space=C.approach('sol').space;space.days=-63001.5;
microReadout('atom syre',space);
for(const [spec,mode] of [['kärna','nuclear'],['kvarkar','quarks'],['sträng','string'],['2p','excited'],
    ['atom','orbital'],['planck','ruler'],['superposition','coherent']]){
    S.scaleLabel(space,spec);assert.equal(S.scaleMode(space),mode);
}
M.clockStep(space,'0 as');const old=M.localPhase(space,0);
M.clockStep(space,'+100 as');assert.ok(Math.abs(M.localPhase(space,0)-old)>1);
M.clockStep(space,'-0,1 fs');assert.equal(M.localPhase(space,0),old);
M.clockStep(space,'+1 ys');assert.equal(space.physics.fine,1);
M.clockStep(space,'+0.1 ys');assert.equal(space.physics.fine,1);
assert.match(microReadout('sönderfall H3',space).message,/100 % kvar/);
space.days+=365;assert.match(activityLabel(space),/94,53/);
space.days-=365;assert.match(activityLabel(space),/100 % kvar/);
}
""", timeout=60)

    def test_planet_camera_optical_settings(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const {photoControl:photo}=await gg('SceneCamera');
const v={x:1,y:2,z:3,pitch:-.5,yaw:.7};
assert.equal(photo('foto',v),null);
assert.match(photo('zoom 2',null),/@strand/);
assert.match(photo('tilt 0',{space:{}}),/@strand/);
for(const cmd of ['zoom 3×','tilt -3°','shift 12 %','fokus 0,6 m','bländare f/4'])assert.match(photo(cmd,v),/^Objektiv/);
const expected={zoom:3,tilt:-3,shift:12,focus:.6,stop:4};
assert.deepEqual(v.photo,expected);
for(const bad of ['tilt 8.5','shift -36','zoom NaN','zoom 9','fokus 0','fokus 2 mm','bländare f/0']){
    assert.match(photo(bad,v),/auto/);assert.deepEqual(v.photo,expected);
}
photo('tilt auto',v);assert.equal(v.photo.tilt,undefined);assert.equal(v.photo.zoom,3);
photo('objektiv återställ',v);assert.deepEqual(v,{x:1,y:2,z:3,pitch:-.5,yaw:.7});
}
""", timeout=60)

    def test_planet_wavelength_transport(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const R=await gg('Radiometry'),D=await gg('SpectralData');
const same=(x,y,tol=1e-12)=>assert.ok(Number.isFinite(x)&&Math.abs(x-y)<tol,x+' against '+y);
const d65=R.tristimulus('d65'),sun=R.illuminant();
assert.deepEqual(d65.rgb,[255,255,255]);same(d65.xy[0],.3127,.0001);same(d65.xy[1],.329,.0001);
assert.equal(R.nm.length,471);same(sun.total,740.506,.001);assert.equal(sun.uncertainty.length,471);
assert.ok(sun.uncertainty.every(q=>q>0));
for(const T of [0,2.725,26,38,100,1800,5772,12000,50000,1e9]){
    const light=R.illuminant('K:'+T),rgb=R.blackbodyColour(T);
    assert.ok([...light.values,...light.white,...rgb].every(x=>Number.isFinite(x)&&x>=0));
    // Only zero kelvin has exactly zero radiance. At 38 K even the tiny
    // Wien tail is representable as a double, but encodes as black.
    if(!T)assert.deepEqual(rgb,[0,0,0]);
    if(T===38)assert.ok(R.planckRadiance(830,T)>0);
    if(T<100)assert.deepEqual(R.toSRGB(rgb),[0,0,0]);
    if(T===1800)assert.ok(rgb[0]>rgb[1]*3);
    if(T===12000)assert.ok(rgb[0]<rgb[2]);
    for(let i=0;i<3;i++)same(light.white[i],rgb[i],.001);
}
const spectrum=R.illuminant('K:5772').values;
same(R.nm[spectrum.indexOf(Math.max(...spectrum))],2.897771955e6/5772,.51);
for(const [name,lines] of Object.entries(R.lamps)){
    const s=R.illuminant(name);
    same(s.total,lines.reduce((x,k)=>x+k[1],0),1e-6);
    same(s.values.reduce((t,v,i)=>t+v*R.nm[i],0),lines.reduce((t,k)=>t+k[0]*k[1],0),1e-7);
}
for(const key of Object.keys(D.nk)){
    for(const angle of [0,45,89.999,90]){
        const a=R.transport(key,2,angle);
        const b=R.transport(key,4,angle);
        for(let i=0;i<471;i++){
            const r=a.reflected[i],n=a.n[i],k=a.k[i];
            same(r+a.passed[i]+a.absorbed[i],1);
            if(!angle)same(r,((n-1)**2+k*k)/((n+1)**2+k*k));
            if(angle===90)same(r,1,1e-8);
            same(b.passed[i]*(1-r),a.passed[i]**2);
            assert.ok(r>=0&&a.passed[i]>=0&&a.absorbed[i]>=0);
        }
    }
}
const a=R.sampleMaterial('vatten','sol',1);
same(a.passed[90],.9567,.0001);same(a.passed[290],.7092,.0001);
assert.ok(R.sampleMaterial('is','sol',1).passed[90]>a.passed[90]);
assert.equal(R.sampleMaterial('järn','sol',.001).passed[190],0);
assert.ok(R.sampleMaterial('våt sand').xyz[1]<R.sampleMaterial('sand').xyz[1]);
assert.equal(Object.keys(D.discs).length,19);
for(const key of Object.keys(D.discs)){
    const value=R.discColour(key);assert.ok(value.albedo>0&&value.rgb.every(v=>Number.isFinite(v)&&v>=0));
}
assert.deepEqual(R.discColour('jorden'),R.discColour('earth'));
assert.ok(!R.discColour('nibiru'));
const world=R.shelfSpectrum();assert.ok(world[0]>world[1024]&&world[1026]>world[1024]);
const layer=R.coastSpectrum();
assert.equal(layer.pixels.length,layer.stations*12);
assert.ok(layer.pixels.every(x=>Number.isFinite(x)&&x>=0));
assert.ok(layer.pixels[0]>layer.pixels[4*(layer.stations-1)]);
const view={};
for(const name of ['ljus 455 nm','ljus natrium','ljus 3000 k','ljus 0 k','ljus 520,5 nm']){
    const c=R.spectrumCommand(name,view);assert.ok(c.changed,c.message);
}
assert.equal(view.illumination,'nm:520.5');
for(const name of ['ljus 890 nm','ljus -1 k','ljus constructor','spektrum vatten 1 m 95°']){
    assert.ok(!R.spectrumCommand(name,view).changed);
    assert.equal(view.illumination,'nm:520.5');
}
R.spectrumCommand('ljus auto',view);assert.equal(view.illumination,undefined);
for(const name of ['spektrum vatten 5 m 45°','kurva spektrum sol','spektrum våt sand','spektrum is 0 m','spektrum månen']){
    const a=R.spectrumCommand(name,view);
    assert.equal(a.chart.values.length,471);assert.doesNotMatch(a.message,/NaN|undefined|Infinity/);
    if(name.includes('månen'))assert.equal(a.chart.values[0],null);
}
}
""", timeout=60)

    def test_pilot_world_scale_material_and_curve(self):
        self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const {worldGoal,sampleKind,shootFocus}=await gg('WorldScale'),{lo,hi,sceneAt,surfaceSample}=await gg('ChartSpace');
const {visit}=await gg('Planet');
const {horizon,bodies}=await gg('Cosmos'),{curveSample,curveEmbedding,curvePosition,curvePoint}=await gg('Curve');
const {fieldNoise}=await gg('Flora'),{sand}=await gg('Geology');
const {sandSample,makeBed,distribute}=await gg('Sediment');
assert.equal(worldGoal('scale',0,1),lo);
assert.ok(Math.abs(worldGoal('scale',1,1)-hi)<1e-12);
assert.equal(worldGoal('zoom',1,-3),-3.165);
assert.equal(worldGoal('level',6,1,bodies[0]),Math.log10(2.36*horizon));
assert.equal(worldGoal('metres',-23.06,1),-23.06);
assert.equal(sampleKind({type:'quartz',source:'Sand · kvartsprov'},.004),'sand');
assert.equal(sampleKind({type:'quartz',source:'Klipphäll · kvartsprov'},.004),'');
assert.equal(sampleKind({type:'leaf'},.00003),'leaf');
const meadow=visit('växt gräs');
assert.equal(shootFocus(meadow,new Float32Array(48)).extract.kind,'leaf');
assert.equal(shootFocus(visit('växt cushionsponge'),new Float32Array(48)).extract.kind,'unknown');
assert.equal(shootFocus({...meadow,frame:visit('växt andmat').frame},new Float32Array(48)),null);
const patch=sandSample(sand,fieldNoise,43),grains=patch.grains,mid=0;
assert.equal(grains.length,1681);
for(let i=0;i<grains.length;i++){
    const g=grains[i];
    for(let j=0;j<i;j++){
        const p=grains[j];
        assert.ok((p.x-g.x)**2+(p.z-g.z)**2>=(p.r+g.r)**2-1e-18);
    }
}
const mass=()=>grains.reduce((s,p)=>s+p.r**3,0),volume=mass(),before=grains[mid].y;
assert.equal(patch.lift(mid,false),1);
assert.ok(grains[mid].y>before);
assert.equal(patch.lift(mid,true),0);
assert.ok(patch.drop(.005,0));
for(let i=0;i<50;i++)patch.advance(.003);
assert.ok(!patch.moving&&grains[mid].x>.004);
assert.ok(patch.lift(mid,true)>20);
assert.ok(patch.drop(-.003,0));
for(let i=0;i<50;i++)patch.advance(.003);
assert.equal(patch.held,0);assert.equal(mass(),volume);
assert.ok(grains.every(p=>!p.held&&!p.falling&&p.y>=p.r));
const bed=makeBed(0,0,.2,sand,9.81,()=>0);
const scene=sceneAt({frame:[[1,0,0],[0,1,0],[0,0,1]],y:1,soil:bed},new Float32Array(48));
const sample=surfaceSample(scene),h=sample(scene.up,.01);
distribute(bed,0,0,.001,.3);assert.ok(sample(scene.up,.01)>h);
const c=curveSample(256);
for(let j=0;j<20&&c.extend(64);j++){}
assert.equal(c.points.length,256);
const ids=new Set();
for(const {x,y,p} of c.points){
    assert.ok(curvePoint(x,y));
    const vector=curveEmbedding(x,y);
    assert.equal(vector.length,64);
    assert.deepEqual(curvePosition(vector),p);
    assert.ok(Math.hypot(...p)>1.04&&Math.hypot(...p)<1.16);
    ids.add(x+','+y);
}
assert.equal(ids.size,256);
const other=curveSample(256);
const wanted=c.points.at(-1);
assert.equal(other.select(wanted.x,wanted.y),0);
assert.equal(other.select(1n,1n),null);
other.extend(500);
assert.deepEqual(other.points[0],wanted);
assert.equal(other.points.length,256);
assert.equal(other.select(wanted.x,wanted.y),0);
assert.equal(other.points.filter(p=>p.x===wanted.x&&p.y===wanted.y).length,1);
assert.throws(()=>curveEmbedding(1n,1n));
const {starField,fieldCount,modulus}=await gg('Curve');
assert.throws(()=>starField(fieldCount+1n));
const first=starField(1n),next=starField(2n),last=starField(fieldCount);
for(const slice of [first,next,last]){
    let turns=0;
    while(slice.extend(96))assert.ok(++turns<=42);
    assert.ok(slice.points.length>0&&slice.points.length<=8192);
    const seen=new Set(slice.points.map(p=>p.x+','+p.y));
    assert.equal(seen.size,slice.points.length);
    for(const {x,y} of slice.points){
        assert.ok(curvePoint(x,y));
        if(y)assert.ok(seen.has(x+','+(modulus-y)));
    }
}
assert.deepEqual(first.points.slice(0,256),c.points);
const earlier=new Set(first.points.map(p=>p.x));
assert.ok([...next.points,...last.points].every(p=>!earlier.has(p.x)));
assert.ok(last.points.length<=2*Number(modulus%4096n));
}
""")

    def test_planet_chart_focus_and_navigation(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const C=await gg("Cosmos"),P=await gg("Planet"),A=await gg("ChartSpace"),S=await gg("ChartSample");
const {observer,level,landmark,chartTrack,surfacePoint,sceneAt,pointOf,spanText,spacePick,coastPick,cameraBasis,earthPoint,global:out,local,norm,vadd,unit,vdot,vcross}=A;
const wanted=[45.8765,-124.31004],days=[0,9450,18260,-73042,0];
for(const label of ["hem","jorden","saturnus","månen","mars","titan","europa","pluto"]){
    const t=P.visit('yta '+label+' '+wanted.join(' '));
    assert.ok(t,label);
    const start=t.frame.flat();
    for (const day of days){
        let s=t.space;
        if(s)assert.ok(C.setTimeSeconds(s,day*86400,t));
        else s={days:day,anchor:0,delta:t.frame[1]};
        const up=C.groundSite(s);
        assert.ok(Math.abs(up.lat-wanted[0])<1e-8&&Math.abs(up.lon-wanted[1])<1e-8,[label,day,up.lon,up.lat]);
        assert.ok(Math.abs(vdot(t.frame[0],t.frame[1]))<1e-10);
        assert.ok(Math.abs(vdot(t.frame[1],t.frame[2]))<1e-10);
    }
    assert.deepEqual(t.frame.flat(),start);
}
for (const name of ['jorden','venus','merkurius','månen','titan','ceres']) {
    const o=landmark(name).body;
    const t=chartTrack(o,0,false,365,72),a=chartTrack(o,0,true,1200,72);
    assert.deepEqual(t[72],[0,0,0,0]);assert.deepEqual(a[72],t[72]);
    assert.ok(norm(vadd(t[0],t.at(-1),-1))<.02*norm(t[0]),name);
    assert.ok(a.every((p,i)=>p.every(Number.isFinite)&&(!i||a[i-1][3]<p[3])));
    assert.deepEqual(t,chartTrack(o,0,false,365,72));
}

const {chartClock}=await gg("StarChart"),{galacticPixel,unpackDust}=await gg("ChartDust");
const v=C.approach('jorden');v.yaw=0;
const clock=chartClock({view:v,frozen:true,cursor:90,epoch:0},8000);
assert.equal(clock.scene,1.5);assert.ok(clock.epoch>0&&clock.epoch<1);
assert.deepEqual(clock,chartClock({view:v,frozen:true,cursor:90,epoch:0},9500));
const a=spacePick(v,.5+.08/6,.5+.1/6);
v.photo={zoom:6};
const b=spacePick(v,.58,.6);
assert.equal(b.body.name,'jorden');
assert.ok(norm(vadd(a.up,b.up,-1))<1e-10);
const t=P.visit(b.travel),land=C.groundSite(t.space);
const angle=Math.PI/180;
assert.ok(Math.abs(land.lat*angle-Math.asin(b.up[1]))<1e-10);
assert.ok(Math.abs(land.lon*angle-Math.atan2(b.up[2],-b.up[0]))<1e-10);
const beach={visitId:32},hit={visit:32,id:22,up:[0,1,0],h:0};
assert.equal(coastPick(beach,hit).extract.kind,'quartz');
assert.equal(coastPick(beach,{...hit,id:21}).extract.kind,'water');
assert.ok(P.visit(coastPick(beach,hit).travel));
assert.equal(coastPick(beach,{...hit,visit:33}),null);
assert.equal(coastPick(beach,{...hit,up:[0,0,0]}),null);
const q=S.quartzSample();
assert.equal(q.atoms[0].s,'Si');
let bonds=0;
for(const [i,j] of q.edges){
    if(i===0)bonds++;
    assert.equal(q.atoms[i].s,'Si');
    assert.equal(q.atoms[j].s,'O');
    const d=norm(vadd(q.atoms[i].p,q.atoms[j].p,-1));
    assert.ok(1.60<d&&d<1.62,d);
}
assert.equal(bonds,4);
let sum=[0,0,0];
for(let i=0;i<49152;i++){
    const u=galacticPixel(i);
    assert.ok(Math.abs(norm(u)-1)<1e-12);sum=vadd(sum,u);
}
assert.ok(norm(sum)<1e-8);
assert.equal(unpackDust(0),0);assert.equal(unpackDust(16),.00001);

}
""", timeout=60)

    def test_planet_plant_geometry_and_catalogue(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const {openAsBlob}=await import('node:fs');
const {fileURLToPath}=await import('node:url');
globalThis.XMLHttpRequest=class{
    open(method,url){this.name=fileURLToPath(url);}
    async send(){try{this.response=await openAsBlob(this.name);this.onload();}catch(e){this.onerror();}}
};

const {plantBlock,plantNamed,herbarium,plantDetail,community}=await gg('Flora');
const {visit,localSite}=await gg('Planet');
assert.equal(Object.keys(herbarium).length,174);
const counts=[0,0,0];
let forms=0;
for(const p of Object.values(herbarium)){
    assert.equal(p.blocks.length,3*p.variants);
    assert.equal(plantNamed(p.id.toLowerCase()),p,p.id);
    assert.ok(p.height>0&&p.distances[0]>=p.distances[1]);
    const target=visit('växt '+p.id.toLowerCase());
    assert.equal(target.shoot.id,p.id);
    if(p.group==='lagoon')assert.ok(target.diving);
    else assert.equal(localSite(target.frame[1]).name,target.shoot.site);
    assert.ok(target.frame.flat().every(Number.isFinite));
    for(let i=0;i<p.variants;i++){
        forms++;
        for(let l=0;l<=2;l++){
            const b=await plantBlock(p,i,l);
            assert.ok(b.extent>0&&b.extent<30);
            const n=b.position.length;
            assert.equal(b.joint.length,n);
            assert.equal(b.tissue.length,n);
            assert.equal(b.normal.length,n);
            assert.equal(b.colour.length*3,n*4);
            counts[l]+=b.indices.length/3;
        }
    }
}
assert.equal(forms,521);
assert.deepEqual(counts,[377917,827972,1865247]);
for(const [sv,id] of [['sjögräs','turtleGrass'],['ormbunke','woodFern'],['Helianthus annuus','sunflower'],['solros','sunflower']]){
    assert.equal(plantNamed(sv)?.id,id,sv);
}
assert.equal(plantNamed('toString'),null);
assert.equal(visit('växt').space,undefined);
for(const label of ['lagoon','reef','grove','shore','wood','savanna','boreal','marsh','lawn','meadow','field','pasture','arid','bank','damp'])
    for(let i=0;i<60;i++)assert.ok(herbarium[community(label,i/60)]);
assert.equal(plantDetail(herbarium.meadow,6),2);
assert.equal(plantDetail(herbarium.meadow,12),0);
assert.equal(plantDetail(herbarium.meadow,12,1,2),2);

}
""", timeout=96)

    def test_planet_precipitation_phase_shelter_and_rewind(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const I=await gg('Interception'),B=await gg('WeatherBoundary');
const dry=I.precipitationPhase(275.15,.42),warm=I.precipitationPhase(275.15,1);
assert.ok(dry.wetBulb<warm.wetBulb&&dry.snow>warm.snow);
assert.equal(warm.wetBulb,2);assert.ok(warm.snow<.1);
assert.ok(I.precipitationPhase(268,.9).snow>.999);
const eq=(a,b,tol=1e-10)=>assert.ok(Math.abs(a-b)<tol,[a,b]);
for(const T of [0,245,268,273.15,275,285,300,330]){
    let a=null;
    for(const rate of [3,0,.01,1,7,.35,0,45,0]){
        const dt=.26,air={air:T,humidity:.7,localPressure:97000,east:5,rate,sun:230};
        const b=I.wetStep(a,dt,air);
        for(let i=0;i<3;i++){
            assert.ok(b.runoff[i]>=0&&b.evaporated[i]>=0&&b.film[i]>=0&&b.film[i]<=1);
            eq((a?.frozen??0)+(a?.water[i]??0)+dt*rate,b.frozen+b.water[i]+b.runoff[i]+b.evaporated[i]);
        }
        a=b;
    }
}
const air={air:286,humidity:.73,rate:2,east:4,sun:324};
const x=I.wetStep(null,1,air),y=I.wetStep(null,.43,air),z=I.wetStep(y,.57,air);
for(let i=0;i<3;i++){
    eq(z.water[i],x.water[i]);eq(y.runoff[i]+z.runoff[i],x.runoff[i]);
}
const v={};
I.presetEvent(v,'snö',1);
const first=I.presetAt(v.showers,3601);
I.presetEvent(v,'klart',3601);
const clear=I.presetAt(v.showers,3601);
eq(first.driftE,clear.driftE);eq(first.driftN,clear.driftN);
assert.ok(I.presetAt(v.showers,7201).film.frozen<first.film.frozen);
assert.equal(I.presetAt(v.showers,0),null);
assert.deepEqual(I.presetAt(v.showers,3051).film,I.presetAt([v.showers[0]],3051).film);
I.presetEvent(v,'regn',3301);assert.equal(v.showers.length,2);
assert.equal(I.presetAt(v.showers,4001).kind,'regn');
const points=[-1,0,.25,1,3].map(h=>({hour:h,air:269,humidity:.9,east:1+h,north:2,rain:h>0?24:0}));
I.surfaceHistory(points,0,52);
assert.ok(points.at(-1).snowWater>2.65);
const window=B.saveWindow(points,{focus:0});
assert.equal(B.weatherKeys.length,32);
assert.equal(B.coastalAir('snö',5),null);
const r=B.coastalAir({window,start:0},1800);
eq(r.meteo.driftE,2250,1e-6);eq(r.meteo.driftN,3600,1e-6);
assert.ok(r.meteo.snowWater>0&&r.meteo.leafFilm>=0);
const points3=[-1450,1000,-1400,1450,1000,-1400,0,1000,1450];
const kinds={WOOD:0,LEAF:1};
for(const [kind,lit] of [[0,0],[1,116]]){
    const lids=I.rainShelter(points3,[0,0,0,kind],[0,1,2],3,kinds,0,()=>0,9,9);
    // The same roof or canopy shelters dry land and a 3 m deep channel.
    // Keep the shadow channel and all three uncovered samples intact.
    for(const depth of [0,3]){
        const bed=new Uint8Array(162);
        for(let i=0;i<81;i++)bed[2*i]=(4-depth)*4096>>8;
        const mask=I.exposedSurface([12,13,14,15],[-4,0],bed,lids,0,9,9);
        assert.deepEqual([...mask],[12,255,13,255,14,255,15,lit]);
    }
}
}
""", timeout=60)

    def test_planet_pbit_sample_journal_and_rewind(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const {openPbit}=await gg('Pbit'),B=await openPbit();
const {wasm}=await gg('Kernels');
const e=await wasm('pbit'),d=new DataView(e.memory.buffer),start=e.pbit_selftest(1000n);
assert.equal(d.getUint32(start,true),1);
const record=(i,element='O')=>({body:i%53,up:[Math.sin(i),0,Math.cos(i)],h:-20.413,scale:-3.82,medium:'water',element});
assert.equal(B.find(0,[0,0,1]),null);
for(let i=0;i<4096;i++){
 const a=record(i);assert(B.save(a));let b=B.find(a.body,a.up);
 assert(b);assert.deepEqual(B.identity(b.body,b.up),B.identity(a.body,a.up));
 assert(Math.hypot(...a.up.map((v,k)=>v-b.up[k]))<5e-12);
 assert.deepEqual({...b,up:a.up},a);
 if([0,1023,4094,4095].includes(i)) console.log(B.usage());
}
assert.equal(B.save(record(4096)),false);assert.equal(B.latest().length,4096);
const C=await openPbit(B.snapshot()); assert.deepEqual(C.latest(),B.latest());
for(let i=4095;i>=0;i--){
 assert(C.undo());const a=record(i);assert.equal(C.find(a.body,a.up),null);
}
assert(!C.undo());
for(let i=0;i<1024;i++)assert(C.save(record(1,'O')));
assert(C.save(record(1,'H')));assert.equal(C.latest()[0].element,'H');
assert(C.undo());assert.equal(C.latest()[0].element,'O');assert.equal(C.latest().length,1);
assert.deepEqual(C.identity(1,[1,0,0]),C.identity(1,[1,0,-0]));
assert.deepEqual(C.identity(1,[0,1,1e-16]),C.identity(1,[1e-16,1,0]));
assert.throws(()=>C.save({...record(4),up:[0,0,0]}));
console.log('pbit round trip, capacity and rewind passed');
}
""", timeout=60)

    def test_planet_local_atlas_ranges_and_land_cover(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const {openAsBlob}=await import('node:fs');
const {fileURLToPath}=await import('node:url');
let ranged=0,traffic=0;
globalThis.XMLHttpRequest=class{
    open(method,url){this.name=fileURLToPath(url);}
    setRequestHeader(k,v){
        assert.equal(k,'Range');
        this.range=v.match(/^bytes=(\d+)-(\d+)$/).slice(1).map(Number);
    }
    async send(){
        try{
            let b=await openAsBlob(this.name);
            if(this.range){
                ranged++;
                b=b.slice(this.range[0],this.range[1]+1);
                if(!b.size)throw Error('Range');
            }
            this.status=200;this.response=b;traffic+=b.size;
            await this.onload();
        }catch(e){this.onerror();}
    }
};
const A=await gg('BuiltAtlas'),S=await gg('ChartSpace'),C=await gg('Cosmos');
const {townMesh}=await gg('TownView');
const cities=[[18.0687,59.3293],[2.3488,48.85341],[-74.006,40.71],[24.94,60.17],[36.81667,-1.28333],[139.6917,35.6895],[-46.63,-23.55],[151.207,-33.867]];
const w=A.cityWindow(()=>{});
for(const [lon,lat] of cities){
 let city=S.earthPoint({lon,lat,name:''});
 const n=A.localTown(city.up,city.body.radius),start=performance.now();
 w.update(lon,lat,1080,n.radius);
 while(w.pending&&performance.now()-start<18000)await new Promise(r=>setTimeout(r,25));
 const m=townMesh(w.tiles,n,650,()=>0,1,1.5);
 const stat=m?.userData;
 const p=[];
 for(let i=-6;i<=6;i++)p.push(w.wet(lon,lat+i*.0006));
 assert.ok(!w.missing&&!w.pending&&stat?.houses>500&&stat?.streets>1000&&stat?.lakes>0,[lon,lat]);
 if(lon===2.3488||lon===18.0687)assert.ok(p.includes(2),'central river');
 const pos=m.geometry.getAttribute('position');
 assert.ok(pos.count>30000&&pos.array.every(Number.isFinite));
 m?.geometry.dispose();m?.material.dispose();
}
w.close();
assert.ok(ranged>20&&traffic<40*1024*1024,[traffic,ranged]);
const {atlasBytes,checkedAtlas}=await gg('AtlasIO');
await assert.rejects(checkedAtlas('Habitat',391935));
await assert.rejects(checkedAtlas('Habitat',391937));
await assert.rejects(atlasBytes("Habitat0",-3,2));
await assert.rejects(atlasBytes("Habitat0",0,200e6));
const {coverWindow,vegetated}=await gg('LandCover');
const atlas=coverWindow();
for (const [lon,lat,value] of [[23.88,52.75,115],[115.106,-8.798,200],[-70.028,-32.677,60],[18.068,59.32,50],[0,89,-1],[0,-75,-1]]){
    const info={};await atlas.update(lon,lat,400,true);
    const k=atlas.sample(lon,lat,info);
    assert.ok(!atlas.failed&&info.valid===(value!==-1));
    assert.equal(k,Math.max(0,value));
    assert.equal(vegetated(k),k===115);
    assert.ok(!info.coarse);
}
const pending=atlas.update(-147,65,125000,true);
const incoming=atlas.update(23.88,52.75,700,true);
await Promise.all([pending,incoming]);
assert.equal(atlas.sample(23.88,52.75),115);
const info={};atlas.sample(14,48,info);assert.ok(info.valid&&info.coarse);
const {materialAt}=await gg("ChartSample");
const {visit}=await gg('Planet');
const item=S.searchChart('bialowieza')[0];
const sc=S.sceneAt(visit('yta jorden 52.75 23.88'),null,item);
sc.cover=atlas;
assert.equal(materialAt(sc).type,'leaf');
assert.equal(materialAt({...sc,focus:{...item,building:true}}).type,'unknown');
assert.equal(materialAt(sc,{kind:'quartz',source:'test'}).type,'quartz');
atlas.clear();
console.log('eight real urban areas and local vegetation read',ranged,traffic);
}
""", timeout=60)

    def test_planet_leaf_geometry_and_smooth_dive(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const {nucleosome,localAtom}=await gg("Chromatin");
const {chartZoomStep}=await gg('StarChart'),{lo,hi}=await gg('ChartSpace');
const {atoms,edges,referenceSite,nearest,strand}=nucleosome();
assert.equal(atoms.length,13607);
assert.equal(atoms.filter(a=>a.group<2).length,6021);
assert.deepEqual(strand.map(a=>a.length),[146,146]);
assert.deepEqual(atoms[referenceSite].p,[0,0,0]);
assert.equal(atoms[localAtom()].s,'P');
for(const [s,i] of Object.entries(nearest)){
    assert.equal(atoms[i].s,s);
    assert.equal(localAtom({material:'leaf',index:133333},s),i);
}
const seen=new Set();
for(const [a,b] of edges){
    const dist=Math.hypot(...atoms[a].p.map((x,j)=>x-atoms[b].p[j]));
    assert.ok(a<b&&atoms[a].group===atoms[b].group&&dist>=1&&dist<2.5);
    seen.add(a+','+b);
}
assert.equal(seen.size,edges.length);
assert.equal(seen.size,14430);
const site=atoms.findLastIndex(a=>a.s==='N');
assert.equal(localAtom({material:'leaf',atom:'N',index:site},'N'),site);
const {openPbit}=await gg('Pbit'),book=await openPbit();
const probe={element:'N',medium:'leaf',body:9,scale:-8.91,h:87,up:[1,0,0],index:site};
assert.ok(book.save(probe));
assert.equal(book.latest()[0].index,site);
assert.equal(book.latest()[0].medium,'leaf');
assert.equal(book.latest()[0].element,'N');
for(const origin of [-2,-27,lo+.064,hi-.22]){
    for(const dir of [-1,1]){
        const v=dir*2.4;
        const expected=chartZoomStep(origin,0,origin,v,.2);
        let x={scale:origin,velocity:0,goal:origin,speed:v};
        for(let i=0;i<20;i++)x=chartZoomStep(x.scale,x.velocity,x.goal,x.speed,.01);
        for(const k of ['scale','velocity','goal'])assert.ok(Math.abs(x[k]-expected[k])<1e-8,[k,x[k],expected[k]]);
        const reversed=chartZoomStep(x.scale,x.velocity,x.scale,-v,1e-7);
        assert.ok(Math.abs(reversed.scale-x.scale)<1e-6&&Math.abs(reversed.velocity-x.velocity)<.0001);
        assert.ok(x.scale>=lo&&x.scale<=hi);
    }
}
console.log("chromatin sites and smooth zoom verified");
}
""", timeout=60)

    def test_planet_hyperspace_sources_are_disjoint_and_bounded(self):
        self.run_js(r"""
{
const gg=f=>import("./qml/components/engine/RelationCloud"+f+".js");
const fs=await import('node:fs');const S=await gg('Survey'),L=await gg('LabLessons');
const bytes=(await import('node:zlib')).gunzipSync(fs.readFileSync('./qml/components/engine/RelationCloudSurvey.bin'));
const data=S.installSurvey(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),true);
const scene=installation(128),relations=(await gg('RelationLessons')).relationLessons({scene});
const b=L.createLabLessons(0,data,relations),deck=b.train,panel=b.panel(32);
assert.equal(panel.length,32);
assert.equal(new Set(panel.map(r=>r.input)).size,panel.length);
assert.equal(deck.length,16);
assert.equal(new Set(b.domains).size,6);
for(const name of new Set(b.domains)){
 const size=deck.reduce((sum,d,k)=>sum+(b.domains[k]===name?d.length:0),0);
 assert.ok(size>=2000000,name+' '+size);
}
assert.equal(b.stats().attempts,0);
assert.ok(b.bytes>0&&b.bytes<=L.lessonLimit);
const gaia=await gg('GaiaCounts'),o=await gg('OrbitPeriods');
assert.equal(gaia.gaiaOrder,7);
assert.equal(gaia.gaiaCounts.length,196608);
assert.equal(gaia.gaiaCounts.reduce((v,n)=>v+n,0),1812731847);
assert.equal(o.periods.reduce((v,r)=>v+r[1],0),o.periodSource.count-o.periodSource.omitted);
const inputs=new Set(panel.map(r=>r.input));
for(const [k,d] of deck.entries()){
 // Exhaust the observational tables. The dense T,p,S grid is addressed
 // analytically, test the end points of every pressure and salt interval.
 for(let i=0;i<d.length;i+=k===2?307:k>=12?251:1){
  const row=d.at(i);
  if(!/^@x:[ -~]+=$/.test(row.input)||row.input.length+row.target.length+1>32||!row.target||inputs.has(row.input))
   assert.fail('invalid or overlapping '+k+' / '+row.input);
 }
 assert.ok(d.at(d.length-1).target);
}
for(const i of [0,1,3,5,6,7,8]){
 const keys=new Set();
 for(const part of [deck[i],b.quiz[i]])for(let k=0;k<part.length;k++){
  const row=part.at(k);
  if(keys.has(row.input))assert.fail('duplicate '+row.input);
  keys.add(row.input);
  if(i===0){
   const [,a,op,c]=/^@x:(\d+)([+*/-])(\d+)=$/.exec(row.input);
   assert.equal(Number(row.target),({'+':+a + +c,'-':a-c,'*':a*c,'/':a/c})[op]);
  }
 }
}
assert.equal(deck[0].length+b.quiz[0].length,5702);
assert.equal(deck[9].length+b.quiz[9].length,173224+1097833);
assert.equal(deck[10].length+b.quiz[10].length,100817);
assert.equal(deck[11].length+b.quiz[11].length,5595);
for(const [k,n,ops] of [[12,2048,2],[13,1024,3],[14,1024,3]]){
 assert.equal(deck[k].length+b.quiz[k].length,n*n*ops);
 for(const [pool,held] of [[deck[k],false],[b.quiz[k],true]]){
  for(let i=0;i<pool.length;i+=127){
   const row=pool.at(i),[a,c]=row.input.match(/\d+/g).map(Number);
   assert.equal((a&15)===(c&15),held);
   assert.equal(row.group,b.domains[k]);
  }
 }
}
assert.equal(b.include({train:Array(32)},32),null);
assert.equal(b.include({train:[]},8),null);
for(let n=0;n<36;n++){
 const data={train:[],validation:panel.slice()};
 const finish=b.include(data,32);
 assert.equal(data.train.length,1);assert.deepEqual(data.validation,panel);
 const group=data.train[0].group;
 finish({groups:{[group]:{loss:group==='logic'?12:1}}},n%2===0);
 finish(null,true);
 if(n===17)assert.equal(group,'logic');
}
assert.equal(b.stats().attempts,36);
assert.equal(b.stats().saved,18);
assert.deepEqual(b.panel(32),panel);

}
""", timeout=95)

    def test_planet_hyperspace_universe_pairs(self):
        report=self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const bytes=(await import('node:zlib')).gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin'));
const atlas=(await gg('Survey')).installSurvey(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),true);
const pairs=(await gg('UniverseLessons')).universeLessons(atlas);
const {createLabLessons}=await gg('LabLessons'),N=await gg('LabNumerics'),model={scene:installation(736)};
const book=createLabLessons(0,atlas,(await gg('RelationLessons')).relationLessons(model));
const a=await N.fitNumbers(book),b=await N.fitNumbers(book,{transfer:false});
assert.ok(a.shared.length>=7&&a.exportState().length<b.exportState().length);
assert.ok(Number.isFinite(a.order));
for(const deck of pairs.decks){
 for(const [held,n] of [[true,deck.tests],[false,deck.count]]){
  for(let i=0;i<=512;i++){
   const row=deck.at(Math.floor(i*(n-1)/512),held);
   assert.ok(row.i<row.j);
   assert.equal((row.j*(row.j-1)/2+row.i)%17===0,held);
   assert.ok(N.spatialOrder(a.order,row.x,row.y)===row.answer);
  }
  assert.throws(()=>deck.at(n,held),RangeError);
 }
}
assert.equal(pairs.decks.length,22);
assert.equal(pairs.decks.slice(0,14).reduce((n,d)=>n+d.count,0),1117436624603);
assert.equal(pairs.decks.slice(14).reduce((n,d)=>n+d.count,0),17*30720);
assert.match(pairs.probe(a.order),/5632\/5632/);
const {bjorken,scales}=await gg('QuarkData'),{proton}=await gg('Quarks');
const parton=pairs.decks.find(d=>d.id==='parton');
for(let j=0;j<768;j+=7){
 const r=parton.trainAt(j);
 const check=proton(bjorken[Math.floor((1+r.i%16)*bjorken.length/17)],scales[Math.floor((r.i>>4)*scales.length/16)]);
 assert.ok(Math.abs(r.a-[check.u,check.d,check.g][r.axis])<1e-6);
}
assert.match(pairs.show('par moln 1',a.order),/kondensat/);
assert.match(pairs.show('par vag 2',a.order),/dämpning/);
assert.match(pairs.show('par dr1 1',a.order),/källor per befolkad cell/);
assert.match(pairs.show('par meteor 3',a.order),/fart/);
assert.match(pairs.show('par icon 1',a.order),/modellväder/);
const view=(await gg('ViewLessons')).viewLessons();
view.observe({x:1,z:0});view.observe({x:2,z:0});
const tags=new Set();
for(let i=0;i<24;i++){
 pairs.advance(a.order);
 const pass={train:[]},done=book.include(pass,32,view,pairs);
 assert.ok(done);tags.add(pass.train[0].input.slice(0,3));done(null,i%2===0);
}
assert.deepEqual(tags,new Set(['@x:','@v:','@u:']));
const studio=(await gg('LabStudio')).createLabStudio({head:()=>model,enabled:()=>({checked:true}),fileSize:()=>0,active:()=>true});
const t=performance.now();assert.match(await studio.command('48*19'),/912/);
const cold=performance.now()-t;
const warm=performance.now();
for(let i=0;i<1000;i++)assert.match(await studio.command('48*19'),/912/);
const elapsed=performance.now()-warm;
console.log(JSON.stringify({cold,warm1000:elapsed,bytes:studio.bytes(),shared:a.shared,
 before:b.exportState().length,after:a.exportState().length,pairs:pairs.probe(a.order)}));
}
""")
        print(report.strip())

    @unittest.skipUnless(os.environ.get('GG_TEST_LAB_TRAINING')=='1','paired six-domain CPU trial')
    def test_planet_hyperspace_balanced_training(self):
        report=self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const bytes=(await import('node:zlib')).gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin'));
const atlas=(await gg('Survey')).installSurvey(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),true);
const scene=installation(736),O=await gg('Omni'),P=await gg('TrainingPolicy');
const model=(await C.enableCausalLanguageAsync(C.createModel(scene,vocab,{hidden:5,seed:42}),
 {width:16,layers:2,heads:2,ffn:42,context:32,factorRank:16,seed:42})).model;
const studio=(await gg('LabStudio')).createLabStudio({head:()=>model,
 enabled:()=>({checked:true}),fileSize:()=>0,active:()=>true});
const session=O.initSession(),book=studio.lessons(),domains=[...new Set(book.domains)];
const axes=domains.map(name=>book.domains.flatMap((id,k)=>name===id?[k]:[]));
const quiz=r=>axes.map(ids=>book.quiz[ids[r%ids.length]].at(207+Math.floor(r/ids.length)));
const panels=Array.from({length:12},(_,i)=>Array.from({length:5},(_,k)=>quiz(i*5+k)).flat());
assert.equal(new Set(panels.flat().map(x=>x.input)).size,360);
async function results(head){
 const groups=domains.map(()=>({loss:0,hits:0}));
 for(const panel of panels){
  const res=await C.scoreCausalKnowledgeAsync(head,panel,{budgetMs:12000});
  assert.equal(res.status,'PASS');
  for(const [j,g] of domains.entries()){
   const t=res.groups[g];
   groups[j].loss+=t.loss/panels.length;groups[j].hits+=Math.round(t.accuracy*t.examples);
  }
 }
 return {loss:groups.reduce((s,v)=>s+v.loss,0)/6,hits:groups.reduce((s,v)=>s+v.hits,0),groups};
}
const initial=await results(model),arms=['base','lab'].map(name=>({name,head:model,accepted:0,counts:Array(6).fill(0)}));
console.log(JSON.stringify({domains,initial}));
for(let r=0;r<256;r++){
 for(const arm of arms){
  const batch=O.causalKnowledgeDataset(session,{round:r,context:32,examplesPerDomain:4,
   validationPerDomain:4,trainingSelection:'spread',anchorValidation:true});
  const done=arm.name==='lab'?studio.include(batch,32):null;
  for(const q of batch.train.slice(24))arm.counts[domains.indexOf(q.group)]++;
  const before=await C.scoreCausalKnowledgeAsync(arm.head,batch.validation);
  const out=await C.trainCausalKnowledgeAsync(arm.head,batch.train,{
   learningRate:r<48?.1:P.AUTOMATIC_RATES[(r-48)%P.AUTOMATIC_RATES.length],
   gradientStrategy:'domain-minnorm',validationExamples:batch.validation,budgetMs:12000});
  assert.equal(out.status,'PASS');
  const ok=out.validation.loss<before.loss&&P.causalKnowledgeRetention(before,out.validation,
   arm.head.language.knowledgeAnchors,{requireNonRegression:true}).accepted;
  if(ok){arm.head=out.model;arm.accepted++;}
  done?.(before,ok);
 }
 if([47,127,255].includes(r))for(const {name,head,accepted,counts} of arms){
  const score=await results(head);
  console.log(JSON.stringify({round:r+1,name,accepted,counts,score}));
  assert.ok(accepted>0&&score.loss<initial.loss);
 }
}
assert.ok(arms[1].counts.every(n=>n>0));
}
""",timeout=900)
        print(report.strip())

    def test_planet_hyperspace_joint_learning(self):
        report=self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const bytes=(await import('node:zlib')).gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin'));
const atlas=(await gg('Survey')).installSurvey(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),true);
const model={scene:installation(736)},studio=(await gg('LabStudio')).createLabStudio({head:()=>model,
 enabled:()=>({checked:true}),fileSize:()=>0,active:()=>true});
const book=studio.lessons(),rounds=(await gg('LabRounds')).labRounds(book),n=10n**19n;
assert.equal(rounds.count,n);
const inputs=new Set();
for(const i of [0n,1n,2n,2n**53n,2n**53n+1n,n-2n,n-1n]){
 const rows=rounds.round(i);
 assert.equal(new Set(rows.map(r=>r.group)).size,6);
 assert.deepEqual(rounds.round(i),rows);
 inputs.add(rows.map(r=>r.input).join('|'));
}
assert.equal(inputs.size,7);
assert.throws(()=>rounds.round(n),RangeError);assert.throws(()=>rounds.round(-1n),RangeError);
for(let r=0;r<60;r++){
 const data={train:[],validation:book.panel(32)},before=structuredClone(data.validation);
 const done=studio.include(data,32);
 assert.equal(new Set(data.train.map(q=>q.group)).size,6);
 assert.deepEqual(data.validation,before);
 if(r%4===3)for(const q of rounds.round(BigInt(r)>>2n))assert.ok(data.train.some(x=>x.input===q.input));
 done(null,true);
}
assert.equal(book.stats().saved,60);
for(let i=25;i<=32;i++){
 const data={train:Array.from({length:i},()=>({input:'placeholder'}))};
 studio.include(data,32);assert.ok(data.train.length<=32);
}
assert.match(await studio.command('fråga '+n),/Språk/);
assert.match(await studio.command('fråga '+(n+1n)),/Välj/);
assert.match(await studio.command('överlapp 64'),/64 provomgångar/);
const expert=await (await gg('LabNumerics')).fitNumbers(book);
await assert.rejects(rounds.probe(expert,{cancel:()=>true}),/LAB_CANCELLED/);
const out=await rounds.probe(expert,{n:1000000});
for(let i=0;i<6;i++)for(let j=0;j<6;j++){
 assert.equal(out.both[i][j],out.both[j][i]);
 assert.ok(out.both[i][j]>=out.all&&out.both[i][j]<=out.both[i][i]&&out.both[i][i]<=out.n);
}
assert.ok(out.all<out.n&&out.all>.9*out.n);
console.log(out.report);
}
""",timeout=120)
        print(report.strip())

    def test_live_rsi_dialogue_retains_correct_answers_and_uses_bounded_rules(self):
        self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const {trainStudent,studentAnswer,improveDialogue}=await gg('Distillation'),O=await gg('Omni');
const {domains}=trainStudent(),m=domains.language;
const probes=[
 ['god kväll gg','Hej!'],['tjena hej','Hej!'],['hello gg','Hej!'],['hej hallå','Hej!'],
 ['gg tack så mycket','Varsågod!'],['gg stort tack','Varsågod!'],['gg tusen tack','Varsågod!'],
 ['gg god natt','Vi ses!'],['gg vi ses','Vi ses!'],['gg hejdå','Vi ses!'],
 ['gg vad heter du','Jag är GG i Logiklabb.'],['gg vad kallas du','Jag är GG i Logiklabb.'],
 ['gg vad kan du göra','Jag kan'],['gg hjälp','Jag kan'],
 ['gg hur mår du','Jag är igång'],['gg hur är läget','Jag är igång'],
 ['vad är en fråga',null],['hej hur gör jag',null],['vem har det',null],['tack skriv en dikt',null],
 ['hej vad är det för något',null],['vem är det',null],['vad är det med mig',null],['vad har jag',null]
];
const test=(q,a,rule)=>{const s=studentAnswer(q,k=>domains[k],rule)?.answer??null;return a?s?.startsWith(a)===true:s===a;};
const count=rule=>probes.filter(([q,a])=>test(q,a,rule)).length;
let policy=null,initial=null,previous=0,accepted=0,rejected=0;
const copy=structuredClone(domains);
for(let round=0;round<256;round++){
 const current=policy?.slice(),trial=improveDialogue(m,policy,round);
 initial??=trial.before;
 assert.deepEqual(policy,current??null);
 assert.equal(trial.total,26);
 assert.ok(trial.correct>=previous);previous=trial.correct;
 if(!trial.next){assert.equal(trial.loss,trial.before);rejected++;continue;}
 assert.ok(trial.loss<trial.before);accepted++;
 policy=trial.next;
 assert.equal(policy[1],accepted);
 const state=O.withRSI(O.initSession(),policy),restored=O.cloneSession(state);
 assert.deepEqual(restored.rsi,policy);assert.notEqual(restored.rsi,policy);
 assert.equal(restored.revision,0);
}
assert.ok(accepted>1&&rejected>1&&previous>18);
assert.deepEqual(domains,copy);
assert.ok(count(policy)>count());
for(const [q,a] of probes)if(test(q,a))assert.ok(test(q,a,policy),q);
assert.ok(test('tack skriv en dikt',null,policy));
assert.ok(test('hej','Hej!',policy));
assert.ok(test('vad är 37 plus 25','62',policy));
for(const bad of [false,null,policy.slice(1),[...policy,0],...[[0,2],[1,-1],[1,2**32],[2,8],[3,127],[9,null],[16,512.5]].map(([k,v])=>policy.with(k,v))])
 assert.throws(()=>O.withRSI(O.initSession(),bad),/RSI_INVALID/);
let user=O.withRSI(O.initSession(),policy);
user=O.addMaterial(user,'a'.repeat(4096)).session;
const size=O.serializeSession(user).length;
const added=O.addMaterial(user,'b'.repeat(O.MAX_SESSION_BYTES-size));
assert.ok(added.admission.accepted&&!added.session.rsi);
assert.equal(added.session.materials.length,2);
assert.deepEqual(user.rsi,policy);
}
""")

    def test_logiklabb_student_distils_train_only_and_reuses_six_verified_areas(self):
        self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const {createLabStudio}=await gg('LabStudio');
const {trainStudent,studentAnswer}=await gg('Distillation');
const model=C.createModel(installation(128),vocab,{hidden:5,seed:42}),copy=structuredClone(model);
const studio=createLabStudio({head:()=>model,enabled:()=>({checked:true}),fileSize:()=>0,active:()=>true});
assert.ok(await studio.warmStudent());
const initial=studio.studentStats();
assert.ok(initial.student&&initial.bytes>0&&initial.bytes<=96*1024);
assert.equal(initial.parts,6);
assert.deepEqual(initial.teachers,{qwen3:33,deepseek:949,qwen235:2105,shared:2377,qwen4:7,chatgpt:100});
const cases=[
 [' HEJ!!! ','Hej!'],['hejsan GG','Hej!'],['Hallå GG','Hej!'],['Tack för hjälpen GG','Varsågod!'],
 ['Hej då','Vi ses!'],['Vem är du?','Jag är GG i Logiklabb.'],
 ['Vad är summan av 97 och 38?','135'],['123 * 321','39483'],['44/8','5.5'],['32%7','4'],
 ['Är 997 udda?','Ja'],['Är 124 jämnt?','Ja'],['Är 74 större än 75?','Nej'],['Kommer 3 innan 9?','Ja'],
 ['Vad är plural av katt?','katter'],['area 94x37','3478'],['söder åt höger','väst'],
 ['Vad är motsatsen till öst?','väst'],['12 kg i g','12000 g'],['117 min i s','7020 s'],
 ['9 kg * 5 m/s²','45 N'],['x=41;x+=17;x','58'],['x=90;x-=18;x','72'],['x=7;x*=11;x','77']
];
for(const [q,answer] of cases)assert.equal(studio.quick(q)?.answer,answer,q);
for(const q of ['Hej, förklara gravitation','Tack men nej','Hur mår katten?','Vad heter du på franska?',
 'Vad är 1/0?','7 % 0','7 + 4 * 3','1.5 * 4','x=98;alert(1);x','hej\nöppna en fil','Hur många neutroner har kol?'])
 assert.equal(studio.quick(q),null,q);
assert.match(studio.quick('Var ligger Göteborg?').answer,/Göteborg \(SE\)/);
assert.match(studio.quick('Hur många neutroner har kol-14?').answer,/8 neutroner/);
assert.match(studio.quick('Vilket atomnummer har järn?').answer,/26/);
const stats=studio.studentStats();
assert.ok(stats.hits>=cases.length);
assert.equal(stats.bindings,initial.bindings);
assert.equal(stats.bytes,initial.bytes);
assert.deepEqual(copy,model);
const blocked=createLabStudio({head:()=>model,enabled:()=>true,fileSize:()=>32*1024*1024,active:()=>true});
assert.equal(blocked.warmStudent(),null);
assert.equal(blocked.quick('hej'),null);
const {domains}=trainStudent(),book=studio.lessons(),quiz=book.quiz[0];
// Use a freshly fitted student. The learner has no access to the quiz or the live chat.
const seen=new Set(),key=input=>{
 const [,a,op,b]=input.match(/^@x:(\d+)([+*/-])(\d+)=$/);
 return [Math.min(+a,+b),op,Math.max(+a,+b)].join('|');
};
for(let i=0;i<book.train[0].length;i++)seen.add(key(book.train[0].at(i).input));
(await gg('Omni')).teachCompact((_,q)=>{
 const m=q.match(/^(?:räkna )?(\d+[+*/-]\d+)$/);
 if(m)seen.add(key('@x:'+m[1]+'='));
});
assert.equal(quiz.length,271);
for(let i=0;i<quiz.length;i++){
 const {input,target}=quiz.at(i);
 assert.ok(!seen.has(key(input)));
 assert.equal(studentAnswer(input.slice(3,-1),k=>domains[k]).answer,target,input);
}
}
""")

    def test_logiklabb_focus_rejects_tampering_and_discards_obsolete_bindings(self):
        self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const {modelFocus}=await gg('Focus'),{labMemory}=await gg('LabMemory');
const {trainStudent}=await gg('Distillation'),{hashRecord}=await gg('Merkle');
const model=C.createModel(installation(128),vocab,{hidden:5,seed:42}),memory=labMemory(model);
const focus=modelFocus(),{domains}=trainStudent();
assert.ok(await focus.install(domains,memory));
const initial=await focus.snapshot();
assert.ok(initial&&focus.stats().ready);
assert.ok(Object.isFrozen(focus.read('language').weights));
assert.throws(()=>focus.read('missing'),/FOCUS_MISS/);
const file=await hashRecord({test:1}),file2=await hashRecord({test:2});
focus.checkpoint(file);
const saved=await focus.snapshot();
assert.ok(saved!==initial&&focus.stats().parts===7);
focus.checkpoint(file2);
assert.ok((await focus.snapshot())!==saved);
focus.checkpoint(file);
assert.ok((await focus.snapshot())===saved);
const bytes=Uint8Array.of(1,2,3);
await focus.numeric(bytes);
const current=await focus.snapshot();
assert.ok(current!==saved&&focus.stats().parts===8);
const old=focus.numeric(Uint8Array.of(9,8,7));
const latest=focus.numeric(bytes);
await Promise.all([old,latest]);
assert.ok((await focus.snapshot())===current);
focus.numeric(null);
assert.ok((await focus.snapshot())===saved);
const tampered={put:b=>memory.put(b),read:()=>{
 const raw=JSON.parse(new TextDecoder().decode(memory.read()));
 raw.science.force++;
 return new TextEncoder().encode(JSON.stringify(raw));
}};
const updating=focus.install(domains,tampered);
assert.throws(()=>focus.read('arithmetic'),/FOCUS_MISS/);
assert.equal(await updating,false);
assert.ok(focus.stats().failed&&!focus.stats().ready);
assert.ok((await focus.snapshot())===null);
assert.ok(await focus.install(domains,memory));
assert.ok((await focus.snapshot())===saved);
}
""")

    def test_planet_hyperspace_swedish_questions(self):
        self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const {createLabStudio}=await gg('LabStudio');
const {fitQuestions,questionBytes,parseQuestion,questionAnswer}=await gg('LabLanguage');
const model=C.createModel(installation(128),vocab,{hidden:5,seed:42}),copy=structuredClone(model);
let active=true,size=0;
const studio=createLabStudio({head:()=>model,enabled:()=>({checked:true}),fileSize:()=>size,active:()=>active});
const questions=[
 ["Vad är summan av 37 och 25?","62","arithmetic"],
 ["37 + 25","62","arithmetic"],
 ["Multiplicera 18 med 7","126","arithmetic"],
 ["Är 8 större än 9?","Nej","language"],
 ["Kommer 7 före 9?","Ja","language"],
 ["Bitvis och 7 och 3","3","logic"],
 ["7 bitvis xor 3","4","logic"],
 ["Vad är vattnets fas vid 293 K 101 kPa 0 g/kg?","Flytande vatten","state"],
 ["Hur många neutroner med atomnummer 8 och masstal 16?","8","science"],
 ["Omloppstid vid 15,34 varv per dygn","94 min","geometry"]
];
assert.equal(fitQuestions().byteLength,questionBytes);
assert.deepEqual(fitQuestions(),fitQuestions());
assert.equal(questionAnswer(new Uint8Array(questionBytes),parseQuestion('37+25'),{answer:()=>{throw Error()}}),null);
for(const q of ['Vilken färg har solen?','37/0','7 + 4 + 8','summan av 37 och 25 i binärt','vatten 20 C 101 0',
                '37 ^ 2', '1,2 plus 2,3','3*4; gör något mer','summan av 3 eller 7','7 bitvis och 1024']){
 assert.equal(await studio.ask(q),null,q);
}
assert.equal(studio.bytes()<32*1024*1024,true);
active=false;assert.equal(studio.ask('37 + 25'),null);
active=true;size=32*1024*1024;assert.equal(await studio.ask('37 + 25'),null);
size=0;
for(const [q,answer,group] of questions)assert.deepEqual(await studio.ask(q),{answer,group},q);
assert.equal(new Set(questions.map(q=>q[2])).size,6);
assert.ok(studio.bytes()<32*1024*1024);
await studio.command('rsi');
await studio.command('ångra');
assert.equal((await studio.ask('Vad är 37 plus 25?')).answer,'62');
assert.deepEqual(model,copy);
}
""")

    def test_planet_hyperspace_memory_and_controls(self):
        self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const model=C.createModel(installation(128),vocab,{hidden:5,seed:42}),copy=structuredClone(model);
const bank=(await gg('LabMemory')).labMemory(model);
for(const [a,b] of [[3,6895],[16000,5],[32768,32768]]){
 const payload=n=>Uint8Array.from({length:n},(_,i)=>(i*31+n)&255),x=payload(a),y=payload(b);
 bank.put(x);x.fill(0);assert.deepEqual(bank.read(),payload(a));
 bank.put(y);bank.read().fill(0);assert.deepEqual(bank.read(),y);
 assert.throws(()=>bank.put(new Uint8Array(32769)),/PAYLOAD/);
 assert.ok(bank.stats().bytes<=320*1024&&bank.stats().hits);
 assert.ok(bank.undo());assert.deepEqual(bank.read(),payload(a));assert.equal(bank.undo(),false);
}
const {createLabStudio}=await gg('LabStudio'),box={checked:true};
let size=0,updates=0;
const studio=createLabStudio({head:()=>model,enabled:()=>box,fileSize:()=>size,active:()=>true});
const init=studio.command('prov');studio.stop();await assert.rejects(init,/LAB_CANCELLED/);
size=32*1024*1024;assert.match(await studio.command('kör'),/32 MiB/);size=0;
assert.match(await studio.command('av'),/av/);assert.ok(!box.checked);
assert.match(await studio.command('på'),/3D-minne/);assert.ok(box.checked);
assert.match(await studio.command('48*19'),/912/);
assert.match(await studio.command('vatten 293 101 0'),/flytande vatten/);
assert.match(await studio.command('norad 15,34'),/94 min/);
assert.match(await studio.command('1\/0'),/Utanför/);
const status=await studio.command('kör',()=>updates++);
assert.match(status,/stopp/);await studio.command('stopp');
const stopped=updates;await new Promise(r=>setTimeout(r,45));
assert.equal(stopped,updates);assert.match(await studio.command('ångra'),/Ingen/);
const weights=(await studio.command('gaia')).weights;
const next=await studio.command('rsi');
assert.notDeepEqual(next.weights,weights);
assert.deepEqual((await studio.command('fel')).weights,next.weights);
assert.deepEqual((await studio.command('ångra')).weights,weights);
assert.deepEqual((await studio.command('universum')).weights,weights);
assert.equal((await studio.command('normal')).mode,'off');
assert.deepEqual(model,copy);
}
""")

    def test_planet_hyperspace_view_and_sky(self):
        report=self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const {tuneSky,skyStudy,skyIndex,skyRegions}=await gg('SkyStudy'),{gaiaCounts}=await gg('GaiaCounts');
const regions=skyRegions();
assert.equal(regions.bytes,32640);
for(const [zoom,cells] of [[1,4096],[2,1024],[3,256],[6,64]]){
 const result=regions.read(0,zoom);
 assert.equal(result.cells,cells);assert.equal(result.used,cells*15/16);
 assert.ok(Math.abs(Math.hypot(result.x,result.y)-1)<1e-10);
 let x=0,y=0;
 for(let i=0;i<cells;i++)if(i%64>=4){
  const d=Math.log10(gaiaCounts[i])-4;x+=1/Math.hypot(1,d);y+=d/Math.hypot(1,d);
 }
 assert.ok(Math.abs(result.density-4-y/x)<1e-5);
}
const start=skyStudy();
assert.equal(start.test,12288);assert.equal(start.groups,3072);
assert.equal(skyIndex(-3,48),skyIndex(357,48));assert.equal(skyIndex(4,91),-1);
const tuned=await tuneSky(start.weights),control=await tuneSky(start.weights,undefined,{recursive:false,rounds:tuned.attempts});
assert.equal(tuned.attempts,control.attempts);
assert.ok(tuned.history.length>=2&&tuned.improved);
assert.deepEqual(tuned.history[0],control.history[0]);assert.notDeepEqual(tuned.history[1],control.history[1]);
assert.equal(tuned.history.reduce((loss,h)=>{assert.ok(h.loss<loss);return h.loss;},tuned.before),tuned.loss);
const trial=skyStudy(tuned.weights),fixed=skyStudy(tuned.fixed);
assert.ok(trial.mae<fixed.mae&&trial.mae<start.mae&&trial.mae<start.baseline);
// A changed test target can change a score, never the fit or its neighbours.
gaiaCounts[0]+=500;
try{
 assert.deepEqual(regions.read(0,1),skyRegions().read(0,1));
 const changed=skyStudy();
 assert.deepEqual(changed.weights,start.weights);assert.deepEqual(changed.model,start.model);
 assert.notEqual(changed.mae,start.mae);assert.deepEqual(await tuneSky(start.weights),tuned);
}finally{gaiaCounts[0]-=500;}
const {viewLessons}=await gg('ViewLessons'),v=viewLessons(),cosmos=await gg('Cosmos');
const view=cosmos.approach('sol'),sky=(await gg('SpaceView')).spaceView({value:null},()=>{},{width:1280,height:720});
const u=sky.scene.children.find(m=>m.material.uniforms?.gaiaView).material.uniforms;
const {photoControl}=await gg('SceneCamera');
photoControl('zoom 4',view);view.space.gaiaWeights=tuned.weights;
const fieldView=viewLessons();
view.yaw=0;fieldView.observe(view);assert.match(fieldView.report(),/Gaiafält · 240\/256/);
let texture;
for(const [mode,index] of [['observed',1],['model',2],['error',3],['off',0]]){
 view.space.gaiaMode=mode;sky.update(view,0);
 assert.equal(u.gaiaView.value,index);assert.equal(sky.camera.zoom,4);
 if(index){texture??=u.survey.value;assert.equal(texture,u.survey.value);}
}
assert.ok(texture.image.data.some((x,i)=>i%4===2&&x>0));
assert.ok(texture.image.data.some((x,i)=>i%4===3&&x>0));
for(let i=0;i<24;i++){view.space.delta=[0,0,10**(9+i*.01)];v.observe(view);}
assert.ok(v.stats().accepted>0);const seen=v.stats().seen;
v.observe(view);assert.equal(v.stats().seen,seen);
const earth=cosmos.approach('jorden');earth.space.skimming=true;
v.observe(earth);assert.match(v.report(),/luft \(K\)/);assert.equal(v.source,'Vind');
const before=structuredClone(earth);v.observe(earth);assert.deepEqual(earth,before);
v.reset();assert.equal(v.take(),null);
console.log(JSON.stringify({reference:start.baseline,ols:start.mae,fixed:fixed.mae,
 recursive:trial.mae,nonRecursive:skyStudy(control.weights).mae,updates:tuned.history.length,attempts:tuned.attempts,counts:tuned.counts}));
}
""")
        print(report.strip())

    @unittest.skipUnless(os.environ.get('GG_TEST_AQUARIUS')=='1','full local atlas run')
    def test_planet_hyperspace_epoch(self):
        report=self.run_js(r"""
{
const gg=f=>import('./qml/components/engine/RelationCloud'+f+'.js');
const bytes=(await import('node:zlib')).gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin'));
const atlas=(await gg('Survey')).installSurvey(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),true);
const {createLabLessons}=await gg('LabLessons'),N=await gg('LabNumerics');
const model={scene:installation(736)},book=createLabLessons(0,atlas,(await gg('RelationLessons')).relationLessons(model));
const initial=await N.fitNumbers(book),bank=(await gg('LabMemory')).labMemory(model);
bank.put(initial.exportState((await gg('SkyStudy')).skyStudy().weights));
const original=N.readNumbers(bank.read()),before=N.numberProbe(book,original,Infinity);
let progress=0;
const result=await N.trainNumbers(book,original,{progress:n=>{assert.ok(n>=progress);progress=n;}});
assert.ok(progress>0);assert.equal(result.seen,book.train.reduce((n,d)=>n+d.length,0));
assert.ok(result.changes>0&&result.gain>0&&result.gain<=result.seen-result.right);
assert.ok(result.trained.exportState().length<original.exportState().length);
bank.put(result.trained.exportState(original.weights));
const after=N.numberProbe(book,N.readNumbers(bank.read()),Infinity);
assert.equal(before.n,after.n);assert.equal(after.missing,0);
assert.ok(after.correct>=before.correct);
assert.ok(after.correct>.99*after.n);
assert.ok(result.review.every((r,i)=>r.length<=64&&r.every(j=>j<book.train[i].length)));
assert.equal(book.panel(32).length,32);assert.ok(bank.stats().canUndo);
const rounds=(await gg('LabRounds')).labRounds(book);
const overlap=await rounds.probe(N.readNumbers(bank.read()),{n:1000000});
console.log(overlap.report);
console.log(JSON.stringify({seen:result.seen,right:result.right,quiz:after.n,before:before.correct,after:after.correct,
 changes:result.changes,gain:result.gain,originalBytes:original.exportState().length,trainedBytes:result.trained.exportState().length,
 lessons:book.bytes,bank:bank.stats().bytes,errors:after.rows.filter(r=>r.correct!==r.n).map(r=>[r.name,r.n-r.correct])}));
}
""",timeout=240)
        print(report.strip())

    def test_planet_relation_lessons_pose_and_replay(self):
        self.run_js(r"""
{
const {relationLessons}=await import('./qml/components/engine/RelationCloudRelationLessons.js');
const {createLabLessons}=await import('./qml/components/engine/RelationCloudLabLessons.js');
for(const points of [16,128]){
    const model=C.createModel(installation(points),vocab,{hidden:5,seed:42});
    const {positions}=S.observeScene(model.scene),deck=relationLessons(model);
    const observed=i=>Math.round(1000*positions[i])+0; // Canonicalize -0 as the text does.
    assert.ok(deck.bytes>0&&deck.bytes<1024*1024);
    if(points===128)assert.ok(deck.train.length+deck.quiz.length>2000000);
    const lab=createLabLessons(0,null,deck),slot=lab.names.indexOf('Egna 3D-relationer');
    assert.equal(lab.domains[slot],'geometry');
    // Exhaust the small scene independently. A coordinate pair occurring
    // on several axes is one comparison. No pairs are stored by the deck.
    const expected=new Set(),split=new Map(),axes=new Set();
    if(points===16)for(let a=0;a<3;a++){
        for(let i=a;i<positions.length;i+=3)for(let j=a;j<positions.length;j+=3)
            if(observed(i)!==observed(j))expected.add(observed(i)+','+observed(j));
    }
    for(const test of [false,true]){
        const pool=(test?lab.quiz:lab.train)[slot],n=pool.length;
        assert.ok(n>0&&n%2===0);
        assert.equal(n,(test?deck.quiz:deck.train).length);
        for(const i of [-1,.5,n])assert.throws(()=>deck.question(i,test),RangeError);
        for(let i=0;i<(points===16?n:512);i++){
            const row=pool.at(i),{group,input,target}=row;
            const match=/^@x:k([0-9a-z]+),(-?\d+),(-?\d+)=$/.exec(input);
            assert.ok(match&&group==='geometry'&&input.length+target.length+1<=32);
            const id=parseInt(match[1],36),a=id>>>26,from=(id>>>13)&8191,to=id&8191;
            const x=Number(match[2]),y=Number(match[3]);
            assert.ok(a<3&&from!==to&&x!==y);
            axes.add(a);
            assert.equal(x,observed(3*from+a));assert.equal(y,observed(3*to+a));
            assert.equal(target,x>y?'1':'0');
            if(points===16)assert.ok(expected.delete(x+','+y),'unknown or repeated pair');
            const key=Math.min(from,to)*8192+Math.max(from,to);
            if(split.has(key))assert.equal(split.get(key),test,'point pair leaked across splits');
            split.set(key,test);
            // The opposite direction is adjacent in the unpermuted pool.
            if(i<32){
                assert.deepEqual(pool.at(i+n),row);
                const direct=pool.ordered(i),inverse=pool.ordered(i^1);
                const [,u,v]=direct.input.slice(0,-1).split(',');
                assert.ok(inverse.input.endsWith(','+v+','+u+'='));
                assert.notEqual(inverse.target,direct.target);
            }
        }
    }
    assert.equal(expected.size,0);assert.equal(axes.size,3);
    const saved=deck.question(0);
    model.scene.time+=1;
    assert.deepEqual(deck.question(0),saved);
    assert.notDeepEqual(relationLessons(model).question(0),saved);
    model.scene.time-=1;
    assert.deepEqual(relationLessons(model).question(0),saved);
}
}
""")

    def test_planet_ground_atlas_and_transport(self):
        self.run_js(r"""
{
const C=await import('./qml/components/engine/RelationCloudCosmos.js');
const {installSurvey}=await import('./qml/components/engine/RelationCloudSurvey.js');
const {gunzipSync}=await import('node:zlib');
const bytes=gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin'));
const data=installSurvey(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),true);
const {elevation}=await import('./qml/components/engine/RelationCloudSurface.js');
const {climate,meteorTrack}=await import('./qml/components/engine/RelationCloudClimate.js');
const {convection,dielectric,plasmaReport,plasmaData}=await import('./qml/components/engine/RelationCloudPlasma.js');
const {modes,swellHeight}=await import('./qml/components/engine/RelationCloudSeaSpectrum.js');
const {cells}=await import('./qml/components/engine/RelationCloudPlaces.js');
assert.ok(Object.values(cells).reduce((s,c)=>s+c.split('\n').length,0)>170000);
const roads=gunzipSync(await readFile('./qml/components/engine/RelationCloudRoads.bin'));
const segments=roads.readUInt32LE(64800*4);
assert.ok(segments>600000&&roads.length===64801*4+8*segments);
for(const n of ['tokyo','london','sydney','nairobi','new york','rio de janeiro','stockholm','-82 179.99']){
    const v=C.approach('jorden '+n);
    assert.equal(C.current(v.space).name,'jorden');
    const before=v.space.delta.slice();
    assert.ok(C.setOrbitTick(v.space,90*60,v));
    assert.ok(Math.hypot(...v.space.delta.map((x,i)=>x-before[i]))>1000);
    assert.ok(C.setOrbitTick(v.space,0,v));
    assert.ok(Math.hypot(...v.space.delta.map((x,i)=>x-before[i]))<.001);
}
assert.ok(!C.approach('jorden 91 0'));
assert.ok(elevation('jorden',87,28)>4000&&elevation('jorden',-130,0)<-2000);
assert.ok(elevation('månen',-11.32,-43.37)<-2000&&elevation('mars',-133,18)>16000);
for(const n of ['jorden','månen','mars'])assert.equal(elevation(n,-180,0),elevation(n,180,0));
assert.equal(C.dwarfs.length,5);
assert.equal(C.asteroids.length,1023);
assert.equal(data.planets.size,5595);
assert.equal(C.moons.length,456);
const planets=C.bodies.filter(o=>o.elements);
assert.equal(planets.length,8);
for(const name of [...planets,...C.dwarfs,...C.asteroids,...C.moons].map(o=>o.name).concat([...data.planets.keys()])){
    const v=C.approach('yta '+name);
    assert.ok(v?.space.skimming,name);
    const s=v.space,o=C.current(s),r=Math.hypot(...s.delta);
    assert.ok(Number.isFinite(r)&&r>C.groundRadius(o,s.delta,s),name);
    assert.ok(Math.abs(r-C.ridingRadius(o,s.delta,s))<.0001,name);
}
for(const o of [...C.dwarfs,...C.asteroids,C.lookup('trappist-1 e')]){
    assert.notDeepEqual(C.positionAt(o,{days:31}),C.positionAt(o,{days:0}));
}
for(const name of ['sgr','m87','kvasar','vitt hål']){
    const s=C.approach(name).space,o=C.current(s);
    s.guide=o;
    C.fly(s,s.delta.map(x=>-x*12));
    assert.equal(!!s.captured,name!=='vitt hål');
    assert.ok(Math.abs(Math.hypot(...s.delta)/o.radius-(s.whiteHole?1.005:1))<1e-10);
}
const pass=C.approach('sgr').space;
pass.delta[0]=4*C.current(pass).radius;
C.fly(pass,[0,0,-2*pass.delta[2]]);
assert.ok(!pass.captured);
const v=C.approach('hh30');
assert.ok(Math.abs(Math.hypot(...v.space.delta)/C.au-560)<.01);
assert.ok(Math.abs(C.dustOrbit(C.current(v.space),365.25)-Math.sqrt(.45)*2*Math.PI)<.001);
const sea=climate('jorden',.5,.4,1,0),high=climate('jorden',.5,.4,1,8000);
assert.ok(high.density<sea.density&&high.density>0&&sea.pressure===101325);
assert.ok(sea.daily>climate('jorden',.5,-.4,1,0).daily);
const {path}=meteorTrack();
assert.ok(path.at(-1).mass<path[0].mass&&path.at(-1).energy<path[0].energy);
const {data:flow,n,depth,frames,samples:[quiet,spot]}=convection();
assert.equal(flow.length,n*n*depth*frames*4);
assert.notDeepEqual(flow.slice(0,n*n*depth*4),flow.slice(-n*n*depth*4));
assert.notDeepEqual(flow.slice(0,n*n*4),flow.slice(n*n*4,n*n*8));
assert.deepEqual(flow,(await plasmaData()).data);
assert.ok(spot.alfven>quiet.alfven&&spot.electric>0);
for(const run of [quiet,spot]){
    assert.ok(run.courant<1&&run.kinetic>0&&run.kinetic<1000);
    assert.ok(Math.abs(run.vertical)<.1);
}
assert.ok(quiet.kinetic>spot.kinetic&&quiet.heat>Math.abs(spot.heat));
assert.equal(dielectric(0,1e9).groupSpeed,299792458);
const optical=dielectric(1e19,5e14);
assert.ok(optical.fp>28e9&&optical.fp<29e9&&optical.groupSpeed<299792458);
assert.equal(dielectric(1e19,1e9).groupSpeed,0);
assert.throws(()=>dielectric(-1,1e9),RangeError);
assert.match(await plasmaReport(1),/ingen fortplantning/);
assert.match(await plasmaReport(100),/grupphastighet/);
assert.match(C.physicsLabel(C.approach('solfläck').space),/Fotosfärmodell 5772 K/);
for(const m of modes)assert.ok(Math.abs(m.omega**2-9.81*Math.hypot(m.kx,m.kz))<1e-8);
assert.notEqual(swellHeight(11,7,0),swellHeight(11,7,1));
}
""", timeout=90)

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

    def test_planet_orion_mass_and_tracers(self):
        self.run_js(r"""
{
const {settleGas}=await import('./qml/components/engine/RelationCloudGravity.js');
const C=await import('./qml/components/engine/RelationCloudCosmos.js');
const N=await import('./qml/components/engine/RelationCloudNebula.js');
const {profiles}=await import('./qml/components/engine/RelationCloudStellarFields.js');
const {installSurvey}=await import('./qml/components/engine/RelationCloudSurvey.js');
const {gunzipSync}=await import('node:zlib');
const bytes=gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin'));
installSurvey(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),true);

// Hold the cloud fixed, move just one point mass, then remove that source.
const box={centre:[0,0,0],step:.04,size:[25,25,25]};
const centre=(25**3-1)/2,density=new Float32Array(25**3);
density[centre]=15;
const step=(side,speed)=>settleGas(box,density,[{p:[.08*side,0,0],mass:10*Math.abs(side)}],
    null,15000,speed).moved;
const left=step(-1,.09),right=step(1,.09),pressure=step(0,.09);
assert.ok(left[centre-1]>pressure[centre-1]&&right[centre+1]>pressure[centre+1]);
assert.ok(left[centre+1]<pressure[centre+1]&&right[centre-1]<pressure[centre-1]);
assert.ok(Math.abs(left[centre-1]-right[centre+1])<.0001);
assert.ok(step(0,0)[centre]>pressure[centre]);
assert.equal(density[centre],15);

const env=N.orionVolume(),{levels,path,knots,stars}=env;
assert.deepEqual(levels.map(l=>l.step),[1,.2,.04]);
assert.equal(knots.length,12);
assert.equal(path.length,28);
assert.equal(stars.length,1383);
assert.equal(env.emitter.mass,2.5);
assert.ok(levels[2].stats.warmest>levels[0].stats.warmest&&levels[0].stats.warmest>15);
const hot=knots.find(k=>k.name==='HOPS-370');
assert.ok(Math.abs(Math.atan2(hot.xyz[1],hot.xyz[0])*180/Math.PI-(83.75+27.629/240))<1e-8);
assert.ok(Math.abs(Math.asin(hot.xyz[2]/Math.hypot(...hot.xyz))*180/Math.PI+5+9/60+33.47/3600)<1e-8);
assert.deepEqual(env.emitter.p,hot.p);
for(const level of levels){
    const {size,centre,step,stats,grid}=level;
    assert.ok(stats.before>0&&stats.redistributed>0);
    assert.ok(Math.abs(stats.before-stats.after)<stats.before*1e-6);
    // Sample all connecting segments at sub-cell intervals, including
    // the transition between the old wide-field and close-up paths.
    for(let i=1;i<path.length;i++){
        const a=path[i-1].p,b=path[i].p;
        const n=Math.ceil(Math.hypot(...a.map((x,j)=>x-b[j]))*2/step);
        for(let l=0;l<=n;l++){
            const c=a.map((v,j)=>Math.floor((v+(b[j]-v)*l/n-centre[j])/step+size[j]/2));
            if(c.some((x,j)=>x<0||x>=size[j]))continue;
            const index=c[0]+size[0]*(c[1]+size[1]*c[2]);
            assert.ok(grid[4*index]>90,'break in the gas spine');
        }
    }
}
const front=C.approach('orion a'),o=C.current(front.space);
for(const name of ['orionsida','orionbak']){
    const v=C.approach(name);
    assert.equal(C.current(v.space).index,o.index);
    assert.ok(Math.abs(Math.hypot(...v.space.delta)/o.radius-2.45)<1e-10);
    assert.ok(Math.hypot(...v.space.delta.map((x,j)=>x-front.space.delta[j]))>3*o.radius);
    assert.equal(N.orionVolume(),env);
}
const frame=C.observationFrame(o);
for(const c of N.cloudCores(o,profiles)){
    const source=knots.find(k=>k.name===c.tracer);
    const expect=C.world(source.xyz.map((x,j)=>(x-o.xyz[j])*C.ly/o.radius));
    const actual=frame[0].map((x,j)=>x*c.x+frame[1][j]*c.y+frame[2][j]*c.z);
    assert.ok(Math.hypot(...actual.map((x,j)=>x-expect[j]))<1e-8);
}
assert.match(C.gasData(front.space),/HOPS-370/);
}
""")

    def test_planet_nebula_atlas_and_stellar_birth_sites(self):
        self.run_js(r"""
{
const C=await import('./qml/components/engine/RelationCloudCosmos.js');
const N=await import('./qml/components/engine/RelationCloudNebula.js');
const {profiles}=await import('./qml/components/engine/RelationCloudStellarFields.js');
const {installSurvey}=await import('./qml/components/engine/RelationCloudSurvey.js');
const {gunzipSync}=await import('node:zlib');
const bytes=gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin'));
const data=installSurvey(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),true);
const library=N.associateFields(profiles);
assert.equal(library.tiles.length,64);
assert.ok(library.tiles.every(t=>t.bands&&t.contrast>0&&Number.isFinite(t.mean)));
assert.equal(library.references.length,27);
const ridge=N.orionRidge();
assert.equal(ridge.length,16);
assert.ok(Math.abs(ridge[4].p[0]+12.925)<.001&&Math.abs(ridge[4].p[2]+27.523)<.001);
assert.ok(Math.abs(Math.hypot(...ridge.at(-1).p.map((x,j)=>x+(j===2?420:0)))-467.31)<.001);
const grid=N.orionGrid(),[w,h,d]=N.cloudSize;
assert.equal(grid.length,w*h*d*4);
for(const {p} of ridge){
    const [x,y,z]=p.map((n,j)=>Math.floor(n+N.cloudSize[j]/2));
    assert.ok(grid[4*((z*h+y)*w+x)]>90);
}
const clump=N.collapse(12,1e5,.1);
assert.ok(clump.ratio>1&&Math.abs(clump.years-106600)<2);
assert.ok(N.collapse(200,1e3,.03).ratio<1);
const cloud=C.lookup('omc-2'),near=N.neighbourhood(cloud.xyz,cloud.radius/C.ly);
let stars=0;
for(let i=0;i<data.baseCount;i++){
    const k=7*i,bits=data.words[k+5];
    if((bits&255)!==1||!(bits>>>16)||!data.f[k+3])continue;
    if(Math.hypot(...cloud.xyz.map((x,j)=>x-data.f[k+j]))<=3.6*cloud.radius/C.ly)stars++;
}
assert.ok(stars>0&&stars===near.stars&&near.flux>0&&near.strength>0);
const before=N.cloudCores(cloud,profiles),first=C.lookup('omc-2 / s1');
const totals={wise:[0,0,0],plate:[0,0,0]};
let nebulae=0;
for(let i=0;i<data.baseCount;i++){
    if(![7,10,11,23].includes(data.words[7*i+5]&255))continue;
    const row=data.read(i),tile=profiles.get(row.name)?.[0];
    const colour=library.estimate(row,row.xyz,tile);
    assert.ok([...colour.warm,...colour.cool,...colour.response].every(Number.isFinite));
    nebulae++;
    const cores=N.cloudCores(row,profiles);
    if(!N.forming(row)){assert.equal(cores.length,0);continue;}
    assert.equal(row.type,7);
    assert.ok(cores.some(c=>c.z<0)&&cores.some(c=>c.z>0));
    const total=row.info.startsWith('WISE H II')?totals.wise:totals.plate;
    total[0]++;
    const n=cores.reduce((a,c)=>a+(c.ratio>1?Math.min(12,Math.ceil(2*c.ratio)):0),0);
    if(n){
        const last=C.lookup(row.name+' / S'+n);
        assert.ok(last?.young&&last.root.index===row.index&&last.p.every(Number.isFinite));
        assert.equal(last.method,3);
        total[1]++;total[2]+=n;
    }
    assert.equal(C.lookup(row.name+' / S'+(n+1)),null);
}
assert.equal(nebulae,1586);
assert.deepEqual(totals,{wise:[1381,1273,33257],plate:[14,11,288]});
assert.deepEqual(N.cloudCores(cloud,profiles),before);
assert.deepEqual(C.lookup(first.name).local,first.local);
assert.ok(near.gradient.every(Number.isFinite)&&Math.hypot(...near.gradient)>0);
assert.ok(Math.abs(near.gradient[1]-near.gradient[3])<1e-10);
const zero={x:0,y:0,z:0,w:0},shape=N.scaffold(42,[zero]);
assert.deepEqual(shape,N.scaffold(42,[zero]));
assert.ok(shape.includes(255)&&shape.includes(0));
const v=C.approach('WISE G317.059-00.937'),o=C.current(v.space);
v.space.delta=v.frame[2].map(x=>1.4*x*o.radius);
const star=C.resolveApproach(v.space,o);
assert.ok(star.young&&star.index===C.lookup(star.name).index);
assert.match(C.gasData(v.space),/Modell från liknande siktlinjer/);
assert.match(C.gasData(C.approach('orion a').space),/29 unga modellstjärnor/);
assert.equal(C.current(C.approach('orionfilament').space).index,cloud.index);
const view=C.approach('stoftskiva');
assert.equal(C.current(view.space).index,first.index);
assert.ok(Math.abs(Math.hypot(...view.space.delta)/C.au-115)<1e-10);
assert.equal(C.dustOrbit(first,-500),-C.dustOrbit(first,500));
assert.ok(Math.abs(C.dustOrbit(first,500)/C.dustOrbit(first,500,4)-8)<1e-10);
const experiment=C.approach('vitt hål').space;
assert.equal(C.current(experiment),C.current(C.approach('sgr').space));
assert.match(C.location(experiment),/Hypotetiskt/);
assert.equal(C.lookup('vitt hål'),undefined);
for(const name of ['modellfält 1','modellhop 1']){
    const visit=C.approach(name);
    const {field}=C.localFields(visit.space).find(entry=>entry.o.name===name);
    assert.equal(new Set(field.knots).size,6);
    for(const slot of field.knots){
        const member=field.point(slot);
        assert.ok(member.type===1||member.birthCloud);
        assert.deepEqual(member.path,C.lookup(member.name).path);
    }
}
assert.ok(C.lookup('modellstjärna 1').young);
assert.ok(C.lookup('modellstjärna 1000000000000000000000000').p.every(Number.isFinite));
}
""")

    def test_planet_uhd_cloud_tiles_and_flight(self):
        self.run_js(r"""
{
const T=await import('./qml/knowledge-cell/vendor/three.module.js');
const C=await import('./qml/components/engine/RelationCloudCosmos.js');
const {installSurvey}=await import('./qml/components/engine/RelationCloudSurvey.js');
const {spaceView}=await import('./qml/components/engine/RelationCloudSpaceView.js');
const {gunzipSync}=await import('node:zlib');
const bytes=gunzipSync(await readFile('./qml/components/engine/RelationCloudSurvey.bin'));
installSurvey(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),true);
let refresh=false,target,tiles=[],frame,light=null,cache,previewWidth;
const sky=spaceView({value:null},()=>{refresh=true},{width:1280,height:720,type:T.HalfFloatType});
const renderer={domElement:{width:3840,height:2160},setRenderTarget(t){target=t;},render(m){
    if(m===sky.scene||!m.material.uniforms.resolvedGas?.value)return;
    const u=m.material.uniforms;
    if(!u.inMotion.value){
        cache=target;
        assert.ok(target.scissorTest&&target.viewport.equals(target.scissor));
        tiles.push(target.viewport.toArray());
    }else previewWidth=target.viewport.z;
    light=u.lamp.value.toArray();
}};
const tick=()=>{
    refresh=false;
    sky.update(frame,1);sky.render(renderer);
    return sky.scene.children.find(m=>m.visible&&m.userData.id===frame.space.anchor)?.material.uniforms.gas?.value;
};
const visit=name=>{frame=C.approach(name);frame.yaw=0;};
visit('orion a');
const object=C.current(frame.space);
frame.space.delta=frame.frame[2].map(x=>x*object.radius*.38);
const preview=tick(),source=light;
assert.equal(preview.image.width,720);assert.ok(refresh);
assert.equal(previewWidth,720);
assert.equal(tick(),preview);
assert.equal(tiles.length,1);
frame.yaw=.12;
assert.equal(tick(),preview,'moving discards a partial view');
assert.ok(previewWidth>300&&previewWidth<400,'fast motion keeps a smaller region in the same texture');
frame.space.spectrum=1;tick();
tiles=[];
for(let i=0;i<15;i++)assert.equal(tick(),preview,'no visible tile seams');
const sharp=tick();
assert.ok(!refresh);
assert.deepEqual(light,source,'changing the filter must keep the light fixed');
assert.equal(sharp.image.width,3840);assert.equal(sharp.image.height,2160);
assert.deepEqual(tiles,Array.from({length:16},(_,i)=>[i%4*960,Math.floor(i/4)*540,960,540]));
assert.equal(tick(),sharp);assert.equal(tiles.length,16,'still frame must reuse the integral');
visit('pelarna');tick();
assert.notEqual(tick(),sharp);
visit('orion a');
assert.notEqual(tick(),sharp,'no reuse after another volume took ownership');
let disposed=0;
assert.equal(cache.texture,sharp);
cache.addEventListener('dispose',()=>disposed++);
renderer.domElement={width:1280,height:720};
tick();
assert.equal(disposed,1);
assert.equal(sky.texture.image.width,1280);
for(let i=0;refresh&&i<6;i++)tick();
assert.equal(tick().image.width,1280);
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
    assert.ok(coast.visible,'Downward flight at '+y);
}
for(const z of [2449.9,2450.1,4399.9,4400.1,11000,26000,350000]){
    const h=6000,frame=planetFrame(0,z),drop=z*z/(radius+Math.sqrt(radius*radius-z*z));
    const pitch=-Math.atan2(h+drop,z);
    place(camera,{...pose,z,y:h,frame,pitch});
    assert.equal(coast.visible,z<350000,'Geometric horizon at '+z);
    const delta=uniforms.coastOffset.value;
    assert.ok(Math.abs(camera.position.z-delta.z-z*(1+h/radius))<1e-8);
    assert.ok(Math.abs(camera.position.y-delta.y-(h-drop*(1+h/radius)))<1e-8);
    place(camera,{...pose,z,y:h,frame,pitch:0,yaw:Math.PI});
    assert.equal(coast.visible,false,'Behind the eye at '+z);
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
lighting.update({x:0,y:.3},'regn',1,false,17);
rain(u.weatherFX.value.x);assert.equal(drops.geometry.instanceCount,20480);
// Run the actual scalar GLSL expression in JS. Integrate the whole
// projected footprint in radius units for stationary and moving drops.
const kernel=drops.material.fragmentShader.match(/float exposureMean\([^)]*\)\s*\{([^}]+)\}/);
assert.ok(kernel);
const mean=new Function('x2','y','h','const {max,min,sqrt}=Math;'+kernel[1].replace(/float /g,'let '));
assert.equal(mean(0,0,0),1);
assert.ok(Math.abs(mean(0,0,7)-2*Math.SQRT2/21)<1e-12);
for(const h of [0,1e-8,.0001,.001,1,7,50]){
    let area=0;
    for(let x=-1.415;x<1.42;x+=.01)
        for(let y=-h-1.41;y<h+1.42;y+=.02)area+=mean(x*x,y,h);
    area*=.01*.02;
    assert.ok(Math.abs(area-Math.PI)<1.5e-5,`half path ${h}, area ${area}`);
}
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
assert.deepEqual([info.release,info.files,info.operators,info.valid,info.paths,info.rows.length],[5,1304,419,253,256,676]);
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

    def test_generation_reads_one_row_per_step_and_keeps_custom_bridge_full_tape(self):
        self.run_js(r"""
const {createRegisterBridge}=await import('./qml/components/engine/RelationCloudGeometricRegisters.js'),
 scene=installation(128),pose=G.observeGeometry(scene.geometry,scene.time).pose;
for(const projection of [{},{factorRank:3}]){
 const c=L.config({width:8,layers:2,heads:2,ffn:13,context:8,...projection}),w=L.initialize(c,42),original=w.slice();
 function registers(){
  const memory=Paged.createMemory({byteLength:16*1024*1024,fixedCloud:0}),writer=Paged.prepareMemory(memory,pose);
  try{Paged.write16Batch(writer,Uint32Array.from(w,(_,i)=>2*i),Uint16Array.from(w,v=>v&65535));}
  finally{Paged.releaseMemory(writer);}
  return createRegisterBridge({memory,pose,weightOffset:0,weightCount:w.length});
 }
 for(const [prompt,temperature] of [['',0],['Älv 🌍',.72]]){
  const options={maxTokens:6,temperature,seed:1234},prefixes=[],
   custom={coordinateBridge:true,*weights(fallback){return fallback;},*transition(phase,mode,state){
    if(phase==='INPUT')prefixes.push(state.tokens.slice());
    if(phase==='OUTPUT'&&mode==='enter')assert.equal(state.x.length,prefixes.at(-1).length*c.width);
    if(phase==='OUTPUT'&&mode==='leave')assert.deepEqual(state.logits,L.forward(c,w,prefixes.at(-1)).logits);
    return state;
   }},full=await L.generateAsync(c,w,prompt,{...options,geometryBridge:custom});
  assert.equal(full.status,'PASS');assert.equal(prefixes.length,full.generatedTokens);
  assert.deepEqual(await L.generateAsync(c,w,prompt,options),full);
  const real=registers(),selected=registers();
  try{
   assert.deepEqual(await L.generateAsync(c,w,prompt,{...options,geometryBridge:real}),full);
   for(const tokens of prefixes)await L.forwardSelectedAsync(c,w,tokens,
    {targetStart:tokens.length-1,targetCount:1,geometryBridge:selected});
   assert.equal(real.stats().observedScalars,selected.stats().observedScalars,'Only the last row reaches the head');
  }finally{real.close();selected.close();}
 }
 assert.deepEqual(w,original);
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
