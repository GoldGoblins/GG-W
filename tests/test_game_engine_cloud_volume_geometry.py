"""Independent 36-bit XYZ coordinate-memory bounds and packing checks.

Only RAM fixtures are created in the installed Node runtime. The owned scratch
budget is checked and cleaned even if a numerical assertion fails.
"""
from pathlib import Path
import json
import shutil
import subprocess
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
NODE=shutil.which('node')
# Retired production reader, frozen only as an independent optimization oracle.
# It is evaluated in RAM; the application never imports or calls this copy.
PREVIOUS_READER=r"""
/* Three-dimensional finite precision coordinate memory. Each logical point
 * owns three independent 12-bit cube cells, bijectively mapped into the unit
 * ball. A logical 16-bit word stream crosses those 36-bit points. All decoded
 * buffers are ephemeral; no expected word, parameter or cached coordinate is
 * consulted by read(). The global Lipschitz bound of the inverse radial map
 * handles cube-face ties and arbitrarily small nonzero radii without division
 * of uncertainty intervals by a near-zero estimated radius.
 */
export const LAYOUT_SCHEMA='gg.cloud-volume.layout.v1';
export const AXIS_BITS=12,GRID=4096,BITS_PER_POINT=36,NOISE_SIGMAS=6;
const EPS=Number.EPSILON,U32=2**-24,MAX_POINTS=8192,LIPSCHITZ=3*Math.sqrt(3);
const need=(ok,code)=>{if(!ok)throw new RangeError(code);};
function integer(n,lo,hi,code){need(Number.isInteger(n)&&n>=lo&&n<=hi,code);return n;}
function array(a,Type,length,code){need(a instanceof Type&&a.length===length&&a.buffer instanceof ArrayBuffer,code);}
export function addressOffset(point,axis){
    integer(point,0,MAX_POINTS-1,'VOLUME_ADDRESS_INVALID');integer(axis,0,2,'VOLUME_ADDRESS_INVALID');
    const address=point*3+axis;let x=Math.imul(address+1,0x9e3779b1)>>>0;x^=x>>>16;
    x=Math.imul(x,0x7feb352d)>>>0;x^=x>>>15;x=Math.imul(x,0x846ca68b)>>>0;x^=x>>>16;return x&4095;
}
export function pointsForWords(count){integer(count,0,18432,'VOLUME_WORD_COUNT_INVALID');return Math.ceil(count*16/BITS_PER_POINT);}
function shape(value){
    const clouds=integer(value?.clouds,1,16,'VOLUME_CLOUDS_INVALID'),pointsPerCloud=integer(value?.pointsPerCloud,1,2048,'VOLUME_POINTS_INVALID'),count=clouds*pointsPerCloud;
    need(count<=MAX_POINTS&&(value.count===undefined||value.count===count),'VOLUME_COUNT_INVALID');return {clouds,pointsPerCloud,count};
}
const physicalId=(point,s)=>(point%s.clouds)*s.pointsPerCloud+Math.floor(point/s.clouds);
export function cubeToBall(cube){
    need(cube?.length===3&&Array.from(cube).every(x=>Number.isFinite(x)&&Math.abs(x)<=1),'VOLUME_CUBE_INVALID');
    const radius=Math.hypot(...cube),maximum=Math.max(...Array.from(cube,Math.abs));return Float64Array.from(cube,x=>radius?x*maximum/radius:0);
}
export function ballToCube(ball){
    need(ball?.length===3&&Array.from(ball).every(Number.isFinite),'VOLUME_BALL_INVALID');
    const radius=Math.hypot(...ball),maximum=Math.max(...Array.from(ball,Math.abs));return Float64Array.from(ball,x=>maximum?x*radius/maximum:0);
}
function fromGrid(q){return cubeToBall(Array.from(q,x=>(2*x+1)/GRID-1));}
export function snapPosition(position){
    need(position?.length===3&&Array.from(position).every(Number.isFinite),'VOLUME_TARGET_INVALID');
    const radius=Math.hypot(...position);need(radius<=1+1e-6,'VOLUME_TARGET_OUTSIDE_BALL');
    const ball=Array.from(position,x=>radius>1?x/radius:x),cube=ballToCube(ball);
    const physicalGrid=Uint16Array.from(cube,x=>Math.max(0,Math.min(GRID-1,Math.floor((x+1)*GRID/2))));
    return {position:Float32Array.from(fromGrid(physicalGrid)),physicalGrid};
}
export function createLocalPositions(value){
    const s=shape(value),positions=new Float32Array(s.count*3);
    for(let point=0;point<s.count;point++){const q=[0,1,2].map(axis=>addressOffset(point,axis)),id=physicalId(point,s);positions.set(fromGrid(q),id*3);}
    return positions;
}
function inversePose(pose,s){
    array(pose?.centers,Float32Array,s.clouds*3,'VOLUME_CENTERS_INVALID');array(pose?.frames,Float32Array,s.clouds*9,'VOLUME_FRAMES_INVALID');
    need(pose.centers.buffer!==pose.frames.buffer,'VOLUME_ALIAS');const F=pose.frames,inverse=new Float64Array(s.clouds*9);
    for(const c of pose.centers)need(Number.isFinite(c)&&Math.abs(c)<=8,'VOLUME_CENTERS_INVALID');
    for(let cloud=0;cloud<s.clouds;cloud++){
        const f=cloud*9;for(let i=0;i<9;i++)need(Number.isFinite(F[f+i])&&Math.abs(F[f+i])<=1.00001,'VOLUME_FRAMES_INVALID');
        for(let a=0;a<3;a++)for(let b=a;b<3;b++){let dot=0;for(let i=0;i<3;i++)dot+=F[f+a*3+i]*F[f+b*3+i];need(Math.abs(dot-(a===b?1:0))<2e-5,'VOLUME_FRAMES_INVALID');}
        const a=F[f],b=F[f+3],c=F[f+6],d=F[f+1],e=F[f+4],g=F[f+7],h=F[f+2],i=F[f+5],j=F[f+8];
        const co=[e*j-g*i,c*i-b*j,b*g-c*e,g*h-d*j,a*j-c*h,c*d-a*g,d*i-e*h,b*h-a*i,a*e-b*d],det=a*co[0]+b*co[3]+c*co[6];
        need(Math.abs(det-1)<3e-5,'VOLUME_FRAMES_INVALID');for(let k=0;k<9;k++)inverse[f+k]=co[k]/det;
    }
    return inverse;
}
function randomNormal(seed){
    let value=seed>>>0;const random=()=>{value=(value+0x6d2b79f5)>>>0;let x=Math.imul(value^(value>>>15),1|value);x^=x+Math.imul(x^(x>>>7),61|x);return ((x^(x>>>14))>>>0)/4294967296;};
    return ()=>Math.sqrt(-2*Math.log(Math.max(Number.EPSILON,random())))*Math.cos(2*Math.PI*random());
}
export function read(snapshot,{wordCount,noise=0,seed=20261204,injectNoise=false,minMargin=4,activeOnly=false,checkedPoints}={}){
    const s=shape(snapshot);integer(wordCount,0,Math.floor(s.count*36/16),'VOLUME_WORD_COUNT_INVALID');
    need(Number.isFinite(noise)&&noise>=0&&noise<=1,'VOLUME_NOISE_INVALID');integer(seed,0,0xffffffff,'VOLUME_SEED_INVALID');
    need(typeof injectNoise==='boolean'&&typeof activeOnly==='boolean'&&Number.isFinite(minMargin)&&minMargin>=0,'VOLUME_OPTIONS_INVALID');
    const observedPoints=checkedPoints===undefined?(activeOnly?pointsForWords(wordCount):s.count):integer(checkedPoints,pointsForWords(wordCount),s.count,'VOLUME_COVERAGE_INVALID');
    const full=observedPoints===s.count;
    array(snapshot.positions,Float32Array,s.count*3,'VOLUME_POSITIONS_INVALID');
    for(const x of snapshot.positions)need(Number.isFinite(x)&&Math.abs(x)<=10,'VOLUME_POSITIONS_INVALID');
    const pose=snapshot.pose,I=inversePose(pose,s);need(snapshot.positions.buffer!==pose.centers.buffer&&snapshot.positions.buffer!==pose.frames.buffer,'VOLUME_ALIAS');
    const normal=randomNormal(seed),axisWords=new Uint16Array(observedPoints*3),physicalGrid=new Uint16Array(observedPoints*3),
        localPositions=full?new Float64Array(s.count*3):null,cubePositions=full?new Float64Array(s.count*3):null;
    let margin=Infinity,maxCubeError=0,minRadius=Infinity,maxRadius=0;
    for(let point=0;point<observedPoints;point++){
        const id=physicalId(point,s),cloud=Math.floor(id/s.pointsPerCloud),p=cloud*3,f=cloud*9,at=id*3;
        const world=Array.from(snapshot.positions.subarray(at,at+3));if(injectNoise&&noise)for(let a=0;a<3;a++)world[a]+=noise*normal();
        const center=Array.from(pose.centers.subarray(p,p+3)),delta=world.map((x,a)=>x-center[a]),local=[0,0,0];
        for(let row=0;row<3;row++)for(let a=0;a<3;a++)local[row]+=I[f+row*3+a]*delta[a];
        const cube=ballToCube(local),maxWorld=Math.max(...world.map(Math.abs)),maxCenter=Math.max(...center.map(Math.abs)),maxLocal=Math.max(...local.map(Math.abs));
        const worldError=world.map(x=>U32*Math.abs(x)+2**-150+128*EPS*(1+Math.max(maxWorld,maxCenter))+NOISE_SIGMAS*noise),localError=[0,0,0];
        for(let row=0;row<3;row++){
            for(let a=0;a<3;a++)localError[row]+=Math.abs(I[f+row*3+a])*worldError[a];
            localError[row]+=256*EPS*(1+maxWorld+maxCenter+maxLocal);
        }
        // H(p)=p*||p||2/||p||inf is globally 3*sqrt(3)-Lipschitz
        // in sup norm. Thus this interval is valid even at max-face ties,
        // across the origin, or when a local uncertainty box includes zero.
        const error=LIPSCHITZ*Math.max(...localError)+128*EPS*(1+Math.max(...Array.from(cube,Math.abs)));
        maxCubeError=Math.max(maxCubeError,error);const radius=Math.hypot(...local);minRadius=Math.min(minRadius,radius);maxRadius=Math.max(maxRadius,radius);
        if(full){localPositions.set(local,at);cubePositions.set(cube,at);}
        for(let axis=0;axis<3;axis++){
            const u=cube[axis],q=Math.floor((u+1)*GRID/2);need(q>=0&&q<GRID,'VOLUME_CELL_OUTSIDE_BALL');
            const lower=2*q/GRID-1,upper=2*(q+1)/GRID-1,distance=Math.min(u-lower,upper-u);
            margin=Math.min(margin,distance/error);physicalGrid[point*3+axis]=q;axisWords[point*3+axis]=(q-addressOffset(point,axis))&4095;
        }
    }
    need(margin>=minMargin,'VOLUME_READ_MARGIN_UNSAFE');
    const words=new Uint32Array(wordCount);
    for(let index=0;index<wordCount;index++){
        let bit=index*16,written=0;while(written<16){const at=Math.floor(bit/12),shift=bit%12,take=Math.min(16-written,12-shift),mask=(1<<take)-1;
            words[index]|=((axisWords[at]>>>shift)&mask)<<written;written+=take;bit+=take;}
    }
    return {words,axisWords,physicalGrid,localPositions,cubePositions,
        layout:{schema:LAYOUT_SCHEMA,...s,observedPoints,axisWords:axisWords.slice()},
        diagnostics:{...s,observedPoints,fullAdmission:full,axisBits:AXIS_BITS,encodedBitsPerPoint:BITS_PER_POINT,minMargin:margin,maxCubeError,minRadius,maxRadius,
            noiseSigma:noise,noiseEnvelopeSigmas:NOISE_SIGMAS,syntheticNoise:injectNoise,
            noiseScope:'Six sigma per world axis is a declared noise envelope, not an absolute Gaussian guarantee.'}};
}

"""
HARNESS=r"""
import assert from 'node:assert/strict';
import * as V from './qml/components/engine/RelationCloudVolumeGeometry.js';
import * as M from './qml/components/engine/RelationCloudMath.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
const plain=a=>JSON.stringify(a,(_,v)=>ArrayBuffer.isView(v)?Array.from(v):v);
function installation(){const g=G.createGeometry(M.createModel({clouds:9,pointsPerCloud:16,layout:'central',distribution:'volume'}),{normalize:true});g.pointSpin.fill(0);g.localPositions=V.createLocalPositions(g);return g;}
function simple(points=4){const frames=new Float32Array([1,0,0,0,1,0,0,0,1]),centers=new Float32Array([0,0,0]);return {clouds:1,pointsPerCloud:points,count:points,positions:V.createLocalPositions({clouds:1,pointsPerCloud:points}),pose:{frames,centers}};}
function referenceOffset(p,a){let x=((BigInt(p*3+a)+1n)*0x9e3779b1n)&0xffffffffn;x^=x>>16n;x=(x*0x7feb352dn)&0xffffffffn;x^=x>>15n;x=(x*0x846ca68bn)&0xffffffffn;x^=x>>16n;return Number(x&4095n);}
function referencePositions(axes,clouds,points){const result=new Float32Array(clouds*points*3);for(let p=0;p<clouds*points;p++){
 const u=[0,1,2].map(a=>(2*((axes[p*3+a]+referenceOffset(p,a))&4095)+1)/4096-1),r=Math.hypot(...u),m=Math.max(...u.map(Math.abs)),id=(p%clouds)*points+Math.floor(p/clouds);
 for(let a=0;a<3;a++)result[id*3+a]=u[a]*m/r;
}return result;}
const near=(a,b,tol=1e-12)=>{for(let i=0;i<a.length;i++)assert.ok(Math.abs(a[i]-b[i])<=tol,`${i}: ${a[i]} vs ${b[i]}`);};
"""


