// Signed coordinate time in TDB days from JD 2451545.0. All positions
// exposed to the scene are heliocentric ICRF metres, rates in m/s.
import {segments} from './RelationCloudEphemerisData.js';
import {series} from './RelationCloudCometData.js';
import {motions} from './RelationCloudMotions.js';
const day=86400,year=365.25,au=149597870700,pc=au*648000/Math.PI;
export const supported=d=>Number.isFinite(d)&&d>=-73048&&d<=18262;
export const centres={merkurius:1,venus:2,jorden:399,månen:301,mars:4,jupiter:5,saturnus:6,uranus:7,neptunus:8,pluto:9,sol:10};
const tables=new Map();

// Build the record directory once. Do not retain hundreds of thousands
// of JS arrays or expand the entire ephemeris for a single orbit.
function table(id,encoded,stride,n){
    let tab=tables.get(id);
    if(tab)return tab;
    const bytes=atob(encoded),index=new Uint32Array(n);
    let at=0;
    for(let i=0;i<n;i++){
        index[i]=at;
        for(let j=0;j<stride;j++)while(bytes.charCodeAt(at++)>=128){}
    }
    if(at!==bytes.length)throw Error('Fel längd på banserien');
    const words=new Float64Array(stride);
    let last=-1;
    tab=i=>{
        if(i===last)return words;
        if(i<0||i>=n)throw RangeError('Bantid utanför serien');
        let pos=index[i];
        for(let k=0;k<stride;k++){
            let v=0,f=1,c;
            do{
                c=bytes.charCodeAt(pos++);
                v+=f*(c&127);f*=128;
            }while(c>=128);
            words[k]=v%2?-(v+1)*.5:v*.5;
        }
        last=i;
        return words;
    };
    tables.set(id,tab);
    return tab;
}

function addRow(id,t,x,sign){
    const [start,width,m,n,encoded]=segments[id];
    const u=(t-start)/width,i=Math.floor(u),z=2*(u-i)-1;
    const c=table(id,encoded,3*m,n)(i);
    for(let k=0;k<3;k++){
        // Clenshaw and its analytic derivative, both on [-1,1].
        let b=0,a=0,da=0,db=0;
        for(let j=m-1;j>0;j--){
            const next=c[k*m+j]+2*z*b-a,dnext=2*b+2*z*db-da;
            a=b;b=next;da=db;db=dnext;
        }
        x[k]+=sign*(c[k*m]+z*b-a);
        x[k+3]+=sign*(b+z*db-da)*2/(width*day);
    }
}
export function solarState(name,days){
    if(!supported(days))return null;
    const id=Object.hasOwn(centres,name)?centres[name]:0;
    if(!id)return null;
    const result=[0,0,0,0,0,0];
    if(id===10)return result;
    addRow(id,days,result,1);
    if(id===301||id===399)addRow(3,days,result,1);
    addRow(10,days,result,-1);
    return result;
}
export function lunarState(days){
    if(!supported(days))return null;
    const state=[0,0,0,0,0,0];
    addRow(301,days,state,1);addRow(399,days,state,-1);
    return state;
}
export const cometInfo=s=>Object.hasOwn(series,s)?{arc:series[s][0].replace(' to ',' – '),maxKm:series[s][2]}:null;
export function cometState(symbol,days){
    if(!supported(days)||!Object.hasOwn(series,symbol))return null;
    const [,count,,encoded]=series[symbol],row=table(symbol,encoded,6,count);
    const u=(days+73048.5)/8,left=Math.max(0,Math.min(count-4,Math.floor(u)-1)),t=u-left;
    const x=[0,0,0,0,0,0],h=8*day;
    for(let i=0;i<4;i++){
        const d=t-i,r=row(left+i);
        // Derivative of a product, including exactly at the knots.
        let l=1,dl=0,s=0;
        for(let j=0;j<4;j++)if(i!==j){
            dl=(dl*(t-j)+l)/(i-j);l*=(t-j)/(i-j);s+=1/(i-j);
        }
        for(let k=0;k<3;k++){
            const p=10*r[k],hv=.0001*r[k+3]*h;
            const y=(1-2*d*s)*p+d*hv;
            x[k]+=l*l*y;
            x[k+3]+=(2*l*dl*y+l*l*(hv-2*s*p))/h;
        }
    }
    return x;
}
const rates=new Float32Array(Uint8Array.from(atob(motions),c=>c.charCodeAt(0)).buffer);
export function stellarVelocity(row){
    return [0,1,2].map(j=>rates[row*3+j]*pc/(year*day));
}
export function dateOf(days){
    const t=Date.UTC(2000,0,1,12)+Math.round(days*86400)*1000;
    return new Date(t).toISOString().slice(0,19).replace('T',' ');
}
export function dayOf(text){
    const m=/^(\d{4}-\d\d-\d\d)(?:[ t](\d\d:\d\d)(:\d\d)?)?$/i.exec(text.trim());
    if(!m)return null;
    const str=m[1]+' '+(m[2]??'12:00')+(m[3]??':00');
    const t=Date.parse(str.replace(' ','T')+'Z');
    const d=(t-Date.UTC(2000,0,1,12))/86400000;
    return supported(d)&&dateOf(d)===str?d:null;
}

// One-way validation. Launch solely from the first ephemeris state and
// predict the following positions with two-body velocity Verlet. A signed
// timestamp lookup and a propagated orbit have different uncertainty.
export function forecastOrbit(state,gm,timeDays,substep=.125){
    if(!state||!(gm>0)||!Number.isFinite(timeDays)||!(substep>0))return null;
    const n=Math.max(1,Math.ceil(Math.abs(timeDays)/substep));
    if(n>200000)return null;
    const h=timeDays*day/n,r=state.slice(0,3),v=state.slice(3);
    const force=()=>-gm/Math.hypot(...r)**3;
    let a=force();
    for(let i=0;i<n;i++){
        for(let k=0;k<3;k++){v[k]+=.5*h*r[k]*a;r[k]+=v[k]*h;}
        a=force();
        for(let k=0;k<3;k++)v[k]+=.5*h*r[k]*a;
    }
    return [...r,...v];
}
