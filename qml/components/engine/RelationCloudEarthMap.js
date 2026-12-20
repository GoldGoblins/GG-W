// The atlas and its transects read the same Earth that the camera visits.
// No raster tile server or second clock. Longitude is unwrapped in a
// viewport and normalised only when a new geographic sample is requested.
import {groundSite,current,weatherPoint} from './RelationCloudCosmos.js';
import {findPlace,mapPlaces,loadRoads} from './RelationCloudGeography.js';
import {geodesic,longitude,metresPerDegree} from './RelationCloudGeodesy.js';
import {earthLevel,elevation} from './RelationCloudSurface.js';
import {basinOf,lakeKind,findWater,channelLine,waterStage,localName,coastAt,coastalTile,waterTile,
    drainage,localCoverage,localLines,waterSite,waterBody} from './RelationCloudWaterways.js';
import {plumeAt,mouthText,waterMixture} from './RelationCloudEstuary.js';
import {underIce} from './RelationCloudSubglacialData.js';
import {coverWindow,coverColour,coverName} from './RelationCloudLandCover.js';
import {landsatLabel,landsatClass,waterWindow,openWaterIndex,inlandLabel,hydroLayer,reachRoute,reachInfo,atlasLines,observationsAt,observedLabel,channelCoverage,hydroLakeAt} from './RelationCloudHydroAtlas.js';
import {phaseDiagram,waterEnergy,zeroC,hydrostatic,iceDensity} from './RelationCloudThermodynamics.js';
import {weatherHistory} from './RelationCloudHistory.js';
import {lakeReference} from './RelationCloudHydrosphere.js';
import {lakeTemperatureLabel,prepareLakeTemperature} from './RelationCloudLakeTemperature.js';
import {sourceText,coastReading} from './RelationCloudCoastalHistory.js';
import {seaSurface,seaNormal,seaSource} from './RelationCloudOceanAtlas.js';
import {dateOf} from './RelationCloudEphemeris.js';

