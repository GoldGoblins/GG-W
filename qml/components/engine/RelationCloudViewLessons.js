import {omni} from './RelationCloudOmniBrain.js';
// Sample the scene clock and observer used by the renderer. The predictor
// estimates the next sampled value, never writes back into physics or weather.
import {current,groundSite,weatherPoint,screenRay,equator} from './RelationCloudCosmos.js';
import {gaiaCounts} from './RelationCloudGaiaCounts.js';
import {skyIndex,skyRegions} from './RelationCloudSkyStudy.js';
import {readWindow} from './RelationCloudWeatherBoundary.js';

const labels={d:'avstånd (log₁₀ m)',a:'luft (K)',p:'tryck (hPa)',e:'östvind (m/s)',n:'nordvind (m/s)',
    h:'fuktandel',c:'molnandel',t:'kosmisk temperatur (K)',g:'Gaia (log₁₀ antal)',x:'ö · x',z:'ö · z'};
function sample(view,region){
    const s=view.space,body=s&&current(s),epoch=s?.physics?.epoch;
    const values={};
    let atmosphere,field,sky,source='Vatten',name=body?.name??'Strand';
    if(epoch){values.t=epoch.T;source='COBE / Planck';}
    else if(s){
        const distance=Math.hypot(...s.delta);
        if(distance>0)values.d=Math.log10(distance);
        source=body.drTile||body.address||/desi|dr1/i.test(name)?'DESI DR1':
            /gaia/i.test(name)?'Gaia DR3':s.span?'NIST · joner':'Banor';
        if(s.skimming&&body.name==='jorden'){
            const {lon,lat}=groundSite(s);
            atmosphere=weatherPoint(s,lon,lat);
            source='Vind';
        }else if(view.frame&&!s.skimming&&!s.span&&!s.band){
            // The same J2000 direction as the centre of the angular overlay.
            const v=screenRay(view),[x,y,z]=v.map((_,j)=>v.reduce((sum,c,i)=>sum+c*equator[i][j],0));
            const i=skyIndex(Math.atan2(y,x)*180/Math.PI,Math.asin(Math.max(-1,Math.min(1,z)))*180/Math.PI);
            if(i>=0&&(i&63)>=4){
                values.g=Math.log10(gaiaCounts[i]);
                sky=i&~1;
            }
            if(i>=0){
                field=region(i,view.photo?.zoom??1);
                values['f'+field.cells]=field.density;
            }
            if(s.gaiaMode)source='Gaia · hela himlen';
        }
    }else{
        values.x=view.x;values.z=view.z;
        const w=view.storm?.window;
        if(w){atmosphere=readWindow(w,w.focus);source='Vind';}
    }
    if(atmosphere){
        const {air,pressure,east,north,humidity,cover}=atmosphere;
        Object.assign(values,{a:air,p:pressure==null?null:pressure/100,e:east,n:north,h:humidity,c:cover});
    }
    return {name,values,source,field,sky};
}
export function viewLessons(){
    const tracks=new Map();
    let regions,field;
    const region=(i,zoom)=>(regions??=skyRegions()).read(i,zoom);
    let seen=0,trials=0,accepted=0,scope=null,source='',name='',pending=null,cursor=0;
    function reset(){
        scope=null;pending=null;name=source='';field=null;
        for(const t of tracks.values()){delete t.value;delete t.delta;}
    }
    function observe(view){
        if(!view)return;
        const row=sample(view,region);
        if(scope!==view.visitId||row.name!==name){reset();scope=view.visitId;}
        ({source,name,field}=row);
        const changed=[];
        for(const [key,t] of tracks)if(!Number.isFinite(row.values[key])){
            delete t.value;delete t.delta;
        }
        for(const [key,value] of Object.entries(row.values)){
            if(!Number.isFinite(value))continue;
            let t=tracks.get(key);
            if(!t){t={weight:0,n:0,xx:0,xy:0,before:0,after:0,base:0};tracks.set(key,t);}
            if(t.value==null){t.value=value;continue;}
            if(t.value===value)continue; // a still frame provides no new evidence
            const d=value-t.value;
            changed.push({key,a:t.value,b:value});
            if(t.delta!=null){
                const x=t.delta;
                seen++;
                // Fit on twelve transitions, freeze, compare on the NEXT eight.
                if(t.n<12){
                    t.xx+=x*x;t.xy+=x*d;
                    if(t.n===11)t.candidate=Math.min(1.5,Math.max(-1,t.xy/t.xx));
                }else{
                    t.base+=Math.abs(d);
                    t.before+=Math.abs(d-t.weight*x);
                    t.after+=Math.abs(d-t.candidate*x);
                }
                if(++t.n===20){
                    trials++;
                    if(t.after<.99*Math.min(t.base,t.before)){t.weight=t.candidate;accepted++;}
                    t.n=t.xx=t.xy=t.base=t.before=t.after=0;
                }
            }
            t.delta=d;t.value=value;
        }
        // Separate namespace from the sealed catalogue exercises. Only one
        // new comparison waits for an ordinary language pass, never a queue.
        if(row.sky!=null&&row.sky!==omni.views.get(3)?.[0])
            omni.observe(3,[row.sky,gaiaCounts[row.sky],gaiaCounts[row.sky+1]]);
        if(changed.length){
            if(changed.some(t=>t.key==='e'||t.key==='n'))
                omni.observe(0,[-1,Math.round(row.values.e*100),Math.round(row.values.n*100)]);
            const {key,a,b}=changed[cursor++%changed.length];
            const x=Math.round(a*100),y=Math.round(b*100);
            if(x!==y)pending={group:'state',input:'@v:'+key+x+','+y+'=',target:y>x?'1':'0'};
        }
    }
    const summary=()=>name?name+' · '+seen+' övergångar · '+accepted+'/'+trials+' bättre prognoser':'Väntar på en aktiv vy.';
    function report(){
        const rows=[summary(),'Modellvärde → nästa förändrade prov i samma vy'];
        for(const [key,t] of tracks)if(t.value!=null){
            const next=t.value+(t.delta??0)*t.weight;
            const label=labels[key]??('Gaiafält · '+field.used+'/'+field.cells+' celler · log₁₀ täthet');
            rows.push(label+' · '+t.value.toFixed(4)+' → '+next.toFixed(4));
        }
        return rows.join('\n');
    }
    return {observe,report,summary,reset,get source(){return source;},get bytes(){return regions?.bytes??0;},
        take(){const row=pending;pending=null;return row;},stats:()=>({seen,trials,accepted})};
}