@unittest.skipUnless(NODE,'Installed Node required')
class RelationCloudVolumeGeometryTests(unittest.TestCase):
    def run_js(self,source,*,expose_gc=False):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            result=subprocess.run([NODE,*(['--expose-gc'] if expose_gc else []),'--input-type=module','-e',HARNESS+source],cwd=PROJECT,
                capture_output=True,text=True,encoding='utf-8',timeout=40,check=False)
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())
        self.assertEqual(result.returncode,0,result.stderr[-7000:])

    def test_owned_sparse_phases_match_full_reads_writes_neighbors_padding_and_release(self):
        self.run_js(r"""
const g=installation(),wordCount=101,all=Array.from({length:wordCount},(_,i)=>i),reads=[0,1,2,4,8,9,10,48,49,50,99,100],writes=[1,4,9,49,100];
for(const time of [0,.2,31.25]){
 const plan=V.prepareOwnedOperation(g,time,{wordCount}),source=V.readPrepared(plan,Uint16Array.from(reads)),
  full=V.read(G.observeGeometry(g,time),{wordCount}),before=g.localPositions.slice();
 for(const i of all)assert.equal(source.words[i],reads.includes(i)?full.words[i]:0);
 assert.equal(source.diagnostics.fullAdmission,false);assert.ok(source.diagnostics.observedPoints<g.count);
 for(const i of writes){source.words[i]=(i*22171+719)&65535;full.words[i]=source.words[i];}
 const expected=V.projectLocal(full.words,full.layout,before,{preserveUnchanged:true}),actual=V.projectPrepared(plan,source,writes);
 assert.deepEqual(actual,expected,'sparse projection changed a neighbor/padding/unused coordinate');assert.deepEqual(g.localPositions,before,'projection mutated unpublished source');
 g.localPositions=actual;assert.deepEqual(V.read(G.observeGeometry(g,time),{wordCount}).words,full.words);
 assert.throws(()=>V.projectPrepared(plan,source,writes),/STALE/);
 const fresh=V.readPrepared(plan,all);assert.deepEqual(fresh.words,full.words,'phase reused previous decoded words');
 fresh.words[0]^=1;assert.throws(()=>V.projectPrepared(plan,fresh,[1]),/WRITE_SCOPE/);
 assert.throws(()=>V.readPrepared(plan,[wordCount]),/WORDS_INVALID/);
 const missing=V.readPrepared(plan,[0]);assert.throws(()=>V.projectPrepared(plan,missing,[1]),/COVERAGE/);
 const stale=V.readPrepared(plan,[0]);g.localPositions=g.localPositions.slice();assert.throws(()=>V.projectPrepared(plan,stale,[0]),/STALE/);
 V.releasePreparedOperation(plan);assert.throws(()=>V.readPrepared(plan,[0]),/PREPARED_INVALID/);
}
const corrupt=installation();corrupt.localPositions[corrupt.localPositions.length-1]=NaN;
assert.throws(()=>V.prepareOwnedOperation(corrupt,.5,{wordCount:101}),/POSITION/,'full admission skipped an unused point');
""")

    def test_compiled_scopes_copy_caller_indices_and_bind_one_live_operation(self):
        self.run_js(r"""
const g=installation(),wordCount=101,initial=V.read(G.observeGeometry(g,.5),{wordCount}),
 words=Uint32Array.from({length:wordCount},(_,i)=>(i*22171+719)&65535);
g.localPositions=V.projectLocal(words,initial.layout,g.localPositions);
const first=V.prepareOwnedOperation(g,.5,{wordCount}),second=V.prepareOwnedOperation(installation(),.5,{wordCount}),
 readIndices=Uint16Array.of(0,1,100),writeIndices=[1],
 reads=V.prepareWordScope(first,readIndices),writes=V.prepareWordScope(first,writeIndices);
assert.ok(Object.isFrozen(reads));assert.deepEqual(Object.keys(reads),[]);
readIndices.fill(9);writeIndices[0]=0;
const source=V.readPrepared(first,reads);
for(let i=0;i<wordCount;i++)assert.equal(source.words[i],[0,1,100].includes(i)?words[i]:0,'caller changed compiled read scope');
source.words[1]^=0x55;words[1]=source.words[1];
g.localPositions=V.projectPrepared(first,source,writes);
assert.deepEqual(V.read(G.observeGeometry(g,.5),{wordCount}).words,words,'caller changed compiled write scope');
assert.throws(()=>V.readPrepared(second,reads),/SCOPE_INVALID/);
assert.throws(()=>V.prepareWordScope(second,writes),/SCOPE_INVALID/);
const fresh=V.readPrepared(first,reads);assert.throws(()=>V.projectPrepared(second,fresh,[1]),/STALE/);
V.releasePreparedOperation(first);
assert.throws(()=>V.readPrepared(first,reads),/PREPARED_INVALID/);
assert.throws(()=>V.prepareWordScope(first,[0]),/PREPARED_INVALID/);
V.releasePreparedOperation(second);
""")

    def test_retained_addresses_bind_fresh_pose_values_and_topology_without_reusing_old_scope_authority(self):
        self.run_js(r"""
const firstGeometry=installation(),wordCount=101,first=V.prepareOwnedOperation(firstGeometry,.2,{wordCount}),
 indices=Uint16Array.of(100,0,1,7,9,10,49,50),original=Array.from(indices),writeIndices=[100,1,9,50],
 reads=V.prepareWordScope(first,indices),writes=V.prepareWordScope(first,writeIndices),
 template=V.retainWordScopeAddresses(reads),writeTemplate=V.retainWordScopeAddresses(writes),addressBytes=V.wordScopeAddressBytes(template);
assert.ok(Object.isFrozen(template));assert.deepEqual(Object.keys(template),[]);assert.ok(addressBytes>0&&addressBytes<1024);
assert.equal(V.retainWordScopeAddresses(reads),template);indices.fill(6);writeIndices.fill(6);
V.releasePreparedOperation(first);
assert.throws(()=>V.retainWordScopeAddresses(reads),/PREPARED_SCOPE_INVALID/);
assert.equal(V.wordScopeAddressBytes(template),addressBytes,'address metadata must not depend on the released source operation');
const g=installation();G.editCloud(g,1,{position:[1.2,-.4,.8],orientation:[35,14,-27],spin:[.17,.23,.05],orbit:[-.2,.3,.11]});
const time=3.5,full=V.read(G.observeGeometry(g,time),{wordCount}),words=Uint32Array.from({length:wordCount},(_,i)=>(i*22171+719)&65535);
g.localPositions=V.projectLocal(words,full.layout,g.localPositions);
const second=V.prepareOwnedOperation(g,time,{wordCount}),bound=V.prepareWordScope(second,template),boundWrites=V.prepareWordScope(second,writeTemplate),
 fresh=V.prepareWordScope(second,original),source=V.readPrepared(second,bound),reference=V.readPrepared(second,fresh),
 independent=V.readPrepared(second,bound,{readOnly:true}),before=g.localPositions.slice();
assert.deepEqual(source,reference,'retained addresses changed current pose admission or read diagnostics');
assert.equal(V.retainWordScopeAddresses(bound),template);assert.equal(V.wordScopeAddressBytes(template),addressBytes);
for(let i=0;i<wordCount;i++)assert.equal(source.words[i],original.includes(i)?words[i]:0,'template reused old decoded words or caller indices');
assert.notEqual(source.words.buffer,independent.words.buffer);
for(const i of [100,1,9,50]){source.words[i]^=(i*17+31)&65535;words[i]=source.words[i];}
const current=V.read(G.observeGeometry(g,time),{wordCount});current.words.set(words);
const expected=V.projectLocal(current.words,current.layout,before,{preserveUnchanged:true}),actual=V.projectPrepared(second,source,boundWrites);
assert.deepEqual(actual,expected,'old inverse pose, neighboring bits or padding leaked into rebound projection');assert.deepEqual(g.localPositions,before);
assert.throws(()=>V.prepareWordScope(second,reads),/PREPARED_SCOPE_INVALID/,'old scopes cannot silently gain cross-operation authority');
assert.throws(()=>V.readPrepared(second,reads),/PREPARED_SCOPE_INVALID/);
assert.throws(()=>V.readPrepared(second,template),/PREPARED_WORDS_INVALID/,'a template must bind to a freshly admitted operation before use');
assert.throws(()=>V.prepareWordScope(second,structuredClone(template)),/PREPARED_WORDS_INVALID/);
assert.throws(()=>V.retainWordScopeAddresses({}),/PREPARED_SCOPE_INVALID/);assert.throws(()=>V.wordScopeAddressBytes(bound),/PREPARED_ADDRESS_INVALID/);
g.localPositions=actual;assert.deepEqual(V.read(G.observeGeometry(g,time),{wordCount}).words,words);
assert.deepEqual(independent.words,reference.words,'a later projection mutated an older caller-owned read');
g.centers[3]+=.01;assert.throws(()=>V.readPrepared(second,bound),/PREPARED_STALE/,'retained addresses bypassed fresh pose ownership');
V.releasePreparedOperation(second);assert.throws(()=>V.prepareWordScope(second,template),/PREPARED_INVALID/);
for(const [clouds,pointsPerCloud,count] of [[9,16,102],[1,144,101],[9,17,101]]){
 const other=G.createGeometry(M.createModel({clouds,pointsPerCloud,layout:'central',distribution:'volume'}),{normalize:true});
 other.pointSpin.fill(0);other.localPositions=V.createLocalPositions(other);
 const plan=V.prepareOwnedOperation(other,.2,{wordCount:count});
 try{assert.throws(()=>V.prepareWordScope(plan,template),/PREPARED_ADDRESS_SHAPE_INVALID/);}finally{V.releasePreparedOperation(plan);}
}
""")

    def test_retained_address_template_does_not_keep_source_geometry_scope_or_inverse_owner_alive(self):
        self.run_js(r"""
assert.equal(typeof globalThis.gc,'function');
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudVolumeGeometry.js',import.meta.url);
let code=await readFile(url,'utf8');assert.ok(code.includes('return inverse;'));
code=code.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href))
 .replace('return inverse;','globalThis.__inverseAddressRefs.push(new WeakRef(inverse));return inverse;')
 .replace('return {absoluteInverse,centerMaximum};','globalThis.__inverseAddressRefs.push(new WeakRef(absoluteInverse),new WeakRef(centerMaximum));return {absoluteInverse,centerMaximum};');
globalThis.__inverseAddressRefs=[];
const prepared=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
function retainedOnly(){
 const geometry=installation(),plan=prepared.prepareOwnedOperation(geometry,.5,{wordCount:101}),
  scope=prepared.prepareWordScope(plan,[100,0,1,9]),template=prepared.retainWordScopeAddresses(scope),
  result={template,geometryRef:new WeakRef(geometry),planRef:new WeakRef(plan),scopeRef:new WeakRef(scope)};
 prepared.releasePreparedOperation(plan);return result;
}
try{
 const retained=retainedOnly();assert.ok(__inverseAddressRefs.length>0);let released=false;
 for(let i=0;i<30;i++){
  await new Promise(resolve=>setTimeout(resolve,0));globalThis.gc();
  if(!retained.geometryRef.deref()&&!retained.planRef.deref()&&!retained.scopeRef.deref()
   &&__inverseAddressRefs.every(ref=>ref.deref()===undefined)){released=true;break;}
 }
 assert.ok(released,'a pure address template retained source geometry, operation, scope or an old inverse');
 assert.ok(prepared.wordScopeAddressBytes(retained.template)>0);
 const fresh=installation(),plan=prepared.prepareOwnedOperation(fresh,1.7,{wordCount:101});
 try{
  const scope=prepared.prepareWordScope(plan,retained.template),source=prepared.readPrepared(plan,scope);
  assert.equal(prepared.retainWordScopeAddresses(scope),retained.template);assert.ok(source.diagnostics.minMargin>=4);
 }finally{prepared.releasePreparedOperation(plan);}
}finally{delete globalThis.__inverseAddressRefs;}
""",expose_gc=True)

    def test_compiled_addresses_and_fresh_pose_constants_match_frozen_reader_each_selected_point(self):
        reference='const previousV=await import("data:text/javascript;base64,"+Buffer.from('+json.dumps(PREVIOUS_READER)+').toString("base64"));\n'
        self.run_js(reference+r"""
for(const [clouds,pointsPerCloud] of [[1,24],[9,16],[16,8]]){
 const g=G.createGeometry(M.createModel({clouds,pointsPerCloud,layout:'central',distribution:'volume'}),{normalize:true});
 g.pointSpin.fill(0);g.localPositions=V.createLocalPositions(g);
 const wordCount=Math.floor(g.count*36/16)-1,indices=[wordCount-1,0,1,7,9,10,Math.floor(wordCount/2),1],
  unique=[...new Set(indices)],points=[...new Set(unique.flatMap(index=>[Math.floor(index*16/36),Math.floor((index*16+15)/36)]))].sort((a,b)=>a-b),
  words=Uint32Array.from({length:wordCount},(_,i)=>(i*22171+719)&65535),base=V.read(G.observeGeometry(g,0),{wordCount});
 g.localPositions=V.projectLocal(words,base.layout,g.localPositions);
 let template=null,oldSource=null;
 for(const time of [0,.37,31.25]){
  if(clouds>1)G.editCloud(g,1,{position:[1.2,-.4,.8],orientation:[35+time/10,14,-27],spin:[.17,.23,.05],orbit:[-.2,.3,.11]});
  const world=G.observeGeometry(g,time),full=previousV.read(world,{wordCount}),plan=V.prepareOwnedOperation(g,time,{wordCount});
  try{
   const scope=V.prepareWordScope(plan,template??indices),source=V.readPrepared(plan,scope),
    fresh=V.readPrepared(plan,V.prepareWordScope(plan,indices),{readOnly:true});
   assert.deepEqual(source,fresh,'retained addresses changed fresh pose arithmetic');
   template??=V.retainWordScopeAddresses(scope);
   const expectedBytes=wordCount*2+V.pointsForWords(wordCount)*2+unique.length*(4+1+2+2)+points.length*(6+1);
   assert.equal(V.wordScopeAddressBytes(template),expectedBytes,'retained address buffers were omitted or counted twice');
   for(let index=0;index<wordCount;index++)assert.equal(source.words[index],unique.includes(index)?full.words[index]:0);
   let minMargin=Infinity,maxCubeError=0,minRadius=Infinity,maxRadius=0;
   // The frozen reader independently observes one selected world point at a
   // time with its real cloud pose. Its aggregate has the exact same point
   // order and arithmetic, without consulting the new compiled metadata.
   for(const point of points){
    const cloud=point%clouds,id=cloud*pointsPerCloud+Math.floor(point/clouds),
     one=previousV.read({clouds:1,pointsPerCloud:1,count:1,positions:world.positions.slice(id*3,id*3+3),
      pose:{centers:world.pose.centers.slice(cloud*3,cloud*3+3),frames:world.pose.frames.slice(cloud*9,cloud*9+9)}},{wordCount:0});
    minMargin=Math.min(minMargin,one.diagnostics.minMargin);maxCubeError=Math.max(maxCubeError,one.diagnostics.maxCubeError);
    minRadius=Math.min(minRadius,one.diagnostics.minRadius);maxRadius=Math.max(maxRadius,one.diagnostics.maxRadius);
   }
   assert.deepEqual(source.diagnostics,{...full.diagnostics,observedPoints:points.length,fullAdmission:false,minMargin,maxCubeError,minRadius,maxRadius});
   const previousWords=source.words.slice(),writes=V.prepareWordScope(plan,[unique[0],unique[2]]),before=g.localPositions.slice();
   source.words[unique[0]]^=0x8001;source.words[unique[2]]^=0x55;full.words[unique[0]]=source.words[unique[0]];full.words[unique[2]]=source.words[unique[2]];
   const expected=V.projectLocal(full.words,full.layout,before,{preserveUnchanged:true}),actual=V.projectPrepared(plan,source,writes);
   assert.deepEqual(new Uint8Array(actual.buffer),new Uint8Array(expected.buffer),'compiled masks changed a neighbor/padding/unused coordinate');
   assert.deepEqual(fresh.words,previousWords,'projection changed an independent read');g.localPositions=actual;
   assert.deepEqual(previousV.read(G.observeGeometry(g,time),{wordCount}).words,full.words);
   if(oldSource)assert.throws(()=>V.projectPrepared(plan,oldSource,writes),/PREPARED_STALE/);
   oldSource=fresh;
   const frame=g.frames[0];g.frames[0]+=.001;assert.throws(()=>V.readPrepared(plan,scope),/PREPARED_STALE/);g.frames[0]=frame;
  }finally{V.releasePreparedOperation(plan);}
 }
}
""")

    def test_prepared_reads_reuse_only_compiled_hash_addresses_and_detect_changed_points(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudVolumeGeometry.js',import.meta.url);
let code=await readFile(url,'utf8');assert.ok(code.includes('function offsetAt(point,axis){'));
code=code.replace('function offsetAt(point,axis){','function offsetAt(point,axis){globalThis.__addressHashCalls++;')
 .replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
globalThis.__addressHashCalls=0;
try{
 const compiled=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64')),
  g=installation(),wordCount=101,plan=compiled.prepareOwnedOperation(g,.5,{wordCount}),
  indices=[100,0,1,7,9,10,49,50],scope=compiled.prepareWordScope(plan,indices);
 try{
  __addressHashCalls=0;const a=compiled.readPrepared(plan,scope),b=compiled.readPrepared(plan,scope,{readOnly:true});
  assert.deepEqual(a,b);assert.equal(__addressHashCalls,0,'a prepared read recomputed immutable address hashes');
  a.words[1]^=0x55;g.localPositions=compiled.projectPrepared(plan,a,compiled.prepareWordScope(plan,[1]));
  const current=compiled.readPrepared(plan,scope,{readOnly:true});assert.equal(current.words[1],b.words[1]^0x55);
  const point=0,id=(point%g.clouds)*g.pointsPerCloud+Math.floor(point/g.clouds),previous=g.localPositions.slice();
  g.localPositions.fill(0,id*3,id*3+3);assert.throws(()=>compiled.readPrepared(plan,scope),/READ_MARGIN_UNSAFE/);
  g.localPositions=previous;g.centers[3]+=.01;assert.throws(()=>compiled.readPrepared(plan,scope),/PREPARED_STALE/);
 }finally{compiled.releasePreparedOperation(plan);}
}finally{delete globalThis.__addressHashCalls;}
""")

    def test_pinned_v8_finite_norm_matches_builtin_bits_and_unknown_runtimes_keep_fallback(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudVolumeGeometry.js',import.meta.url),
 source=(await readFile(url,'utf8')).replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href)),
 load=async environment=>import('data:text/javascript;base64,'+Buffer.from('const globalThis='+JSON.stringify(environment)+';\n'+source+'\nexport {finiteNorm3,hasExactFiniteNorm3};').toString('base64')),
 known=await load({process:{versions:{v8:'13.6.233.17-node.53'}}}),fallback=await load({});
assert.equal(known.hasExactFiniteNorm3,true);assert.equal(fallback.hasExactFiniteNorm3,false);
for(const [userAgent,expected] of [['Mozilla/5.0 QtWebEngine/6.10.2 Chrome/140.0.7339.225 Safari/537.36',true],
 ['Mozilla/5.0 QtWebEngine/6.11.2 Chrome/140.0.0.0 Safari/537.36',true],
 ['QtWebEngine/6.11.2 Chrome/140.0.0.0',true],['QtWebEngine/6.11.3 Chrome/140.0.0.0',false],
 ['QtWebEngine/6.10.2 Chrome/140.0.0.0',false],['QtWebEngine/6.11.20 Chrome/140.0.0.0',false],
 ['QtWebEngine/6.11.2x Chrome/140.0.0.0',false],['OtherQtWebEngine/6.11.2 Chrome/140.0.0.0',false],
 ['QtWebEngine/6.11.2 Chrome/141.0.0.0',false],['QtWebEngine/6.11.2 Chrome/140.0.0.00',false],
 ['QtWebEngine/6.11.2 OtherChrome/140.0.0.0',false],['QtWebEngine/6.11.2',false],
 ['Chromium/140.0.7339.225',true],['Chrome/140.0.0.0',false],['Chrome/140.0.7339.2250',false],
 ['Chrome/139.0.7339.225',false],['Firefox/140.0',false],['',false]])
 assert.equal((await load({navigator:{userAgent}})).hasExactFiniteNorm3,expected,userAgent);
assert.equal((await load({process:{versions:{v8:'13.6.233.17-node.54'}}})).hasExactFiniteNorm3,false);
const edge=[0,-0,Number.MIN_VALUE,-Number.MIN_VALUE,2*Number.MIN_VALUE,2**-1022,-(2**-1022),2**-512,-(2**-512),
 2**-40,1-Number.EPSILON,1,1+Number.EPSILON,-1,.5,2**511,-(2**511),2**1023,-(2**1023),Number.MAX_VALUE,-Number.MAX_VALUE];
let state=0x5e202612;function rand(){state=(state+0x6d2b79f5)>>>0;let x=Math.imul(state^(state>>>15),1|state);x^=x+Math.imul(x^(x>>>7),61|x);return ((x^(x>>>14))>>>0)/4294967296;}
for(let i=0;i<100000;i++){
 let x,y,z;
 if(i<edge.length**3){x=edge[i%edge.length];y=edge[Math.floor(i/edge.length)%edge.length];z=edge[Math.floor(i/(edge.length**2))%edge.length];}
 else if(i%2){
  x=(2*Math.floor(rand()*4096)+1)/4096-1;y=(2*Math.floor(rand()*4096)+1)/4096-1;z=(2*Math.floor(rand()*4096)+1)/4096-1;
  const radius=Math.hypot(x,y,z),maximum=Math.max(Math.abs(x),Math.abs(y),Math.abs(z));
  x=Math.fround(x*maximum/radius);y=Math.fround(y*maximum/radius);z=Math.fround(z*maximum/radius);
 }else{x=(rand()*2-1)*2**(Math.floor(rand()*2098)-1074);y=(rand()*2-1)*2**(Math.floor(rand()*2098)-1074);z=(rand()*2-1)*2**(Math.floor(rand()*2098)-1074);}
 const expected=Math.hypot(x,y,z);assert.ok(Object.is(known.finiteNorm3(x,y,z),expected),'pinned expression changed a finite three-argument result');
 assert.ok(Object.is(fallback.finiteNorm3(x,y,z),expected));
}
const originalHypot=Math.hypot;let calls=0;
try{
 Math.hypot=(...args)=>{calls++;return originalHypot(...args);};
 known.finiteNorm3(.2,.3,.4);assert.equal(calls,0,'known implementation called the variadic builtin');
 fallback.finiteNorm3(.2,.3,.4);assert.equal(calls,1,'unknown runtime bypassed its Math.hypot');
}finally{Math.hypot=originalHypot;}
const g=installation(),other=structuredClone(g),wordCount=101,a=known.prepareOwnedOperation(g,.37,{wordCount}),b=fallback.prepareOwnedOperation(other,.37,{wordCount});
try{
 const indices=[100,0,1,7,9,10,49,50],ra=known.prepareWordScope(a,indices),rb=fallback.prepareWordScope(b,indices),
  left=known.readPrepared(a,ra),right=fallback.readPrepared(b,rb);
 assert.deepEqual(left,right);assert.notEqual(left.words.buffer,right.words.buffer);
 for(const i of [1,9,100]){left.words[i]^=0x8001;right.words[i]^=0x8001;}
 const pa=known.projectPrepared(a,left,known.prepareWordScope(a,[1,9,100])),pb=fallback.projectPrepared(b,right,fallback.prepareWordScope(b,[1,9,100]));
 assert.deepEqual(new Uint8Array(pa.buffer),new Uint8Array(pb.buffer));assert.deepEqual(g,other,'projection mutated unpublished source');
 assert.throws(()=>known.projectPrepared(a,left,[1]),/STALE/);assert.throws(()=>fallback.projectPrepared(b,right,[1]),/STALE/);
 g.localPositions=pa;other.localPositions=pb;
 assert.deepEqual(known.readPrepared(a,ra,{readOnly:true}),fallback.readPrepared(b,rb,{readOnly:true}));
 g.localPositions.fill(0,0,3);other.localPositions.fill(0,0,3);
 assert.throws(()=>known.readPrepared(a,ra),/READ_MARGIN_UNSAFE/);assert.throws(()=>fallback.readPrepared(b,rb),/READ_MARGIN_UNSAFE/);
}finally{known.releasePreparedOperation(a);fallback.releasePreparedOperation(b);}
""")

    def test_large_unordered_scopes_keep_exact_words_projection_padding_and_public_ownership(self):
        self.run_js(r"""
const g=G.createGeometry(M.createModel({clouds:9,pointsPerCloud:576,layout:'central',distribution:'volume'}),{normalize:true});
g.pointSpin.fill(0);g.localPositions=V.createLocalPositions(g);
const wordCount=11663,initial=V.read(G.observeGeometry(g,.2),{wordCount}),
 words=Uint32Array.from({length:wordCount},(_,i)=>(i*22171+719)&65535);
g.localPositions=V.projectLocal(words,initial.layout,g.localPositions);
const scattered=[wordCount-1,0,1,7777,2,7000,3,wordCount-2,1],
 wider=Array.from({length:200},(_,i)=>(i*4783+7817)%wordCount),all=Array.from({length:wordCount},(_,i)=>wordCount-1-i);
for(const reads of [scattered,wider,all,[]]){
 const plan=V.prepareOwnedOperation(g,.2,{wordCount}),scope=V.prepareWordScope(plan,reads),
  source=V.readPrepared(plan,scope),independent=V.readPrepared(plan,scope,{readOnly:true}),
  before=g.localPositions.slice(),full=V.read(G.observeGeometry(g,.2),{wordCount}),present=new Set(reads),
  writes=[...present].filter((_,i)=>i%3===0),writeScope=V.prepareWordScope(plan,writes);
 for(let i=0;i<wordCount;i++)assert.equal(source.words[i],present.has(i)?full.words[i]:0);
 assert.deepEqual(Object.keys(source).sort(),['diagnostics','words']);assert.notEqual(source.words.buffer,independent.words.buffer);
 for(const i of writes){source.words[i]^=(i*17+31)&65535;full.words[i]=source.words[i];}
 const expected=V.projectLocal(full.words,full.layout,before,{preserveUnchanged:true}),actual=V.projectPrepared(plan,source,writeScope);
 assert.deepEqual(new Uint8Array(actual.buffer),new Uint8Array(expected.buffer),'packed scope changed projection/neighbor/padding bits');
 assert.deepEqual(g.localPositions,before,'unpublished projection changed authoritative geometry');
 for(const i of present)assert.equal(independent.words[i],words[i],'a later writable phase aliased an older read');
 g.localPositions=actual;assert.deepEqual(V.read(G.observeGeometry(g,.2),{wordCount}).words,full.words);words.set(full.words);
 const fresh=V.readPrepared(plan,scope,{readOnly:true});for(const i of present)assert.equal(fresh.words[i],words[i]);
 assert.throws(()=>V.projectPrepared(plan,source,writeScope),/STALE/);V.releasePreparedOperation(plan);
}
""")

    def test_private_projection_reuses_two_buffers_and_rejects_recycled_witnesses(self):
        self.run_js(r"""
const g=installation(),wordCount=101,initial=g.localPositions,before=initial.slice(),
 plan=V.prepareOwnedOperation(g,.2,{wordCount,recyclePositions:true}),buffers=new Set();
let stale;
for(let i=0;i<9;i++){
 const source=V.readPrepared(plan,[0,1]),full=V.read(G.observeGeometry(g,.2),{wordCount});
 source.words[0]^=123;full.words[0]^=123;
 const expected=V.projectLocal(full.words,full.layout,g.localPositions,{preserveUnchanged:true});
 g.localPositions=V.projectPrepared(plan,source,[0]);buffers.add(g.localPositions.buffer);
 assert.deepEqual(g.localPositions,expected);
 if(i===0)stale=V.readPrepared(plan,[0]);
 if(i===2)assert.throws(()=>V.projectPrepared(plan,stale,[0]),/STALE/);
}
assert.equal(buffers.size,2);assert.ok(!buffers.has(initial.buffer));assert.deepEqual(initial,before);
V.releasePreparedOperation(plan);
""")

    def test_sparse_phase_and_dirty_verification_allocate_only_the_observed_axis_subset(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudVolumeGeometry.js',import.meta.url),
 marker='return {words,axisWords,physicalGrid,localPositions,cubePositions,',rollback='preparedSources.set(source,{handle,positions,set,';
let code=await readFile(url,'utf8');assert.ok(code.includes(marker));assert.ok(code.includes(rollback));
code=code.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href))
 .replace(marker,'globalThis.__axisAllocationAudit.push({subset:!!subset,axisBytes:axisWords.byteLength,wordBytes:words.byteLength});'+marker)
 .replace(rollback,'globalThis.__axisAllocationAudit.push({rollbackBytes:originalWords.byteLength});'+rollback);