const clamp=(v,l,h)=>Math.max(l,Math.min(v,h));
const formats=[];
const fmt=(n,d=1)=>(formats[d]??=new Intl.NumberFormat('sv-SE',{maximumFractionDigits:d})).format(n);
// A subglacial lake is a point in the inventory, never an open-water mask.
export function underIceSample(i,space){
    const row=underIce[i];
    if(!row)return null;
    const [name,region,lat,lon,thickness,depth,area,volume,,,activity]=row;
    const p={name:name||'Isvattensjö '+(i+1),lon,lat,region,thickness,depth,area,volume,activity,index:i+1};
    const weather=weatherHistory(space?.days??0,lon,lat,space?.physics?.projection);
    const z=elevation('jorden',lon,lat);
    const air=weather.pressure*Math.exp(-Math.max(0,z)*9.81/(287.05*weather.air));
    if(thickness!=null){
        const pressure=hydrostatic(air,iceDensity,thickness);
        Object.assign(p,{pressure,melting:phaseDiagram(pressure).freeze,
            bottom:depth?hydrostatic(pressure,1000,depth):null});
    }
    return p;
}
export function underIceReport(query='',space){
    const key=query.toLowerCase().trim().replace('vostoksjön','vostok');
    if(!key)return {message:'Livingstone m.fl. · 773 sjöar under is · 675 i Antarktis, 64 på Grönland och 34 på andra platser\n'+
        '638 poster har en entydig numerisk istjocklek. Kartan visar fyndpunkter, inga antagna strandlinjer.\n'+
        '@underis Vostok · @underis 12 · @underis Island · @underis nära'};
    const places={grönland:'greenland',island:'iceland',antarktis:'antarctica',schweiz:'switzerland'};
    const rows=[];
    let i=Number(key)-1;
    if(key==='nära'){
        const here=target(space,'');
        if(!here)return {message:'Välj en plats på jorden först.'};
        i=-1;
        let best=Infinity;
        for(const [j,row] of underIce.entries()){
            const distance=geodesic(here,{lon:row[3],lat:row[2]}).distance;
            if(distance<best){best=distance;i=j;}
        }
    }else if(!Number.isInteger(i)){
        for(const [j,r] of underIce.entries()){
            if(r[0].toLowerCase()===key){i=j;break;}
            if((places[key]??key)===r[1].toLowerCase()||r[0].toLowerCase().includes(key))rows.push(j);
        }
        if(!Number.isInteger(i)&&rows.length===1)i=rows[0];
        if(!Number.isInteger(i)&&key==='vostok')i=1;
    }
    const p=underIceSample(i,space);
    if(!p){
        if(!rows.length)return {message:'Ingen sådan post. Prova @underis Vostok eller @underis 1–773.'};
        return {message:rows.length+' träffar · välj @underis följt av nummer\n'+rows.map(j=>{
            const r=underIce[j];return (j+1)+' · '+(r[0]||r[1])+' · '+r[2]+'°, '+r[3]+'°';
        }).join('\n')};
    }
    return {centre:{...p,width:Math.max(20,Math.sqrt(p.area||0)*2.5),ice:true},
        message:[p.name+' · '+p.region+' · under is · '+coords(p),
            p.thickness?'Istäcke '+fmt(p.thickness)+' m · beräknat överlagringstryck '+fmt(p.pressure/1e6,3)+' MPa':
                'Entydig istjocklek saknas. Ingen tryckskattning.',
            p.melting?'Smältpunkt för rent vatten ≈ '+fmt(p.melting-zeroC,3)+' °C · '+fmt(p.melting,3)+' K':'',
            p.area?'Rapporterad yta '+fmt(p.area,3)+' km²':'',
            p.bottom?'Om iskolumnen sträcker sig över största djupet '+fmt(p.depth)+' m ger modellen '+fmt(p.bottom/1e6,3)+' MPa vid bottnen.':'',
            'Livingstone m.fl. (2022) · IAPWS · antaget 917 kg/m³ is. Smältpunkten är ingen mätning av vattnets temperatur.',
            'Markören visar läget under isen. Besök går till ytan.'].filter(Boolean).join('\n')};
}
export async function prepareWater(space,query,keepGoing=()=>true){
    const head=/^(vatten|sjö|bäck|å|älv|flod|vattendrag|jorden|karta|mynning|flödesväg|profil|sjöar)(?: +(.+))?$/.exec(query);
    if(!head||query==='vatten auto')return;
    const tail=(head[2]??'').replace(/^(?:flödesväg|mynning|vatten|satellit|landsat|grwl|marktäcke|växtlighet|längs)(?: +|$)/,'').split(/→|->| +via +/)[0].trim();
    if(head[1]==='sjöar'){
        if(/^(?:satellit|glakes)(?: |$)/.test(head[2]??''))await hydroLayer('Observed');
        else await openWaterIndex(/^ranta10/.test(tail));
        return;
    }
    if(['hela','världen','värld'].includes(tail))return;
    const term=head[1]==='sjö'?query:tail;
    let centre=term?target(space,term):target(space,'');
    if(!centre||/^(?:sjö |sjö$)/.test(term)){
        await openWaterIndex(true);
        centre=target(space,term);
    }
    if(!centre||!keepGoing())return;
    await waterWindow(centre.lon,centre.lat,22,22,head[1]==='karta'?'map':'scene');
    const flow=/^(?:karta +)?(?:flödesväg|mynning)(?: |$)/.test(query);
    if(!keepGoing())return;
    if(!flow){
        // Linked gauges can start an experiment on a tributary/outlet
        // far from the reference lake. Visiting the lake first must not
        // change the temperature of the basin at launch.
        if(head[1]!=='karta'&&head[1]!=='profil'){
            const p=waterSite(centre.lon,centre.lat);
            const key=p?.width&&basinOf(p);
            const ref=typeof key==='string'&&findWater(key);
            if(lakeKind(ref))await waterWindow(ref.lon,ref.lat,2,2,'basin');
        }
        return;
    }
    const picked=target(space,term);
    if(!picked)return;
    const site=waterSite(picked.lon,picked.lat);
    if(drainage(picked.key?picked:site)||/ +via +/.test(query))return;
    const lake=site&&!site.width&&site.kind!=='ocean'?site:null;
    const title=picked.name||site?.name||'Vald punkt';
    if(lake?.endorheic)return {message:title+' · sluten sjö med tillflöde och utan ytutlopp. '+inlandLabel(lake)};
    let start=picked;
    if(lake&&!picked.width){
        if(!lake.outlet)return {message:title+' · sjön saknar säker utloppspunkt i det här underlaget.'};
        start=lake.outlet;
        await waterWindow(start.lon,start.lat,16,16,'outlet');
    }
    const track=await reachRoute(start,keepGoing);
    if(!track)return;
    const end=track.tail.caspian?'Kaspiska havet':track.sea?'kusten':'slutet bäcken';
    return {site:{...picked,name:title},track,path:title+' → '+end,
        note:'RiverATLAS · '+fmt(track.reaches,0)+' sträckor · '+km((picked.snap??0)+track.snap)+
            ' från '+(lake?'sjöns utloppspunkt':picked.snap?'namnposition':'vald punkt')+' till mittlinjen'+
            (track.dry?' · '+track.dry+' med noll i modellerat årsmedel':'')+
            '\n'+reachInfo(track.start)+'\nSlutpunkt '+coords(track.mouth)+
            (track.tail.caspian?' · höjd enligt HydroLAKES (−29 m)':'')+
            '\nHuvudfåra från startpunkten. Modellerad höjd och vattenföring, ej uppmätt restid.'};
}
const coords=p=>fmt(p.lat,4)+'° '+fmt(p.lon,4)+'°';
const km=m=>m>=1000?fmt(m/1000,m<10000?2:1)+' km':fmt(m,1)+' m';
export const toPlace=p=>'@jorden '+p.lat.toFixed(7)+' '+p.lon.toFixed(7);
function target(space,key){
    if(key){
        const name=key.toLowerCase().trim().replace(/^(?:jorden|vatten) +/,'');
        return findWater(name)??findPlace(name);
    }
    if(space&&current(space)?.name==='jorden'&&space.skimming){
        const {lon,lat}=groundSite(space);
        return {lon,lat,name:space.site||'Här'};
    }
    return null;
}
// A drainage profile follows the map polyline, including the regulated
// drops. Distances use WGS 84 and sampling stays on the channel axis
// even when a long chord would otherwise leave a narrow river.
function waterPath(space,text=''){
    const [query,arm]=text.trim().split(/\s+via\s+/i);
    const here=query?null:target(space,'');
    const site=query?findWater(query):here&&waterSite(here.lon,here.lat);
    const branch=arm?findWater(arm)?.name||arm:'';
    const track=drainage(site,branch);
    if(!track||track.points.length<2)return {message:
        'Ingen säker träff i SVAR eller RiverATLAS. Prova @flödesväg Amazonas eller @flödesväg Klarälven via Nordre älv.'};
    if(arm&&!track.selected)return {message:'Grenen '+arm+' finns inte längs den valda vägen.'};
    const names=track.names.filter((n,i)=>n!==site.name&&i===track.names.indexOf(n));
    const steps=names.length<5?names:[...names.slice(0,2),'…',...names.slice(-2)];
    const path=[site.name,...steps].join(' → ');
    const mouth=track.mouth&&waterSite(track.mouth.lon,track.mouth.lat);
    const end=track.sea?mouth?.name||'havet':'sista kända förbindelsen';
    const options=track.forks.flatMap(f=>f.choices.filter(n=>n&&n!==f.chosen&&!names.includes(n)));
    const note='SMHI SVAR 2016:8 · '+fmt(track.reaches,0)+' sträckor · '+
        fmt(track.forks.length,0)+' förgreningar'+(track.uncertain?' · '+track.uncertain+' osäkra länkar':'')+
        (options.length?'\nAlternativ gren vid förgrening · '+[...new Set(options)].slice(0,3).join(', '):'')+
        '\nEn väg i kartan. Fördelning av flöde och restid kräver en hydraulisk modell.';
    return {site,track,path:path+' → '+end,note,mouth};
}

export function drainageProfile(space,name,prepared){
    const res=prepared??waterPath(space,name);
    if(!res.track)return res;
    return riverProfile(space,name,res);
}
export function drainageMap(space,name,atMouth=false,prepared){
    const res=prepared??waterPath(space,name);
    if(!res.track)return res;
    const {track,mouth,path,site,note}=res;
    if(atMouth&&!track.sea&&!track.global)return {message:path+'\nHär saknas en kartlagd förbindelse till havet.'};
    const goal=mouth??track.points.at(-1);
    let centre;
    if(atMouth)centre={name:(track.sea?'Mynning · ':'Slutpunkt · ')+(mouth?.name||site.name),lon:goal.lon,lat:goal.lat,width:14};
    else{
        let min=90,max=-90,left=180,right=-180;
        for(const p of track.points){
            min=Math.min(min,p.lat);max=Math.max(max,p.lat);
            left=Math.min(left,p.lon);right=Math.max(right,p.lon);
        }
        const lat=.5*(max+min),{dx,dy}=metresPerDegree(lat);
        const width=clamp(.00126*Math.max(dx*(right-left),dy*(max-min)/.64),4,40080);
        centre={name:'Flödesväg · '+site.name,lon:(left+right)*.5,lat,width};
    }
    centre.route=track.points;
    centre.selected=goal;
    return {centre,message:path+'\n'+note+'\nKlicka på kartan för att läsa av. Välj Besök för att fortsätta där.'};
}

