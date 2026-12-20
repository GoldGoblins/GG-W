// File-backed global hydrography. In-memory blocks contain the original
// geographic vertices at 10^-5 degrees, independent of the screen resolution.
import {atlasBytes,checkedAtlas} from './RelationCloudAtlasIO.js';
import {longitude,metresPerDegree} from './RelationCloudGeodesy.js';
import {toGrid,fromGrid} from './RelationCloudSweref.js';
import {heightAt} from './RelationCloudEarthHeights.js';
import {prepareLakeTemperature} from './RelationCloudLakeTemperature.js';

export const inlandStart=2000000;
const FIN=3500000,obs=4000000,RIV=8000000;
export const reachStart=RIV;
const rad=Math.PI/180,unit=1e5;
const fold=s=>(s||'').trim().normalize('NFD').replace(/\p{M}/gu,'').toLowerCase();
const data=new Map(),opening=new Map(),active=new Map(),names=new Map();
const country=new Map(),titles=new Map();
const qnum=x=>x.toLocaleString('sv-SE',{maximumFractionDigits:2});
let reader=atlasBytes,available=false,revision=0;
export const hydroRevision=()=>revision;
export function useInlandFiles(fn){
    if(opening.size||data.size)throw Error('Hydrography already open');
    reader=fn;
}
function countryNames(){
    if(country.size)return;
    const en=new Intl.DisplayNames('en',{type:'region',fallback:'none'});
    const sv=new Intl.DisplayNames('sv',{type:'region',fallback:'none'});
    for(let i=0;i<676;i++){
        const a=String.fromCharCode(65+Math.floor(i/26),65+i%26),h=en.of(a),s=sv.of(a);
        if(h&&s){
            // DisplayNames also resolves historic aliases, e.g. UK/GB,
            // SU/RU and FX/FR. Canonicalise before indexing any names.
            const code=new Intl.Locale('und-'+a).region;
            for(const l of [h,s,a])country.set(fold(l),code);
            titles.set(code,s);
        }
    }
    const aliases={
        US:['United States of America','USA','Förenta staterna'],GB:['Storbritannien','England','UK'],
        NL:['Holland'],CD:['Democratic Republic of the Congo'],CG:['Republic of Congo'],
        BS:['The Bahamas'],TZ:['United Republic of Tanzania'],RS:['Republic of Serbia'],MK:['Macedonia'],
        CI:['Ivory Coast'],CZ:['Czech Republic'],BA:['Bosnia and Herzegovina'],SZ:['Swaziland'],
        CV:['Cape Verde'],FM:['Federated States of Micronesia'],TL:['East Timor'],GN:['Guinea'],
        GW:['Guinea Bissau'],AG:['Antigua and Barbuda'],KN:['Saint Kitts and Nevis'],
        TT:['Trinidad and Tobago'],MM:['Myanmar'],TR:['Turkey'],NZ:['Nya Zeeland','Nyazeeland'],
        VG:['British Virgin Islands'],NCY:['Northern Cyprus','Nordcypern']
    };
    for(const [code,list] of Object.entries(aliases))for(const l of list)country.set(fold(l),code);
    titles.set('NCY','Nordcypern');
}
function iso(input){
    countryNames();
    return country.get(fold(input))||input;
}
function label(code){return titles.get(code)??code;}
function indexNames(meta){
    const base=meta.format==='Finland'?FIN:inlandStart;
    meta.nations=meta.countries.map(iso);
    meta.byID=new Map();
    for(const [raw,id,n,size,x,y,block] of meta.names){
        const name=raw.replace(/\x92/g,'’');
        const record={key:base+id,name,country:meta.nations[n],lon:x/unit,lat:y/unit,size:size/100,block};
        const word=fold(name);
        meta.byID.set(id,name);
        for(const str of new Set([word,word.replace(/^(lake|lac|lago) /,'').replace(/ (lake|reservoir)$/,'')])){
            if(!names.has(str))names.set(str,[]);
            names.get(str).push(record);
        }
    }
    delete meta.names;
}
async function inflate(blob,limit){
    const stream=blob.stream().pipeThrough(new DecompressionStream('gzip'));
    const bytes=await new Response(stream).arrayBuffer();
    if(bytes.byteLength>limit)throw Error('Hydrography block size');
    return bytes;
}
async function directory(format){
    const source=reader===atlasBytes?null:await reader(format);
    if(reader!==atlasBytes&&(!(source instanceof Blob)||source.size<12))throw Error('Local atlas missing');
    const header=source?source.slice(0,12):await atlasBytes(format,0,12);
    const head=new DataView(await header.arrayBuffer());
    const size=head.getUint32(4,true),start=size+12,total=start+head.getUint32(8,true);
    if(head.getUint32(0)!==0x47474831||size>40e6||!size||source&&source.size!==total)
        throw Error('Hydrography header');
    const raw=source??await checkedAtlas(format,total);
    const meta=JSON.parse(new TextDecoder().decode(await inflate(await raw.slice(12,start),100e6)));
    if(meta.format!==format||!(meta.tile>0&&meta.count>0))throw Error('Wrong water layer');
    if(meta.names)indexNames(meta);
    const layer={raw,meta,start,cache:new Map(),pending:new Map(),bytes:0};
    data.set(format,layer);
    return layer;
}
export async function hydroLayer(format){
    if(data.has(format))return data.get(format);
    if(!opening.has(format)){
        const promise=directory(format).finally(()=>opening.delete(format));
        opening.set(format,promise);
    }
    return opening.get(format);
}