globalThis.__axisAllocationAudit=[];
try{
 const packed=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64')),
  g=G.createGeometry(M.createModel({clouds:9,pointsPerCloud:576,layout:'central',distribution:'volume'}),{normalize:true});
 g.pointSpin.fill(0);g.localPositions=V.createLocalPositions(g);
 const wordCount=11663,plan=packed.prepareOwnedOperation(g,.2,{wordCount}),scope=packed.prepareWordScope(plan,[wordCount-1,0]);
 __axisAllocationAudit.length=0;
 const source=packed.readPrepared(plan,scope),second=packed.readPrepared(plan,scope,{readOnly:true}),before=g.localPositions.slice();
 assert.equal(source.words.byteLength,wordCount*4,'public words must remain independently owned with their original shape');
 assert.ok(__axisAllocationAudit.filter(row=>row.subset).every(row=>row.axisBytes<=24),'a two-word scope allocated a full primary axis arena');
 assert.deepEqual(__axisAllocationAudit.filter(row=>'rollbackBytes' in row),[{rollbackBytes:8}]);
 source.words[wordCount-1]=0x1234;
 const full=V.read(G.observeGeometry(g,.2),{wordCount});full.words[wordCount-1]=0x1234;
 const expected=V.projectLocal(full.words,full.layout,before,{preserveUnchanged:true});
 __axisAllocationAudit.length=0;
 const actual=packed.projectPrepared(plan,source,[wordCount-1]);
 assert.deepEqual(actual,expected);assert.deepEqual(g.localPositions,before);assert.equal(second.words[wordCount-1],0);
 assert.equal(__axisAllocationAudit.length,1);assert.equal(__axisAllocationAudit[0].subset,true);
 assert.ok(__axisAllocationAudit[0].axisBytes<=12,'one dirty word verified via a full primary axis arena');
 assert.equal(__axisAllocationAudit[0].wordBytes,0,'dirty-point verification must not construct decoded word storage');
 packed.releasePreparedOperation(plan);
}finally{delete globalThis.__axisAllocationAudit;}
""")

    def test_lean_admission_keeps_exact_words_margins_and_full_point_failures(self):
        self.run_js(r"""
