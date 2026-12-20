// SMHI SVAR 2016:8, in SWEREF 99 TM metres. See SURVEY-CREDITS.md.
// Use one graph for navigation, cross sections, currents and picking.
// A tile holds only visible reaches. Connections under lakes are graph
// edges, never an extra strip of dry ground or a second river surface.
import {features,index,graph,links,pools,vectors,footprint,curves,falls} from './RelationCloudSwedenData.js';
import {oceanBed,chartDepth} from './RelationCloudEarthHeights.js';
import {fromGrid,toGrid} from './RelationCloudSweref.js';

export const startKey=1000000;
const SIDE=10000,bin=32,clamp=x=>Math.max(0,Math.min(1,x));
const streams=new Map(),entries=new Map(),cache=new Map();
const radians=Math.PI/180;
const byName=new Map(),names=new Map();
const inside=(lon,lat)=>lat>=54&&lat<72&&lon>=7&&lon<=27;
const openSea=code=>code===26||code===27;
const cursor={};
function remember(map,key,value,limit){
    if(map.size>=limit)map.delete(map.keys().next().value);
    map.set(key,value);
    return value;
}
function reader(data){
    let pos=0;
    function next(){
        let n=0,s=0,b;
        do{b=data.charCodeAt(pos++);n|=(b&127)<<s;s+=7;}while(b>=128);
        return n;
    }
    function signed(){
        const a=next();
        return (a>>>1)^-(a&1);
    }
    return {get offset(){return pos;},byte:()=>data.charCodeAt(pos++),next,signed};
}
let mask,network;
function covered(x,y){
    x=Math.floor((x-200000)/200);
    y=Math.floor((y-6000000)/200);
    if(x<0||y<0||x>=4000||y>=9000)return false;
    if(!mask){
        const src=reader(atob(footprint)),data=new Uint8Array(4500000);
        for(let i=0;i<data.length;){
            const value=src.byte(),n=src.next();
            if(n<=0||i+n>data.length)throw Error('Ogiltig avrinningsmask');
            data.fill(value,i,i+n);
            i+=n;
        }
        mask=data;
    }
    return !!(mask[y*500+(x>>3)]&(128>>(x&7)));
}
export function localCoverage(lon,lat){
    if(!inside(lon,lat))return false;
    const {x,y}=toGrid(lon,lat,cursor);
    return covered(x,y);
}
function graphData(){
    if(!network){
        const src=atob(graph),b=new Uint8Array(src.length);
        for(let j=0;j<b.length;j++)b[j]=src.charCodeAt(j);
        network=new DataView(b.buffer);
    }
    return network;
}
const stride=24;
const field=(i,p)=>graphData().getUint32(i*stride+p,true);
function level(k,i,s){
    const row=features[k];
    if(pools[i])return features[pools[i]][8];
    if(row[1]==='Göta älv'||row[1]==='Nordre älv'||row[1]==='Göteborgsgrenen'){
        const j=field(i,4),next=j&&field(j,0)===k?field(j,20):0;
        const d=next*s+field(i,20)*(1-s);
        const t=clamp(d/Math.max(1,row[5]*1000));
        if(row[1]!=='Göta älv')return .2*t;
        let h=.2+.13*t;
        for(const [x,drop] of falls)h+=drop*clamp((d-x+100)/200);
        return h;
    }
    const a=network.getFloat32(i*stride+12,true),b=network.getFloat32(i*stride+16,true);
    return a+(b-a)*s;
}
function segment(i){
    const hit=streams.get(i);
    if(hit)return hit;
    const k=field(i,0),next=field(i,4),p=field(i,8);
    const start=Math.floor(p/3)*4,end=(i+1)*stride<network.byteLength?Math.ceil(field(i+1,8)/3)*4:curves.length;
    const raw=atob(curves.slice(start,end)).slice(p%3);
    const src=reader(raw),code=src.byte(),n=src.next(),line=new Float64Array(3*n);
    let x=0,y=0,d=0;
    for(let j=0;j<line.length;j+=3){
        const a=src.signed(),b=src.signed();
        if(j)d+=Math.hypot(a,b);
        line[j]=x+=a;line[j+1]=y+=b;
        line[j+2]=d;
    }
    for(let j=2;j<line.length;j+=3)line[j]=level(k,i,d?line[j]/d:0);
    return remember(streams,i,{k,next,code,line},2048);
}

