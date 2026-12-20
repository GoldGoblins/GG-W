// Couple Swedish river interventions to their mapped coastal outlets.
// The cell closes the watershed budget. Its weighted footprint in the
// viewer is a diagnostic reconstruction, not additional water storage.
import {drainage,findWater,waterSite} from './RelationCloudWaterways.js';
import {coastReading,seaLevel} from './RelationCloudCoastalHistory.js';
import {seaSurface,seaNormal} from './RelationCloudOceanAtlas.js';
import {coastalPrior,cycleAt} from './RelationCloudShark.js';
import {hasGauge} from './RelationCloudHistory.js';
import {addMouth} from './RelationCloudCatchment.js';
import {waterEnergy,phaseDiagram,waterAt,zeroC} from './RelationCloudThermodynamics.js';

const rad=Math.PI/180,unit=35.16504/35,clamp=(v,l,h)=>Math.max(l,Math.min(v,h));
function ambient(cell,d,projection){
    const {lon,lat,prior}=cell;
    const deep=coastReading(lon,lat,d,4,true,projection);
    const level=seaLevel(lon,lat,d,projection);
    const normal=prior?null:seaNormal(lon,lat,d);
    let S=prior?cycleAt(prior.deep,d)*unit:normal?.S??cell.S;
    if(deep)S+=(unit*deep.value-S)*deep.weight;
    const T=cycleAt(prior?.lower,d)??normal?.T??cell.T;
    return {T,S:clamp(S,0,40),level,deep};
}
export function attachOutlets(st,d,projection){
    const key=st.g.key;
    // Do not skip intermediate downstream gauges on ungauged lakes,
    // or create another discharge for their receiving watershed.
    if(!st.boxes.river||!hasGauge(key,'flow'))return;
    const source=findWater(key);
    if(!source)return;
    const arms=key==='Vänern'?[['north','Nordre älv',.75],['south','Göteborgsgrenen',.25]]:[['river','',1]];
    for(const [name,branch,share] of arms){
        const path=drainage(source,branch);
        if(!path?.sea||!path.mouth||branch&&!path.selected)continue;
        const {lon,lat}=path.mouth,wet=waterSite(lon,lat);
        if(wet?.kind!=='ocean')continue;
        const dx=111195*Math.cos(lat*rad);
        const a=path.points.at(-2);
        const east=(lon-a.lon)*dx,north=(lat-a.lat)*111195;
        const length=Math.hypot(east,north);
        const point={lon,lat,label:wet.name,dx,east:length?east/length:0,north:length?north/length:0};
        const cutoff=Math.min(d,projection?.from??d);
        const prior=coastalPrior(lon,lat,cutoff,key,share);
        const initial=seaSurface(lon,lat,d,null,projection);
        const SP=cycleAt(prior?.surface,d);
        const T=initial?.measured?.value??cycleAt(prior?.thermal,d)??initial?.actual??9;
        // Very old periods may predate all local observations. These
        // fallback salinities are regional assumptions, never gauge values.
        const S=SP!=null?SP*unit:initial?.S??(lon<13?25:lat>63?3:6);
        const cell=addMouth(st,name,point,prior,T,clamp(S,0,40));
        cell.sea=ambient(cell,d,projection);
        cell.level=cell.sea.level;
    }
}
export function forceOutlets(st,d,projection){
    if(st.mouths)for(const m of Object.values(st.mouths))m.sea=ambient(m,d,projection);
}
export function plumeAt(space,lon,lat){
    if(!space?.physics?.water?.length||lat<54||lat>67||lon<9||lon>26)return null;
    const t=Math.round((space.days??0)*86400);
    let best=null,weight=0;
    for(const run of space.physics.water){
        if(!run.now?.mouths||run.time!==t)continue;
        for(const m of Object.values(run.now.mouths)){
            const x=(lon-m.lon)*m.dx,y=(lat-m.lat)*111195;
            if(Math.abs(x)>m.length||Math.abs(y)>m.length)continue;
            const along=x*m.east+y*m.north,across=y*m.east-x*m.north;
            const r=(along/(along<0?m.width*2:m.length))**2+(across/(m.width*6))**2;
            if(r>=1)continue;
            const w=(1-r)**2;
            if(w<=weight)continue;
            weight=w;best=m;
        }
    }
    if(!best)return null;
    const m=best,speed=m.flow/(m.width*m.depth);
    return {m,weight,H:m.energy/(m.v*1000),S:m.salt/m.v,east:speed*m.east,north:speed*m.north};
}
export function waterMixture(plume,p,T,S){
    const {weight:w}=plume;
    const H=w*plume.H+(1-w)*waterAt(T,p,S).H;
    return waterEnergy(H,phaseDiagram(p,clamp(w*plume.S+(1-w)*S,0,40)));
}
export function mouthText(plume){
    const {m,weight}=plume,q=m.prior,fit=q?.fit;
    const lines=[m.key+' → '+m.label+' · mynningsmodell '+(100*weight).toFixed(0)+' % · '+m.flow.toFixed(1)+
        ' m³/s · beräknat utbyte '+m.exchange.toFixed(1)+' m³/s'];
    if(q)lines.push('SMHI SHARK · '+q.name+' '+q.km.toFixed(1)+' km · '+q.n+
        ' parade provdagar, 0–2 m och 10–20 m'+(q.pending?' · delvis preliminärt':''));
    if(fit)lines.push('Kontroll mot '+fit.test+' senare prov med känd djupsalthalt · medelfel |ΔSP| '+
        fit.mae.toFixed(2)+' · konstant medel '+fit.meanError.toFixed(2));
    else lines.push('Antaget blandningsutbyte · för få parade prov med flöde för separat kontroll');
    if(m.sea.deep)lines.push('SMHI '+m.sea.deep.name+' · '+m.sea.deep.z+' m · djupvattnets SP '+
        m.sea.deep.value.toFixed(2));
    return lines.join('\n');
}