function riverProfile(space,name,res=null){
    const candidate=res?.site||findWater(name);
    const site=!res&&candidate?.source==='RiverATLAS'?findWater(name,false):candidate;
    const line=res?.track.points||(site?.width&&channelLine(site.key));
    if(!line?.length)return {message:'Välj ett vattendrag, till exempel @profil längs Göta älv.'};
    const values=[],compare=[],labels=[],times=[],points=[],position=[];
    let distance=0,key=0,stage=0,body=null;
    for(let i=1;i<line.length;i++){
        const a=line[i-1],b=line[i],length=geodesic(a,b)?.distance;
        if(!length)continue;
        if(key!==(b.key??site.key)){
            key=b.key??site.key;
            body=b.reach??waterBody(key);
            stage=waterStage(space,key);
        }
        const count=Math.ceil(length/(res?.track.global?Math.max(150,res.track.length/10):Math.max(150,site.size)));
        for(let j=times.length?1:0;j<=count;j++){
            const t=j/count;
            const p={lon:longitude(a.lon+t*longitude(b.lon-a.lon)),lat:a.lat+(b.lat-a.lat)*t};
            const d=distance+t*length,z=a.level+(b.level-a.level)*t;
            times.push(points.length);labels.push(km(d)+(b.reach?' · '+fmt(b.reach.throughput,1)+' m³/s':res?' · '+body.name:''));position.push(d);points.push(p);
            values.push(z-body.depth);compare.push(stage+z);
        }
        distance+=length;
    }
    if(!distance)return {message:'Linjen saknar mätbar längd.'};
    const title=res?.path||site.name+' · längs vattendraget';
    return {title,labels,values,compare,times,points,position:position.map(d=>d/distance),unit:'m',
        jumpLabel:'Besök punkten',primary:'Modellbotten',compareName:'Vattenyta',
        message:title+' · '+km(distance)+' · WGS 84\nFrån '+fmt(compare[0],2)+' till '+
            fmt(compare.at(-1),2)+' m över havet · fall ≈ '+fmt(compare[0]-compare.at(-1),2)+
            ' m\nKartlagd sträcka · modellerad bredd och botten. Flera kartsegment kan ha samma namn.'+
            (res?'\n'+res.note:site.source==='SMHI SVAR'?'\nSMHI SVAR 2016:8 · @flödesväg '+site.name:'')+
            (!res&&site.name==='Göta älv'?'\nVargön, Trollhättan och Lilla Edet · fortsätt i @profil längs Nordre älv eller @profil längs Göteborgsgrenen':'')};
}
export function profile(space,arg){
    const help='@profil Vänern → Göteborg · @profil Tokyo från din nuvarande plats · ange latitud före longitud';
    if(!arg)return {message:help+' · @profil längs Göta älv'};
    const along=/^längs +(.+)$/i.exec(arg);
    if(along)return riverProfile(space,along[1]);
    const parts=arg.trim().split(/\s*(?:→|->|\btill\b)\s*/);
    if(parts.length>2)return {message:help};
    const a=target(space,parts.length===2?parts[0]:''),b=target(space,parts.at(-1));
    const route=geodesic(a,b);
    if(!route||route.distance<.05)return {message:'Välj två skilda platser på jorden. '+help};
    const n=Math.max(64,Math.min(900,Math.ceil(route.distance/150)));
    const times=[],labels=[],values=[],compare=[],points=[];
    const wet={};
    for(let i=0;i<=n;i++){
        const d=route.distance*i/n;
        const p=i===0?a:i===n?b:route.at(d);
        earthLevel(p.lon,p.lat,space,0,wet);
        labels.push(km(d));
        times.push(i);points.push(p);
        values.push(wet.z);
        compare.push(wet.key?wet.level:null);
    }
    const title=a.name+' → '+b.name;
    return {title,labels,values,compare,times,points,unit:'m',jumpLabel:'Besök punkten',
        primary:'Mark/botten',compareName:'Vattenyta',message:title+' · '+km(route.distance)+
        ' · inledande bäring '+fmt(route.bearing)+'°\nWGS 84 · prov var '+km(route.distance/n)+
        ' · blå mark/botten · gul vattenyta\nLägst '+fmt(Math.min(...values))+' m · högst '+
        fmt(Math.max(...values))+' m · små vattendrag och toppar kan falla mellan proven.'};
}
export function mapCentre(space,query=''){
    const layer=/^(satellit|landsat|grwl|marktäcke|växtlighet)(?: |$)/.exec(query)?.[1];
    if(layer){
        const p=mapCentre(space,query.slice(layer.length).trim());
        if(!p)return null;
        const mode=layer==='grwl'?'landsat':layer==='växtlighet'?'marktäcke':layer;
        return {...p,mode,width:p.width<40080?Math.min(mode==='marktäcke'?72:mode==='landsat'?30:300,p.width):p.width};
    }
    const world=['världen','hela','jorden','värld'].includes(query);
    const p=world?null:target(space,query);
    if(!world&&query&&!p)return null;
    return p?{name:p.name,lon:p.lon,lat:p.lat,width:p.width?35:p.kind==='ocean'?1100:p.size?
        clamp(Math.sqrt(p.size)*5,32,650):160}:{name:'Jorden',lon:0,lat:0,width:40080};
}
export function windowOf(centre,w,h){
    const lon=longitude(centre.lon);
    const width=clamp(centre.width,4,40080);
    const {dx,dy}=metresPerDegree(centre.lat);
    const deltaY=Math.min(180,width*1000*h/(w*dy));
    const deltaX=Math.min(360,width*1000/Math.max(1,dx,dy*width/40080));
    const lat=clamp(centre.lat,deltaY/2-90,90-deltaY/2);
    return {lon,lat,width,deltaX,deltaY,w,h,
        // Physical footprint limits which outlines a screen pixel can resolve.
        spacing:Math.max(deltaX*dx/w,deltaY*dy/h),
        place:(x,y)=>({lon:longitude(lon+(x/w-.5)*deltaX),lat:lat+(.5-y/h)*deltaY}),
        x:u=>w*(.5+longitude(u-lon)/deltaX),y:v=>h*(.5-(v-lat)/deltaY)};
}
const land=[[0,116,149,104],[250,146,156,111],[700,179,161,120],[1600,164,132,107],
    [3100,143,122,118],[4600,196,185,173],[6500,244,242,235]];
const bathy=[[0,100,196,203],[50,70,166,183],[200,48,128,165],[1500,31,86,129],
    [4500,19,52,90],[8000,10,26,54]];
const temperatures=[[-2,57,76,151],[3,62,132,192],[10,56,180,185],[17,218,216,145],
    [25,246,159,89],[32,181,64,61]];
