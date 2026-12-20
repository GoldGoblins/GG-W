// Depth-integrated Saint-Venant equations on a local metric patch. Water
// equivalent h [m], unit-width momentum h*u [m²/s], enthalpy [J/m²], salt
// and mobile sediment [kg/m²]. A face is evaluated once for both owners.
import {iceZero,liquidCp,phaseDiagram,waterAt,waterEnergy,zeroC} from './RelationCloudThermodynamics.js';
const tiny=1e-8,rho=1000;
const fields=['h','mx','my','E','salt','load'];
const sums=['volume','heat','salt','sediment'];

export function makeFloodplain({nx=32,ny=16,dx=10,dy=dx,g=9.81,pressure=101325,roughness=.032,
    substrate=1600,cell}){
    if(!(Number.isInteger(nx)&&nx>0&&Number.isInteger(ny)&&ny>0&&nx*ny<=65536&&
        dx>0&&dy>0&&g>0&&substrate>0&&roughness>=0&&Number.isFinite(dx+dy+g+substrate+roughness)))
        throw RangeError('hydraulic grid');
    const n=nx*ny;
    const state={nx,ny,dx,dy,g,n,pressure,roughness,substrate,elapsed:0,
        boundary:{volume:0,heat:0,salt:0,sediment:0},exchange:{volume:0,heat:0,salt:0,sediment:0},
        evaporation:0,rain:0,steps:0};
    for(const k of [...fields,'bed','rock'])state[k]=new Float64Array(n);
    for(let i=0;i<n;i++){
        const {bed=0,depth=0,u=0,v=0,T=288.15,S=0,sediment=0,erodible=0}=cell(i%nx,Math.floor(i/nx));
        if(!(depth>=0&&erodible>=0&&sediment>=0&&Number.isFinite(depth+bed+u+v+sediment+erodible)))
            throw RangeError('hydraulic cell');
        const phase=waterAt(T,pressure,S);
        state.bed[i]=bed;
        state.rock[i]=bed-erodible;
        state.h[i]=depth;
        state.mx[i]=phase.liquid*depth*u;
        state.my[i]=phase.liquid*depth*v;
        state.salt[i]=S*depth;
        state.E[i]=phase.H*depth*rho;
        state.load[i]=depth*sediment;
    }
    state.start=inventory(state);
    return state;
}
export function inventory(s){
    let volume=0,heat=0,salt=0,sediment=0;
    const area=s.dx*s.dy;
    for(let i=0;i<s.n;i++){
        volume+=s.h[i];heat+=s.E[i];salt+=s.salt[i];
        sediment+=s.load[i]+(s.bed[i]-s.rock[i])*s.substrate;
    }
    return {volume:volume*area,heat:heat*area,salt:salt*area,sediment:sediment*area};
}
export function balance(s){
    const value=inventory(s),error={};
    for(const k of sums)error[k]=value[k]-s.start[k]-s.exchange[k]-s.boundary[k];
    return error;
}
export function waterCell(s,i){
    const h=s.h[i],S=h>0?Math.min(40,s.salt[i]/h):0;
    const phase=h>0?waterEnergy(s.E[i]/(rho*h),phaseDiagram(s.pressure,S)):null;
    const depth=h*(phase?.liquid??0);
    return {depth,level:s.bed[i]+h,bed:s.bed[i],phase,S,
        u:depth>tiny?s.mx[i]/depth:0,v:depth>tiny?s.my[i]/depth:0,
        sediment:depth>tiny?s.load[i]/depth:0};
}
const work=new WeakMap();
function buffers(s){
    if(!work.has(s)){
        const b={};
        for(const k of [...fields,'d','z','u','v','e','sal','c','ice'])
            b[k]=new Float64Array(s.n+2*s.ny);
        work.set(s,b);
    }
    return work.get(s);
}
// Optional prescribed reservoir outside a face. Other edges reflect.
function ghost(b,j,res,g,p){
    const {depth,bed=0,u=0,v=0,S=0,T=288.15,sediment=0}=res;
    if(!(depth>=0&&sediment>=0&&Number.isFinite(depth+bed+u+v+sediment)))throw RangeError('reservoir');
    const phase=waterAt(T,p,S);
    b.d[j]=depth*phase.liquid;b.z[j]=bed+depth-b.d[j];
    b.u[j]=b.d[j]?u:0;b.v[j]=b.d[j]?v:0;
    b.e[j]=(T-zeroC)*liquidCp*rho;b.sal[j]=S;b.c[j]=sediment;
    return Math.hypot(u,v)+Math.sqrt(g*depth);
}
// Reconstruct against the higher bed (Audusse et al.). Subtracting the
// pressure of each side's reconstructed depth is the bed source term.
// Equal free surfaces at rest then give zero update, even at a dry shore.
function face(b,s,l,r,axis,weight,wall){
    const g=s.g,a=axis?b.v:b.u,t=axis?b.u:b.v;
    const z=Math.max(b.z[l],b.z[r]);
    const L=Math.max(0,b.d[l]+b.z[l]-z),R=Math.max(0,b.d[r]+b.z[r]-z);
    if(L+R<=tiny)return;
    const al=L>tiny?a[l]:0,ar=wall?-al:R>tiny?a[r]:0;
    const wave=Math.max(Math.abs(al)+Math.sqrt(g*L),Math.abs(ar)+Math.sqrt(g*R));
    const q=.5*(L*al+R*ar-wave*(R-L));
    const pressure=.25*g*(R-L)*(R+L);
    const dynamic=.5*(L*al*al+R*ar*ar-Math.sign(weight)*wave*(R*ar-L*al));
    const source=q>=0?l:r;
    const trans=q*t[source],energy=q*b.e[source],salt=q*b.sal[source],soil=q*b.c[source];
    const x=axis?b.my:b.mx,y=axis?b.mx:b.my;
    x[l]-=(dynamic+pressure)*weight;
    if(wall)return;
    x[r]+=(dynamic-pressure)*weight;
    const w=weight;
    y[l]-=w*trans;y[r]+=w*trans;
    b.h[l]-=w*q;b.h[r]+=w*q;
    b.E[l]-=w*energy;b.E[r]+=w*energy;
    b.salt[l]-=w*salt;b.salt[r]+=w*salt;
    b.load[l]-=w*soil;b.load[r]+=w*soil;
    if(l>=s.n||r>=s.n){
        const scale=(l>=s.n?1:-1)*w*s.dx*s.dy;
        s.boundary.volume+=q*scale;s.boundary.heat+=energy*scale;
        s.boundary.salt+=salt*scale;s.boundary.sediment+=soil*scale;
    }
}
function weather(s,i,dt,f){
    const area=s.dx*s.dy,rain=(f.rain??0)*dt/3.6e6;
    let h=s.h[i],E=s.E[i];
    if(rain>0){
        E+=rain*rho*f.rainH;
        h+=rain;s.rain+=area*rain;
    }
    if(!h)return;
    const input=typeof f.heat==='function'?f.heat(i,s.elapsed):f.heat??0;
    E=Math.max(h*rho*iceZero,E+input*dt);
    const S=Math.min(40,s.salt[i]/h),st=waterEnergy(E/(rho*h),phaseDiagram(s.pressure,S));
    // Atmospheric losses take heat and water, never salt or sediment.
    const evap=Math.min(st.liquid*h,(f.evaporation??0)*dt/3.6e6,
        Math.max(0,(E-iceZero*h*rho)/((2.501e6-iceZero)*rho)));
    const steam=h*st.vapour;
    if(evap||steam){
        const loss=evap+steam;
        const residualH=liquidCp*(st.T-zeroC);
        if(steam)E=st.vapour===1?0:rho*(h-steam)*(st.liquid?residualH:waterAt(st.T,s.pressure,S).H);
        E-=rho*2.501e6*evap;
        const retained=1-loss/h;
        s.mx[i]*=retained;s.my[i]*=retained;
        h=Math.max(0,h-loss);s.evaporation+=area*loss;
        E=h?Math.max(h*rho*iceZero,E):0;
    }
    s.exchange.volume+=area*(h-s.h[i]);s.exchange.heat+=area*(E-s.E[i]);
    s.h[i]=h;s.E[i]=E;
}
export function advanceWater(s,seconds,forcing={}){
    const {nx,ny,n,dx,dy,g}=s,b=buffers(s),end=s.elapsed+seconds;
    const {west,east,windX=0,windY=0,coriolis=0,erosion=0,settling=0,threshold=.3}=forcing;
    if(!(Number.isFinite(end)&&seconds>=0&&erosion>=0&&settling>=0&&threshold>=0&&
        (forcing.rain??0)>=0&&(forcing.evaporation??0)>=0&&Number.isFinite(windX+windY+coriolis+
        erosion+settling+threshold+(forcing.rain??0)+(forcing.evaporation??0))))throw RangeError('hydraulic forcing');
    const heat=forcing.heat??0;
    if(typeof heat!=='function'&&!Number.isFinite(heat))throw RangeError('heat flux');
    const source=!!(heat||forcing.rain||forcing.evaporation);
    const f=source&&{...forcing,rainH:waterAt(forcing.rainT??283.15,s.pressure).H};
    const stress=.0013*1.225*Math.hypot(windX,windY)/rho;
    // Each face can border a different part of a surveyed section.
    // The single-reservoir case uses the same state on every row.
    function boundary(edge,offset){
        let max=0;
        if(!edge)return max;
        if(Array.isArray(edge)&&edge.length!==ny)throw RangeError('boundary rows');
        for(let j=0;j<ny;j++){
            const row=Array.isArray(edge)?edge[j]:edge;
            max=Math.max(max,ghost(b,offset+j,row,g,s.pressure));
        }
        return max;
    }
    const left=boundary(west,n),right=boundary(east,n+ny);
    let steps=0;
    while(s.elapsed<end){
        let maxX=Math.max(left,right),maxY=0;
        for(const k of fields)b[k].fill(0);
        for(let i=0;i<n;i++){
            const h=s.h[i],S=h>0?Math.max(0,Math.min(40,s.salt[i]/h)):0;
            const H=h>0?s.E[i]/(rho*h):0;
            // Pure liquid interior, far from either transition. The shortcut
            // has the same caloric law as waterEnergy in this pressure range.
            const fluid=H>100&&H<330000&&s.pressure>=60000&&s.pressure<=200000;
            const phase=fluid||!h?null:waterEnergy(H,phaseDiagram(s.pressure,S));
            const d=h*(phase?.liquid??1);
            b.d[i]=d;b.z[i]=s.bed[i]+(h-d);b.ice[i]=phase?.ice??0;
            b.u[i]=d>tiny?s.mx[i]/d:0;b.v[i]=d>tiny?s.my[i]/d:0;
            b.e[i]=rho*(phase?(phase.T-zeroC)*liquidCp:H);
            b.sal[i]=d>tiny?Math.min(40,s.salt[i]/d):0;
            b.c[i]=d>tiny?s.load[i]/d:0;
            const a=Math.sqrt(g*d);
            maxX=Math.max(maxX,Math.abs(b.u[i])+a);
            maxY=Math.max(maxY,Math.abs(b.v[i])+a);
        }
        // Include both directions in the Courant bound. The outgoing mass
        // cannot exceed that in the donor, even when both faces drain.
        const dt=Math.min(end-s.elapsed,.4/(maxX/dx+(ny>1?maxY/dy:0)),source||stress?30:Infinity);
        if(!(dt>0&&s.elapsed+dt>s.elapsed)||++steps>250000)throw RangeError('hydraulic CFL');
        const x=dt/dx,y=dt/dy;
        for(let i=0;i<n;i++){
            const col=i%nx;
            if(!col){
                if(west)face(b,s,n+Math.floor(i/nx),i,0,x,false);
                else face(b,s,i,i,0,-x,true);
            }
            if(col<nx-1)face(b,s,i,i+1,0,x,false);
            else if(east)face(b,s,i,n+ny+Math.floor(i/nx),0,x,false);
            else face(b,s,i,i,0,x,true);
            if(ny===1)continue;
            if(i<nx)face(b,s,i,i,1,-y,true);
            if(i<n-nx)face(b,s,i,i+nx,1,y,false);
            else face(b,s,i,i,1,y,true);
        }
        const cs=Math.cos(coriolis*dt),sn=Math.sin(coriolis*dt);
        for(let i=0;i<n;i++){
            for(const k of fields)s[k][i]+=b[k][i];
            if(!(s.h[i]>=0&&s.salt[i]>=-1e-10&&s.load[i]>=-1e-10))throw Error('hydraulic positivity');
            if(source)weather(s,i,dt,f);
            const d=Math.max(0,b.d[i]+b.h[i]);
            if(d<=tiny||s.h[i]<=tiny){s.mx[i]=s.my[i]=0;continue;}
            const stressTime=dt*stress*(1-b.ice[i])*Math.min(1,d/.04);
            const a=s.mx[i]+windX*stressTime,c=s.my[i]+windY*stressTime;
            const speed=Math.hypot(a,c)/d;
            // Semi-implicit Manning drag. No explicit friction sign reversal.
            const drag=g*s.roughness**2*speed/d**(4/3),m=1/(1+dt*drag);
            s.mx[i]=(cs*a+sn*c)*m;s.my[i]=(cs*c-sn*a)*m;
            if(erosion||settling){
                const tau=drag*speed*d*rho;
                const entrained=Math.min(Math.max(0,s.bed[i]-s.rock[i])*s.substrate,
                    dt*erosion*Math.max(0,tau-threshold));
                const deposited=s.load[i]*(-Math.expm1(-settling*dt/d));
                s.load[i]+=entrained-deposited;
                s.bed[i]+=(deposited-entrained)/s.substrate;
            }
        }
        s.elapsed+=dt;s.steps++;
    }
    return s;
}