function tileID(x,y,d){
    const width=360/d;
    return ((x%width)+width)%width+width*Math.min(180/d-1,Math.max(0,y));
}
function blocks(meta,lon,lat,dx,dy){
    const d=meta.tile,r=new Set();
    if(!Number.isFinite(lon+lat+dx+dy)||dx<0||dy<0||Math.abs(lat)>90)return r;
    const x=(longitude(lon)+180)/d,y=(lat+90)/d;
    for(let u=Math.floor(x-dx/d);u<=Math.floor(x+dx/d);u++){
        for(let v=Math.floor(y-dy/d);v<=Math.floor(y+dy/d);v++){
            const seq=meta.coverage[tileID(u,v,d)];
            if(seq)for(const id of seq)r.add(id);
        }
    }
    return r;
}
// GRWL 1.01 is distributed as projected 30 m GeoTIFFs. Preserve the
// individual UTM grids and all four classifications, including canals.
// A zero denotes land OR water outside the connected river network.
function rasterBlock(frame,buffer){
    const [,left,top,width,height]=frame,at=(height+1)*4;
    if(!Number.isInteger(width)||!Number.isInteger(height)||width<1||height<1||
       at>buffer.byteLength||(buffer.byteLength-at)%5)throw Error('GRWL grid');
    const rows=new Uint32Array(buffer,0,height+1),n=rows[height];
    if(at+5*n!==buffer.byteLength||rows[0]!==0)throw Error('GRWL row count');
    const start=new Uint16Array(buffer,at,n),span=new Uint16Array(buffer,at+2*n,n);
    const category=new Uint8Array(buffer,at+4*n,n);
    return {raster:true,frame,rows,start,span,category,left,top,width,height};
}
function runAt(b,x,row){
    let lo=b.rows[row],hi=b.rows[row+1];
    while(lo<hi){
        const mid=(lo+hi)>>>1;
        if(b.start[mid]+b.span[mid]<=x)lo=mid+1;
        else hi=mid;
    }
    return lo;
}
const gridScratch={};
function rasterAt(lon,lat,out,tiles){
    if(out)out.tile=null;
    const meta=data.get('Landsat')?.meta;
    if(!meta||!Number.isFinite(lon+lat)||Math.abs(lat)>90)return 0;
    const ids=meta.coverage[tileID(Math.floor(lon+180),Math.floor(lat+90),1)];
    if(!ids)return 0;
    let code=0;
    // At seams a populated pixel in either overlapping tile wins over
    // unclassified background. The order of the file index is stable.
    for(const id of ids){
        const b=tiles.get('Landsat'+id);
        if(!b)continue;
        const meridian=b.frame[0];
        const point=toGrid(meridian+longitude(lon-meridian),lat,gridScratch,meridian);
        const x=(point.x-b.left)/30,y=(b.top-point.y)/30;
        if(!(x>=0&&y>=0&&x<b.width&&y<b.height))continue;
        const row=Math.floor(y),i=runAt(b,x,row);
        code=i<b.rows[row+1]&&b.start[i]<=x?b.category[i]:0;
        if(out){out.tile=b;out.x=x;out.y=y;out.row=row;out.run=i;}
        if(code)return code;
    }
    return code;
}
const flowing=c=>c===255||c===126;
// Find the closest connected river cell from a dry network reference.
// The reference and the pixel sample stay separate, including across UTM
// zone boundaries. Search row runs instead of scanning a disc of pixels.
export function riverPixel(lon,lat,radius=750){
    if(!available||!Number.isFinite(lon+lat+radius)||Math.abs(lat)>90||!(radius>0))return null;
    const {dx,dy}=metresPerDegree(lat,scaleAt);
    let best=radius*radius,pos=null;
    for(const b of active.values())if(b.raster){
        const m=b.frame[0];
        if(Math.abs(longitude(lon-m))>10)continue;
        const u=toGrid(m+longitude(lon-m),lat,gridScratch,m);
        const x=(u.x-b.left)/30,y=(b.top-u.y)/30,n=radius/30+1;
        if(x< -n||y< -n||x>b.width+n||y>b.height+n)continue;
        for(let j=Math.max(0,Math.floor(y-n));j<=Math.min(b.height-1,y+n);j++){
            const by=(j+.5-y)*30;
            if(by*by>best)continue;
            for(let i=runAt(b,x-n,j);i<b.rows[j+1]&&b.start[i]<=x+n;i++){
                if(!flowing(b.category[i]))continue;
                const a=b.start[i],c=Math.max(a,Math.min(a+b.span[i]-1,Math.floor(x)))+.5;
                const distance=(c-x)**2*900+by*by;
                if(distance>=best)continue;
                const p=fromGrid(b.left+c*30,b.top-(j+.5)*30,m);
                const length=Math.hypot(longitude(p.lon-lon)*dx,(p.lat-lat)*dy);
                if(length>radius)continue;
                best=distance;
                pos={lon:longitude(p.lon),lat:p.lat,distance:length,code:b.category[i]};
            }
        }
    }
    return pos;
}
// Signed distance to a bank on the native 30 m grid. Cells flagged
// river and delta are connected. A tile border is not a coastline.
function rasterBank(loc,inside,limit){
    const {tile:b,x,y,row}=loc;
    let best=limit/30;
    for(let d=0;d<=best+1;d++){
        for(let side=d?-1:1;side<=1;side+=2){
            const r=row+d*side;
            if(r<0||r>=b.height)continue;
            const dy=Math.max(0,r-y,y-r-1);
            if(dy>=best)continue;
            let dx=best,i=r===row?loc.run:runAt(b,x,r);
            const first=b.rows[r],end=b.rows[r+1];
            if(inside){
                if(i===end||b.start[i]>x||!flowing(b.category[i]))dx=0;
                else{
                    let a=b.start[i],c=a+b.span[i];
                    for(let j=i-1;j>=first&&b.start[j]+b.span[j]===a&&flowing(b.category[j]);j--)a=b.start[j];
                    for(let j=i+1;j<end&&b.start[j]===c&&flowing(b.category[j]);j++)c+=b.span[j];
                    if(a>0)dx=Math.min(dx,x-a);
                    if(c<b.width)dx=Math.min(dx,c-x);
                }
            }else{
                for(let j=i-1;j>=first&&x-b.start[j]-b.span[j]<dx;j--)
                    if(flowing(b.category[j])){dx=x-b.start[j]-b.span[j];break;}
                for(;i<end&&b.start[i]-x<dx;i++)
                    if(flowing(b.category[i])){dx=b.start[i]-x;break;}
            }
            if(dx<best)best=Math.min(best,Math.sqrt(dx*dx+dy*dy));
        }
    }
    return (inside?-1:1)*30*best;
}

export function landsatClass(lon,lat){
    return rasterAt(lon,lat,null,active);
}
const categories={255:'flod',180:'sjö eller magasin',126:'tidvatten eller delta',86:'kanal'};
export function landsatLabel(lon,lat){
    const loc={},code=rasterAt(lon,lat,loc,active);
    const label='GRWL · Landsat 30 m · ';
    if(!loc.tile)return label+'kartblad saknas här.';
    if(!code)return label+'ingen klassad förbindelse till flodnätet.';
    return label+categories[code];
}