const salts=[[0,116,200,234],[10,64,157,191],[25,61,169,149],[33,245,226,154],
    [35,239,153,76],[38,147,73,125]];
// A screen stencil avoids attributing sub-pixel wind features to a
// 48 × 24 climate field. Point queries still use the original analysis.
const atmosphere={
    luft:{name:'Lufttemperatur',legend:'−50…45 °C',read:q=>q.air-273.15,
        ramp:[[-50,109,66,156],[-24,55,102,172],[-8,67,179,210],[0,194,228,228],
            [12,84,191,129],[22,234,201,97],[32,232,115,72],[45,128,40,67]]},
    vind:{name:'Vind',legend:'0…18 m/s',read:q=>Math.hypot(q.east,q.north),
        ramp:[[0,31,43,78],[2,34,92,129],[5,30,167,174],[8,87,196,141],
            [12,241,213,101],[18,220,91,67]]},
    regn:{name:'Nederbörd',legend:'0…30 mm/d',read:q=>q.rain,
        ramp:[[0,70,62,54],[.2,105,107,93],[1,99,170,138],[3,52,174,197],
            [6,43,126,207],[12,98,68,181],[30,223,140,231]]},
    moln:{name:'Molntäcke',legend:'0…100 %',read:q=>q.cover*100,
        ramp:[[0,12,43,77],[25,51,95,142],[50,104,144,177],[75,170,194,213],[100,247,247,243]]},
    havsis:{name:'Havsis',legend:'0…100 %',read:q=>q.ice*100,
        ramp:[[0,18,55,94],[10,32,118,167],[30,64,179,189],[70,148,212,226],[100,250,247,252]]}
};
function weatherStencil(v,space,layer){
    const step=5,n=Math.ceil(v.w/step)+1;
    let a,b,first=-step;
    const line=y=>{
        const values=new Float32Array(n);
        for(let i=0;i<n;i++){
            const p=v.place(i*step,Math.min(v.h,y));
            values[i]=layer.read(weatherPoint(space,p.lon,p.lat));
        }
        return values;
    };
    return (x,y)=>{
        if(y>=first+step){
            first+=step;a=b??line(0);b=line(first+step);
        }
        const u=x/step,i=Math.floor(u),t=u-i,f=(y-first)/Math.min(step,v.h-first);
        return (a[i]*(1-t)+a[i+1]*t)*(1-f)+(b[i]*(1-t)+b[i+1]*t)*f;
    };
}
function windLayer(ctx,v,space){
    ctx.save();ctx.beginPath();
    for(let y=21;y<v.h-30;y+=29)for(let x=14;x<v.w-12;x+=30){
        const p=v.place(x,y),q=weatherPoint(space,p.lon,p.lat);
        const speed=Math.hypot(q.east,q.north);
        if(speed<.15)continue;
        // Project a physical tangent into local pixel coordinates.
        const {dx,dy}=metresPerDegree(p.lat);
        const a=q.east*v.w/(Math.max(1,dx)*v.deltaX),b=-q.north*v.h/(dy*v.deltaY);
        const h=Math.hypot(a,b),u=a/h,r=b/h,l=3+Math.min(7,speed*.85);
        ctx.moveTo(x-u*l,y-r*l);ctx.lineTo(x+u*l,y+r*l);
        ctx.moveTo(x+u*(l-3.5)-r*2,y+r*(l-3.5)+u*2);
        ctx.lineTo(x+u*l,y+r*l);ctx.lineTo(x+u*(l-3.5)+r*2,y+r*(l-3.5)-u*2);
    }
    ctx.lineWidth=3.4;ctx.strokeStyle='#0c2434a6';ctx.stroke();
    ctx.lineWidth=1.35;ctx.strokeStyle='#e3f7ffec';ctx.stroke();ctx.restore();
}
function colour(pixels,k,ramp,t,shade){
    let j=1;
    while(j<ramp.length-1&&t>ramp[j][0])j++;
    const a=ramp[j-1],b=ramp[j],q=clamp((t-a[0])/(b[0]-a[0]),0,1);
    for(let c=1;c<=3;c++)pixels[k+c-1]=(a[c]+(b[c]-a[c])*q)*shade;
    pixels[k+3]=255;
}
const simulated=m=>m==='provsalt'||m==='provtemp';
const surfaceT=m=>m==='temperatur'||m==='provtemp';
export function seaPoint(lon,lat,space,temperature=true){
    const t=space?.days??0,p=space?.physics?.projection;
    const weather=temperature?weatherHistory(t,lon,lat,p):null;
    const ref=seaSurface(lon,lat,t,weather?.skin,p);
    const runs=space?.physics?.water;
    const key=runs?.length?basinOf({kind:'ocean',lon,lat}):null;
    const state=runs?.find(r=>r.key===key&&r.time===Math.round(t*86400))?.now;
    const plume=state||space?.water?null:plumeAt(space,lon,lat);
    let S=space?.water?.[1]??ref?.S,T=space?.water?.[0]??ref?.actual;
    if(state?.boxes.sea?.v){
        const q=state.boxes.sea;
        S=clamp(q.salt/q.v,0,40);
        T=waterEnergy(q.skin,phaseDiagram(state.p??101325,S)).T-zeroC;
    }else if(plume){
        S??=plume.S;
        if(temperature)T=waterMixture(plume,weather?.pressure??101325,zeroC+(T??plume.m.T),S).T-zeroC;
        S+=plume.weight*(plume.S-S);
    }
    return {S,T,plume,ref};
}
const riverColour={255:0x36deff,180:0x397de3,126:0x54f1b1,86:0xffb550};
export function sampleMap(view,days=0,mode='terräng',world=null,cover=null){
    // Pin the stage throughout a progressive draw even during playback.
    const space={days,storm:world?.storm,water:world?.water,physics:{storms:world?.physics?.storms,projection:world?.physics?.projection,
        water:world?.physics?.water?.map(({key,time,now})=>({key,time,now}))}};
    const {w,h,spacing}=view;
    const pixels=new Uint8ClampedArray(w*h*4);
    const wet={},area={},count=w*h;
    const z=new Float32Array(count),type=new Uint8Array(count),tint=new Float32Array(count);
    const sky=atmosphere[mode],sample=sky?weatherStencil(view,space,sky):null;
    const detailed=spacing<15000;
    const axis=new Float64Array(w);
    for(let i=0;i<w;i++)axis[i]=view.place(i+.5,0).lon;
    let row=0;
    function next(rows=8){
        const last=Math.min(h,row+rows);
        for(;row<last;row++){
            const lat=view.place(0,row+.5).lat;
            for(let i=0,k=row*w;i<w;i++,k++){
                const lon=axis[i],height=elevation('jorden',lon,lat);
                if(detailed){
                    earthLevel(lon,lat,space,spacing,wet,height);
                    coastAt(lon,lat,area);
                    z[k]=wet.z;
                    type[k]=wet.key>0?2:area.glacier?3:area.shelf?4:wet.key<0?1:0;
                }else{
                    z[k]=height;
                    type[k]=height<0?1:0;
                }
                if(mode==='marktäcke')tint[k]=cover?.sample(lon,lat,null,view.width>110)??0;
                else if(mode==='landsat')tint[k]=view.width<=350?landsatClass(lon,lat):0;
                else if(sky)tint[k]=sample(i+.5,row+.5);
                else if(mode!=='terräng'&&type[k]===1){
                    const norm=simulated(mode)?seaPoint(lon,lat,space,surfaceT(mode)):seaNormal(lon,lat,days);
                    tint[k]=(surfaceT(mode)?norm?.T:norm?.S)??NaN;
                }
            }
        }
        return row===h;
    }
    function finish(){
        if(row!==h)throw Error('Incomplete map');
        for(let j=0,k=0;j<h;j++){
            const {dx,dy}=metresPerDegree(view.place(0,j+.5).lat);
            const sx=Math.max(1800,dx*view.deltaX/w),sy=Math.max(1800,dy*view.deltaY/h);
            for(let i=0;i<w;i++,k++){
                const east=(z[i===w-1?k:k+1]-z[i?k-1:k])*3.6/sx;
                const south=(z[j===h-1?k:k+w]-z[j?k-w:k])*3.6/sy;
                const light=clamp(.65+(.36+.35*(east+south))/Math.hypot(1,east,south),.54,1.32);
                if(mode==='marktäcke'||mode==='landsat'){
                    const paint=mode==='marktäcke'?coverColour[tint[k]]:riverColour[tint[k]];
                    if(paint){
                        const a=mode==='marktäcke'?light:1;
                        pixels[k*4]=(paint>>16)*a;pixels[k*4+1]=(paint>>8&255)*a;
                        pixels[k*4+2]=(paint&255)*a;pixels[k*4+3]=255;
                    }else colour(pixels,k*4,type[k]?bathy:land,type[k]?-z[k]:z[k],light*.38);
                }
                else if(sky&&(mode!=='havsis'||type[k]===1)){
                    const coast=i>0&&type[k-1]!==type[k]||j>0&&type[k-w]!==type[k];
                    const shade=coast?.48:clamp((type[k]===0?.85:1)*(.5+light*.5),.65,1.2);
                    colour(pixels,k*4,sky.ramp,tint[k],shade);
                }else if(type[k]===2)colour(pixels,k*4,bathy,78,1.06);
                else if(type[k]>=3)colour(pixels,k*4,land,6500,light*(type[k]===4?.93:1.04));
                else if(type[k]===0)colour(pixels,k*4,land,z[k],light*(mode==='terräng'?1:.61));
                else if(mode==='terräng')colour(pixels,k*4,bathy,-z[k],light);
                else if(Number.isFinite(tint[k]))colour(pixels,k*4,surfaceT(mode)?temperatures:salts,tint[k],1);
                else pixels.set([42,52,70,255],k*4);
            }
        }
        return pixels;
    }
    return {next,finish};
}

