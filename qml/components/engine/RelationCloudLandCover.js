// CGLS LC100 2019. North-west cell corners, EPSG:4326. Keep "outside
// the product" distinct from bare ground, an unclassified cell and ocean.
import {atlasBytes} from './RelationCloudAtlasIO.js';
import {compressed} from './RelationCloudForecastAtlas.js';

const nx=355,ny=138,width=362880,height=141120,side=1024,step=1008;
const names={20:'Buskmark',30:'Gräs och örter',40:'Odlad mark',50:'Bebyggelse',
    60:'Gles eller bar mark',70:'Snö och is',80:'Permanent vatten',90:'Örtvåtmark',
    100:'Mossa och lav',200:'Hav'};
const leaves=['','städsegrön barrskog','städsegrön lövskog','barrfällande skog',
    'lövfällande skog','blandskog','skog'];
export const forest=k=>k>=111&&k<=116||k>=121&&k<=126;
export const vegetated=k=>k===20||k===30||k===40||k===90||forest(k);
export function coverName(k){
    if(forest(k))return (k<120?'Tät ':'Öppen ')+leaves[k%10];
    return names[k]??'Ingen klassning';
}
export const coverColour=[];
// Display palette for classes, separate from the material model.
for(const [k,c] of Object.entries({20:0x9ca85a,30:0xa8c669,40:0xdebc65,50:0xb1847c,60:0xc2a878,
    70:0xedfaff,80:0x276eab,90:0x42998a,100:0xafad8f,111:0x13433c,112:0x136034,113:0x356642,
    114:0x50854b,115:0x326c49,116:0x437350,121:0x376d62,122:0x437f4c,123:0x508851,
    124:0x89ae56,125:0x639453,126:0x659563,200:0x104264}))coverColour[+k]=c;
let directory,continental;
function index(){
    return directory??=atlasBytes('Habitat').then(blob=>blob.arrayBuffer()).then(raw=>{
        const d=new DataView(raw);
        if(d.byteLength!==16+8*nx*ny||new TextDecoder().decode(raw.slice(0,8))!=='GGLC1001'||
           d.getUint32(8,true)!==nx||d.getUint32(12,true)!==ny)throw Error('Land cover');
        return d;
    }).catch(err=>{directory=null;throw err;});
}
function overview(){
    return continental??=compressed('Vegetation').then(data=>{
        if(data.length!==width*height/2048)throw Error('Continental cover');
        return data;
    }).catch(err=>{continental=null;throw err;});
}
const cache=new Map();
async function read(id){
    if(cache.has(id)){
        const v=cache.get(id);cache.delete(id);cache.set(id,v);return v;
    }
    const task=index().then(async d=>{
        const x=id%nx,y=Math.floor(id/nx),at=16+8*id;
        const offset=d.getUint32(at,true),size=d.getUint32(at+4,true);
        const w=Math.min(side,width-x*side),h=Math.min(side,height-y*side);
        if(!size)return {w,uniform:offset};
        const data=await compressed('Habitat'+(y>>4),offset,offset+size);
        if(data.length!==w*h)throw Error('Habitat block');
        return {w,data};
    }).catch(err=>{if(cache.get(id)===task)cache.delete(id);throw err;});
    cache.set(id,task);
    if(cache.size>18)cache.delete(cache.keys().next().value);
    return task;
}
const wrap=x=>x-Math.floor(x/width)*width;
function offset(lon,lat){
    if(!Number.isFinite(lon)||!(lat<=80&&lat> -60))return -1;
    const i=wrap(Math.floor((180+lon)*step)),j=Math.min(height-1,Math.floor((80-lat)*step));
    return i+j*width;
}
function nearby(lon,lat,radius){
    const p=offset(lon,lat);
    if(p<0)return [];
    const x=p%width,y=Math.floor(p/width),dy=Math.ceil(radius*step/110000)+1;
    const dx=Math.ceil(dy/Math.cos((Math.abs(lat)+1)*Math.PI/180));
    // Keep the centre even at high latitude. At intermediate ranges,
    // use the overview outside the nearby field, without wrap artefacts.
    const all=new Set(),from=x-Math.min(side-1,dx),end=x+Math.min(side-1,dx);
    for(let i=from;i<=end;){
        const xx=wrap(i),a=xx>>10;
        for(let j= -1;j<=1;j++){
            const b=y+Math.min(side-1,dy)*j;
            if(b>=0&&b<height)all.add(a+nx*(b>>10));
        }
        i+=Math.min(width,(a+1)*side)-xx;
    }
    return [...all].sort((a,b)=>a-b);
}
export function coverWindow(refresh=()=>{}){
    let tiles=new Map(),big,signature='',pending,revision=0,token=0,failed=false;
    function update(lon,lat,radius=0,wide=false){
        const ids=radius<0?[]:nearby(lon,lat,radius);
        const key=(wide?'g':'n')+ids.join(',');
        if(key===signature)return pending;
        const turn=++token;
        signature=key;failed=false;
        pending=Promise.all([Promise.all(ids.map(read)),wide?overview().catch(()=>null):null]).then(([areas,r])=>{
            if(turn!==token)return false;
            tiles=new Map(ids.map((id,i)=>[id,areas[i]]));big=r;
            failed=wide&&!r;revision++;refresh();return true;
        }).catch(()=>{
            if(turn===token){tiles.clear();failed=true;revision++;refresh();}
            return false;
        });
        return pending;
    }
    function sample(lon,lat,detail,coarse=false){
        if(detail){detail.valid=false;detail.coarse=false;detail.tree=null;}
        const p=offset(lon,lat);if(p<0)return 0;
        const x=p%width,y=Math.floor(p/width),entry=!coarse&&tiles.get((x>>10)+nx*(y>>10));
        if(entry){
            const k=entry.data?entry.data[(x&1023)+(y&1023)*entry.w]:entry.uniform;
            if(detail)detail.valid=true;
            return k===255?0:k;
        }
        if(!big)return 0;
        const j=2*((x>>6)+(y>>6)*(width>>6));
        if(detail){detail.valid=true;detail.coarse=true;detail.tree=big[j+1]/255;}
        return big[j];
    }
    function clear(){
        if(!signature)return;
        token++;tiles.clear();big=null;pending=null;signature='';revision++;
    }
    return {get revision(){return revision;},get failed(){return failed;},update,sample,clear};
}
export function localCover(window,u,detail,coarse=false){
    return window?.sample(Math.atan2(u[2],-u[0])*180/Math.PI,
        Math.atan2(u[1],Math.hypot(u[2],u[0]))*180/Math.PI,detail,coarse)??0;
}