export async function inlandBlock(layer,id){
    const {meta,cache,pending,start,raw}=layer;
    if(cache.has(id)){
        const entry=cache.get(id);cache.delete(id);cache.set(id,entry);return entry;
    }
    if(!pending.has(id)){
        pending.set(id,(async()=>{
            const [off,size,n]=meta.blocks[id];
            if(!(off>=0&&size>0&&off+start+size<=raw.size&&n>0&&n<=128e6))throw Error('Water tile bounds');
            const buffer=await inflate(await raw.slice(start+off,start+off+size),n);
            if(buffer.byteLength!==n)throw Error('Incomplete water tile');
            const block=meta.format==='Landsat'?rasterBlock(meta.frames[id],buffer):
                meta.format==='Rivers'&&id<0?
                {lookup:new DataView(buffer)}:decodeBlock(meta,buffer);
            block.bytes=n+(block.entries?.size??0)*240;
            layer.bytes+=block.bytes;
            cache.set(id,block);
            while(cache.size>1&&(cache.size>48||layer.bytes>36e6)){
                const key=cache.keys().next().value;
                layer.bytes-=cache.get(key).bytes;
                cache.delete(key);
            }
            return block;
        })().finally(()=>pending.delete(id)));
    }
    return pending.get(id);
}
export function lookupLake(query){
    const [head,nation]=query.split(',',2);
    const word=fold(head).replace(/^(sjo|lake|lac|lago) /,'').replace(/ (lake|reservoir)$/,'');
    const list=names.get(word);
    if(!list)return null;
    const filter=nation?iso(nation):null;
    let item=null;
    for(const r of list){
        if(!filter||r.country===filter){
            if(!item||r.size>item.size)item=r;
        }
    }
    return item;
}

const regionNames={'Africa':'Afrika','Asia':'Asien','Europe':'Europa','North America':'Nordamerika',
    'South America':'Sydamerika','Oceania':'Oceanien'};
function satelliteCount(layer,min=3){
    if(!layer)return 'GLAKES saknas i den lokala atlasen.';
    if(!(min>=3&&min<=5e7))return 'GLAKES · välj en gräns från 3 ha.';
    const {inventory,continents}=layer.meta;
    let total=0;
    const report=inventory.map((rows,i)=>{
        let count=0;
        for(const [area,n] of rows)if(area>=min)count+=n;
        total+=count;
        return (regionNames[continents[i]]??continents[i])+' · '+qnum(count)+' st';
    });
    return ['GLAKES · största observerade utbredning 1984–2019 · ≥ '+qnum(min)+' ha',
        'Hela registret · '+qnum(total)+' st',...report,
        'Hela hektar i arealklasserna. Gränser från olika datum kan sammanfalla.',
        'Välj Satellitsjöar i @karta. Överlapp med andra register räknas inte som ytterligare vatten.'].join('\n');
}
function observedBody(ref){
    const {key,meta,view,header:h}=ref;
    const flags=view.getUint8(h+18),region=meta.continents[view.getUint16(h+16,true)];
    return ref.body={key,source:'GLAKES',lon:view.getInt32(h+4,true)/unit,lat:view.getInt32(h+8,true)/unit,
        region:regionNames[region]??region,area:view.getFloat32(h+12,true),weighted:view.getFloat32(h+20,true),
        glacier:!!(flags&1),permafrost:!!(flags&2),inlandBasin:!!(flags&4),reservoir:!!(flags&8)};
}
export function observationsAt(lon,lat,selection=active){
    const matches=[];
    const x=Math.round(longitude(lon)*1e10)/1e5,y=Math.round(lat*1e10)/1e5;
    const bin=grid(Math.floor(x/5000),Math.floor(y/5000));
    for(const block of selection.values())if(block.historic){
        for(const list of [block.cells.get(bin),block.wide]){
            if(list)for(const item of list)if(inside(item,x,y,false,scaleAt))matches.push(inlandBody(item));
        }
    }
    return matches;
}
export function observedLabel(p){
    if(!p)return 'Ingen träff i den inlästa delen av GLAKES. Mindre vatten kan saknas.';
    const options=[p.glacier?'glaciär':'',p.permafrost?'permafrost':'',p.inlandBasin?'slutet bäcken':'',p.reservoir?'magasin':''];
    return ['GLAKES 1984–2019 · '+p.region,...options.filter(Boolean),
        'maximal utbredning '+qnum(p.area)+' km²','frekvensviktad yta '+qnum(p.weighted)+' km²'+(p.weighted>p.area+.001?' (över maximal yta i källan)':'')].join(' · ');
}

export function lakeInventory(text=''){
    const args=fold(text).replace(/\s*(?:hektar|ha)$/,'').trim();
    const [query,cut]=[args.replace(/(?:^|\s+)\d+(?:[.,]\d+)?$/,'').trim(),/(?:^|\s+)(\d+(?:[.,]\d+)?)$/.exec(args)];
    if(/^(?:satellit|glakes)(?: |$)/.test(query))return satelliteCount(data.get('Observed'),cut?Number(cut[1].replace(',','.')):3);
    const fin=/^ranta10(?: |$)/.test(query),format=fin?'Finland':'Lakes';
    const layer=data.get(format);
    if(!layer)return 'Det lokala sjöregistret kunde inte öppnas.';
    const {inventory,nations}=layer.meta;
    const area=cut?Number(cut[1].replace(',','.')):fin?1:10;
    const min=fin?0:10;
    const source=fin?'Syke Ranta10':'HydroLAKES v1.0';
    if(!(area>=min&&area<=5e7))return source+' · välj en gräns från '+min+' ha. Mindre vatten kan saknas.';
    const results=[];
    function tally(title,i){
        let n=0,ha=0;
        for(const [k,m] of inventory[i])if(k>=(fin?Math.ceil(area*100-1e-8):area)){
            n+=m;
            ha+=k*m;
        }
        results.push({title,n,area:ha/(fin?10000:100)});
    }
    const all=!query||query==='hela'||query==='varlden'||query==='jorden'||query==='globalt';
    if(all||fin)nations.forEach((code,i)=>tally(label(code),i));
    else for(const str of query.split(/\s*(?:,|\boch\b|\bmot\b)\s*/)){
        const code=iso(str),k=nations.indexOf(code);
        if(k<0){
            results.push({title:label(code),absent:true});
        }else tally(label(code),k);
    }
    const list=all?results.sort((a,b)=>b.n-a.n):results;
    if(all){
        list.unshift({title:'Hela registret',n:results.reduce((a,b)=>a+b.n,0),area:results.reduce((a,b)=>a+b.area,0)});
    }
    return [source+' · sjöar och magasin ≥ '+qnum(area)+' ha',
        ...list.map(p=>p.title+' · '+(p.absent?'saknar egen redovisning':qnum(p.n)+' st · '+(fin?'≈ ':'')+qnum(p.area)+' km²')),
        fin?'Finländskt strandlinjeunderlag. Ytor summeras nedåt i steg om 0,01 ha.':
        'Gränssjöar räknas vid utloppet. Länder och namn enligt källan. Antarktis ingår inte.',
        'Samma sjö kan finnas i flera register. Registren summeras inte.',
        '@sjöar Sverige, Finland 10 ha · @sjöar Ranta10 1 ha · @sjöar satellit · @underis Vostok'].join('\n');
}

