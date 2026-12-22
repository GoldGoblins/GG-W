// Fit on the installed GG survey. A normal run only reports validation.
// --write updates the one shipped model record after the held-out checks.
import {readFileSync,writeFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {strict as assert} from 'node:assert';
import {decodeSurvey} from '../../qml/components/engine/RelationCloudSurvey.js';
import {sources} from '../../qml/components/engine/RelationCloudCosmos.js';
import {fitLight,createPopulation} from '../../qml/components/engine/RelationCloudModelStars.js';
import {packProfile,unpackAtlas,readSky,packedProfile} from '../../qml/components/engine/RelationCloudAtlasModel.js';

const engine=new URL('../../qml/components/engine/',import.meta.url);
const data=gunzipSync(readFileSync(new URL('RelationCloudSurvey.bin',engine)));
const atlas=decodeSurvey(data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength),true);
const {local,luminous}=fitLight(atlas,sources);
const count=atlas.nuclei.length;
assert.ok(count>16&&count<2**24);
const position=i=>atlas.f.subarray(7*atlas.nuclei[i],7*atlas.nuclei[i]+3);
const bin=i=>Math.floor(i*16/count);
const test=i=>i%5===0;
const clamp=(v,max=255)=>Math.min(max,Math.max(0,Math.round(v)));
const field=new Uint8Array(72);
const store=(k,word)=>field.set([word,word>>8,word>>16],k);
store(0,count);

// The median tree puts related sky positions close in the ordinal sequence.
// Only training rows contribute to the centroids, scatter and spacings.
const bins=Array.from({length:16},()=>({sum:[0,0,0],n:0,squares:0}));
const mean=[0,0,0],separation=[];
let n=0;
for(let i=0;i<count;i++){
    if(test(i))continue;
    const c=bins[bin(i)],p=position(i);
    for(let d=0;d<3;d++){
        c.sum[d]+=p[d];mean[d]+=p[d];c.squares+=p[d]*p[d];
    }
    c.n++;n++;
    if(i&&!test(i-1)){
        const q=position(i-1);
        separation.push(Math.hypot(p[0]-q[0],p[1]-q[1],p[2]-q[2]));
    }
}
for(const [i,c] of bins.entries()){
    const centre=c.sum.map(v=>v/c.n);
    const sigma=Math.sqrt(Math.max(0,(c.squares/c.n-centre.reduce((s,x)=>s+x*x,0))/3));
    const [x,y,z]=centre.map(v=>clamp(v/1e9+31.5,63));
    store(3+3*i,x|(y<<6)|(z<<12)|(clamp(sigma/2e8,63)<<18));
}
separation.sort((a,b)=>a-b);
field[71]=clamp(separation[separation.length>>1]/4e6);

// Equal-mass luminosity bins retain paired temperature and luminosity in log space.
function fit(rows,first,k){
    const train=rows.filter((_,i)=>!test(i)).sort((a,b)=>a[0]-b[0]);
    assert.ok(train.length>=k);
    for(let j=0;j<k;j++){
        const part=train.slice(Math.floor(j*train.length/k),Math.floor((j+1)*train.length/k));
        const avg=d=>part.reduce((s,v)=>s+v[d],0)/part.length;
        field[51+2*(first+j)]=clamp((avg(0)+6)*20);
        field[52+2*(first+j)]=clamp((avg(1)-3.1)*150);
    }
}
fit(local.rows,0,6);fit(luminous.rows,6,4);

const {weights}=unpackAtlas(Buffer.from(packedProfile,'base64'));
const packet=packProfile(weights,field);
const decoded=unpackAtlas(packet);
assert.equal(packet.length,512);
assert.deepEqual(decoded.weights,weights);
assert.deepEqual(decoded.field,field);
const sky=readSky(decoded.field);
assert.equal(sky.count,count);
const population=createPopulation(sky);
let error=0,constant=0,generated=0;
for(let i=0;i<count;i++){
    if(!test(i))continue;
    const p=position(i),cell=sky.cells[bin(i)];
    const simulated=population.root(i,1,v=>v).xyz;
    for(let d=0;d<3;d++){
        error+=(p[d]-cell.centre[d])**2;
        generated+=(p[d]-simulated[d])**2;
        constant+=(p[d]-mean[d]/n)**2;
    }
}
// Test quantization error in the two-dimensional log plane against a single
// trained centroid. This is reconstruction error, not a match to named stars.
function evaluate(rows,knots){
    const train=rows.filter((_,i)=>!test(i)),held=rows.filter((_,i)=>test(i));
    const centroid=[0,1].map(d=>train.reduce((s,v)=>s+v[d],0)/train.length);
    const rmse=points=>Math.sqrt(held.reduce((s,[x,y])=>s+Math.min(...points.map(
        ([a,b])=>(x-a)**2+(y-b)**2)),0)/held.length);
    return {training:train.length,held:held.length,rmse:rmse(knots.rows),baseline:rmse([centroid])};
}
const metrics={
    positions:{training:n,held:count-n,rmse:Math.sqrt(error/(count-n))/1e9,
        generatedRmse:Math.sqrt(generated/(count-n))/1e9,baseline:Math.sqrt(constant/(count-n))/1e9},
    local:evaluate(local.rows,sky.local),luminous:evaluate(luminous.rows,sky.luminous)
};
for(const m of Object.values(metrics))assert.ok(m.rmse<m.baseline);
assert.ok(metrics.positions.generatedRmse<metrics.positions.baseline);
const encoded=Buffer.from(packet).toString('base64');
console.log(JSON.stringify({metrics,bytes:packet.length,clusterLy:sky.cluster,unchanged:encoded===packedProfile}));
if(process.argv.includes('--write')&&encoded!==packedProfile){
    const path=new URL('RelationCloudAtlasModel.js',engine);
    const source=readFileSync(path,'utf8');
    assert.equal(source.split(packedProfile).length,2);
    const output=source.replace(packedProfile,encoded);
    assert.equal(output.length,source.length);
    writeFileSync(path,output);
    assert.equal(readFileSync(path,'utf8'),output);
}