export function nationalEntry(key){
    const old=entries.get(key);
    if(old)return old;
    const [kind,name,alias,x,y,size,depth,width,grade,ref]=features[key-startKey];
    return remember(entries,key,{key,kind,name:name||(!width?'Sjö':'Vattendrag'),alias,
        ...fromGrid(x,y),size,depth,width,level:width?null:grade,slope:width?grade*.001:0,
        salinity:0,streamNode:width?ref:0,source:'SMHI SVAR'},1024);
}
export function nationalName(key){return features[key-startKey]?.[1]||'';}
export function nationalLevel(key){return features[key-startKey][8];}

// Preserve alternatives at a bifurcation. This traces a cartographic
// route, not a division of discharge or a transit-time measurement.
export function route(site,through=true,arm=''){
    if(!site||site.key<startKey)return null;
    const row=features[site.key-startKey];
    let node=site.streamNode||row[9];
    if(row[0]==='reach'&&!site.streamNode||row[0]==='sea')return null;
    if(!node)return null;
    const seen=new Set(),points=[],names=[],forks=[];
    const first=field(node,0);
    let sea=false,previous=0,selected=false,mouth=null,uncertain=0;
    while(node&&!seen.has(node)){
        const {k,next,code,line}=segment(node);
        if(openSea(code)){
            sea=true;
            if(through){
                if(!mouths.has(node))mouths.set(node,coastalPoint(line));
                const point=mouths.get(node);
                if(point)mouth={...point};
            }
            break;
        }
        if(!through&&k!==first)break;
        seen.add(node);
        if(code===14||code===15)uncertain++;
        const name=features[pools[node]||k][1];
        if(name&&name!==names.at(-1))names.push(name);
        let start=0;
        if(!previous&&site.streamNode&&Number.isInteger(site.streamEdge)&&site.streamEdge>=3){
            start=site.streamEdge;
            const t=site.streamFraction;
            points.push({...fromGrid(line[start-3]*(1-t)+line[start]*t,line[start-2]*(1-t)+line[start+1]*t),
                level:line[start-1]*(1-t)+line[start+2]*t,key:startKey+k,streamNode:node,code});
        }
        for(let j=start;j<line.length;j+=3){
            if(!j&&previous)continue;
            points.push({...fromGrid(line[j],line[j+1]),level:line[j+2],
                key:startKey+(pools[node]||k),streamNode:node,code});
        }
        previous=node;
        node=next;
        if(links[previous]){
            const choices=[node,...links[previous]];
            const branch=choices.map(j=>features[field(j,0)][1]);
            const pick=arm?branch.indexOf(arm):-1;
            if(pick>=0){node=choices[pick];selected=true;}
            forks.push({index:points.length-1,choices:branch,chosen:features[field(node,0)][1]});
        }
    }
    return {points,names,forks,sea,mouth,uncertain,selected,loop:!!node&&seen.has(node),reaches:seen.size};
}