// Spatial lookup uses raw integer coordinates, including islands. Large
// rings get a second latitude index to avoid walking an entire coastline
// for every sample of the terrain and shallow-water meshes.
const grid=(x,y)=>(y+1800)*7201+(x+3600);
function cursor(buffer){
    const bytes=new Uint8Array(buffer);
    let at=0;
    function number(){
        let n=0,s=1;
        for(let i=0;i<5;i++){
            const b=bytes[at++];
            if(b<128)return n+b*s;
            n+=(b&127)*s;s*=128;
        }
        throw Error('Bad water geometry');
    }
    const signed=()=>{const v=number();return v&1?-(v+1)/2:v/2;};
    return {get offset(){return at;},seek(n){at=n;},number,signed};
}
function decodeBlock(meta,buffer){
    const c=cursor(buffer),view=new DataView(buffer);
    const entries=new Map(),cells=new Map(),wide=[];
    const reach=meta.format==='Rivers',historic=meta.format==='Observed',widths=meta.format==='Widths';
    const base=widths?0:reach?RIV:historic?obs:meta.format==='Finland'?FIN:inlandStart;
    while(c.offset<buffer.byteLength){
        const header=c.offset,id=view.getUint32(header,true),key=widths?header:base+id;
        c.seek(header+(reach?42:historic?28:widths?32:48));
        const length=c.number(),offset=c.offset,end=offset+length;
        if(!length||end>buffer.byteLength||entries.has(key))throw Error('Lake block');
        const parts=c.number();
        let west=Infinity,south=Infinity,east=-Infinity,north=-Infinity;
        for(let k=0;k<parts;k++){
            const count=c.number();
            let x=0,y=0;
            for(let i=0;i<count;i++){
                x+=c.signed();y+=c.signed();
                if(x<west)west=x;
                if(x>east)east=x;
                if(y<south)south=y;
                if(y>north)north=y;
            }
        }
        if(c.offset!==end||west>east||south>north)throw Error('Bad shoreline');
        const ref={key,id,meta,view,header,offset,west,south,east,north};
        entries.set(key,ref);
        // Extend the spatial index by half a channel plus the bed transition.
        let dx=0,dy=0;
        if(reach){
            const w=streamWidth(view.getFloat32(header+28,true));
            dy=reachLimit(w)/1.1;
            dx=dy/Math.max(.001,Math.cos(Math.max(Math.abs(south),Math.abs(north))*rad/unit));
        }
        if(widths){
            dy=(500+view.getFloat32(header+16,true)*.5)/1.1;
            dx=dy/Math.max(.001,Math.cos(Math.max(Math.abs(south),Math.abs(north))*rad/unit));
        }
        const a=Math.floor((west-dx)/5000),b=Math.floor((east+dx)/5000);
        const d=Math.floor((south-dy)/5000),e=Math.floor((north+dy)/5000);
        if((b-a+1)*(e-d+1)>2000){wide.push(ref);continue;}
        for(let j=d;j<=e;j++)for(let i=a;i<=b;i++){
            const index=grid(i,j);
            let bin=cells.get(index);
            if(!bin)cells.set(index,bin=[]);
            bin.push(ref);
        }
    }
    return {entries,cells,wide,reach,historic,widths,format:meta.format};
}