const g=installation(),wordCount=101,initial=V.read(G.observeGeometry(g,.5),{wordCount}),
 words=Uint32Array.from({length:wordCount},(_,i)=>(i*22171+719)&65535);
g.localPositions=V.projectLocal(words,initial.layout,g.localPositions);
function compare(snapshot,options){
 let full,lean,fullError,leanError;
 try{full=V.read(snapshot,options);}catch(error){fullError=error.message;}
 try{lean=V.read(snapshot,{...options,details:false});}catch(error){leanError=error.message;}
 assert.equal(leanError,fullError,'lean admission changed a failure');
 if(fullError)return fullError;
 assert.deepEqual(lean.words,full.words);assert.deepEqual(lean.axisWords,full.axisWords);
 assert.deepEqual(lean.diagnostics,full.diagnostics,'coverage/noise/radius/margin arithmetic changed');
 for(const field of ['physicalGrid','localPositions','cubePositions','layout'])assert.equal(lean[field],null);
 assert.ok(full.layout);assert.ok(full.physicalGrid);
 if(full.diagnostics.fullAdmission){assert.ok(full.localPositions);assert.ok(full.cubePositions);}
 return null;
}
for(const time of [0,.5,31.25])for(const activeOnly of [false,true])for(const noise of [0,1e-8,.001])
 compare(G.observeGeometry(g,time),{wordCount,activeOnly,noise,injectNoise:noise>0,seed:77});