// Sample the first sea arc. At the interface a point can fall in the
// last few metres of a bank. Prefer a marine cell supported by the DTM
// within 500 m along the arc of the first water. Keep the actual outlet
// in the route itself. Cache only the small position, never the path.
const mouths=new Map();
function coastalPoint(line){
    let best=null,score=-Infinity,dist=0,first;
    for(let i=3;i<line.length;i+=3){
        const dx=line[i]-line[i-3],dy=line[i+1]-line[i-2];
        const d=Math.hypot(dx,dy);
        if(!d)continue;
        for(let step=25;step<d+25;step+=100){
            const t=clamp(step/d),along=dist+t*d;
            if(best&&along-first>500)return best;
            const x=line[i-3]+t*dx,y=line[i-2]+t*dy;
            if(atSea(x,y)){
                if(!best)first=along;
                const point=fromGrid(x,y),q=chartDepth(point.lon,point.lat);
                const v=Math.floor(y/SIDE);
                const k=surface(tile(Math.floor(x/SIDE),v).rows[bucket(y,v*SIDE)],x,y);
                const edge=margin(x,y,k,true,{});
                const f=Math.min(1,edge/65)+(q?.weight??0)*.75-(along-first)*.0004;
                if(f>score){best=point;score=f;}
                if(edge>=65&&q?.weight===1)return best;
            }
            if(step>2500)break;
        }
        dist+=d;
    }
    return best;
}
function bucket(y,base){
    return Math.max(0,Math.min(bin-1,Math.floor((y-base)*(bin/SIDE))));
}
const blank={banks:Array(bin).fill([]),rivers:Array(bin).fill([]),rows:Array(bin).fill([]),ids:[]};
let lastId=0,lastTile=blank;
function tile(u,v){
    const id=v*100+u;
    if(id===lastId)return lastTile;
    const entry=index[id];
    if(!entry)return blank;
    lastId=id;
    if(cache.has(id))return lastTile=cache.get(id);
    const [start,n]=entry,read=reader(atob(vectors.slice(start,start+4*Math.ceil(n/3))));
    const ids=[],banks=Array.from({length:bin},()=>[]),rivers=Array.from({length:bin},()=>[]);
    const rows=Array.from({length:bin},()=>[]),x0=u*SIDE,y0=v*SIDE;
    for(let i=read.next();i>0;i--){
        const node=read.next(),{k,line,code}=segment(node);
        const radius=features[k][7]*.5;
        ids.push(node);
        // Code 20/23/24 follows a mapped water surface. The outline
        // prevails over the width prior, including at a narrow island.
        const inReach=code===20||code===23||code===24;
        const margin=inReach?600:radius+150;
        for(let j=3;j<line.length;j+=3){
            const a=line[j-3],b=line[j-2],c=line[j],d=line[j+1];
            if(Math.min(a,c)>x0+SIDE+margin||Math.max(a,c)<x0-margin||
                Math.min(b,d)>y0+SIDE+margin||Math.max(b,d)<y0-margin)continue;
            const hi=bucket(Math.max(b,d)+margin,y0);
            for(let r=bucket(Math.min(b,d)-margin,y0);r<=hi;r++)
                rivers[r].push(a,b,c,d,k,line[j-1],line[j+2],node,inReach?1:0,j);
        }
    }
    while(read.offset<n){
        const k=read.next(),size=read.next();
        let x=x0,y=y0,firstX,firstY;
        for(let j=0;j<=size;j++){
            const a=x,b=y;
            if(j===size){x=firstX;y=firstY;}
            else{x+=read.signed();y+=read.signed();}
            if(j===0){firstX=x;firstY=y;continue;}
            if(x===a&&y===b)continue;
            if(y!==b){
                const hi=bucket(Math.max(b,y),y0);
                for(let r=bucket(Math.min(b,y),y0);r<=hi;r++)rows[r].push(a,b,x,y,k);
            }
            if(x===a&&x%SIDE===0||y===b&&y%SIDE===0)continue;
            const hi=bucket(Math.max(b,y)+600,y0);
            for(let r=bucket(Math.min(b,y)-600,y0);r<=hi;r++)banks[r].push(a,b,x,y,k);
        }
    }
    if(read.offset!==n)throw Error('Fel vid avkodning av vattenytor');
    return lastTile=remember(cache,id,{rows,banks,rivers,ids},96);
}
const crossed=new Set();
function surface(rows,x,y){
    crossed.clear();
    for(let j=0;j<rows.length;j+=5){
        const b=rows[j+1],d=rows[j+3];
        if((b>y)===(d>y)||x>=rows[j]+(rows[j+2]-rows[j])*(y-b)/(d-b))continue;
        const key=rows[j+4];
        if(!crossed.delete(key))crossed.add(key);
    }
    let sea=0,reach=0;
    for(const k of crossed){
        if(features[k][0]==='lake')return k;
        if(features[k][0]==='reach')reach=k;
        else sea=k;
    }
    return reach||sea;
}
function margin(x,y,active,wet,out){
    let best=600**2,key=-1;
    const x1=Math.floor((x+600)/SIDE),y1=Math.floor((y+600)/SIDE);
    for(let u=Math.floor((x-600)/SIDE);u<=x1;u++)
    for(let v=Math.floor((y-600)/SIDE);v<=y1;v++){
        const edges=tile(u,v).banks[bucket(y,v*SIDE)];
        for(let j=0;j<edges.length;j+=5){
            const k=edges[j+4],kind=features[k][0];
            if(wet&&active!==k||!wet&&kind==='reach'&&!features[k][7])continue;
            const ax=x-edges[j],ay=y-edges[j+1],dx=edges[j+2]-edges[j],dy=edges[j+3]-edges[j+1];
            const t=clamp((ax*dx+ay*dy)/(dx*dx+dy*dy));
            const d=(ax-t*dx)**2+(ay-t*dy)**2;
            if(d>=best)continue;
            // Do not turn the boundary between two coastal districts
            // of the same sea into a dry bank.
            if(wet&&kind==='sea'){
                const l=Math.hypot(dx,dy),mx=edges[j]+t*dx,my=edges[j+1]+t*dy;
                if(inWater(mx-dy/l*3,my+dx/l*3)&&inWater(mx+dy/l*3,my-dx/l*3))continue;
            }
            best=d;key=kind==='sea'?0:startKey+k;
        }
    }
    out.shore=key;out.distance=Math.sqrt(best);
    return out.distance;
}
function inWater(x,y){
    const v=Math.floor(y/SIDE);
    return surface(tile(Math.floor(x/SIDE),v).rows[bucket(y,v*SIDE)],x,y)!==0;
}
function atSea(x,y){
    const v=Math.floor(y/SIDE);
    return features[surface(tile(Math.floor(x/SIDE),v).rows[bucket(y,v*SIDE)],x,y)]?.[0]==='sea';
}
function streamAxis(q,x,y,lon,lat,reach,out){
    let best=Infinity,key=0;
    for(let j=0;j<q.length;j+=10){
        const k=q[j+4],radius=.5*features[k][7];
        if(!reach&&q[j+8])continue;
        const ax=x-q[j],ay=y-q[j+1],dx=q[j+2]-q[j],dy=q[j+3]-q[j+1],l2=dx*dx+dy*dy;
        const t=clamp((ax*dx+ay*dy)/l2);
        const r2=(ax-t*dx)**2+(ay-t*dy)**2;
        if(r2>(reach?600**2:(radius+150)**2))continue;
        const r=Math.sqrt(r2),bank=r-radius,dist=reach?r+(q[j+8]?0:200):bank;
        if(dist>=best)continue;
        best=dist;key=k;
        const l=Math.sqrt(l2);
        out.east=dx/l;out.north=dy/l;
        out.offset=(dx*ay-dy*ax)/l;
        out.bank=reach?-Math.max(.001,out.distance):bank;
        out.level=q[j+5]+t*(q[j+6]-q[j+5]);
        out.localSlope=(q[j+5]-q[j+6])/l;
        out.streamNode=q[j+7];out.streamEdge=q[j+9];out.streamFraction=t;
        const f=reach?clamp(out.distance/Math.max(1,radius)):1-r/radius;
        out.depth=features[k][6]*Math.max(0,1-(1-f)**4);
    }
    if(key){
        // Grid convergence at the point, first order.
        const theta=Math.atan(Math.tan((lon-15)*radians)*Math.sin(lat*radians));
        const c=Math.cos(theta),s=Math.sin(theta),{east,north}=out;
        out.east=c*east+s*north;out.north=c*north-s*east;
        out.key=startKey+key;
    }
    return key;
}
export function localSample(lon,lat,out,bed,near){
    if(!inside(lon,lat))return false;
    const {x,y}=toGrid(lon,lat,cursor);
    if(x<100000||x>=1000000||y<6000000||y>=7800000)return false;
    const u=Math.floor(x/SIDE),v=Math.floor(y/SIDE);
    const cell=tile(u,v),row=bucket(y,v*SIDE);
    const key=surface(cell.rows[row],x,y);
    if(!key&&!covered(x,y))return false;
    out.regional=true;
    const body=features[key];
    const kind=body?.[0];
    const d=near?margin(x,y,key,!!key,out):600;
    if(kind==='lake'){
        out.key=key+startKey;out.level=body[8];
        const f=clamp(d/Math.min(600,35+body[6]*10));
        out.depth=Math.max(.005,body[6]*f*(2-f));
    }else if(kind==='sea'){
        out.key=-1;out.level=0;out.seaName=body[1];
        out.depth=oceanBed(lon,lat,bed,d,out);
    }else if(!streamAxis(cell.rivers[row],x,y,lon,lat,kind==='reach',out)){
        // A wide bay may have no centreline in range. Keep it wet,
        // with no extrapolation of a distant flow direction.
        if(kind==='reach'){
            out.key=key+startKey;out.level=body[8];
            out.depth=Math.max(.005,body[6]*clamp(d/Math.max(1,body[7]*.5)));
        }else{out.key=0;out.level=out.depth=0;}
    }
    return true;
}