function lines(ref){
    const c=cursor(ref.view.buffer);c.seek(ref.offset);
    const count=c.number();
    const out=[],open=ref.meta.format==='Rivers'||ref.meta.format==='Widths';
    let size=0;
    for(let i=0;i<count;i++){
        const n=c.number(),ring=new Int32Array(n*2+(open?0:2));
        let x=0,y=0;
        for(let j=0;j<n*2;j+=2){
            ring[j]=x+=c.signed();ring[j+1]=y+=c.signed();
        }
        if(!open){ring[n*2]=ring[0];ring[n*2+1]=ring[1];}
        out.push(ring);
        size+=n;
    }
    ref.lines=out;
    if(open||size<200)return out;
    // Store offsets into a single buffer. Each adjacent band includes a
    // 620 m margin for the real shoreline distance, not just winding.
    const all=new Int32Array(4*size),rows=new Map();
    let at=0;
    for(const points of out)for(let i=0;i<points.length-2;i+=2){
        const a=points[i+1],b=points[i+3];
        const from=Math.floor((Math.min(a,b)-580)/2000),to=Math.floor((Math.max(a,b)+580)/2000);
        for(let j=from;j<=to;j++){
            let row=rows.get(j);
            if(!row)rows.set(j,row=[]);
            row.push(at);
        }
        all[at++]=points[i];all[at++]=a;all[at++]=points[i+2];all[at++]=b;
    }
    ref.segments=all;ref.rows=rows;
    return out;
}
const scaleAt={};
function inside(ref,x,y,near,answer){
    if(x<ref.west||x>ref.east||y<ref.south||y>ref.north)return false;
    const rings=ref.lines??lines(ref);
    const row=ref.rows?.get(Math.floor(y/2000));
    const {dx,dy}=metresPerDegree(y/unit,scaleAt);
    const sx=dx/unit,sy=dy/unit;
    let wet=false,best=360000;
    const edges=(points,indices)=>{
        const n=indices?indices.length:points.length-2;
        for(let i=0;i<n;i+=indices?1:2){
            const k=indices?indices[i]:i;
            const y0=points[k+1],y1=points[k+3];
            const x0=points[k],x1=points[k+2];
            if((y0>y)!==(y1>y)&&x<x0+(x1-x0)*(y-y0)/(y1-y0))wet=!wet;
            if(!near)continue;
            const u=(x-x0)*sx,v=(y-y0)*sy;
            const a=(x1-x0)*sx,b=(y1-y0)*sy;
            const t=Math.max(0,Math.min(1,(a*u+b*v)/(a*a+b*b||1)));
            const d=(u-t*a)**2+(v-t*b)**2;
            if(d<best)best=d;
        }
    };
    if(row)edges(ref.segments,row);
    else if(!ref.rows)for(const ring of rings)edges(ring);
    if(wet)answer.distance=Math.sqrt(best);
    return wet;
}
export function inlandBody(ref){
    if(typeof ref==='number')ref=entryAt(ref);
    if(!ref)return null;
    if(ref.meta.format==='Rivers')return ref.hydroVersion===revision?ref.body:reachBody(ref);
    if(ref.body)return ref.body;
    if(ref.meta.format==='Observed')return observedBody(ref);
    const {key,id,meta,view,header:h}=ref;
    const x=view.getInt32(h+4,true)/unit,y=view.getInt32(h+8,true)/unit;
    const isFin=meta.format==='Finland';
    const size=isFin?view.getFloat32(h+12,true):view.getUint32(h+12,true)*.01;
    const countryCode=meta.nations[view.getUint16(h+16,true)];
    const kind=view.getUint8(h+18),volumeType=view.getUint8(h+19);
    const property=offset=>view.getFloat32(h+offset,true);
    const measuredLevel=isFin?property(40):view.getInt16(h+20,true);
    const level=measuredLevel===-9999?Math.max(0,heightAt(x,y)):measuredLevel;
    const shoreline=property(24),volume=isFin?null:property(28);
    // Finland has shoreline and often elevation, not a sounding for each
    // pond. A geometric prior is deliberately marked and never used as an observation.
    const depth=volume>0?volume/size:Math.min(20,.8+2.6*size**.22);
    const q=property(32),area=property(36);
    const name=meta.byID.get(id)??(kind===2?'Vattenmagasin':'Sjö');
    // Known terminal basins. The discharge column then describes inflow.
    // The local equation of state is restricted to 0..40 g/kg.
    const endorheic=!isFin&&[1,13,67,136,141,158,1432].includes(id);
    const brine=!isFin&&[13,67,1432].includes(id);
    const salinity=isFin?0:brine?40:({1:12,136:6,141:22,158:2.5}[id]??0);
    return ref.body={key,name,kind:kind===2?'reservoir':'lake',lon:x,lat:y,size,hylak:isFin?null:id,
        width:0,depth:Math.max(.05,depth),meanDepth:depth,level,slope:0,salinity,endorheic,brine,
        source:isFin?'Syke Ranta10':'HydroLAKES',country:label(countryCode),countryCode,
        volume,volumeType,shoreline,regulation:kind,throughput:q>=0?q:null,
        watershed:area>0?area:null,elevationEstimate:measuredLevel===-9999,
        outlet:isFin?null:{lon:property(40),lat:property(44)}};
}
function entryAt(key){
    for(const block of active.values()){
        if(block.widths||block.raster)continue;
        const match=block.entries?.get(key);
        if(match)return match;
    }
    for(const layer of data.values())for(const block of layer.cache.values()){
        if(block.widths||block.raster)continue;
        const match=block.entries?.get(key);
        if(match)return match;
    }
    return null;
}
export function inlandSample(lon,lat,out,near,selection=active,format=null){
    if(selection===active&&!available)return false;
    // Decimal positions round-trip through a Cartesian planet frame.
    // Normalize below 12 micrometres before the half-open crossing test.
    const x=Math.round(lon*1e10)/1e5,y=Math.round(lat*1e10)/1e5;
    const bin=grid(Math.floor(x/5000),Math.floor(y/5000));
    for(const block of selection.values()){
        if(block.historic||block.reach||block.widths||block.raster||format&&block.format!==format)continue;
        const group=block.cells.get(bin);
        if(!group&&!block.wide.length)continue;
        for(let n=0;n<2;n++){
            const choices=n?block.wide:group;
            if(!choices)continue;
            for(const item of choices)if(inside(item,x,y,near,out)){
                const p=inlandBody(item);
                out.key=p.key;out.level=p.level;out.shore=out.distance<600?p.key:-1;
                const f=Math.min(1,out.distance/Math.min(600,35+10*p.depth));
                out.depth=Math.max(.005,p.depth*f*(2-f));
                return true;
            }
        }
    }
    return false;
}