const valid=G.observeGeometry(g,.5),before=plain(valid),full=V.read(valid,{wordCount}),
 lean=V.read(valid,{wordCount,details:false});
assert.equal(lean.diagnostics.fullAdmission,true);assert.equal(plain(valid),before);
const axes=full.layout.axisWords.slice(),projected=V.projectLocal(lean.words,full.layout,g.localPositions,{preserveUnchanged:true});
assert.deepEqual(projected,g.localPositions,'padding/unused coordinates changed');assert.deepEqual(full.layout.axisWords,axes);
assert.deepEqual(V.capture(valid,{wordCount}),full,'public capture lost detailed layout');
for(const details of [0,1,null,'false'])assert.throws(()=>V.read(valid,{wordCount,details}),/OPTIONS_INVALID/);
const invalid=[];
const badUnused=simple(8);badUnused.positions[badUnused.positions.length-1]=NaN;invalid.push(badUnused);
const unsafeUnused=simple(8);unsafeUnused.positions.fill(0,unsafeUnused.positions.length-3);invalid.push(unsafeUnused);
const badFrame=simple(8);badFrame.pose.frames[0]=.5;invalid.push(badFrame);
const aliased=simple(1);aliased.positions=aliased.pose.centers;invalid.push(aliased);
for(const snapshot of invalid)assert.ok(compare(snapshot,{wordCount:2}),'lean/full admission skipped invalid input');
assert.equal(compare(simple(8),{wordCount:2,minMargin:Number.MAX_VALUE}),'VOLUME_READ_MARGIN_UNSAFE');
assert.equal(compare(simple(8),{wordCount:2,noise:.001,injectNoise:true,seed:11}),'VOLUME_READ_MARGIN_UNSAFE');
""")

    def test_readonly_prepared_reads_stay_fresh_owned_and_cannot_project(self):
        self.run_js(r"""
