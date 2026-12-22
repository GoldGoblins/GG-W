// Feed the original portable HTML on stdin. Stdout is the WebView2 build input.
// An optional first argument points to the training worker's finished report
// for the current desktop files after a verified weight round trip.
// Do not append a second training record or require an installed GG at runtime.
import {readFileSync,statSync} from 'node:fs';
import {strict as assert} from 'node:assert';
import {equator,lookup,ly} from '../../qml/components/engine/RelationCloudCosmos.js';
import {packProfile,packedProfile,readAtlasModel,unpackAtlas} from '../../qml/components/engine/RelationCloudAtlasModel.js';
import {manifest} from '../../qml/components/engine/RelationCloudRecoveryModel.js';

let html=readFileSync(0,'utf8');
function replace(needle,withText){
    assert.equal(html.split(needle).length,2,'Unexpected portable template at '+needle.slice(0,30));
    html=html.replace(needle,()=>withText);
}
function moduleText(name){
    const url=new URL('../../qml/components/engine/RelationCloud'+name+'.js',import.meta.url);
    const src=readFileSync(url,'utf8').replace(/^import \{readAtlasModel,readSky\} from '\.\/RelationCloudAtlasModel\.js';\s*/,'');
    assert.doesNotMatch(src,/^import |<\/script/im);
    return src.replace(/^export /gm,'');
}

// The CPU view uses the same local coordinates at each level as GG. Adding all
// offsets to a single cosmic position would erase the nearest stars' separation.
function cpuView(axes,sun,metres){
    const dot=(x,y)=>x.reduce((s,v,i)=>s+v*y[i],0);
    const world=v=>axes.map(row=>dot(row,v));
    const cross=(a,b)=>a.map((x,i)=>a[(i+1)%3]*b[(i+2)%3]-a[(i+2)%3]*b[(i+1)%3]);
    const unit=v=>v.map(a=>a/Math.hypot(...v));
    function frame(o){
        const back=unit(sun.map((x,j)=>x-o.p[j]));
        const west=unit(cross(world([0,0,1]),back));
        return [west,cross(back,west),back];
    }
    const model=unpackAtlas(throughPose(Uint8Array.from(atob(packedProfile),c=>c.charCodeAt(0))));
    procedural=createPopulation(readSky(model.field));
    function nodes(){
        const rows=[[0,0,0]];
        for(let i=0;i<111;i++){
            const id=Math.floor((i+.5)*procedural.count/111);
            rows.push(procedural.root(id,metres,world).p.map(x=>x/(metres*2.85e10)));
        }
        return rows;
    }
    function visit(cmd){
        const addr=modelAddress(cmd);
        if(!addr)return null;
        const obj=resolveModel(addr,null,null,metres,world,null,frame);
        const relative=o=>obj.path.slice(o.path?.length??0).reduceRight(
            (v,p)=>v.map((a,j)=>a-p[j]),[0,0,0]);
        const fields=modelFields({guide:obj},null,null,metres,[0,0,0],relative,obj,world,null,frame);
        const {field}=fields.find(f=>f.o.index===obj.fieldIndex);
        const {pos,light,count}=field;
        const k=obj.slot*3;
        const rows=Array.from({length:count},(_,i)=>{
            const a=i*3,temperature=light[a]*5772;
            const colour=field.group?(light[a]<1?0xffcd94:0xb6ceff):
                temperature>9000?0xadcfff:temperature>6600?0xd9eaff:temperature>5100?0xffeed3:
                temperature>3850?0xffc692:0xff8552;
            return [.54*(pos[a]-pos[k]),.54*(pos[a+1]-pos[k+1]),.54*(pos[a+2]-pos[k+2]),
                colour,i===obj.slot?5:Math.min(1.7,.32+Math.sqrt(light[a+1]))];
        });
        return {obj,rows};
    }
    function bank(weights=model.weights){
        // The XYZ page must contain the trits, including the sky, at every
        // training pass. The original interface reads the decoded predictor.
        const page=field(packProfile(weights,model.field));
        return {read:()=>unpackAtlas(page.read()).weights,stats:()=>page.stats()};
    }
    return {nodes,visit,bank};
}
const old=html.match(/const compiled='([A-Za-z0-9+/=]+)', report=/);
assert.ok(old,'Missing original training record');
// The portable training set predates the desktop snapshot. Preserve its own
// predictor and the measurements displayed in its embedded training report.
let original=Uint8Array.from(Buffer.from(old[1],'base64'));
const {field}=readAtlasModel();
if(process.argv[2]){
    const report=JSON.parse(readFileSync(process.argv[2],'utf8'));
    const engine=new URL('../../qml/components/engine/',import.meta.url);
    const entries=manifest.map(([filename,,group])=>[filename.split('/').at(-1),
        statSync(new URL(filename,engine)).size,group]);
    const total=entries.reduce((s,row)=>s+row[1],0);
    const previous=html.match(/const manifest=(\[\[.*?\]\]);/);
    const summary=html.match(/, report=(\{"frames":.*?\});/);
    assert.ok(previous&&summary);
    const ids=rows=>rows.map(([name,,g])=>[name,g]);
    assert.deepEqual(ids(entries),ids(JSON.parse(previous[1])));
    assert.equal(report.trained,total);
    assert.equal(report.checked,total);
    assert.equal(report.frames,4491);
    assert.equal(report.best,report.correct);
    assert.equal(report.groups.reduce((s,row)=>s+row[0],0),report.correct);
    for(let i=0;i<16;i++){
        assert.equal(report.groups[i][1],entries.reduce((s,[,n,g])=>s+(g===i?n:0),0));
    }
    assert.doesNotMatch(JSON.stringify(report),/</);
    replace(previous[1],JSON.stringify(entries));
    replace(summary[1],JSON.stringify(report));
    html=html.replaceAll('11381729984',String(total)).replaceAll('11381729983n',String(total-1)+'n');
    replace('från GG Desktop 202. Namn','från samma GG-version. Namn');
    replace('Filerna stämmer inte med GG Desktop 202.', 'Filerna stämmer inte med den här versionen.');
    original=readAtlasModel().weights;
}
const payload=packProfile(original,field);
assert.deepEqual(unpackAtlas(payload),{weights:original,field});
const record=Buffer.from(payload).toString('base64');
replace(old[0],'const report=');
replace('let bank=compiled?field(Uint8Array.from(atob(compiled),c=>c.charCodeAt(0))):null;',
        'let bank=stellarAtlas.bank();');
