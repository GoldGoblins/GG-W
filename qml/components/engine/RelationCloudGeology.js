// GLiM at 0.5 degrees and the SGU 1:1M maps sampled in SWEREF 99 TM.
// Decode a bounded set of scan lines, never the entire global height field.
import {world,bed,cover,rock,soils,names,points} from './RelationCloudGeologyData.js';
function raster(rows,width){
    const cache=new Map();
    return (x,y)=>{
        if(!rows[y]||x<0||x>=width)return 0;
        let row=cache.get(y);
        if(!row){
            const bytes=atob(rows[y]);
            row=new Uint8Array(width);
            let j=0;
            for(let i=0;i<bytes.length;i+=2){
                const end=j+bytes.charCodeAt(i);
                row.fill(bytes.charCodeAt(i+1),j,end);j=end;
            }
            if(j!==width)throw Error('Geology row width');
            if(cache.size>=64)cache.delete(cache.keys().next().value);
            cache.set(y,row);
        }
        return row[x];
    };
}
const globalCell=raster(world,720),bedCell=raster(bed,800),soilCell=raster(cover,800);
const legend=['Ingen uppgift','Lösa sediment','Basisk vulkanit','Klastisk sedimentbergart',
    'Basisk djupbergart','Blandad sedimentbergart','Karbonatbergart','Sur vulkanit','Metamorf bergart',
    'Sur djupbergart','Intermediär vulkanit','Vatten','Pyroklastiskt material','Intermediär djupbergart',
    'Evaporit','Ingen uppgift','Is och glaciär'];
// Forward transverse Mercator on GRS80. Sweden only. Accuracy needed here
// is a fraction of the kilometre sample spacing.
export function sweref(lon,lat){
    const r=Math.PI/180,f=1/298.257222101,e=f*(2-f),e2=e*e,e3=e2*e;
    const phi=lat*r,s=Math.sin(phi),c=Math.cos(phi),t=Math.tan(phi)**2;
    const a=c*(lon-15)*r,C=e*c*c/(1-e),N=6378137/Math.sqrt(1-e*s*s);
    const M=6378137*((1-e/4-3*e2/64-5*e3/256)*phi-
        (3*e/8+3*e2/32+45*e3/1024)*Math.sin(2*phi)+
        (15*e2/256+45*e3/1024)*Math.sin(4*phi)-35*e3/3072*Math.sin(6*phi));
    return [500000+.9996*N*(a+(1-t+C)*a**3/6+(5-18*t+t*t+72*C-58*e/(1-e))*a**5/120),
        .9996*(M+N*Math.tan(phi)*(a*a/2+(5-t+9*C+4*C*C)*a**4/24+
        (61-58*t+t*t+600*C-330*e/(1-e))*a**6/720))];
}
// Representative model parameters, not chemical analyses at the cursor.
// Bulk density kg/m³, dry repose (degrees), relief factor, RGB and a
// characteristic clast spacing in metres.
function material(name,density,repose,rough,rgb,grain){
    return {name,density,repose,rough,rgb,grain};
}
export const sand=material('Sand',1630,33,.72,0xdaba80,.00052);
const till=material('Morän',2020,38,1.12,0xa89880,.006);
const silt=material('Finsediment',1570,27,.33,0x998473,.000036);
const peat=material('Torv',580,37,.58,0x644935,.0013);
const mafic=material('Mörk magmatit',2960,43,1.35,0x585860,.0016);
const granite=material('Granitoid',2670,43,1.21,0xc3a598,.0032);
const gneiss=material('Metamorf bergart',2780,42,1.06,0x938a89,.0023);
const limestone=material('Karbonatbergart',2550,39,.8,0xc8be9f,.00017);
const strata=material('Sedimentbergart',2330,36,.91,0xbb906f,.00035);
const ice=material('Is',917,27,.42,0xc6deec,.001);
const unknown=material('Ospecificerat underlag',2300,35,1,0x958579,.001);
const lunar=material('Regolit',1550,37,1.25,0x928e8b,.00009);
const martian=material('Stoft och regolit',1500,32,.89,0xb35e3c,.00014);
const byCode=[unknown,sand,mafic,strata,mafic,strata,limestone,granite,gneiss,granite,mafic,
    unknown,till,granite,limestone,unknown,ice];
const byRock=rock.map(s=>/^(Granit|Pegmatit|Tonalit|Syeni|Ryolit)/i.test(s)?granite:
    /^(Gabbro|Diabas|Basalt|Amfibolit|Diorit|Ultrabas)/i.test(s)?mafic:
    /^(Kalksten|Dolomit)/i.test(s)?limestone:/^(Lera|Sandsten|Lerskiffer|Slamsten|Konglomerat)/i.test(s)?strata:
    /^(Meta|Gnejs|Glimmer|Migmatit|Kvartsit)/i.test(s)?gneiss:unknown);
const bySoil=soils.map(s=>/^(Isälv|Postglacial)/.test(s)?sand:/^Morän/.test(s)?till:
    /^Lera/.test(s)?silt:s==='Torv'?peat:s==='Glaciär'?ice:null);
export function substrate(body,u,v,info){
    if(body!=='jorden')return body==='månen'?lunar:body==='mars'?martian:unknown;
    const id=globalCell(Math.floor(720*(u-Math.floor(u))),Math.min(359,Math.floor(v*360)));
    let b=0,h=0;
    const lon=(u-.5)*360,lat=90-180*v;
    if(lat>54&&lat<70&&lon>9&&lon<26){
        const [e,n]=sweref(lon,lat),x=Math.floor(e/1000)-200,y=Math.floor(n/1000)-6000;
        b=bedCell(x,y);h=soilCell(x,y);
        if(info)info.xy=[e,n];
    }
    if(info)Object.assign(info,{global:legend[id],bed:rock[b],cover:soils[h]});
    return bySoil[h]??(b&&byRock[b]!==unknown?byRock[b]:byCode[id]);
}
let deposits;
function nearest(x,y){
    deposits??=atob(points);
    const code=i=>deposits.charCodeAt(i);
    const int=i=>code(i)+256*code(i+1)+65536*code(i+2);
    let best=5000,hit;
    for(let i=0;i<deposits.length;i+=8){
        const dy=int(i+3)-y;
        if(dy>best)break;
        if(dy<-best)continue;
        const d=Math.hypot(int(i)-x,dy);
        if(d<best){best=d;hit=names[code(i+6)+256*code(i+7)];}
    }
    return hit?'SGU · närmaste registerpunkt inom 5 km · '+hit[0]+' · ca '+Math.round(best)+
        ' m · angiven lägesosäkerhet < '+hit[1]+' m. Ingen slutsats om marken under dig.':'';
}
export function geologicalReport(lon,lat){
    const info={},m=substrate('jorden',.5+lon/360,.5-lat/180,info);
    return ['Jorden · '+Math.abs(lat).toFixed(5)+'° '+(lat<0?'S':'N')+', '+Math.abs(lon).toFixed(5)+'° '+(lon<0?'V':'Ö')+' · GLiM 0,5° · '+info.global,
        (info.bed||info.cover)&&'SGU 1:1 miljon · 1 km provrutor · berggrund '+(info.bed||'saknas')+
            ' · jordart '+(info.cover||'saknas'),
        'Modell för torr mark · '+m.name+' · '+m.density+' kg/m³ · rasvinkel '+m.repose+'°',
        info.xy&&nearest(...info.xy)].filter(Boolean).join('\n');
}