const g=installation(),wordCount=101,plan=V.prepareOwnedOperation(g,.5,{wordCount}),indices=Uint16Array.of(0,1,100),
 scope=V.prepareWordScope(plan,indices),before=g.localPositions.slice(),
 readOnly=V.readPrepared(plan,scope,{readOnly:true}),writable=V.readPrepared(plan,scope);
assert.deepEqual(readOnly,writable);assert.notEqual(readOnly.words.buffer,writable.words.buffer);
readOnly.words[1]^=0x55;assert.throws(()=>V.projectPrepared(plan,readOnly,[1]),/STALE/);
assert.deepEqual(g.localPositions,before,'rejected readonly projection mutated coordinates');
writable.words[1]^=0x1234;
g.localPositions=V.projectPrepared(plan,writable,[1]);
const current=V.readPrepared(plan,scope,{readOnly:true}),full=V.read(G.observeGeometry(g,.5),{wordCount});
for(let i=0;i<wordCount;i++)assert.equal(current.words[i],[0,1,100].includes(i)?full.words[i]:0);
assert.deepEqual(readOnly.words,Uint32Array.from({length:wordCount},(_,i)=>i===1?0x55:0),'later read changed a caller-owned readonly buffer');
assert.throws(()=>V.projectPrepared(plan,current,[]),/STALE/);
for(const readOnly of [0,1,null,'false'])assert.throws(()=>V.readPrepared(plan,scope,{readOnly}),/OPTIONS_INVALID/);
const stale=V.readPrepared(plan,scope);g.localPositions=g.localPositions.slice();
assert.throws(()=>V.projectPrepared(plan,stale,[1]),/STALE/);
V.releasePreparedOperation(plan);
assert.throws(()=>V.readPrepared(plan,scope,{readOnly:true}),/PREPARED_INVALID/);
assert.throws(()=>V.projectPrepared(plan,current,[1]),/PREPARED_INVALID/);
""")

    def test_explicit_word_target_stays_fresh_clears_outside_scope_and_preserves_projection_witness(self):
        self.run_js(r"""
const g=installation(),wordCount=101,plan=V.prepareOwnedOperation(g,.5,{wordCount}),scope=V.prepareWordScope(plan,[0,1,100]),
 target=new Uint32Array(wordCount).fill(0xdead),independent=V.readPrepared(plan,scope,{readOnly:true}),
 first=V.readPrepared(plan,scope,{wordTarget:target});
assert.equal(first.words,target);assert.deepEqual(first.words,independent.words);
assert.throws(()=>V.readPrepared(plan,scope,{readOnly:true,wordTarget:target}),/WORD_TARGET_BUSY/);
assert.deepEqual(first.words,independent.words,'a refused reuse cannot clear a live writable observation');
first.words[1]=0x1234;g.localPositions=V.projectPrepared(plan,first,[1]);
target.fill(0xbeef);const current=V.readPrepared(plan,scope,{readOnly:true,wordTarget:target});
assert.equal(current.words,target);assert.equal(current.words[1],0x1234);
for(let i=0;i<wordCount;i++)if(![0,1,100].includes(i))assert.equal(current.words[i],0,'unobserved slots cannot retain old operand values');
assert.ok(independent.words.every(value=>value===0),'an ordinary observation must remain independently owned');
assert.throws(()=>V.projectPrepared(plan,current,[1]),/STALE/);
// Even an adversarial output-array method cannot alias the original witness.
Object.defineProperty(target,'slice',{value:()=>target});
const full=V.prepareWordScope(plan,Array.from({length:wordCount},(_,i)=>i)),writable=V.readPrepared(plan,full,{wordTarget:target});
writable.words[0]^=1;writable.words[100]^=1;
assert.throws(()=>V.projectPrepared(plan,writable,[0]),/WRITE_SCOPE/,'the independent original still detects an unlisted edit');
writable.words[100]^=1;g.localPositions=V.projectPrepared(plan,writable,[0]);
const pending=V.readPrepared(plan,scope,{wordTarget:target});V.releasePreparedOperation(plan);
assert.throws(()=>V.projectPrepared(plan,pending,[1]),/PREPARED_INVALID/);
const next=V.prepareOwnedOperation(g,.5,{wordCount});
assert.equal(V.readPrepared(next,[1],{readOnly:true,wordTarget:target}).words[1],0x1234,'release removes any unconsumed target lease');
V.releasePreparedOperation(next);
""")

    def test_word_target_rejects_bad_types_sizes_and_hidden_geometry_pose_address_aliases_without_mutation(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudVolumeGeometry.js',import.meta.url);
let code=await readFile(url,'utf8');
assert.equal(code.split('return handle;').length,2);
code=code.replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href))
 .replace('return handle;','globalThis.__targetPlan=ownedOperations.get(handle);return handle;')
 .replace('preparedScopes.set(scope,{plan,set,template:null});return scope;',
  'preparedScopes.set(scope,{plan,set,template:null});globalThis.__targetScope=set;return scope;');
globalThis.__targetPlan=null;globalThis.__targetScope=null;
try{
 const owned=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64')),
  g=installation(),wordCount=1,plan=owned.prepareOwnedOperation(g,.5,{wordCount}),before=plain(g),
  scope=owned.prepareWordScope(plan,[0]);
 const swapped=new Uint8Array(1);Object.setPrototypeOf(swapped,Uint32Array.prototype);
 for(const target of [[],new Int32Array(1),new Uint32Array(0),new Uint32Array(2),new Proxy(new Uint32Array(1),{}),swapped])
  assert.throws(()=>owned.readPrepared(plan,scope,{wordTarget:target}),/WORD_TARGET_INVALID/);
 if(typeof SharedArrayBuffer==='function')assert.throws(()=>owned.readPrepared(plan,scope,{wordTarget:new Uint32Array(new SharedArrayBuffer(4))}),/WORD_TARGET_INVALID/);
 const buffers=new Set([...Object.values(g),__targetPlan.inverse,__targetPlan.absoluteInverse,__targetPlan.centerMaximum,...Object.values(__targetScope)]
  .filter(value=>ArrayBuffer.isView(value)&&value.buffer.byteLength>=4).map(value=>value.buffer));
 for(const buffer of buffers){
  const target=new Uint32Array(buffer,0,1);
  Object.defineProperty(target,'buffer',{value:new ArrayBuffer(4)});
  assert.throws(()=>owned.readPrepared(plan,scope,{wordTarget:target}),/VOLUME_ALIAS/,'an own .buffer property must not hide an alias');
 }
 assert.equal(plain(g),before);owned.releasePreparedOperation(plan);
}finally{delete globalThis.__targetPlan;delete globalThis.__targetScope;}
""")

    def test_fresh_layout_delta_projection_keeps_untouched_coordinates_and_exact_words(self):
        self.run_js(r"""
const s=simple(8);for(let i=0;i<3;i++)s.positions[i]+=1e-7;
const source=V.read(s,{wordCount:18}),before=s.positions.slice(),axes=source.layout.axisWords.slice(),words=source.words.slice();
words[4]=0xc123;
const full=V.projectLocal(words,source.layout,before),delta=V.projectLocal(words,source.layout,before,{preserveUnchanged:true});
assert.deepEqual(V.read({...s,positions:delta},{wordCount:18}).words,words);
assert.deepEqual(V.read({...s,positions:full},{wordCount:18}).words,words);
for(let p=0;p<8;p++){
 const touched=p===1||p===2;
 assert.deepEqual(delta.subarray(p*3,p*3+3),(touched?full:before).subarray(p*3,p*3+3));
}
assert.notDeepEqual(delta.subarray(0,3),full.subarray(0,3),'default projection no longer snaps unchanged coordinates');
assert.deepEqual(source.layout.axisWords,axes);assert.deepEqual(s.positions,before);
assert.throws(()=>V.projectLocal(words,source.layout,before,{preserveUnchanged:1}),/OPTIONS/);
""")

    def test_scalar_projection_is_bit_exact_to_frozen_array_projection_without_point_allocations(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises'),url=new URL('./qml/components/engine/RelationCloudVolumeGeometry.js',import.meta.url),
 scalar=String.raw`        const x=(2*((axes[at]+offsetAt(point,0))&4095)+1)/GRID-1,
            y=(2*((axes[at+1]+offsetAt(point,1))&4095)+1)/GRID-1,
            z=(2*((axes[at+2]+offsetAt(point,2))&4095)+1)/GRID-1,
            radius=Math.hypot(x,y,z),maximum=Math.max(Math.abs(x),Math.abs(y),Math.abs(z)),id=physicalId(point,s)*3;
        positions[id]=radius?x*maximum/radius:0;positions[id+1]=radius?y*maximum/radius:0;positions[id+2]=radius?z*maximum/radius:0;`,
 retired=String.raw`        const q=[0,1,2].map(axis=>(axes[point*3+axis]+offsetAt(point,axis))&4095);positions.set(fromGrid(q),physicalId(point,s)*3);`;
let text=await readFile(url,'utf8');const start=text.indexOf('export function projectLocal(');assert.ok(start>0);
const prefix=text.slice(0,start),body=text.slice(start);assert.ok(body.includes(scalar));
text=(prefix+body.replace(scalar,retired)).replace(/from '(\.\/[^']+)'/g,(_,path)=>'from '+JSON.stringify(new URL(path,url).href));
const previous=await import('data:text/javascript;base64,'+Buffer.from(text).toString('base64')),
 exact=(a,b)=>assert.deepEqual(new Uint8Array(a.buffer,a.byteOffset,a.byteLength),new Uint8Array(b.buffer,b.byteOffset,b.byteLength));