function annotation(ctx,v,roads,mode,space,course){
    const {w,h,lat,lon,deltaX,deltaY,spacing}=v;
    ctx.save();ctx.beginPath();ctx.rect(0,0,w,h);ctx.clip();ctx.lineJoin='round';
    const blocked=[[0,h-27,w,h],[w-40,0,w,31]];
    const offers=[];
    if(roads&&deltaX<1.9&&deltaY<1.9){
        ctx.beginPath();
        roads(lon,lat,(x,y,a,b)=>{
            if(Math.abs(v.x(x)-v.x(a))>w*.8)return;
            ctx.moveTo(v.x(x),v.y(y));ctx.lineTo(v.x(a),v.y(b));
        });
        ctx.lineWidth=2;ctx.strokeStyle='#2c272049';ctx.stroke();
        ctx.lineWidth=1;ctx.strokeStyle='#ffe2a8c9';ctx.stroke();
    }
    const mapClasses=mode==='landsat'||mode==='marktäcke';
    if(!mapClasses&&deltaX*deltaY<640){
        const y0=Math.floor(lat-deltaY/2),x0=Math.floor(lon-deltaX/2);
        for(let y=y0;y<=Math.min(89,Math.floor(lat+deltaY/2));y++)
        for(let x=x0;x<=Math.floor(lon+deltaX/2);x++){
            const start=w*(.5+(x-lon)/deltaX);
            ctx.save();ctx.beginPath();ctx.rect(start,v.y(y+1),w/deltaX,h/deltaY);ctx.clip();
            const tile=waterTile(x,y),marine=coastalTile(x,y);
            for(const {line,stride,width,name,kind} of [...tile.paths,...marine.paths]){
                const coral=kind==='reef';
                if(!coral&&width<spacing*.016)continue;
                ctx.beginPath();
                let linked=false;
                for(let i=0;i<line.length;i+=stride){
                    const px=start+w*(line[i]-longitude(x))/deltaX,py=v.y(line[i+1]);
                    if(!coral&&spacing<=650&&localCoverage(line[i],line[i+1])){linked=false;continue;}
                    if(v.width<=350&&!coral&&kind!=='canal'&&kind!=='seasonal'&&channelCoverage(line[i],line[i+1])){
                        if(name&&px>0&&px<w&&py>0&&py<h&&i===stride*Math.floor(line.length/stride/2))
                            offers.push({name,x:px,y:py,width});
                        linked=false;continue;
                    }
                    if(!linked)ctx.moveTo(px,py);
                    else ctx.lineTo(px,py);
                    linked=true;
                    if(!coral&&i===stride*Math.floor(line.length/stride/2)&&name&&
                        px>0&&px<w&&py>0&&py<h)offers.push({name,x:px,y:py,width});
                }
                ctx.strokeStyle=coral?'#ffe5ae':kind==='canal'?'#95e0dc':'#6dc8f6';
                ctx.lineWidth=coral?1.5:clamp(width/spacing,.85,4);
                if(kind==='seasonal')ctx.setLineDash([3,3]);
                ctx.stroke();
                if(kind==='seasonal')ctx.setLineDash([]);
            }
            ctx.restore();
        }
    }
    if(!mapClasses&&v.width<=350){
        atlasLines(v,false,(body,parts)=>{
            if(localCoverage(body.lon,body.lat)||body.survey&&body.width>spacing*.9)return;
            ctx.beginPath();
            for(const line of parts){
                let last=-Infinity;
                for(let j=0;j<line.length;j+=2){
                    const x=v.x(line[j]/1e5),y=v.y(line[j+1]/1e5);
                    if(Math.abs(x-last)>Math.max(w,180*w/deltaX))ctx.moveTo(x,y);
                    else ctx.lineTo(x,y);
                    last=x;
                }
            }
            ctx.lineWidth=clamp(body.width/spacing,.65,3);
            ctx.strokeStyle=body.throughput>0?'#64caf8be':'#867e69bb';
            ctx.stroke();
        });
        if(mode==='satellit')atlasLines(v,true,(body,parts)=>{
            ctx.beginPath();
            const weight=clamp(body.weighted/body.area,0,1);
            for(const line of parts){
                let last=-Infinity,xx,yy;
                for(let j=0;j<line.length;j+=2){
                    const x=v.x(line[j]/1e5),y=v.y(line[j+1]/1e5);
                    if(Math.abs(x-last)>Math.max(w*2,360*w/deltaX*.5))ctx.moveTo(x,y);
                    else if(j===line.length-2||Math.abs(x-xx)+Math.abs(y-yy)>.45)ctx.lineTo(x,y);
                    else continue;
                    xx=x;yy=y;last=x;
                }
                ctx.closePath();
            }
            ctx.fillStyle='rgba(53,226,226,'+(.09+.45*weight)+')';
            ctx.fill('evenodd');ctx.lineWidth=1.1;ctx.strokeStyle='#ffbd78e5';ctx.stroke();
        });
    }
    if(!mapClasses)localLines(v,(points,kind,name,width,marked)=>{
        ctx.beginPath();
        let best=Infinity,at;
        for(const p of points){
            const x=v.x(p.lon),y=v.y(p.lat);
            ctx.lineTo(x,y);
            if(name&&x>0&&x<w&&y>0&&y<h){
                const d=(x-.5*w)**2+(y-.5*h)**2;
                if(d<best){best=d;at={x,y};}
            }
        }
        if(at)offers.push({name,width,...at});
        if(!marked){
            ctx.strokeStyle=kind==='canal'?'#95e0dc':'#6dc8f6';
            ctx.lineWidth=clamp(width/spacing,.85,4);
            ctx.stroke();
        }
    });
    if(mode==='vind')windLayer(ctx,v,space);
    if(course){
        ctx.beginPath();
        for(const p of course)ctx.lineTo(v.x(p.lon),v.y(p.lat));
        ctx.lineWidth=4;ctx.strokeStyle='#132944cd';ctx.stroke();
        ctx.lineWidth=2;ctx.strokeStyle='#ffdf74';ctx.stroke();
        const head=course[0];
        ctx.beginPath();ctx.arc(v.x(head.lon),v.y(head.lat),4,0,Math.PI*2);
        ctx.fillStyle='#ffdf74';ctx.fill();
    }
    // Place larger settlements and waterways first, respecting the
    // available screen space and previously occupied label boxes.
    ctx.textBaseline='middle';ctx.textAlign='left';ctx.lineWidth=3.25;
    const used=new Set();
    function label(name,x,y,water=false){
        if(used.has(name)||y<9||y>h-9||x<4)return;
        ctx.font=water?'italic 12px sans-serif':'600 11px sans-serif';
        const right=x+ctx.measureText(name).width+11;
        if(right>w-4||blocked.some(([a,b,c,d])=>right>=a&&x-6<=c&&y+10>=b&&y-10<=d))return;
        if(!water){
            ctx.beginPath();ctx.arc(x,y,2,0,Math.PI*2);ctx.strokeStyle='#182a38db';ctx.stroke();
            ctx.fillStyle='#ffedcf';ctx.fill();
        }
        ctx.strokeStyle='#0c2434c9';ctx.strokeText(name,x+5,y);
        ctx.fillStyle=water?'#b4eaff':'#fff4d9';ctx.fillText(name,x+5,y);
        used.add(name);blocked.push([x-6,y-9,right,y+9]);
    }
    for(const o of mapPlaces(lon,lat,deltaX,deltaY).slice(0,40))label(o.name,v.x(o.lon),v.y(o.lat));
    for(const p of offers.sort((a,b)=>b.width-a.width))label(p.name,p.x,p.y,true);
    const smallLegend=mapClasses&&w<366;
    const bar=h-(smallLegend?19:0);
    ctx.fillStyle='#0e1e2bd9';ctx.fillRect(0,bar-24,w,h-bar+24);
    ctx.font='11px sans-serif';ctx.fillStyle='#e7faff';
    // Horizontal scale is local to the latitude at the map centre.
    const metre=metresPerDegree(lat).dx*deltaX/w;
    const power=10**Math.floor(Math.log10(Math.max(.01,metre*w*.2)));
    const dist=[5,2,1].map(m=>power*m).find(d=>d<=metre*w*.2)??power;
    const pixels=dist/Math.max(1e-8,metre);
    ctx.fillRect(9,bar-13,pixels,2);ctx.fillRect(9,bar-17,1,6);ctx.fillRect(8+pixels,bar-17,1,6);
    ctx.fillText(km(dist),pixels+15,bar-12);
    if(mapClasses){
        const labels=mode==='landsat'?[[255,'Flod'],[180,'Sjö'],[126,'Delta'],[86,'Kanal']]:
            [[112,'Skog'],[30,'Gräs'],[40,'Åker'],[50,'Bebyggt']];
        let at=smallLegend?9:w-228;
        for(const [code,label] of labels){
            ctx.fillStyle='#'+(mode==='landsat'?riverColour[code]:coverColour[code]).toString(16).padStart(6,'0');
            ctx.fillRect(at,h-16,8,8);
            ctx.fillStyle='#f0fbff';ctx.fillText(label,at+11,h-12,44);at+=54;
        }
    }else{
    const ramp=atmosphere[mode]?.ramp??(surfaceT(mode)?temperatures:mode==='salt'||mode==='provsalt'?salts:bathy);
    const offset=w-108;
    for(let i=0;i<ramp.length;i++){
        const [,r,g,b]=ramp[i];
        ctx.fillStyle='rgb('+r+','+g+','+b+')';
        ctx.fillRect(offset+Math.floor(i*42/ramp.length),h-16,Math.ceil(42/ramp.length),8);
    }
    ctx.fillStyle='#e7faff';ctx.fillText(atmosphere[mode]?.legend??(surfaceT(mode)?'−2…32 °C':mode==='salt'||mode==='provsalt'?'0…38 g/kg':'0…8 km'),offset+46,h-12,59);
    }
    ctx.textAlign='center';ctx.font='bold 11px sans-serif';
    ctx.strokeStyle='#13202cbb';ctx.lineWidth=3;ctx.strokeText('N',w-15,14);ctx.fillText('N',w-15,14);
    ctx.restore();
}
export function mapPoint(p,space,mode='terräng',cover=null,coarse=false){
    if(mode==='landsat')return coords(p)+' · '+landsatLabel(p.lon,p.lat);
    if(mode==='marktäcke'){
        const info={};
        const k=cover?.sample(p.lon,p.lat,info,coarse);
        return coords(p)+' · '+(info.valid?coverName(k)+(info.coarse?
            ' · dominerande klass, skog '+Math.round(100*info.tree)+' % av klassade pixlar':
            ' · ursprunglig ruta'):'saknar marktäckedata här');
    }
    if(mode==='satellit'){
        const rows=observationsAt(p.lon,p.lat);
        return [mapPoint(p,space,'terräng'),...(rows.length?rows.map(observedLabel):[observedLabel(null)])].join('\n');
    }
    const wet=earthLevel(p.lon,p.lat,space),area=coastAt(p.lon,p.lat);
    const type=wet.key<0?wet.seaName||area.name||'Hav':localName(wet.key)||(wet.localSlope?'Vattendrag':'Sjö');
    const region=area.shelf?' · kartlagd shelfis':area.glacier?' · kartlagt glaciärområde':'';
    const location=type+region+' · '+coords(p)+(wet.regional?' · SMHI SVAR':'');
    const depth=wet.key?'Vattenyta '+fmt(wet.level,2)+' m · botten ≈ '+fmt(wet.z)+' m · djup ≈ '+fmt(wet.depth)+' m':
        'Mark ≈ '+fmt(wet.z)+' m';
    if(atmosphere[mode]){
        const q=weatherPoint(space,p.lon,p.lat);
        const source=q.storm?'Väderprov':q.prediction?'Prognos · '+q.prediction:
            (q.normal?'NCEP/NCAR · normal 1991–2020':'NCEP/NCAR · månadsfält')+
            (q.station?' + SMHI '+q.station.name:'');
        return location+'\n'+depth+'\n'+source+' · '+fmt(q.air-273.15)+' °C · '+fmt(q.cover*100,0)+' % moln · '+
            fmt(q.rain,2)+' mm/dygn\nVind Ö '+fmt(q.east)+' · N '+fmt(q.north)+' m/s'+
            (wet.key<0?' · havsis i rutan '+fmt(100*q.ice,0)+' %':'');
    }
    if(wet.key===0)return location+'\n'+depth;
    if(wet.key>0){
        const info=[location,depth],site=waterSite(p.lon,p.lat),day=space?.days??0;
        if(site?.hylak){
            const state=space?.physics?.water?.find(r=>r.key===basinOf(site)&&r.time===Math.round(day*86400))?.now;
            const box=state?.boxes.lake;
            if(box?.v){
                const S=clamp(box.salt/box.v,0,40);
                info.push('Vattenförsök · '+fmt(waterEnergy(box.skin,phaseDiagram(state.p??101325,S)).T-zeroC,2)+' °C');
            }else{
                const ref=lakeReference(site,day,space?.physics?.projection);
                if(ref)info.push(lakeTemperatureLabel(ref));
            }
        }
        return [...info,inlandLabel(waterBody(wet.key))].filter(Boolean).join('\n');
    }
    const t=space?.days??0,meter=coastReading(p.lon,p.lat,t,6,false,space?.physics?.projection);
    const info=[location,depth];
    if(wet.msl)info.push('EMODnet · modellbotten · ej för navigation');
    else if(wet.regional)info.push('Djup från terräng och kustlinje · ej för navigation');
    if(meter)info.push(sourceText(meter)+' · RH 2000 '+fmt(meter.value,3)+' m');
    if(simulated(mode)||mode==='terräng'){
        const v=seaPoint(p.lon,p.lat,space);
        info.push('Ytmodell · '+(v.T==null?'temperatur saknas':fmt(v.T,2)+' °C')+
            ' · '+(v.S==null?'salthalt saknas':fmt(v.S,2)+' g/kg'));
        if(v.plume)info.push(mouthText(v.plume));
        info.push(seaSource(v.ref));
    }else info.push(seaSource(seaNormal(p.lon,p.lat,t)));
    return info.join('\n');
}

