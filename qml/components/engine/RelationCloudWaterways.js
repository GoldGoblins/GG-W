// Body-fixed waterways. Coordinates are degrees east/north, lengths metres.
// Decode only the occupied tiles near a sample. Rings include islands, cut on
// whole degrees by the packer. Ray tests use half-open edges on both axes.
import {longitude,metresPerDegree} from './RelationCloudGeodesy.js';
import * as coast from './RelationCloudCoastalData.js';
import {oceanBed,heightAt} from './RelationCloudEarthHeights.js';
import {seaLevel} from './RelationCloudCoastalHistory.js';
import {gaugeLevel,hasGauge} from './RelationCloudHistory.js';
import {waters,vectors,offsets} from './RelationCloudHydrography.js';

import {inlandBody,inlandStart,inlandSample,hydroLakeAt,lookupLake,reachSample,matchReach,channelCoverage,riverPixel,landsatClass} from './RelationCloudHydroAtlas.js';
import {startKey,nationalEntry,nationalName,nationalLevel,lookup,localSample,route} from './RelationCloudSweden.js';
export {localCoverage,localLines} from './RelationCloudSweden.js';

const cache=new Map(),unit=110500,metric={};
const hydro={waters,vectors,offsets};
const ocean={key:-1,kind:'ocean',name:'Hav',width:0,depth:200,level:0,slope:0,salinity:35};
const fold=s=>(s||'').trim().normalize('NFD').replace(/\p{M}/gu,'').toLowerCase();
const aliases=new Map([['amazonas','amazonfloden'],['amazon','amazonfloden'],['kongo','kongofloden'],['gotalv','gota alv'],
    ['kanal','vitahavskanalen'],['goteborgsgren','goteborgsgrenen'],
    ['lulealven','lule alv'],['umealven','ume alv'],['pitealven','pite alv'],
    ['kalix alv','kalixalven'],['torne alv','tornealven'],['skelleftealven','skellefte alv'],
    ['back','daddys creek'],['alv','gota alv'],['a','eman'],['flod','nilen'],['sjo','vanern'],['hav','ocean'],['vasterhavet','kattegatt']]);