// A local high-resolution shoreline (SMHI, Syke) keeps its own key.
// Borrow a thermal record only on actual overlap with a HydroLAKES
// polygon. No name matching or nearest-centre assignment across land.
export function hydroLakeAt(lon,lat){
    const point={};
    return inlandSample(lon,lat,point,false,active,'Lakes')?point.key-inlandStart:null;
}
const views=new Map();
export const hasInland=()=>available;
export function channelCoverage(lon,lat){
    const meta=data.get('Rivers')?.meta;
    if(!available||!meta)return false;
    const d=meta.tile;
    const a=tileID(Math.floor((lon+180)/d),Math.floor((lat+90)/d),d);
    return meta.coverage[a]?.some(id=>active.has('Rivers'+id))??false;
}
export async function waterWindow(lon,lat,width=16,height=width,view='scene',historic=false){
    if(!Number.isFinite(lon+lat+width+height)||Math.abs(lat)>90||width>350||height>350)return false;
    let scope=views.get(view);
    if(!scope)views.set(view,scope={serial:0,stamp:'',tiles:new Map()});
    const run=++scope.serial;
    const dy=(height/2+1)/110,dx=Math.min(14,(width/2+1)/(111*Math.max(.003,Math.cos(lat*rad))));
    const fin=lon+dx>18&&lon-dx<34&&lat+dy>58&&lat-dy<71;
    const order=fin?['Finland','Lakes','Rivers']:['Lakes','Rivers'];
    if(historic)order.push('Observed');
    order.push('Widths','Landsat');
    const layers=await Promise.all(order.map(format=>hydroLayer(format).catch(()=>null)));
    if(run!==scope.serial)return false;
    const keys=[];
    let size=0;
    for(const layer of layers){
        if(!layer)continue;
        const meta=layer.meta;
        const ids=[...blocks(meta,lon,lat,dx,dy)];
        const bytes=ids.reduce((sum,id)=>sum+meta.blocks[id][2],0);
        // A wide ancillary raster must not make all hydrography disappear.
        if(size+bytes>96e6&&(meta.format==='Widths'||meta.format==='Landsat'))continue;
        size+=bytes;
        for(const id of ids)keys.push([layer,id,meta.format+id]);
    }
    // Never let a zoomed-out map evict a complete local frame mid-draw.
    if(size>96e6||!layers.some(Boolean))return false;
    const id=keys.map(q=>q[2]).join('.');
    // The camera can move between lakes even within the same tile.
    // Thermal data are optional. A failed read must preserve geometry.
    const ready=async()=>{
        if((view==='scene'||view==='map'||view==='basin')&&typeof XMLHttpRequest!=='undefined')
            await prepareLakeTemperature(hydroLakeAt(lon,lat)).catch(()=>false);
        return run===scope.serial;
    };
    if(id===scope.stamp)return ready();
    const next=new Map();
    for(const [layer,key,index] of keys){
        if(run!==scope.serial)return false;
        const block=active.get(index)??await inlandBlock(layer,key);
        next.set(index,block);
    }
    if(run!==scope.serial)return false;
    scope.tiles=next;scope.stamp=id;
    active.clear();
    for(const format of ['Finland','Lakes','Rivers','Observed','Widths','Landsat']){
        for(const v of views.values())for(const [key,value] of v.tiles)if(key.startsWith(format))active.set(key,value);
    }
    available=active.size>0;revision++;
    return ready();
}
export async function openWaterIndex(finnish=false){
    try{
        await hydroLayer('Lakes');
        if(finnish)await hydroLayer('Finland');
        return true;
    }catch{return false;}
}
export function inlandLabel(body){
    if(body?.source==='RiverATLAS')return reachInfo(body);
    if(!body?.countryCode)return '';
    const q=body.throughput;
    return [
        body.source+' · '+body.country+' · '+(body.regulation===2?'magasin':body.regulation===3?'reglerad sjö':'sjö')+
        ' · '+qnum(body.size)+' km² · strand '+qnum(body.shoreline)+' km',
        (body.volumeType===0?'Antaget djup':body.volumeType===3?'Modellskattad volym':'Rapporterad volym')+
            (body.volumeType?' '+qnum(body.volume)+' Mm³':'')+' · medeldjup ≈ '+qnum(body.meanDepth)+' m'+
            (body.elevationEstimate?' · höjd från terrängmodell':''),
        body.watershed?'Avrinningsområde '+qnum(body.watershed)+' km²':'',
        q!=null?'WaterGAP · '+(body.endorheic?'tillflöde till sluten sjö':'långtidsmedel')+' '+qnum(q)+' m³/s':'',
        body.brine?'Saltlake · utanför tillståndsmodellen. Termiska prov vid modellgränsen 40 g/kg.':
            body.endorheic?'Sluten sjö · antagen salthalt '+qnum(body.salinity)+' g/kg':''
    ].filter(Boolean).join('\n');
}

