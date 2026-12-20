// A prepared weather window is plain structured-clone data. Both views
// and the integrator read it without I/O, cache state or dependence on the
// order of time seeks. A model replay is not a forecast.
export const weatherKeys=['air','pressure','humidity','east','north','cover','gust','visibility',
    'base','ceiling','low','mid','high','top','path','rain','localPressure','dew','skin','ice','omega850','e850','n850','e500','n500','e300','n300','brightness',
    'leafFilm','woodFilm','soilFilm','snowWater'];
export const zeroHour=Date.UTC(2000,0,1,12)/3600000;
const clamp=t=>Math.max(0,Math.min(1,t));
const width=2*weatherKeys.length;
export function saveWindow(points,meta){
    const times=new Float64Array(points.length),values=new Float64Array(points.length*width);
    values.fill(NaN);
    for(let i=0;i<points.length;i++){
        const point=points[i];
        times[i]=point.hour;
        if(!Number.isFinite(point.hour)||i&&times[i-1]>=point.hour)throw Error('Weather clock');
        for(let j=0;j<weatherKeys.length;j++){
            const k=weatherKeys[j],p=i*width+2*j;
            values[p]=point[k]??NaN;
            values[p+1]=point.rate?.[k]??NaN;
        }
    }
    return {...meta,times,values};
}
export function readWindow(window,hour){
    if(!window||!Number.isFinite(hour))return null;
    const {times,values}=window;
    if(!times.length||hour<times[0]-1e-8||hour>times.at(-1)+1e-8)return null;
    let a=0,b=times.length-1;
    while(b-a>1){
        const m=(a+b)>>1;
        if(times[m]>hour)b=m;else a=m;
    }
    const dt=times[b]-times[a],u=dt?clamp((hour-times[a])/dt):0;
    const out={hour,rate:{}};
    for(let i=0;i<weatherKeys.length;i++){
        const k=weatherKeys[i],l=width*a+2*i,r=width*b+2*i;
        const x=values[l],y=values[r];
        if(u<1e-7||u>1-1e-7){
            const pos=u<.5?l:r;
            if(Number.isFinite(values[pos]))out[k]=values[pos];
            if(Number.isFinite(values[pos+1]))out.rate[k]=values[pos+1];
            continue;
        }
        if(!Number.isFinite(x)||!Number.isFinite(y))continue;
        if(k==='rain'){out[k]=y;continue;}
        const slope=(y-x)/dt;
        const m=Number.isFinite(values[l+1])?values[l+1]:slope;
        const n=Number.isFinite(values[r+1])?values[r+1]:slope;
        const A=3*slope-2*m-n,B=m+n-2*slope;
        const v=x+u*dt*(m+u*(A+u*B));
        out[k]=v;out.rate[k]=m+u*(2*A+3*u*B);
        if(['cover','humidity','low','mid','high','ice'].includes(k))out[k]=clamp(v);
        else if(!['east','north','skin','omega850','e850','n850','e500','n500','e300','n300'].includes(k))out[k]=Math.max(0,v);
        if(v!==out[k])out.rate[k]=0;
    }
    return out;
}
export function weatherDistance(window,lon,lat){
    const rad=Math.PI/180;
    const a=Math.sin((lat-window.lat)*rad/2)**2+Math.cos(lat*rad)*Math.cos(window.lat*rad)*Math.sin((lon-window.lon)*rad/2)**2;
    return 12742*Math.asin(Math.sqrt(clamp(a)));
}
export function weatherAt(space,hour){
    if(space.physics?.projection)return null;
    const fixed=space.physics?.observations,next=space.weather;
    const latest=next&&(!fixed?.forecast||next.source===fixed.source)?next:null;
    return windowWeight(fixed,hour)>=windowWeight(latest,hour)&&fixed?fixed:latest;
}
export function windowWeight(w,hour){
    if(!w||hour<w.times[0]-1.e-8||hour>w.times.at(-1)+1.e-8)return 0;
    // A selected instant remains fully supported even when it is the
    // first or last valid instant of a short forecast.
    if(w.complete)return 1;
    const f=w.fade||1,first=w.times[0],last=w.times.at(-1);
    const a=Math.min(f,w.focus-first),b=Math.min(f,last-w.focus);
    const t=clamp(Math.min(a>1.e-8?(hour-first)/a:1,b>1.e-8?(last-hour)/b:1));
    return t*t*(3-2*t);
}
// The value at an observation end describes the preceding interval.
// These knots include every change of accumulation support. Integrating
// the disjoint pieces preserves the amount for a partial solver step.
export function rainDepth(w,hour,until,background=0){
    const t=w.times;
    if(!(until>hour&&t?.length))return 0;
    const series=w.precipitation??t,rate=w.rates;
    let i=0,j=series.length;
    while(i<j){
        const m=(i+j)>>>1;
        if(series[m]<=hour)i=m+1;else j=m;
    }
    const idx=2*weatherKeys.indexOf('rain');
    let mm=Math.max(0,Math.min(series[0],until)-hour)*background;
    for(let k=Math.max(1,i);k<series.length&&series[k-1]<until;k++){
        const span=Math.min(series[k],until)-Math.max(series[k-1],hour);
        const v=rate?rate[k]:w.values[k*width+idx];
        mm+=span*(Number.isFinite(v)?v:background);
    }
    mm+=Math.max(0,until-Math.max(hour,series.at(-1)))*background;
    return mm/24;
}
export function assimilate(out,window,days,lon,lat,duration=0){
    const hour=zeroHour+days*24;
    if(!window||window.times[0]>hour+1.e-8||window.times.at(-1)<hour-1.e-8)return out;
    const km=weatherDistance(window,lon,lat);
    if(km>=window.radius)return out;
    const values=readWindow(window,hour);
    if(!values)return out;
    if(duration>0&&Number.isFinite(out.rain))values.rain=rainDepth(window,hour,hour+24*duration,out.rain)/duration;
    // Taper the footprint at a fixed geographical location, never at
    // the camera position. Blend back to the background at the edges.
    const d=km/window.radius;
    const weight=(1-d*d*(3-2*d))*windowWeight(window,hour);
    if(!(weight>0))return out;
    for(const k of weatherKeys){
        if(!Number.isFinite(values[k]))continue;
        if(Number.isFinite(out[k]))out[k]+=(values[k]-out[k])*weight;
        else if(k!=='localPressure'||km<.1)out[k]=values[k];
    }
    out.observed={label:window.label,elevation:window.elevation,km,weight,source:window.origin,model:window.model,
        ref:window.ref,rate:values.rate,visLower:window.visLower,monthly:window.monthly};
    return out;
}