export const lakeKind=x=>!!x&&x.kind!=='ocean'&&!x.width;
// Distinct ocean tiles do not share interventions, even though the
// global sea-level reference is common. Keep the dateline contiguous.
function seaKey(lon,lat){
    return -2-((Math.round(lon*2)+720)%720+720*(180+Math.round(lat*2)));
}
export function basinOf(x){
    if(x.kind==='ocean')return seaKey(x.lon,x.lat);
    if(x.key>=inlandStart)return x.key;
    if(['Vänern','Göta älv','Klarälven','Nordre älv','Göteborgsgrenen'].includes(x.name))return 'Vänern';
    if(['Mälaren','Arbogaån','Fyrisån'].includes(x.name))return 'Mälaren';
    if(['Vättern','Motala ström'].includes(x.name))return 'Vättern';
    if(x.name==='Storsjön'&&x.size<400)return x.key;
    if(x.name==='Torne älv')return 'Torneälven';
    if(x.lon>10&&x.lon<25&&x.lat>55&&x.lat<70&&hasGauge(x.name))return x.name;
    return x.key;
}
export function gaugeFor(site,field){
    if(site?.name==='Klarälven'&&field!=='level')return site.name;
    if(field==='water'&&['Göta älv','Göteborgsgrenen'].includes(site?.name))return site.name;
    return basinOf(site);
}
export function waterSection(site){
    if(site.kind==='ocean')return 'sea';
    if(lakeKind(site))return 'lake';
    if(['Klarälven','Arbogaån','Fyrisån'].includes(site.name))return 'inlet';
    if(site.name==='Nordre älv')return 'north';
    if(site.name==='Göteborgsgrenen')return 'south';
    return 'river';
}
const names=new Map(),landings=new Map();
function entry(key){
    if(key>=inlandStart)return inlandBody(key);
    if(key>=startKey)return nationalEntry(key);
    const [kind,name,alias,lon,lat,size,depth,width,grade]=waters[key];
    return {key,kind,name:name||(!width?'Sjö':'Vattendrag'),alias,lon,lat,size,depth,width,
        level:width?null:grade,slope:width?grade*.001:0,salinity:kind==='salt'?25:0};
}
export function findWater(text,regional=true){
    const raw=fold(text),type=/^(sjo|hav)\s+(.+)$/.exec(raw);
    const query=type?.[2]??raw,name=aliases.get(query)||query;
    // Swedish lake names can coincide with established sea targets.
    // Keep both searchable without redirecting the existing marine probe.
    if(type?.[1]==='hav'||!type&&(name==='ostersjon'||name==='nordsjon'))return marineTarget(name);
    if(type?.[1]==='sjo'){
        const exact=regional&&lookupLake(query);
        if(exact&&(!lookup(name,fold)||query.includes(',')))return inlandBody(exact.key)??{...exact,kind:'lake',width:0};
        const candidate=findWater(query,regional&&name!=='ostersjon'&&name!=='nordsjon');
        const lake=regional&&lookup(name,fold);
        return lakeKind(lake)?lake:lakeKind(candidate)?candidate:null;
    }
    if(name==='ocean')return {...ocean,lon:-26,lat:36};
    if(!names.size)for(let k=1;k<waters.length;k++){
        for(const str of [waters[k][1],waters[k][2]]){
            if(!str)continue;
            const key=fold(str),old=names.get(key);
            if(!old||waters[old][5]<waters[k][5])names.set(key,k);
        }
    }
    const key=names.get(name);
    if(regional){
        const local=lookup(name,fold)??(name.endsWith(' alv')?lookup(name.slice(0,-4)+'alven',fold):
            name==='lilla lule'||name==='muonio'?lookup(name+'alven',fold):null);
        if(local&&(!key||waters[key][5]<=local.size||
            waters[key][3]>7&&waters[key][3]<27&&waters[key][4]>54&&waters[key][4]<72))return local;
    }
    if(!key){
        const body=regional&&lookupLake(name);
        return body?inlandBody(body.key)??{...body,kind:'lake',width:0}:marineTarget(name);
    }
    const site=entry(key);
    // A cartographic midpoint can fall inside an overlapping reservoir.
    // Prefer a nearby reach of the actual channel, without removing lakes
    // or changing the surface under the mouse pointer.
    if(!site.width)return site;
    if(regional&&site.kind!=='canal'&&site.kind!=='seasonal'){
        const hit=matchReach(site);
        if(hit?.reach.survey&&landsatClass(hit.lon,hit.lat)===0){
            const limit=Math.max(2000,2*hit.reach.width);
            const cell=riverPixel(hit.lon,hit.lat,Math.min(limit,230+hit.reach.width*.85));
            if(cell&&waterSite(cell.lon,cell.lat)?.key===hit.key){
                const {dx,dy}=metresPerDegree(site.lat,{});
                const snap=Math.hypot(longitude(cell.lon-site.lon)*dx,(cell.lat-site.lat)*dy);
                if(snap<=limit)return {...hit.reach,name:site.name,lon:cell.lon,lat:cell.lat,level:hit.level,snap};
            }
        }
        if(hit&&waterSite(hit.lon,hit.lat)?.key===hit.key)
            return {...hit.reach,name:site.name,lon:hit.lon,lat:hit.lat,level:hit.level,snap:hit.distance};
    }
    const ref=regional?key:-key;
    if(!landings.has(ref)){
        let best=Infinity,at=null;
        if(waterSite(site.lon,site.lat,undefined,regional)?.key!==key){
            const path=channelLine(key)??[],{dx,dy}=metresPerDegree(site.lat,{});
            for(let j=1;j<path.length;j++){
                const a=path[j-1],b=path[j];
                const lon=longitude(a.lon+.5*longitude(b.lon-a.lon)),lat=.5*(a.lat+b.lat);
                const d=(dx*longitude(lon-site.lon))**2+(dy*(lat-site.lat))**2;
                if(d<best&&waterSite(lon,lat,undefined,regional)?.key===key){at={lon,lat};best=d;}
            }
        }
        landings.set(ref,at);
    }
    return Object.assign(site,landings.get(ref));
}
// Decode diagnostics and physical data through the same map tiling.
// Recently visited cells survive backtracking along a river or trail.
let recent=-1,previous;
const blank={rows:Array(32).fill([]),rivers:Array(32).fill([]),banks:Array(32).fill([]),paths:[]};
export function waterTile(x,y,layer=hydro){
    if(y< -90||y>89)return blank;
    x=longitude(x);
    const index=(y+90)*360+x+180;
    const id=index+(layer===hydro?0:64800);
    if(id===recent)return previous;
    const {offsets,vectors,waters}=layer;
    if(offsets[index]===offsets[index+1])return blank;
    let value=cache.get(id);
    if(value){
        cache.delete(id);cache.set(id,value);recent=id;previous=value;
        return value;
    }
    const bytes=atob(vectors.slice(offsets[index]*4,offsets[index+1]*4));
    let i=0;
    function number(){
        let n=0,s=0,b;
        do{b=bytes.charCodeAt(i++);n|=(b&127)<<s;s+=7;}while(b>=128);
        return n;
    }
    function signed(){
        const d=number();return d%2?-(d+1)/2:d/2;
    }
    const rows=Array.from({length:32},()=>[]),rivers=Array.from({length:32},()=>[]);
    const banks=Array.from({length:32},()=>[]),paths=[];
    while(i+2<bytes.length){
        const key=number(),count=number(),width=key&&waters[key][7],flow=width>0,stride=flow?3:2;
        let px=x*100000,py=y*100000;
        const line=new Float64Array(count*stride);
        for(let j=0;j<line.length;j+=stride){
            px+=signed();py+=signed();
            line[j]=px/100000;
            line[j+1]=py/100000;
            if(flow)line[j+2]=number()*.001-500;
        }
        if(width){
            paths.push({key,line,stride,width,name:waters[key][1],kind:waters[key][0]});
            if(!flow)continue;
        }
        const buffer=flow?rivers:rows,margin=flow?(.5*width+150)/unit:0;
        for(let j=0,j0=flow?-1:line.length-stride;j<line.length;j+=stride){
            if(j0!==-1){
                const a=line[j0],b=line[j0+1],c=line[j],d=line[j+1];
                if(!flow&&layer===hydro){
                    // Ignore the artificial boundary from polygon clipping.
                    // Endpoints on opposite sides still describe a true shore.
                    const cut=a===c&&Math.abs(a-Math.round(a))<1e-8||
                        b===d&&Math.abs(b-Math.round(b))<1e-8;
                    if(!cut){
                        const lo=Math.max(0,Math.floor((Math.min(b,d)-y-.006)*32));
                        const hi=Math.min(31,Math.floor((Math.max(b,d)-y+.006)*32));
                        for(let r=lo;r<=hi;r++)banks[r].push(a,b,c,d,key);
                    }
                }
                const top=Math.max(0,Math.floor((Math.min(b,d)-margin-y)*32));
                const bottom=Math.min(31,Math.floor((Math.max(b,d)+margin-y)*32));
                for(let r=top;r<=bottom;r++){
                    if(flow)buffer[r].push(a,b,c,d,key,line[j0+2],line[j+2]);
                    else if(b!==d)buffer[r].push(a,b,c,d,key);
                }
            }
            j0=j;
        }
    }
    value={rows,rivers,banks,paths};
    if(cache.size>=192)cache.delete(cache.keys().next().value);
    cache.set(id,value);recent=id;previous=value;
    return value;
}
// The same even-odd test for clipped physical outlines and names.
// The smallest containing marine feature supplies the local name.
export const coastalTile=(x,y)=>waterTile(x,y,coast);
export function coastAt(lon,lat,out={}){
    lon=longitude(lon);
    const y=Math.max(-90,Math.min(89,Math.floor(lat)));
    const row=Math.min(31,Math.max(0,Math.floor((lat-y)*32)));
    const p=coastalTile(Math.floor(lon),y).rows[row];
    out.glacier=out.shelf=out.sea=0;
    let last=0,inside=false;
    for(let i=0;i<=p.length;i+=5){
        const k=p[i+4];
        if(last!==k&&inside){
            const item=coast.waters[last],prev=out[item[0]];
            if(!prev||coast.waters[prev][5]>item[5])out[item[0]]=last;
        }
        if(i===p.length)break;
        if(last!==k){last=k;inside=false;}
        const a=p[i+1],b=p[i+3];
        if((a>lat)!==(b>lat)&&lon<p[i]+(lat-a)*(p[i+2]-p[i])/(b-a))inside=!inside;
    }
    out.name=out.sea?coast.waters[out.sea][1]:'';
    return out;
}
const seas=new Map();
function marineTarget(text){
    if(!seas.size){
        for(let i=1;i<coast.waters.length;i++){
            const item=coast.waters[i];
            if(item[0]!=='sea')continue;
            for(const s of item.slice(1,3))if(s){
                const k=fold(s);
                if(!seas.has(k)||seas.get(k)[5]<item[5])seas.set(k,item);
            }
        }
        for(const [name,lon,lat] of [['Östersjön',20,57],['Kattegatt',11.7,56.9],
            ['Bottenviken',22.4,64.9],['Bottenhavet',19,62],['Nordsjön',3,56.3],
            ['Nordatlanten',-26,36],['Kaspiska havet',51,42],['Medelhavet',17.6,35.6],
            ['Stilla havet',-154,9.3],['Atlanten',-32,14]]){
            seas.set(fold(name),['sea',name,'',lon,lat,0]);
        }
    }
    const selected=seas.get(text);
    if(!selected)return null;
    const [,name,,lon,lat,size]=selected;
    // A cartographic label can sit on an island. Only navigate to
    // an open-water location in the requested named feature.
    for(let i=0;i<101;i++){
        const angle=i*2.39996323,r=Math.sqrt(i*size)*.0004;
        const x=longitude(lon+Math.sin(angle)*r/Math.max(.05,Math.cos(lat*Math.PI/180)));
        const y=lat+Math.cos(angle)*r;
        if(Math.abs(y)>90)continue;
        const key=locateWater(x,y,{},-1,false).key;
        // Natural Earth's marine label lies in a closed lake once its
        // HydroLAKES tile has loaded. Keep the same Swedish destination.
        if(!i&&key===inlandStart+1&&name==='Kaspiska havet')
            return {...inlandBody(key),name,lon:x,lat:y};
        if(key!==-1)continue;
        if(i&&coastAt(x,y).name!==name)continue;
        return {...ocean,name,lon:x,lat:y};
    }
    return null;
}
export function localName(key){
    if(key>=inlandStart)return inlandBody(key)?.name||'Inlandsvatten';
    if(key>=startKey)return nationalName(key);
    return key>0?waters[key][1]:key<0?'Hav':'Land';
}