// RiverATLAS is a directed network. Keep the line open and interpolate the
// conditioned reach height by distance along it. Heights coincide at joins.
const streamWidth=q=>q>0?Math.exp(1.86)*q**.51:0;
const reachLimit=w=>w<30?w/2+150:Math.max(w/2+150,Math.min(5200,350+3.5*w));
// Match only comparable channels. A long GRWL summary may cover
// several much shorter network reaches. Require both a plausible width
// and actual river pixels in the neighbourhood. Keep the network flow,
// slope, stationing and downstream links unchanged.
function reachWidth(ref,nominal){
    if(nominal<30||!available)return null;
    const search=Math.min(2400,Math.max(300,nominal*1.35));
    const pieces=segments(ref);
    let winner=null;
    for(const f of [.5,.2,.8]){
        const e=pieces.find(q=>q.at+q.size>=f);
        if(!e)continue;
        const t=Math.max(0,Math.min(1,(f-e.at)/e.size));
        const lon=(e.x+e.vx*t)/unit,lat=(e.y+e.vy*t)/unit;
        if(!channelCoverage(lon,lat))continue;
        const obs=riverObservation(lon,lat,search,nominal);
        if(!obs||obs.median<30||winner&&obs.distance>=winner.distance)continue;
        const u=Math.cos(lat*rad)*e.vx,v=e.vy;
        if(Math.abs(u*obs.east+v*obs.north)<.22*Math.hypot(u,v))continue;
        if(!flowing(landsatClass(lon,lat))&&!riverPixel(lon,lat,Math.min(search,230+obs.median*.65)))continue;
        winner=obs;
        if(obs.distance<100)break;
    }
    return winner;
}
function reachBody(ref){
    const {view,header:h,key,id}=ref;
    const value=n=>view.getFloat32(h+n,true);
    const begin=view.getInt32(h+8,true)/10;
    const next=view.getUint32(h+4,true);
    const parts=ref.lines??lines(ref);
    const p=parts[0],z=parts.at(-1),closed=view.getUint8(h+41);
    const outlet={lon:z.at(-2)/unit,lat:z.at(-1)/unit};
    // HydroSHEDS uses a coastal zero for mouths around the Caspian.
    // There is no open ocean in this region. Use the same lake datum
    // as HydroLAKES record 1 at the final station, leaving all joins intact.
    const caspian=!closed&&!next&&outlet.lon>=46&&outlet.lon<=55.5&&outlet.lat>=36&&outlet.lat<=48;
    const end=caspian?-29:view.getInt32(h+12,true)/10;
    const size=value(16),q=Math.max(0,value(28)),nominal=streamWidth(q);
    const survey=reachWidth(ref,nominal),w=survey?.median??nominal;
    ref.hydroVersion=revision;
    const grade=view.getInt32(h+24,true);
    const slope=grade>0?grade*1e-4:Math.max(.00001,(begin-end)/Math.max(size*1000,1));
    // A uniform equivalent rectangular section. Solve Manning for mean
    // depth at the published discharge. Keep the velocity bound used in
    // the local catchment. Zero mean discharge is not a permanent river.
    const rough=w<40?.049:.035;
    let lo=0,hi=Math.max(1,w);
    for(let i=0;i<32&&w;i++){
        const d=(lo+hi)/2,r=w*d/(w+2*d);
        if(w*d*r**(2/3)*Math.sqrt(slope)/rough<q)lo=d;
        else hi=d;
    }
    const depth=w?Math.max(q/(3.5*w),hi):0;
    return ref.body={key,id,name:'Vattendrag',source:'RiverATLAS',kind:'river',size,
        order:view.getUint8(h+40),next,caspian,
        inlandBasin:!!closed||caspian,begin,end,level:begin,
        lon:p[0]/unit,lat:p[1]/unit,outlet,
        width:w,widthSource:survey?'GRWL':'skattning',nominal,survey,depth,meanDepth:depth,slope,grade,throughput:q,
        minQ:value(32),maxQ:value(36),watershed:value(20),salinity:0};
}
function segments(ref){
    if(ref.segments)return ref.segments;
    let distance=0;
    const a=[];
    for(const points of ref.lines??lines(ref)){
        for(let i=2;i<points.length;i+=2){
            const x=points[i-2],y=points[i-1];
            const vx=points[i]-x,vy=points[i+1]-y;
            const {dx,dy}=metresPerDegree((y+vy*.5)/unit,scaleAt);
            const size=Math.hypot(vx*dx,vy*dy)/unit;
            if(size>0)a.push({x,y,vx,vy,size,at:distance});
            distance+=size;
        }
    }
    for(const e of a){e.at/=distance;e.size/=distance;}
    return ref.segments=a;
}
// GRWL segment numbers are only unique within a source tile. A record is
// addressed by its block and byte offset. A median of 1 is the NA sentinel.
function widthRecord(ref){
    const value=n=>ref.view.getFloat32(ref.header+n,true);
    const low=value(4),median=value(8),mean=value(12),high=value(16),count=value(28);
    return ref.observation={low,high,median:low<=median&&median<=high&&median>1&&count>0?median:null,
        mean:low<=mean&&mean<=high&&mean>1&&count>0?mean:null,flag:value(24),count};
}
export function riverObservation(lon,lat,radius=750,match=0){
    if(!available||!Number.isFinite(lon+lat+radius)||radius<0||Math.abs(lat)>90)return null;
    const {dx,dy}=metresPerDegree(lat,scaleAt);
    const x=lon*unit,y=lat*unit,sx=dx/unit,sy=dy/unit;
    const bin=grid(Math.floor(x/5000),Math.floor(y/5000));
    let best=radius*radius,answer=null;
    for(const block of active.values())if(block.widths){
        for(let l=0;l<(radius>500?1:2);l++){
            const refs=l?block.wide:radius<=500?block.cells.get(bin):block.entries.values();
            if(!refs)continue;
            for(const ref of refs){
                if(Math.max(ref.west-x,x-ref.east)*sx>radius||Math.max(ref.south-y,y-ref.north)*sy>radius)continue;
                const m=ref.observation??widthRecord(ref);
                if(match&&(!m.median||![0,2].includes(m.flag)||m.median>match*6||m.median*4<match))continue;
                for(const e of segments(ref)){
                    const a=e.vx*sx,b=e.vy*sy,s=a*a+b*b;
                    if(!s)continue;
                    const u=(x-e.x)*sx,v=(y-e.y)*sy;
                    const t=Math.max(0,Math.min(1,(a*u+b*v)/s));
                    const d=(u-t*a)**2+(v-t*b)**2;
                    if(d>=best)continue;
                    best=d;
                    answer={...m,lon:(e.x+e.vx*t)/unit,lat:(e.y+e.vy*t)/unit,
                        distance:Math.sqrt(d),east:a/Math.sqrt(s),north:b/Math.sqrt(s)};
                }
            }
        }
    }
    return answer;
}


function streamSegment(out,ref,e,t){
    const p=inlandBody(ref),k=e.at+t*e.size;
    out.lon=(e.x+e.vx*t)/unit;out.lat=(e.y+e.vy*t)/unit;
    out.level=p.begin+(p.end-p.begin)*k;
    out.fraction=k;out.key=p.key;
}
const nearestHit={};
function nearestInBlock(x,y,sx,sy,radius,hit,onRiver,refs){
    if(!refs)return;
    for(const ref of refs){
        const nominal=streamWidth(ref.view.getFloat32(ref.header+28,true));
        if(!nominal)continue;
        const max=reachLimit(nominal)+Math.max(0,radius-150);
        if(Math.max(ref.west-x,x-ref.east)*sx>max||Math.max(ref.south-y,y-ref.north)*sy>max)continue;
        const p=inlandBody(ref),width=p.width*.5;
        const limit=onRiver&&p.survey?Math.min(max,Math.max(width+radius,230+p.width*.85)):width+radius;
        for(const e of segments(ref)){
            const a=e.vx*sx,b=e.vy*sy,s=a*a+b*b;
            if(!s)continue;
            const u=(x-e.x)*sx,v=(y-e.y)*sy;
            const t=Math.max(0,Math.min(1,(a*u+b*v)/s));
            const d=(u-t*a)**2+(v-t*b)**2;
            if(d>limit*limit)continue;
            const score=Math.sqrt(d)-width;
            if(score>radius&&!(onRiver&&p.survey))continue;
            if(score>hit.score||score===hit.score&&hit.key>0&&hit.key<ref.key)continue;
            const length=Math.sqrt(s);
            hit.score=score;hit.east=a/length;hit.north=b/length;hit.offset=(a*v-b*u)/length;
            streamSegment(hit,ref,e,t);
            hit.reach=p;
        }
    }
}
const pixelHit={};
export function reachSample(lon,lat,out,margin=150){
    const bin=grid(Math.floor(lon*20),Math.floor(lat*20));
    const {dx,dy}=metresPerDegree(lat,scaleAt);
    const hit=nearestHit;hit.key=0;hit.score=Infinity;
    const code=rasterAt(lon,lat,pixelHit,active),onRiver=flowing(code);
    for(const b of active.values())if(b.reach){
        nearestInBlock(lon*unit,lat*unit,dx/unit,dy/unit,margin,hit,onRiver,b.cells.get(bin));
        if(b.wide.length)nearestInBlock(lon*unit,lat*unit,dx/unit,dy/unit,margin,hit,onRiver,b.wide);
    }
    if(!hit.key)return false;
    const p=hit.reach;
    let bank=hit.score;
    // Use observed banks where a width and a raster agree with this
    // reach. A missing pixel alone cannot disprove a narrow stream.
    if(p.survey&&pixelHit.tile){
        if(onRiver)bank=rasterBank(pixelHit,true,.5*p.width);
        else if(p.width>=90&&code===0){
            bank=rasterBank(pixelHit,false,margin+.01);
            if(bank>margin)return false;
        }
    }
    out.key=hit.key;out.east=hit.east;out.north=hit.north;out.bank=bank;
    out.offset=hit.offset;out.level=hit.level;out.streamFraction=hit.fraction;
    out.localSlope=(p.begin-p.end)/Math.max(1,p.size*1000);
    // 1-x^4 has mean 4/5 on the equivalent section. The local raster
    // is a planform, not a sounding or a second discharge estimate.
    out.depth=1.25*p.meanDepth*Math.max(0,1-(1+2*bank/p.width)**4);
    return true;
}
export function reachInfo(p){
    return ['RiverATLAS · '+qnum(p.size)+' km · Strahlers ordning '+p.order+
        (p.inlandBasin?' · avrinningsområde utan havsutlopp':''),
        'Uppströms '+qnum(p.watershed)+' km² · '+(p.survey?'GRWL · sträckans medianbredd ':'skattad bredd ')+
            qnum(p.width)+' m · beräknat medeldjup '+qnum(p.meanDepth)+' m',
        'WaterGAP 1971–2000 · naturligt årsmedel '+qnum(p.throughput)+' m³/s'+
        (p.minQ>=0&&p.maxQ>=0?' · lägsta och högsta månadsmedel '+qnum(p.minQ)+'–'+qnum(p.maxQ)+' m³/s':'')].join('\n');
}

