// Overture 2026-12-16.0, ODbL. Atlas and ground flight read the same cropped
// MVT geometry. See tools/world/build_neighbourhoods.py and SURVEY-CREDITS.
import {atlasBytes,checkedAtlas} from './RelationCloudAtlasIO.js';

const PI=Math.PI,rad=PI/180,edge=4096,files=new Map(),layers=['Towns','Streets','CityWater','CityParks'];
export const urbanCredit='© Overture Maps Foundation · © OpenStreetMap contributors · ODbL';
export const heightSources=['','angiven höjd','beräknad från våningsantal','uppskattad efter typ'];
const tileCount=i=>i===3?4096:i===2?8192:16384;
const lonTile=(lon,n)=>n*(lon/360+.5);
export const latTile=(lat,n)=>n*(.5-Math.asinh(Math.tan(lat*rad))/(2*PI));
const limit=(v,min,max)=>Math.min(max,Math.max(min,v));

async function openFile(name){
    if(files.has(name))return files.get(name);
    const job=atlasBytes(name,0,12).then(async header=>{
        const head=new DataView(await header.arrayBuffer());
        if(head.getUint32(0)!==0x47475552||head.getUint32(4)!==0x42303031)throw Error('Stad · format');
        const n=head.getUint32(8,true);
        if(n>20000)throw Error('Stad · antal rutor');
        const view=new DataView(n?await (await atlasBytes(name,12,12+n*12)).arrayBuffer():new ArrayBuffer(0)),table=new Map();
        let pos=12+n*12;
        for(let i=0;i<12*n;i+=12){
            const key=view.getUint32(i,true),offset=view.getUint32(i+4,true),size=view.getUint32(i+8,true);
            if(offset!==pos||table.has(key))throw Error('Stad · offset');
            table.set(key,[pos,pos+=size]);
        }
        const blob=await checkedAtlas(name,pos);
        return {blob,table};
    });
    if(files.size>=8)files.delete(files.keys().next().value);
    files.set(name,job);
    try{return await job;}catch(e){if(files.get(name)===job)files.delete(name);throw e;}
}

// Mapbox Vector Tile 2.1 commands. MoveTo starts another path without
// resetting the delta cursor. Closed interiors are counterclockwise in a
// y-down tile. Preserve their orientation and their associated exterior.
function decode(raw,start,last,create){
    let pos=start,x=0,y=0,left=Infinity,top=Infinity,right=-Infinity,bottom=-Infinity;
    const paths=create?[]:null;
    let path;
    const read=()=>{
        let v=raw[pos++];
        if(v<128)return v;
        v&=127;
        for(let bits=7;bits<=28&&pos<last;bits+=7){
            const b=raw[pos++];v|=(b&127)<<bits;
            if(b<128)return v;
        }
        throw Error('Stad · MVT-tal');
    };
    while(pos<last){
        const tag=read(),cmd=tag&7,n=tag>>>3;
        if(!n)throw Error('Stad · MVT-längd');
        if(cmd===7)continue;
        if((cmd!==1&&cmd!==2)||2*n>last-pos)throw Error('Stad · MVT-kommando');
        for(let i=0;i<n;i++){
            const a=read(),b=read();x+=(a>>>1)^-(a&1);y+=(b>>>1)^-(b&1);
            if(create){
                if(cmd===1)paths.push(path=[]);
                path.push([x,y]);
            }else{
                if(x<left)left=x;if(x>right)right=x;if(y<top)top=y;if(y>bottom)bottom=y;
            }
        }
    }
    return create?paths:[left,top,right,bottom];
}
export function unpackCity(buffer){
    const raw=new Uint8Array(buffer),data=new DataView(buffer);
    let count=0,p=0;
    while(p<raw.length){p+=9+data.getUint32(p+5,true);count++;}
    if(p!==raw.length)throw Error('Stad · saknad geometri');
    const info=new Int32Array(count*5);
    for(let i=0,j=0;i<info.length;i+=5){
        const next=j+9+data.getUint32(j+5,true);
        info[i]=j;
        info.set(decode(raw,j+9,next,false),i+1);
        j=next;
    }
    return {raw,data,info};
}
async function tileData(t){
    const {blob,table}=await openFile(layers[t.layer]+Math.floor(8*t.x/t.n));
    const range=table.get(t.key);
    if(!range)return null;
    const stream=(await blob.slice(...range)).stream().pipeThrough(new DecompressionStream('gzip'));
    return {...t,...unpackCity(await new Response(stream).arrayBuffer())};
}
// The high-resolution surface rings are used for bank position. The
// lower-resolution classification identifies marine areas where possible.
// Union the water features, and use even/odd crossings *within* each feature
// to leave islands and holes dry.
function indexSurface(t){
    const rows=Array.from({length:64},()=>[]);
    const {info,raw,data}=t;
    for(let i=0;i<info.length;i+=5){
        const pos=info[i],tag=raw[pos];
        if(tag!==13&&(tag<33||tag>35))continue;
        const paths=decode(raw,pos+9,pos+9+data.getUint32(pos+5,true),true);
        for(const path of paths){
            for(let k=0,j=path.length-1;k<path.length;j=k++){
                const [x,y]=path[j],[u,v]=path[k];
                if(y===v||Math.max(x,u)<0)continue;
                const end=Math.min(63,Math.floor(Math.max(y,v)/64));
                for(let r=Math.max(0,Math.floor(Math.min(y,v)/64));r<=end;r++)
                    rows[r].push(pos,x,y,v,(u-x)/(v-y));
            }
        }
    }
    t.rows=rows.map(r=>Float64Array.from(r));
}
function waterFeature(active,lon,lat,layer){
    const n=tileCount(layer),x=lonTile(lon,n),y=latTile(lat,n);
    const i=Math.floor(x),j=Math.floor(y),cell=active.get(layer+'/'+(n*j+(i+n)%n));
    if(!cell)return -1;
    if(!cell.rows)indexSurface(cell);
    const px=edge*(x-i),py=edge*(y-j),edges=cell.rows[Math.floor(py/64)];
    let last=-1,inside=false;
    for(let k=0;k<edges.length;k+=5){
        const id=edges[k];
        if(last!==id){
            if(inside)return cell.raw[last];
            last=id;
        }
        const v=edges[k+2];
        if((v>py)!==(edges[k+3]>py)&&px<edges[k+1]+(py-v)*edges[k+4])inside=!inside;
    }
    return inside?cell.raw[last]:0;
}