// Distance to a genuine shoreline, in a local WGS 84 tangent frame.
// Visit adjacent cells only if the 600 m search disk touches an edge.
function shore(lon,lat,scale,unit,lake,dry,out){
    const dx=Math.min(1,600/Math.max(1,scale)),dy=600/unit;
    const u0=Math.floor(lon-dx),u1=Math.floor(lon+dx);
    const v0=Math.floor(lat-dy),v1=Math.floor(lat+dy);
    let best=600*600,which=-1;
    for(let i=u0;i<=u1;i++)for(let j=v0;j<=v1;j++){
        const row=Math.min(31,Math.max(0,Math.floor((lat-j)*32)));
        const edge=waterTile(i,j).banks[row],u=lon-(i-longitude(i));
        for(let k=0;k<edge.length;k+=5){
            const key=edge[k+4];
            if(lake?key!==lake:!dry&&key)continue;
            const ax=(u-edge[k])*scale,ay=(lat-edge[k+1])*unit;
            const bx=(edge[k+2]-edge[k])*scale,by=(edge[k+3]-edge[k+1])*unit;
            const length=bx*bx+by*by;
            const t=length?Math.min(1,Math.max(0,(ax*bx+ay*by)/length)):0;
            const d=(ax-t*bx)**2+(ay-t*by)**2;
            if(d<best){best=d;which=key;}
        }
    }
    const d=Math.sqrt(best);
    out.shore=which;out.distance=d;
    return d;
}
// Write through a scratch record on the hot path through the terrain mesh.
// Depth is positive down. A positive river margin describes a dry bank.
export function locateWater(lon,lat,out={},bed=-200,near=true,regional=true){
    lon=longitude(lon);
    out.east=out.north=out.bank=out.offset=out.localSlope=out.streamNode=0;
    out.shore=-1;out.distance=600;out.seaName='';out.regional=false;out.msl=0;
    out.streamEdge=out.streamFraction=0;
    if(regional&&localSample(lon,lat,out,bed,near))return out;
    if(regional&&inlandSample(lon,lat,out,near))return out;
    const x=Math.floor(lon),y=Math.floor(Math.max(-90,Math.min(89,lat)));
    const t=waterTile(x,y),row=Math.min(31,Math.max(0,Math.floor((lat-y)*32)));
    const p=t.rows[row],q=t.rivers[row];
    let dry=false,lake=0,last=0,inside=false;
    for(let i=0;i<p.length;i+=5){
        const a=p[i+1],b=p[i+3];
        if((a>lat)===(b>lat)||lon>=p[i]+(lat-a)*(p[i+2]-p[i])/(b-a))continue;
        const k=p[i+4];
        if(!k)dry=!dry;
        else{
            if(last!==k){if(inside)lake=last;last=k;inside=false;}
            inside=!inside;
        }
    }
    if(inside)lake=last;
    // The local OSM block in Stockholm is finer than the lake outline.
    if(lon>18.061&&lon<18.066&&lat>59.335&&lat<59.338){lake=0;dry=true;}
    const {dx:scale,dy:unit}=metresPerDegree(lat,metric);
    if(lake&&waters[lake]&&!waters[lake][7]){
        out.key=lake;out.level=waters[lake][8];
        const d=near?shore(lon,lat,scale,unit,lake,dry,out):600;
        // Taper the model bed towards the shore. Large lakes may have
        // surveyed bottom relief, but the surface DEM is not bathymetry.
        const f=Math.min(1,d/Math.min(600,35+waters[lake][6]*10));
        out.depth=Math.max(.005,waters[lake][6]*f*(2-f));
        return out;
    }
    const mapped=regional&&channelCoverage(lon,lat);
    if(mapped&&dry&&reachSample(lon,lat,out))return out;
    let best=Infinity,key=0;
    for(let i=0;i<q.length;i+=7){
        if(mapped&&!['canal','seasonal'].includes(waters[q[i+4]][0]))continue;
        const dx=(q[i+2]-q[i])*scale,dy=(q[i+3]-q[i+1])*unit;
        const ax=(lon-q[i])*scale,ay=(lat-q[i+1])*unit;
        const dd=dx*dx+dy*dy;
        if(!dd)continue;
        const s=Math.max(0,Math.min(1,(ax*dx+ay*dy)/dd));
        const l2=(ax-dx*s)**2+(ay-dy*s)**2,k=q[i+4],radius=waters[k][7]*.5;
        if(l2>(radius+150)**2)continue;
        const bank=Math.sqrt(l2)-radius;
        if(bank>=best)continue;
        const len=Math.sqrt(dd),base=q[i+5];
        best=bank;key=k;out.bank=bank;
        out.east=dx/len;out.north=dy/len;
        out.offset=(dx*ay-dy*ax)/len;
        out.level=base+(q[i+6]-base)*s;
        out.localSlope=(base-q[i+6])/len;
        out.depth=waters[k][6]*Math.max(0,1-(1+bank/radius)**4);
    }
    if(!key||!dry&&best>=0){
        out.key=dry?0:-1;
        const d=near?shore(lon,lat,scale,unit,0,dry,out):600;
        out.depth=dry?0:oceanBed(lon,lat,bed,d,out);out.level=0;
        out.east=out.north=out.bank=out.localSlope=out.offset=0;
    }else out.key=key;
    return out;
}
export const lakeElevation=key=>key>=inlandStart?inlandBody(key)?.level??0:key>=startKey?nationalLevel(key):waters[key][8];
export function waterStage(space,key,lon=0,lat=0){
    const runs=space?.physics?.water,days=space?.days??0;
    const oceanStage=key<0&&space?seaLevel(lon,lat,days,space.physics?.projection):0;
    if(key<0&&!runs?.length)return oceanStage;
    if(key>=inlandStart&&!runs?.length)return 0;
    const site=key<0?ocean:entry(key);
    if(!site)return 0;
    const basin=key<0?seaKey(lon,lat):basinOf(site);
    const st=runs?.find(r=>r.key===basin&&r.time===Math.round(days*86400))?.now;
    const role=waterSection(site);
    const box=st?.boxes[role];
    if(box)return oceanStage+box.v/box.area-box.depth;
    if(key<0)return oceanStage;
    if(typeof basin==='string'&&role==='lake'){
        const observed=gaugeLevel(basin,days,space?.physics?.projection);
        if(observed!=null)return observed-site.level;
    }
    return 0;
}
export const waterBody=key=>key>0?entry(key):ocean;
export function drainage(site,arm=''){
    if(!site?.key||site.key>=inlandStart)return null;
    return route(site,true,arm);
}
export function channelLine(key){
    if(key>=inlandStart)return null;
    if(key>=startKey)return route(nationalEntry(key),false)?.points??null;
    const refs=waters[key]?.[9];
    if(!refs)return null;
    const points=[];
    for(let i=0;i<refs.length;i+=3){
        const id=refs[i],tile=waterTile(id%360-180,Math.floor(id/360)-90);
        const line=tile.paths.filter(p=>p.key===key)[refs[i+1]]?.line;
        if(!line)return null;
        for(let j=3*(refs[i+2]+(i?1:0));j<line.length;j+=3)
            points.push({lon:longitude(line[j]),lat:line[j+1],level:line[j+2]});
    }
    return points;
}
export function waterSite(lon,lat,bed,regional=true){
    const p=locateWater(lon,lat,{},bed??heightAt(lon,lat),true,regional);
    if(!p.key||p.bank>0)return null;
    const body=p.key<0?ocean:entry(p.key);
    const region=p.key<0?coastAt(lon,lat):null;
    const hylak=regional&&lakeKind(body)?body.hylak??hydroLakeAt(lon,lat):null;
    return {...body,...p,hylak,name:p.seaName||region?.name||body.name,
        source:body.source??(p.regional?'SMHI SVAR':'Natural Earth'),lon,lat};
}