// Explicit coordinate queries snap to a centreline. When matching two
// cartographic scales prefer a plausible channel size, so a nearby tributary
// cannot silently replace a named major river. The distance is always shown.
export function matchReach(place,allowDry=false){
    if(!place||!Number.isFinite(place.lon+place.lat)||!available)return null;
    const {lon,lat}=place,{dx,dy}=metresPerDegree(lat,scaleAt);
    const named=place.width&&place.key<RIV;
    const limit=named?Math.max(2000,place.width*2):2000;
    const references=place.key>RIV?entryAt(place.key):null;
    const x=lon*unit,y=lat*unit,sx=dx/unit,sy=dy/unit;
    let hit=null,best=Infinity;
    function inspect(ref){
        const ax=Math.max(ref.west-x,x-ref.east)*sx,ay=Math.max(ref.south-y,y-ref.north)*sy;
        if(ax>limit||ay>limit)return;
        const w=streamWidth(ref.view.getFloat32(ref.header+28,true));
        if(!w&&!allowDry||named&&place.width>100&&w<place.width*.016)return;
        const penalty=named?Math.max(0,Math.log(place.width/Math.max(1,w))-.25)*Math.min(place.width,750):0;
        if(penalty+Math.max(0,ax,ay)>best)return;
        for(const e of segments(ref)){
            const a=e.vx*sx,b=e.vy*sy,s=a*a+b*b;
            if(!s)continue;
            const u=(x-e.x)*sx,v=(y-e.y)*sy;
            const t=Math.max(0,Math.min(1,(a*u+b*v)/s));
            const d=Math.hypot(u-t*a,v-t*b),score=d+penalty;
            if(d>limit||score>best||score===best&&ref.key>=hit.key)continue;
            best=score;
            hit={distance:d,reach:inlandBody(ref),east:a/Math.sqrt(s),north:b/Math.sqrt(s)};
            streamSegment(hit,ref,e,t);
        }
    }
    if(references)inspect(references);
    else for(const b of active.values())if(b.reach){
        for(const ref of b.entries.values())inspect(ref);
    }
    return hit;
}

async function reachById(layer,i){
    const cuts=layer.meta.boundaries;
    const region=cuts.findIndex(value=>value>=i)-1;
    if(region<0||!i)throw Error('River reach identifier');
    const {lookup}=await inlandBlock(layer,-1-region);
    const block=await inlandBlock(layer,lookup.getUint16(2*(i-cuts[region]-1),true));
    const ref=block.entries.get(RIV+i);
    if(!ref)throw Error('River reach missing');
    return ref;
}
export async function reachRoute(start,keepGoing=()=>true){
    const hit=matchReach(start,true);
    if(!hit)return null;
    const layer=await hydroLayer('Rivers'),points=[{...hit}],seen=new Set();
    let id=hit.reach.id,skip=hit.fraction,length=0,tail=null,dry=0;
    while(id){
        if(!keepGoing())return null;
        if(seen.has(id))throw Error('Circular river route');
        seen.add(id);
        const ref=await reachById(layer,id),p=inlandBody(ref);
        if(tail&&(p.lon!==tail.outlet.lon||p.lat!==tail.outlet.lat||p.begin!==tail.end))
            throw Error('Discontinuous river reach');
        for(const e of segments(ref)){
            if(e.at+e.size<=skip+1e-12)continue;
            const f=Math.min(1,e.at+e.size);
            points.push({lon:(e.x+e.vx)/unit,lat:(e.y+e.vy)/unit,key:p.key,
                level:f>1-1e-12?p.end:p.begin+(p.end-p.begin)*f,reach:p});
        }
        if(!p.throughput)dry++;
        length+=(1-skip)*p.size;
        tail=p;id=p.next;skip=0;
    }
    if(points.length<2)return null;
    return {global:true,points,reaches:seen.size,sea:!tail.inlandBasin,
        start:hit.reach,tail,length,dry,mouth:tail.outlet,snap:hit.distance};
}

// Draw long, thin river features even where a single pixel covers both banks.
// The historic layer has its own style and is never part of the wet mask.
export function atlasLines(v,historic,draw){
    const scope=views.get('map');
    if(!scope||v.width>350)return;
    for(const block of scope.tiles.values()){
        if(historic?!block.historic:!block.reach)continue;
        for(const ref of block.entries.values()){
            if(v.lat-v.deltaY*.5>ref.north/unit||v.lat+v.deltaY*.5<ref.south/unit||
                Math.abs(longitude(v.lon-(ref.west+ref.east)/(2*unit)))>.5*(v.deltaX+(ref.east-ref.west)/unit))continue;
            const p=inlandBody(ref);
            if(historic?Math.sqrt(p.area)*1000<v.spacing*.5:
                p.width<v.spacing*.012&&p.order<4)continue;
            draw(p,ref.lines??lines(ref));
        }
    }
}