function windowTiles(lon,lat,radius,R){
    const result=[];
    if(Math.abs(lat)>84||!(radius>0))return result;
    for(let layer=0;layer<layers.length;layer++){
        const n=tileCount(layer),x=lonTile(lon,n),y=latTile(lat,n);
        const m=radius*n/(2*PI*R*Math.cos(lat*rad))+.002;
        for(let i=Math.floor(x-m);i<=x+m;i++)for(let j=Math.floor(y-m);j<=y+m;j++){
            const q=(i+n)%n,key=j*n+q;
            result.push({layer,n,x:q,y:j,key,id:layer+'/'+key,range:(i+.5-x)**2+(j+.5-y)**2});
        }
    }
    return result.sort((a,b)=>a.range-b.range);
}

// Per viewer, share the index, release decoded cells when leaving the area.
// Keep common tiles while panning and discard late replies from older visits.
export function cityWindow(refresh){
    const active=new Map();
    let revision=0,request=0,stamp='',timer=null,missing=false;
    async function read(tiles,ticket){
        const work=tiles.filter(t=>!active.has(t.id));
        for(let i=0;i<work.length&&ticket===request;i+=4){
            const results=await Promise.all(work.slice(i,i+4).map(async t=>{
                try{return [t.id,await tileData(t)];}
                catch{return [t.id,undefined];}
            }));
            if(ticket!==request)return;
            let changed=false;
            for(const [id,value] of results){
                if(value===undefined)missing=true;
                active.set(id,value??null);
                if(value)changed=true;
            }
            if(changed)revision++;
            if(i+4>=work.length)refresh();
        }
    }
    return {
        update(lon,lat,radius,R){
            const tiles=windowTiles(lon,lat,radius,R);
            const list=new Set(tiles.map(t=>t.id)),key=[...list].sort().join(';');
            if(key!==stamp){
                for(const id of active.keys())if(!list.has(id)){if(active.get(id))revision++;active.delete(id);}
                stamp=key;missing=false;
                const ticket=++request;
                clearTimeout(timer);
                if(key)timer=setTimeout(()=>read(tiles,ticket),85);
            }
            return revision;
        },
        // -1 outside, 0 dry, 1 marine, 2 river, 3 inland, 4 unspecified.
        wet(lon,lat){
            if(!active.size||Math.abs(lat)>84)return -1;
            const surface=waterFeature(active,lon,lat,2);
            if(surface===0)return 0;
            const classification=waterFeature(active,lon,lat,3);
            if(classification>0)return classification-32;
            return surface>0?4:classification;
        },
        contains(lon,lat,layer=0){
            const n=tileCount(layer);
            const x=(Math.floor(lonTile(lon,n))+n)%n,y=Math.floor(latTile(lat,n));
            return !!active.get(layer+'/'+(n*y+x));
        },
        get tiles(){return active.values();},
        get missing(){return missing;},
        get pending(){return stamp!==''&&stamp.split(';').length>active.size;},
        close(){clearTimeout(timer);request++;active.clear();stamp='';revision++;}
    };
}