let oldPointArrays=0,newPointArrays=0;
for(const [clouds,pointsPerCloud] of [[1,1],[1,8],[9,16],[9,576],[16,512]]){
 const count=clouds*pointsPerCloud,axes=Uint16Array.from({length:count*3},(_,i)=>(i*22171+719)&4095),
  base=referencePositions(axes,clouds,pointsPerCloud),capacity=Math.floor(count*36/16);
 for(const length of [...new Set([0,1,2,Math.min(7,capacity),Math.min(9433,capacity),capacity])]){
  if(length>capacity)continue;const needed=V.pointsForWords(length);
  for(const observedPoints of [...new Set([needed,count])])for(const preserveUnchanged of [false,true])for(const changed of [false,true]){
   const words=new Uint32Array(length);
   for(let index=0;index<length;index++){
    let bit=index*16,written=0;while(written<16){const at=Math.floor(bit/12),shift=bit%12,take=Math.min(16-written,12-shift);
     words[index]|=((axes[at]>>>shift)&((1<<take)-1))<<written;bit+=take;written+=take;}
    if(changed&&(index%3===0||index===length-1))words[index]^=0x8001;
   }
   const layout={schema:V.LAYOUT_SCHEMA,clouds,pointsPerCloud,count,observedPoints,axisWords:axes.slice(0,observedPoints*3)},
    before=[plain(words),plain(layout),plain(base)],Type=globalThis.Float64Array;let calls=0;
   globalThis.Float64Array=new Proxy(Type,{get(target,key){if(key==='from')return(...args)=>{calls++;return Reflect.apply(target.from,target,args);};return Reflect.get(target,key);}});
   let oldResult,newResult;
   try{oldResult=previous.projectLocal(words,layout,base,{preserveUnchanged});oldPointArrays+=calls;calls=0;
    newResult=V.projectLocal(words,layout,base,{preserveUnchanged});newPointArrays+=calls;
   }finally{globalThis.Float64Array=Type;}
   exact(newResult,oldResult);assert.notEqual(newResult.buffer,base.buffer);assert.deepEqual([plain(words),plain(layout),plain(base)],before);
   for(let point=needed;point<count;point++){const at=((point%clouds)*pointsPerCloud+Math.floor(point/clouds))*3;exact(newResult.subarray(at,at+3),base.subarray(at,at+3));}
  }
 }
}
assert.ok(oldPointArrays>10000);assert.equal(newPointArrays,0,'projection must not allocate a Float64 point array for every changed cell');
const source=simple(8),read=V.read(source,{wordCount:18}),baseline={words:read.words,layout:read.layout,base:source.positions,options:{}},
 error=(module,args)=>{try{return {value:module.projectLocal(args.words,args.layout,args.base,args.options)};}catch(e){return {name:e.name,message:e.message};}};
for(const alter of [x=>x.words=new Uint32Array([65536]),x=>x.words=new Uint16Array(18),x=>x.layout.schema='bad',
 x=>x.layout.axisWords[0]=4096,x=>x.layout.observedPoints=7,x=>x.base[0]=NaN,x=>x.base[0]=1.01,
 x=>x.options.preserveUnchanged=0,x=>x.layout.axisWords=new Uint16Array(1),
 x=>{x.words=new Uint32Array(24);x.layout.axisWords=new Uint16Array(x.words.buffer,0,24);}]){
 const args=structuredClone(baseline);alter(args);const before=plain(args),a=error(previous,args),b=error(V,args);
 assert.deepEqual(b,a);assert.ok(a.message);assert.equal(plain(args),before,'rejected projection mutated caller data');
}
""")

    def test_scalar_reader_is_bit_exact_to_the_frozen_previous_reader_including_error_bounds(self):
        reference='const previousV=await import("data:text/javascript;base64,"+Buffer.from('+json.dumps(PREVIOUS_READER)+').toString("base64"));\n'
        self.run_js(reference+r"""
function compare(snapshot,options){
 let oldResult,newResult,oldError,newError;try{oldResult=previousV.read(snapshot,options);}catch(e){oldError=e.message;}
 try{newResult=V.read(snapshot,options);}catch(e){newError=e.message;}
 assert.equal(newError,oldError);if(!oldError)assert.deepEqual(newResult,oldResult,'word/layout/XYZ/margin/6-sigma changed');
}
const g=installation(),wordCount=100,source=V.read(G.observeGeometry(g,.2),{wordCount}),words=Uint32Array.from({length:wordCount},(_,i)=>(i*22171+719)&65535);
g.localPositions=V.projectLocal(words,source.layout,g.localPositions);
for(const time of [0,.2,31.25])for(const activeOnly of [false,true])for(const noise of [0,1e-8,.001])
 compare(G.observeGeometry(g,time),{wordCount,activeOnly,noise,injectNoise:noise>0,seed:77});
const simpleSnapshot=simple(1);for(const q of [[0,0,0],[4095,4095,4095],[2047,2047,2047],[2048,2048,2048],[0,4095,2048]]){
 simpleSnapshot.positions.set(V.cubeToBall(q.map(x=>(2*x+1)/4096-1)));compare(simpleSnapshot,{wordCount:2});
}
simpleSnapshot.positions=new Float32Array([0,0,0]);compare(simpleSnapshot,{wordCount:2});
simpleSnapshot.positions=Float32Array.from(V.cubeToBall([0,.25,.5]));compare(simpleSnapshot,{wordCount:2});
""")

    def test_radial_bijection_full_volume_and_three_independent_cell_axes(self):
        self.run_js(r"""
