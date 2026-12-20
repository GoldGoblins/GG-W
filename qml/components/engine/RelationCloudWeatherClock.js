// Analysis is deliberately independent of render ticks. The serial reader
// shares decompressed station years and GFS frames across adjacent days.
import {weatherWindow,localDate,analyse,prepareBoundary,weatherDay,atHour} from './RelationCloudStationWeather.js';
import {weatherDistance,windowWeight} from './RelationCloudWeatherBoundary.js';

async function calculate({site,source,hour,day}){
    if(day!=null)return weatherDay(site,day);
    const field=await weatherWindow(site.lon,site.lat,hour,{...site,source});
    const sample=analyse(field,hour);
    return {sample,window:sample&&prepareBoundary(field,sample)};
}
if(globalThis.location?.href===import.meta.url&&typeof document==='undefined'){
    self.onmessage=({data})=>calculate(data).then(result=>postMessage({result}))
        .catch(()=>postMessage({failed:true}));
}

export function weatherClock(){
    let reader=null,active=null,closed=0,timer=0,waiting=false,wanted=null;
    const queue=[];
    const fail=()=>{
        reader?.terminate();reader=null;
        const request=active;
        if(!request)return;
        // The fixed atlas reader can also run in the document on platforms
        // without nested module workers. Keep the same input and epoch.
        calculate(request.job).then(request.resolve,request.reject).finally(()=>{
            if(request===active){active=null;pump();}
        });
    };
    function pump(){
        if(active||!queue.length)return;
        active=queue.shift();
        try{
            if(!reader){
                reader=new Worker(import.meta.url,{type:'module'});
                reader.onmessage=({data})=>{
                    const request=active;active=null;
                    if(data.failed)request.reject(Error('weather archive'));
                    else request.resolve(data.result);
                    pump();
                };
                reader.onerror=reader.onmessageerror=fail;
            }
            reader.postMessage(active.job);
        }catch(e){fail();}
    }
    function job({lon,lat,label,elevation,level},data){
        return new Promise((resolve,reject)=>{
            queue.push({job:{site:{lon,lat,label,elevation,level},...data},resolve,reject});pump();
        });
    }
    function inspect(site,hour,source='auto'){return job(site,{hour,source});}
    function daily(site,day){return job(site,{day});}
    // One active analysis, one coalesced destination. A read may finish
    // while the camera is rotating, crossing the date line, or scrubbing.
    let current;
    function read(){return current=fetchLatest();}
    async function fetchLatest(){
        timer=0;
        if(waiting||!wanted)return;
        const item=wanted,id=closed;
        wanted=null;waiting=true;
        const {space,site,hour,source,refresh}=item;
        try{
            const {window}=await inspect(site,hour,source);
            if(id!==closed||!item.valid()||space.physics?.projection)return;
            const now=atHour(space.days);
            if(window&&windowWeight(window,now)>0){
                space.weather=window;
                if(wanted?.space===space&&covered(window,wanted))wanted=null;
                refresh();
            }
        }catch(e){
            if(id===closed&&item.valid())item.error?.();
        }finally{
            if(id===closed){
                waiting=false;
                if(wanted&&!timer)timer=setTimeout(read,60);
            }
        }
    }
    const covered=(w,item)=>w&&w.source===item.source&&weatherDistance(w,item.site.lon,item.site.lat)<.05&&
        windowWeight(w,item.hour)>.999&&Math.abs(item.hour-w.focus)<(w.monthly?16*24:18);
    function follow(space,here,callbacks){
        if(!here||space.days==null||space.physics?.projection||!localDate(atHour(space.days))){
            wanted=null;return;
        }
        const fixed=space.physics?.observations,hour=atHour(space.days);
        const mode=space.stationMode;
        if(fixed&&(fixed.forecast||weatherDistance(fixed,here.lon,here.lat)<fixed.radius)&&windowWeight(fixed,hour)>.999){
            wanted=null;return;
        }
        // Keep explicit archives pinned. Leaving a prediction interval
        // must never silently select observations in its place.
        const pinned=mode&&(fixed?.forecast||weatherDistance(mode,here.lon,here.lat)<2);
        const site=pinned?mode:{lon:here.lon,lat:here.lat,label:here.lat.toFixed(3)+'° '+here.lon.toFixed(3)+'°'};
        const item={space,site,hour,source:pinned?mode.source:'auto',...callbacks};
        if(covered(space.weather,item)){wanted=null;return;}
        wanted=item;
        if(!waiting&&!timer)timer=setTimeout(read,125);
    }
    async function settle(space){
        if(waiting)await current;
        if(!waiting&&wanted?.space===space){
            clearTimeout(timer);
            await read();
        }
    }
    function close(){
        closed++;wanted=null;clearTimeout(timer);timer=0;waiting=false;
        reader?.terminate();reader=null;
        const error=Error('closed');
        active?.reject(error);active=null;
        while(queue.length)queue.shift().reject(error);
    }
    return {inspect,daily,follow,settle,close};
}