export function showMap(node,centre,space,visit,changeTime){
    const root=document.createElement('section');
    root.className='geom-series geom-map';node.prepend(root);node.scrollTop=0;
    const add=(name,parent=root,label='')=>{
        const item=document.createElement(name);parent.append(item);item.textContent=label;return item;
    };
    let days=space?.days??0,date;
    const cover=coverWindow();
    const title=add('strong'),canvas=add('canvas'),readout=add('p'),controls=add('div');
    canvas.tabIndex=0;
    canvas.setAttribute('aria-label','Jordkarta. Flytta med piltangenter, zooma med plus och minus, besök med Enter.');
    readout.setAttribute('aria-live','polite');
    const off=document.createElement('canvas'),ctx=canvas.getContext('2d'),base=off.getContext('2d');
    const w=clamp(Math.round(root.clientWidth>180?root.clientWidth-14:456),274,820),h=Math.round(w*.64);
    canvas.width=off.width=w;canvas.height=off.height=h;
    let v,p={...centre.selected??centre},token=0,mode=centre.mode??'terräng',roads=null,ready=false,drag;
    const button=(label,help,click)=>{
        const el=add('button',controls,label);
        el.type='button';el.title=help;el.setAttribute('aria-label',help);
        el.addEventListener('click',click);return el;
    };
    function marks(){
        if(!ready)return;
        ctx.drawImage(off,0,0);
        const x=v.x(p.lon),y=v.y(p.lat);
        ctx.beginPath();ctx.arc(x,y,6,0,2*Math.PI);
        ctx.lineWidth=4;ctx.strokeStyle='#142331';ctx.stroke();
        ctx.lineWidth=2;ctx.strokeStyle='#ffe386';ctx.stroke();
        ctx.fillStyle='#ffe386';ctx.fillRect(x-1,y-1,2,2);
    }
    let selection=0;
    function describe(){
        const at=++selection;
        readout.textContent=(mode==='satellit'||mode==='landsat')&&v?.width>350?
            'Zooma in till en kartbredd på högst 350 km för '+(mode==='landsat'?'GRWL':'GLAKES')+'.':
            mapPoint(p,space,mode,cover,v?.width>110);
        if(v?.width<=350&&(mode==='terräng'||mode==='provtemp')){
            const id=hydroLakeAt(p.lon,p.lat);
            if(id)prepareLakeTemperature(id).then(found=>{
                if(found&&at===selection&&root.isConnected)readout.textContent=mapPoint(p,space,mode,cover);
            }).catch(()=>{});
        }
    }
    async function draw(){
        const id=++token;
        ready=false;
        v=windowOf(centre,w,h);
        Object.assign(centre,{lat:v.lat,lon:v.lon,width:v.width});
        title.textContent='Ritar '+centre.name+' …';
        if(mode==='marktäcke'){
            await cover.update(v.lon,v.lat,v.width<=110?v.width*800:-1,true);
            if(id!==token||!root.isConnected)return;
        }
        const source=v.width<=350&&await waterWindow(v.lon,v.lat,v.width,v.width*h/w,'map',mode==='satellit').catch(()=>false);
        if(id!==token||!root.isConnected)return;
        describe();
        const sample=sampleMap(v,days,mode==='satellit'?'terräng':mode,space,cover),stamp=days;
        function chunk(){
            if(id!==token||!root.isConnected)return;
            const start=performance.now();
            do{
                if(sample.next(3)){
                    const image=base.createImageData(w,h);image.data.set(sample.finish());base.putImageData(image,0,0);
                    if(stamp!==days){draw();return;}
                    annotation(base,v,roads,mode,space,centre.route);
                    if(centre.ice){
                        base.fillStyle='#622799';
                        for(const row of underIce){
                            base.beginPath();base.arc(v.x(row[3]),v.y(row[2]),3,0,2*Math.PI);base.fill();
                        }
                    }
                    ready=true;marks();
                    title.textContent=mode==='marktäcke'?centre.name+' · Copernicus LC100 2019 · '+
                        (cover.failed?'ofullständigt':v.width<=110?'100 m, översikt i ytterkant':'dominerande klass 64 × 64'):
                        mode==='landsat'?centre.name+' · GRWL · Landsat 30 m · '+(source?'klassat nät':'zooma in eller kontrollera täckning'):
                        mode==='satellit'?centre.name+' · GLAKES 1984–2019'+
                        (source?' · orange maxgräns, turkos fyllning efter sjöns vattenförekomst':
                            v.width>350?' · zooma in':' · skikt saknas'):
                        centre.name+' · '+dateOf(days).slice(0,10)+' · '+
                        (source?'inlandsvatten · ':'')+(atmosphere[mode]?.name??(mode==='terräng'?'terräng och djup':
                            (simulated(mode)?'Ytmodell · ':'WOA23 · ')+(surfaceT(mode)?'temperatur':'salthalt')));
                    return;
                }
            }while(performance.now()-start<9);
            // The desktop may keep the inspector in a hidden pane, in
            // which case animation frames stop even for a static chart.
            setTimeout(chunk,0);
        }
        setTimeout(chunk,0);
    }
    function step(x,y,factor=1){
        centre.width=clamp(centre.width*factor,4,40080);
        p=x||y?v.place((.5+x)*w,(.5+y)*h):p;
        p.lat=clamp(p.lat,-90,90);
        centre.lon=p.lon;centre.lat=p.lat;
        centre.name=centre.width>=40080?'Jorden':'Jordkarta';
        describe();draw();
    }
    function go(){visit(toPlace(p));}
    const select=add('select',controls);
    select.setAttribute('aria-label','Kartlager');
    for(const [key,label] of [['terräng','Höjd och djup'],['marktäcke','Marktäcke · 2019'],['landsat','Flodnät · Landsat 30 m'],['satellit','Satellitsjöar · 1984–2019'],['temperatur','Havstemperatur · normal'],['salt','Salthalt · normal'],
        ['provtemp','Ytmodell · temperatur'],['provsalt','Ytmodell · salthalt']]){
        add('option',select,label).value=key;
    }
    for(const [key,layer] of Object.entries(atmosphere))add('option',select,layer.name).value=key;
    select.value=mode;
    select.addEventListener('change',()=>{mode=select.value;describe();draw();});
    button('−','Zooma ut',()=>step(0,0,2));
    button('+','Zooma in',()=>step(0,0,.5));
    button('Centrera','Centrera på markeringen',()=>step(0,0));
    button('Besök','Besök den markerade platsen',go);
    if(changeTime){
        const clock=add('div',controls);
        clock.className='map-date';
        const dayButton=(label,help,delta)=>clock.append(button(label,help,()=>changeTime(delta)));
        dayButton('−1 dygn','Backa kartan och simuleringen ett dygn','-1');
        date=add('input',clock);date.type='date';date.setAttribute('aria-label','Simuleringens datum');
        date.min=dateOf(-73048).slice(0,10);date.max=dateOf(18262).slice(0,10);
        date.value=dateOf(days).slice(0,10);
        date.addEventListener('change',()=>{
            if(date.value&&date.checkValidity())changeTime(date.value);
            date.value=dateOf(days).slice(0,10);
        });
        dayButton('+1 dygn','Flytta kartan och simuleringen ett dygn framåt','+1');
        root.onLabTime=now=>{
            if(now!==space||days===space.days||!Number.isFinite(space.days))return;
            days=space.days;
            if(document.activeElement!==date)date.value=dateOf(days).slice(0,10);
            describe();
            if(ready)draw();
        };
    }
    canvas.addEventListener('keydown',e=>{
        const movement={ArrowLeft:[-.2,0],ArrowRight:[.2,0],ArrowUp:[0,-.2],ArrowDown:[0,.2],
            '+':[0,0,.5],'-':[0,0,2]};
        if(e.key==='Enter')go();
        else if(Object.hasOwn(movement,e.key))step(...movement[e.key]);
        else return;
        e.preventDefault();e.stopPropagation();
    });
    function pixel(e){
        const r=canvas.getBoundingClientRect();
        return [(e.clientX-r.left)*w/r.width,(e.clientY-r.top)*h/r.height];
    }
    canvas.addEventListener('pointerdown',e=>{
        if(!ready||e.button!==0)return;
        canvas.setPointerCapture(e.pointerId);drag=pixel(e);
    });
    canvas.addEventListener('pointercancel',()=>{drag=null;marks();});
    canvas.addEventListener('pointermove',e=>{
        if(!drag)return;
        const [x,y]=pixel(e);
        ctx.fillStyle='#101e2b';ctx.fillRect(0,0,w,h);
        ctx.drawImage(off,x-drag[0],y-drag[1]);
    });
    canvas.addEventListener('pointerup',e=>{
        if(!drag)return;
        const [x,y]=pixel(e),dx=drag[0]-x,dy=drag[1]-y;drag=null;
        if(Math.hypot(dx,dy)>3)step(dx/w,dy/h);
        else{p=v.place(clamp(x,0,w),clamp(y,0,h));describe();marks();}
    });
    canvas.addEventListener('wheel',e=>{
        if(!ready||!e.deltaY)return;
        const [x,y]=pixel(e);
        p=v.place(x,y);step(0,0,e.deltaY>0?2:.5);e.preventDefault();
    },{passive:false});
    describe();draw();
    loadRoads(table=>{
        roads=table;
        if(ready&&root.isConnected&&v.deltaX<1.9)draw();
    });
}