// Integrate the east/north cubics analytically. A seek therefore gives
// exactly the same cloud displacement as a direct evaluation of that
// time. A wind change never translates a cloud by velocity * scene age.
function integral(window,hour,k){
    const {times,values}=window,i=2*weatherKeys.indexOf(k);
    let sum=0;
    for(let j=1;j<times.length&&times[j-1]<hour;j++){
        const a=(j-1)*width+i,b=a+width,dt=times[j]-times[j-1];
        const u=Math.min(1,(hour-times[j-1])/dt),x=values[a],y=values[b];
        if(!Number.isFinite(x)||!Number.isFinite(y))continue;
        const s=(y-x)/dt;
        const m=Number.isFinite(values[a+1])?values[a+1]:s;
        const n=Number.isFinite(values[b+1])?values[b+1]:s;
        sum+=dt*u*(x+dt*u*(.5*m+u*((3*s-2*m-n)/3+u*(m+n-2*s)/4)));
    }
    return sum*3600;
}
export function coastalAir(storm,t){
    const w=storm?.window;
    // Presets are read from view.showers. A stale preset string is
    // not a station profile and cannot supply pressure or temperature.
    if(!w)return storm&&typeof storm==='object'?storm:null;
    const age=t-storm.start;
    const requested=w.focus+age/3600;
    const hour=Math.max(w.times[0],Math.min(w.times.at(-1),requested));
    const meteo=readWindow(w,hour);
    if(!meteo)return null;
    const {air=storm.T,pressure=storm.low*100,humidity=storm.rh/100,east=0,north=0}=meteo;
    const move=k=>integral(w,hour,k)-integral(w,w.focus,k)+(requested-hour)*3600*(meteo[k]??0);
    meteo.driftE=move('east');meteo.driftN=move('north');
    meteo.age=age;meteo.source=w.source;meteo.forecast=w.forecast;
    return {T:air,low:pressure/100,high:pressure/100,rh:humidity*100,
        wind:Math.hypot(east,north),visibility:meteo.visibility,meteo};
}
