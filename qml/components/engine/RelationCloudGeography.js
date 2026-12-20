import {atlasBytes} from './RelationCloudAtlasIO.js';
import {cells} from './RelationCloudPlaces.js';

// GeoNames cities1000. Keep the text grouped in one-degree cells, only
// expanding the neighbourhood of the observer. No network in the game.
const swedish=new Map([
    ['Gothenburg','Göteborg'],['Copenhagen','Köpenhamn'],['Helsinki','Helsingfors'],
    ['Reykjavik','Reykjavík'],['Turku','Åbo'],['Vaasa','Vasa'],['Oulu','Uleåborg'],
    ['Saint Petersburg','Sankt Petersburg'],['Warsaw','Warszawa'],['Brussels','Bryssel'],
    ['Rome','Rom'],['Venice','Venedig'],['Athens','Aten'],['Vienna','Wien'],['Lisbon','Lissabon'],
    ['Prague','Prag'],['Cairo','Kairo'],['Moscow','Moskva'],['Beijing','Peking']
]);
const names=new Map([['new york','new york city'],['goteborg','gothenburg']]);
for(const [a,b] of swedish)names.set(b.toLowerCase(),a.toLowerCase());
function place(row){
    const [name,,country,lat,lon,pop]=row.split('|');
    return {name:swedish.get(name)??name,country,lat:+lat/1e5,lon:+lon/1e5,pop:+pop};
}
export function findPlace(key){
    const pair=/^(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)$/.exec(key);
    if(pair)return Math.abs(+pair[1])<=90&&Math.abs(+pair[2])<=180?
        {lat:+pair[1],lon:+pair[2],name:key}:null;
    const terms=key.toLowerCase().split(',');
    const name=names.get(terms[0])??terms[0],country=terms[1]?.trim().toUpperCase();
    if(!name)return null;
    let best;
    for(const text of Object.values(cells)){
        if(!text.toLowerCase().includes(name+'|'))continue;
        for(const row of text.split('\n')){
            const [a,b,c]=row.split('|',3);
            if(country&&country!==c||a.toLowerCase()!==name&&b.toLowerCase()!==name)continue;
            const candidate=place(row);
            if(!best||candidate.pop>best.pop)best=candidate;
        }
    }
    return best;
}
export function nearbyPlaces(lon,lat){
    const x=Math.floor(lon),y=Math.floor(lat),result=[];
    for(let i=x-1;i<=x+1;i++)for(let j=y-1;j<=y+1;j++){
        const text=cells[j*360+((i+540)%360-180)];
        if(text)for(const row of text.split('\n'))result.push(place(row));
    }
    return result;
}

// Select labels in a wrapped geographic window. A coarse view only
// needs the major cities and should not expand the full table per frame.
let capitals;
export function mapPlaces(lon,lat,width,height){
    const keep=o=>Math.abs(o.lat-lat)<=height*.5&&
        Math.abs((o.lon-lon+540)%360-180)<=width*.5;
    const result=[];
    if(width*height>4000){
        if(!capitals){
            capitals=[];
            for(const data of Object.values(cells))for(const row of data.split('\n')){
                if(+row.slice(row.lastIndexOf('|')+1)>350000)capitals.push(place(row));
            }
        }
        for(const p of capitals)if(keep(p))result.push(p);
    }else{
        const y0=Math.max(-90,Math.floor(lat-height*.5)),y1=Math.min(89,Math.floor(lat+height*.5));
        const first=Math.floor(lon-width*.5),last=Math.min(first+359,Math.floor(lon+width*.5));
        for(let x=first;x<=last;x++)for(let y=y0;y<=y1;y++){
            const data=cells[y*360+(x+540)%360-180];
            if(!data)continue;
            for(const row of data.split('\n')){
                const p=place(row);
                if(keep(p))result.push(p);
            }
        }
    }
    return result.sort((a,b)=>b.pop-a.pop);
}

// Natural Earth 1:10m. Global bin offsets followed by 8 bytes per segment.
let roads;
const waiting=[];
export function loadRoads(done){
    if(typeof XMLHttpRequest==='undefined')return;
    if(roads){done(roads);return;}
    waiting.push(done);
    if(waiting.length>1)return;
    atlasBytes('roads').then(data=>{
        const index=new Uint32Array(data,0,64801);
        const view=new DataView(data,64801*4);
        if(index[64800]*8!==view.byteLength)throw Error('road table');
        roads=(lon,lat,line)=>{
            for(let j=Math.max(-90,Math.floor(lat)-1);j<=Math.min(89,Math.floor(lat)+1);j++)
            for(let i=Math.floor(lon)-1;i<=Math.floor(lon)+1;i++){
                const cell=(j+90)*360+(i+540)%360;
                for(let k=index[cell];k<index[cell+1];k++){
                    const x=i+view.getUint16(k*8,true)/1e4,y=j+view.getUint16(k*8+2,true)/1e4;
                    line(x,y,x+view.getInt16(k*8+4,true)/1e4,y+view.getInt16(k*8+6,true)/1e4);
                }
            }
        };
        for(const next of waiting.splice(0))next(roads);
    }).catch(()=>{waiting.length=0;console.warn('Natural Earth road data unavailable');});
}