replace('next=field(r.candidate);','next=stellarAtlas.bank(r.candidate);');
const anchor='const ceil=Math.ceil,sky=[],web=[],disc=[],curve=[];';
const modelCode=['const stellarAtlas=(()=>{',moduleText('AtlasModel').replace(packedProfile,record),moduleText('ModelStars'),
    'return ('+cpuView.toString()+')('+[equator,lookup('sol').p,ly].map(v=>JSON.stringify(v)).join(',')+');',
    '})();'].join('\n');
replace(anchor,modelCode+'\nlet starVisit=null;\n'+anchor);
const initial=html.match(/ let nodes=\[\[0,0,0\]\];\s*while\(nodes\.length<112\)\{[^{}]*\}/);
assert.ok(initial);
replace(initial[0],' const nodes=stellarAtlas.nodes();');
replace('@planet, @banor, @galax, @nätet','@planet, @banor, @galax, @modellstjärna 1, @nätet');
replace(" if(cmd==='träna'||cmd==='trana')",[
    ' const destination=stellarAtlas.visit(cmd);',
    ' if(destination){choose(1,destination);return}',
    " if(cmd==='träna'||cmd==='trana')"].join('\n'));
replace('function choose(n){','function choose(n,destination=null){\n starVisit=destination;');
replace('case 1:cloud(disc);','case 1:cloud(starVisit?.rows??disc);');
replace('if(mode===1){bloom(X+R*flyX','if(mode===1&&!starVisit){bloom(X+R*flyX');
replace("document.querySelector('h1').textContent=titles[mode];$('caption').textContent=captions[mode];",
    "document.querySelector('h1').textContent=starVisit?.obj.name??titles[mode];"+
    "$('caption').textContent=starVisit?.obj.info??captions[mode];");
html=html.replaceAll('112 knutpunkter · modell','112 knutpunkter · tränad modell');
assert.equal(html.split(record).length,2);
assert.ok(!html.includes(old[1])&&Buffer.byteLength(html)<=12582912);
process.stdout.write(html.replace(/\r\n/g,'\n'));