function landing(key){
    const row=features[key-startKey];
    const site=nationalEntry(key);
    const matches=({lon,lat})=>{
        const out={distance:600};
        return localSample(lon,lat,out,-1,false)&&out.key===key&&!(out.bank>0);
    };
    if(matches(site))return site;
    if(row[7]){
        const visited=new Set(),candidates=[];
        let i=row[9];
        while(i&&!visited.has(i)&&field(i,0)===key-startKey){
            visited.add(i);
            const {line,code,next}=segment(i);
            if(code<=13||code===20||code===23||code===24||code===30||code===31){
                for(let j=3;j<line.length;j+=3){
                    const x=(line[j]+line[j-3])*.5,y=(line[j+1]+line[j-2])*.5;
                    const d=(x-row[3])**2+(y-row[4])**2;
                    candidates.push({x,y,d});
                }
            }
            i=next;
        }
        for(const {x,y} of candidates.sort((a,b)=>a.d-b.d)){
            const at=fromGrid(x,y);
            if(matches(at))return {...site,...at};
        }
    }else{
        // Degenerate centroid after metre rounding on a narrow island.
        for(let j=1;j<=96;j++){
            const t=j*2.39996323,r=1+j*j*.015;
            const at=fromGrid(row[3]+Math.sin(t)*r,row[4]+Math.cos(t)*r);
            if(matches(at))return {...site,...at};
        }
    }
    return null;
}
export function lookup(name,fold){
    if(!names.size)for(let k=1;k<features.length;k++){
        const [type,title,,,,size]=features[k];
        if(!title||!size||type==='reach')continue;
        const id=fold(title);
        if(!names.has(id))names.set(id,[]);
        names.get(id).push(k);
    }
    if(!names.has(name))return null;
    if(!byName.has(name)){
        const choices=names.get(name).sort((a,b)=>features[b][5]-features[a][5]);
        let result=null;
        for(const k of choices){
            if(features[k][0]==='sea'){
                const lake=nationalEntry(startKey+k);
                const out={};
                if(localSample(lake.lon,lake.lat,out,-1,false)&&out.seaName===lake.name)
                    result={...lake,key:-1,kind:'ocean',depth:200,level:0,salinity:35};
            }else result=landing(startKey+k);
            if(result)break;
        }
        byName.set(name,result);
    }
    const result=byName.get(name);
    return result&&{...result};
}
export function localLines(viewport,draw){
    const {lon,lat,deltaX,deltaY,spacing}=viewport;
    const west=Math.max(7,lon-deltaX/2),east=Math.min(27,lon+deltaX/2);
    const south=Math.max(54,lat-deltaY/2),north=Math.min(72,lat+deltaY/2);
    if(west>east||south>north||spacing>650)return;
    const corners=[west,east,.5*(west+east)].flatMap(x=>[south,north].map(y=>toGrid(x,y)));
    const lo=axis=>Math.floor(Math.min(...corners.map(p=>p[axis]))/SIDE);
    const hi=axis=>Math.floor(Math.max(...corners.map(p=>p[axis]))/SIDE);
    const seen=new Set(),yMax=hi('y'),xMax=hi('x');
    for(let v=lo('y');v<=yMax;v++)for(let u=lo('x');u<=xMax;u++){
        for(const i of tile(u,v).ids){
            if(seen.has(i))continue;
            seen.add(i);
            const {k,line,code}=segment(i);
            const [kind,name,,,,,,width]=features[k];
            if(width<spacing*.09||line.length<6)continue;
            // Do not paint the estimated width across islands within
            // an already resolved mapped water surface.
            const marked=code===20||code===23||code===24;
            const trace=[];
            for(let j=0;j<line.length;j+=3)trace.push(fromGrid(line[j],line[j+1]));
            draw(trace,kind,name,width,marked);
        }
    }
}