for(const x of [-.999755859375,-.2,.2,.999755859375])for(const y of [-.999755859375,-.3,.3,.999755859375])for(const z of [-.999755859375,-.4,.4,.999755859375]){
 const u=[x,y,z],p=V.cubeToBall(u);assert.ok(Math.hypot(...p)<1);near(V.ballToCube(p),u);
 assert.deepEqual(Array.from(p,Math.sign),u.map(Math.sign));assert.ok(Math.abs(Math.hypot(...p)-Math.max(...u.map(Math.abs)))<1e-12);
}
const s=simple(1),base=[800,1700,2900];
function set(q){s.positions.set(V.cubeToBall(q.map(x=>(2*x+1)/4096-1)));return V.read(s,{wordCount:2});}
const initial=set(base),positions=[];for(let axis=0;axis<3;axis++){
 const q=[...base];q[axis]+=31;const changed=set(q);positions.push(Array.from(s.positions));
 for(let a=0;a<3;a++)assert.equal(changed.axisWords[a],a===axis?(initial.axisWords[a]+31)&4095:initial.axisWords[a]);
 assert.notDeepEqual(changed.words,initial.words);
}
assert.equal(new Set(positions.map(plain)).size,3);
const inner=V.cubeToBall([.1,.2,.3]),outer=V.cubeToBall([.5,.7,.9]);assert.ok(Math.hypot(...outer)>2*Math.hypot(...inner));assert.notEqual(inner[2],outer[2]);
for(let p=0;p<144;p++)for(let a=0;a<3;a++)assert.equal(V.addressOffset(p,a),referenceOffset(p,a));
""")

    def test_stream_boundaries_match_bigint_oracle_without_36_bit_truncation(self):
        self.run_js(r"""
const source=simple(8),base=V.read(source,{wordCount:18}),unchanged=plain(source);
for(const bit of [0,11,12,15,16,23,24,31,32,35,36,47,63,64,71,72,127,255]){
 const words=new Uint32Array(18);words[Math.floor(bit/16)]=1<<(bit%16);
 const positions=V.projectLocal(words,base.layout,source.positions),snapshot={...source,positions},decoded=V.read(snapshot,{wordCount:18});
 assert.deepEqual(decoded.words,words);const stream=1n<<BigInt(bit);
 for(let a=0;a<24;a++)assert.equal(decoded.axisWords[a],Number((stream>>BigInt(a*12))&4095n),`boundary ${bit} axis ${a}`);
 assert.deepEqual(positions,referencePositions(decoded.axisWords,1,8));
}
const words=Uint32Array.from({length:18},(_,i)=>(i*40503+7919)&65535),positions=V.projectLocal(words,base.layout,source.positions),decoded=V.read({...source,positions},{wordCount:18});
let stream=0n;for(let i=0;i<words.length;i++)stream|=BigInt(words[i])<<BigInt(i*16);
for(let a=0;a<24;a++)assert.equal(decoded.axisWords[a],Number((stream>>BigInt(a*12))&4095n));
assert.equal(plain(source),unchanged);
""")

    def test_padding_and_unused_points_remain_the_current_memory_not_reinitialized(self):
        self.run_js(r"""
const source=simple(5),axes=Uint16Array.from({length:15},(_,i)=>(i*1231+509)&4095);source.positions=referencePositions(axes,1,5);
const read=V.read(source,{wordCount:2}),words=new Uint32Array([0x8001,0xffff]),positions=V.projectLocal(words,read.layout,source.positions),decoded=V.read({...source,positions},{wordCount:2});
assert.deepEqual(decoded.words,words);assert.equal(decoded.axisWords[2]&0xf00,axes[2]&0xf00,'high four padding bits changed');
for(let i=3;i<15;i++)assert.equal(decoded.axisWords[i],axes[i]);
assert.deepEqual(positions.subarray(3),source.positions.subarray(3),'unused physical points moved');
""")

    def test_float32_pose_interval_corner_ties_origin_snap_and_declared_noise(self):
        self.run_js(r"""
const g=installation(),words=Uint32Array.from({length:100},(_,i)=>(i*51139+2129)&65535),initial=V.read(G.observeGeometry(g,.3),{wordCount:100});
g.localPositions=V.projectLocal(words,initial.layout,g.localPositions);
for(const time of [0,.3,31.25,1000]){
 const snapshot=G.observeGeometry(g,time),read=V.read(snapshot,{wordCount:100});assert.deepEqual(read.words,words);assert.ok(read.diagnostics.minMargin>=4);
 const noisy=V.read(snapshot,{wordCount:100,noise:1e-8,injectNoise:true,seed:77});assert.deepEqual(noisy.words,words);
 assert.equal(noisy.diagnostics.noiseEnvelopeSigmas,6);assert.throws(()=>V.read(snapshot,{wordCount:100,noise:.001}),/MARGIN/);
}
const s=simple(1);for(const q of [[0,0,0],[4095,4095,4095],[2047,2047,2047],[2048,2048,2048],[0,4095,2048]]){
 s.positions.set(V.cubeToBall(q.map(x=>(2*x+1)/4096-1)));assert.deepEqual(Array.from(V.read(s,{wordCount:2}).physicalGrid),q);
}
const snapped=V.snapPosition([0,0,0]);assert.deepEqual(Array.from(snapped.physicalGrid),[2048,2048,2048]);assert.ok(Math.hypot(...snapped.position)>0);
s.positions=snapped.position;V.read(s,{wordCount:2});
s.positions=new Float32Array([0,0,0]);assert.throws(()=>V.read(s,{wordCount:2}),/MARGIN/);
s.positions=Float32Array.from(V.cubeToBall([0,.25,.5]));assert.throws(()=>V.read(s,{wordCount:2}),/MARGIN/);
assert.throws(()=>V.snapPosition([1,1,1]),/OUTSIDE/);
""")

    def test_global_inverse_bound_handles_ties_and_uncertainty_near_zero(self):
        self.run_js(r"""
const values=[-1,-.5,-1e-5,0,1e-5,.5,1];for(const x of values)for(const y of values)for(const z of values){
 const p=[x,y,z],q=[x+1e-8,y-2e-8,z+3e-8],a=V.ballToCube(p),b=V.ballToCube(q),delta=Math.max(...p.map((v,i)=>Math.abs(v-q[i])));
 assert.ok(Math.max(...Array.from(a,(v,i)=>Math.abs(v-b[i])))<=3*Math.sqrt(3)*delta+1e-14);
}
const s=simple(1),bad={...s,pose:{...s.pose,frames:Float32Array.from([1,0,0,0,.5,0,0,0,1])}};
assert.throws(()=>V.read(bad,{wordCount:1}),/FRAMES/);assert.throws(()=>V.read(s,{wordCount:3}),/WORD_COUNT/);
assert.throws(()=>V.projectLocal(new Uint32Array([65536]),V.read(s,{wordCount:1}).layout,s.positions),/WORDS/);
""")

    def test_explicit_active_prefix_matches_full_read_and_preserves_every_unused_byte(self):
        self.run_js(r"""
const g=installation(),wordCount=100,needed=V.pointsForWords(wordCount),original=plain(g),words=Uint32Array.from({length:wordCount},(_,i)=>(i*22171+719)&65535);
let fullPositions=g.localPositions.slice(),activePositions=g.localPositions.slice();
for(let phase=0;phase<12;phase++){
 const fullSnapshot=G.observeGeometry({...g,localPositions:fullPositions},.5),activeSnapshot=G.observeGeometry({...g,localPositions:activePositions},.5),
       full=V.read(fullSnapshot,{wordCount}),active=V.read(activeSnapshot,{wordCount,activeOnly:true});
 assert.deepEqual(active.words,full.words);assert.equal(active.diagnostics.observedPoints,needed);assert.equal(active.diagnostics.fullAdmission,false);
 assert.equal(active.layout.axisWords.length,needed*3);assert.equal(active.localPositions,null);assert.equal(active.cubePositions,null);
 assert.equal(full.diagnostics.fullAdmission,true);assert.equal(full.diagnostics.observedPoints,g.count);
 words[phase]=(words[phase]+1+phase*13)&65535;
 fullPositions=V.projectLocal(words,full.layout,fullPositions);activePositions=V.projectLocal(words,active.layout,activePositions);
 assert.deepEqual(new Uint8Array(activePositions.buffer),new Uint8Array(fullPositions.buffer));
 for(let p=needed;p<g.count;p++){const id=(p%g.clouds)*g.pointsPerCloud+Math.floor(p/g.clouds);
   assert.deepEqual(activePositions.subarray(id*3,id*3+3),g.localPositions.subarray(id*3,id*3+3));}
}
assert.equal(plain(g),original);
const malformed={...g,localPositions:activePositions.slice()},unusedId=(needed%g.clouds)*g.pointsPerCloud+Math.floor(needed/g.clouds);
malformed.localPositions.set([0,0,0],unusedId*3);const snapshot=G.observeGeometry(malformed,.5);
assert.throws(()=>V.read(snapshot,{wordCount}),/MARGIN/);const partial=V.read(snapshot,{wordCount,activeOnly:true});assert.deepEqual(partial.words,words);
assert.throws(()=>V.read(snapshot,{wordCount,checkedPoints:needed-1}),/COVERAGE/);
""")


if __name__=='__main__':
    unittest.main()