// Liang–Barsky line clipping, shared by both footprint and view bounds.
export function clipEdge(a,b,lo,hi){
    let u=0,v=1;
    for(let i=0;i<2;i++){
        const d=b[i]-a[i];
        if(!d){if(a[i]<lo||a[i]>hi)return;continue;}
        const p=(lo-a[i])/d,q=(hi-a[i])/d;
        u=Math.max(u,Math.min(p,q));v=Math.min(v,Math.max(p,q));
        if(v<=u)return;
    }
    const at=k=>[a[0]+k*(b[0]-a[0]),a[1]+k*(b[1]-a[1])];
    return [u?at(u):a,v<1?at(v):b];
}
export function clipRing(path,lo,hi){
    for(let k=0;k<4&&path.length;k++){
        const i=k>>1,side=k&1,c=side?hi:lo;
        const out=[];
        let a=path[path.length-1],prev=side?a[i]<=c:a[i]>=c;
        for(const b of path){
            const next=side?b[i]<=c:b[i]>=c;
            if(next!==prev){
                const t=(c-a[i])/(b[i]-a[i]);
                if(t>0&&t<1)out.push([a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])]);
            }
            if(next)out.push(b);
            prev=next;a=b;
        }
        path=out;
    }
    return path;
}
export function ringArea(path){
    let sum=0;
    for(let i=0,j=path.length-1;i<path.length;j=i++)sum+=path[j][0]*path[i][1]-path[j][1]*path[i][0];
    return sum*.5;
}
export function localTown(up,radius,east=[1,0]){
    const lat=Math.asin(limit(up[1],-1,1))/rad,lon=Math.atan2(up[2],-up[0])/rad;
    const c=Math.cos(lat*rad),s=Math.sin(lat*rad);
    return {lat,lon,radius,
        // Orthographic tangent projection. Unwrap the dateline and
        // combine latitude differences before multiplying by the radius.
        point(x,y,n){
            const b=Math.atan(Math.sinh(PI*(1-2*y/n))),a=2*PI*(x/n-.5)-lon*rad;
            const dx=radius*Math.cos(b)*Math.sin(a);
            const dz=radius*(Math.sin(lat*rad-b)-s*Math.cos(b)*2*Math.sin(a*.5)**2);
            return [east[0]*dx-east[1]*dz,east[1]*dx+east[0]*dz];
        },
        window(t,reach){
            const mid=lonTile(lon,t.n)-t.x;
            const x=edge*(mid-t.n*Math.round(mid/t.n)),y=edge*(latTile(lat,t.n)-t.y);
            const span=1.02*edge*t.n*reach/(2*PI*c*radius);
            return [x-span,y-span,x+span,y+span];
        }
    };
}
export function visitTown(tiles,frame,half,minSize,poly,stroke){
    const limitArea=half*Math.SQRT2;
    for(const t of tiles){
        if(!t)continue;
        const {raw,data,info}=t,[x0,y0,x1,y1]=frame.window(t,limitArea);
        const scale=2.04*limitArea/(x1-x0);
        const point=([x,y])=>frame.point(t.x+x/edge,t.y+y/edge,t.n);
        for(let i=0;i<info.length;i+=5){
            const j=info[i],l=info[i+1],u=info[i+2],r=info[i+3],b=info[i+4];
            if(l>x1||u>y1||r<x0||b<y0||l>=edge||u>=edge||r<0||b<0)continue;
            const classId=raw[j],kind=t.layer===3?classId:classId&15,top=data.getUint16(j+3,true)/10;
            if(kind>=33&&kind<=35)continue;
            const building=kind<8;
            if(building&&(r-l)*scale<minSize&&(b-u)*scale<minSize&&top<minSize)continue;
            if(kind===11&&minSize>4)continue;
            const paths=decode(raw,j+9,j+9+data.getUint32(j+5,true),true);
            if(!building&&kind!==13&&kind<32){
                for(const path of paths)for(let k=1;k<path.length;k++){
                    const e=clipEdge(path[k-1],path[k],0,edge);
                    if(!e)continue;
                    const ends=clipEdge(point(e[0]),point(e[1]),-half,half);
                    if(ends)stroke(...ends,kind,!!(classId&16));
                }
                continue;
            }
            const base=data.getUint16(j+1,true)/10;
            let rings=[];
            for(const path of paths){
                const outer=ringArea(path)>0;
                if(outer){
                    if(rings.length)poly(rings,kind,base,top);
                    rings=[];
                }else if(!rings.length)continue;
                const cell=l<0||u<0||r>edge||b>edge?clipRing(path,0,edge):path;
                const section=clipRing(cell.map(point),-half,half);
                if(section.length>=3&&Math.abs(ringArea(section))>.002)rings.push(section);
            }
            if(rings.length)poly(rings,kind,base,top);
        }
    }
}
