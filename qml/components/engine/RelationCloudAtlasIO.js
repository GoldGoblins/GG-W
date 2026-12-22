// Only bundled files can be opened. The document has connect-src 'none',
// so its readers share a local module worker while there are active reads.
// Qt's file loader accepts Range but can answer 200 and omit Content-Range.
// Check the actual length. A HEAD would load the whole asset in this host.
const atlasLayers=new Set(['DecimalPi','DecimalE','Lakes','Finland','Rivers','Observed','FinStreams','Widths','Landsat','Metar','MonthlyAir','WeatherMaps','WeatherRuns','StationIndex','Dust','LakeTemperature','Herbarium']);
const tiledSource=layer=>atlasLayers.has(layer)||/^Habitat[0-8]?$/.test(layer)||layer==='Vegetation'||/^Synoptic202[456]\d{4}$/.test(layer)||/^Satellite202[456]\d{5}$/.test(layer)||/^(Towns|Streets|CityWater|CityParks)[0-7]$/.test(layer)||/^Weather202[456]_\d{2}$/.test(layer)||/^Analysis202[456](0[1-9]|1[012])$/.test(layer);
function readAtlas(layer,start,end,tail){
    const tiled=tiledSource(layer),sub=end!==undefined;
    if(sub&&(!tiled||!Number.isSafeInteger(start)||start<0||!Number.isSafeInteger(end)||
        end<=start||end-start>128*1024*1024||end>4294967296))
        return Promise.reject(Error('Atlas range'));
    const file=tiled?'./RelationCloud'+layer+'.bin':layer==='roads'?'./RelationCloudRoads.bin':'./RelationCloudSurvey.bin';
    return new Promise((resolve,reject)=>{
        const req=new XMLHttpRequest();
        req.open('GET',new URL(file,import.meta.url).href);
        const ranged=sub&&typeof req.setRequestHeader==='function';
        if(ranged)req.setRequestHeader('Range','bytes='+start+'-'+(end-(tail?0:1)));
        req.responseType=tiled?'blob':'arraybuffer';
        req.onerror=req.ontimeout=req.onabort=()=>reject(Error('atlas'));
        req.timeout=30000;
        req.onload=async()=>{
            try{
                if(req.status&&req.status!==200&&req.status!==206)throw Error('Atlas status');
                if(tiled){
                    const b=req.response;
                    if(!(b instanceof Blob))throw Error('Atlas file');
                    if(!sub){resolve(b);return;}
                    if(ranged&&b.size===end-start){resolve(b);return;}
                    if(b.size<end||(tail&&b.size!==end)||ranged&&b.size===end-start+1&&tail)
                        throw Error('Atlas size');
                    // Some test hosts / file protocols only support whole Blob reads.
                    resolve(b.slice(start,end));return;
                }
                const stream=new Blob([req.response]).stream().pipeThrough(new DecompressionStream('gzip'));
                resolve(await new Response(stream).arrayBuffer());
            }catch(e){reject(e);}
        };
        req.send();
    });
}
if(globalThis.location?.href===import.meta.url&&typeof document==='undefined'){
    self.onmessage=({data:{id,layer,start,end,tail}})=>readAtlas(layer,start,end,tail)
        .then(blob=>postMessage({id,blob},blob instanceof ArrayBuffer?[blob]:[]))
        .catch(()=>postMessage({id}));
}
let serial=0,worker,idle;
const requests=new Map();
function stop(){
    clearTimeout(idle);
    worker?.terminate();worker=null;
    for(const job of requests.values()){clearTimeout(job.timer);job.reject(Error('atlas'));}
    requests.clear();
}
function finish(id,blob){
    const job=requests.get(id);
    if(!job)return;
    clearTimeout(job.timer);requests.delete(id);
    if(blob instanceof job.type)job.resolve(blob);
    else job.reject(Error('atlas'));
    if(!requests.size)idle=setTimeout(stop,1800);
}
export async function atlasBytes(layer,start,end,tail=false){
    if(typeof document==='undefined')return readAtlas(layer,start,end,tail);
    clearTimeout(idle);
    if(!worker){
        const w=new Worker(import.meta.url,{type:'module'});
        w.onerror=w.onmessageerror=()=>{if(worker===w)stop();};
        w.onmessage=({data})=>finish(data.id,data.blob);
        worker=w;
    }
    const id=++serial;
    return new Promise((resolve,reject)=>{
        const timer=setTimeout(()=>finish(id),35000);
        requests.set(id,{timer,resolve,reject,type:tiledSource(layer)?Blob:ArrayBuffer});
        try{worker.postMessage({id,layer,start,end,tail});}catch{finish(id);}
    });
}
// The table provides the size. Request one extra byte beyond the last
// expected byte, so a truncated file and a trailing append both fail.
export async function checkedAtlas(layer,size){
    if(!Number.isSafeInteger(size)||size<=0)throw Error('Atlas size');
    await atlasBytes(layer,size-1,size,true);
    return {size,slice:(a,b)=>{
        if(b>size)throw Error('Atlas bounds');
        return atlasBytes(layer,a,b);
    }};
}

