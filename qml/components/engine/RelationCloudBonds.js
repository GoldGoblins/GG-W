// Isolated classical clusters. Å, eV, fs, atomic mass units and elementary
// charges. These short trajectories resolve interactions, not bulk material
// properties. No thermostat, periodic images or change of bond topology.
const conv=.0096485332157,kB=8.617333262e-5,kcal=1/23.06055;
const xyz=[0,1,2],dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
function atom(mass,p,q=0,sigma=0,eps=0){
    return {mass,p,q,sigma,eps,f:[0,0,0],v:[0,0,0]};
}
function edge(a,b){
    const d=b.p.map((p,j)=>p-a.p[j]),r=Math.sqrt(dot(d,d));
    if(!(r>1e-6))throw RangeError('coincident atoms');
    return {a,b,r,n:d.map(x=>x/r)};
}
// dU/dr, with the unit vector pointing from a to b.
function pair({a,b,n},derivative){
    for(const j of xyz){
        const force=n[j]*derivative;
        a.f[j]+=force;b.f[j]-=force;
    }
}
function spring(bond,k,length){
    const stretch=bond.r-length;
    pair(bond,k*stretch);
    return .5*k*stretch*stretch;
}
const angle=113.24*Math.PI/180;
function waterPair(separation=2.91){
    const water=(x,theta)=>{
        const hydrogen=t=>atom(1.008,[x+1.012*Math.cos(t),1.012*Math.sin(t),0],.41);
        return [atom(15.999,[x,0,0],-.82,3.1655,.155425*kcal),hydrogen(theta),hydrogen(theta+angle)];
    };
    return [...water(0,0),...water(separation,-angle/2),
        atom(22.99,[-2.65,-1.45,0],1,2.4,.005),atom(35.45,[1,-3.3,0],-1,4.4,.006)];
}
function electrolyte(atoms){
    let bond=0,coulomb=0,lj=0,hBonds=0;
    for(const i of [0,3]){
        const o=atoms[i],a=edge(o,atoms[i+1]),b=edge(o,atoms[i+2]);
        const cos=Math.max(-1,Math.min(1,dot(a.n,b.n)));
        const d=Math.acos(cos)-angle,k=75.90*kcal;
        bond+=spring(a,1059.162*kcal,1.012)+spring(b,1059.162*kcal,1.012)+.5*k*d*d;
        const torque=k*d/Math.sqrt(Math.max(1e-12,1-cos*cos));
        for(const j of xyz){
            const u=torque*(b.n[j]-cos*a.n[j])/a.r,v=torque*(a.n[j]-cos*b.n[j])/b.r;
            a.b.f[j]+=u;b.b.f[j]+=v;o.f[j]-=u+v;
        }
        // A geometric diagnostic only. Dipoles, ions and hydrogen bonds
        // already interact through site charges, so do not add them twice.
        const acceptor=edge(o,atoms[3-i]);
        if(acceptor.r<3.5&&Math.max(dot(a.n,acceptor.n),dot(b.n,acceptor.n))>Math.cos(Math.PI/6))hBonds++;
    }
    for(let i=0;i<atoms.length;i++)for(let j=i+1;j<atoms.length;j++){
        if(j<6&&Math.floor(i/3)===Math.floor(j/3))continue;
        const e=edge(atoms[i],atoms[j]),{a,b,r}=e;
        const charge=14.39964548*a.q*b.q/r;
        const eps=Math.sqrt(a.eps*b.eps),q6=((a.sigma+b.sigma)/2/r)**6;
        coulomb+=charge;lj+=4*eps*(q6*q6-q6);
        pair(e,(24*eps*(q6-2*q6*q6)-charge)/r);
    }
    return {potential:bond+coulomb+lj,bond,coulomb,lj,hBonds};
}

// Sutton–Chen Cu. Each embedding term depends on all neighbours.
function metal(atoms){
    const eps=.012382,C=39.432,edges=[];
    for(const a of atoms)a.density=0;
    for(let i=0;i<atoms.length;i++)for(let j=0;j<i;j++){
        const e=edge(atoms[i],atoms[j]),s=3.61/e.r;
        e.m=s**6;e.nine=s**9;
        e.a.density+=e.m;e.b.density+=e.m;edges.push(e);
    }
    let potential=0;
    for(const a of atoms)potential-=eps*C*Math.sqrt(a.density);
    for(const e of edges){
        potential+=eps*e.nine;
        const sum=1/Math.sqrt(e.a.density)+1/Math.sqrt(e.b.density);
        pair(e,eps*(-9*e.nine+3*C*e.m*sum)/e.r);
    }
    return {potential};
}

function evolve(atoms,forces,T,record){
    const dt=.1,steps=300;
    const sum=fn=>atoms.reduce((s,a)=>s+fn(a),0),mass=sum(a=>a.mass);
    const momentum=()=>xyz.map(j=>sum(a=>a.mass*a.v[j]));
    const angular=()=>xyz.map(j=>{
        const i=(j+1)%3,k=(j+2)%3;
        return sum(a=>a.mass*(a.p[i]*a.v[k]-a.p[k]*a.v[i]));
    });
    const kinetic=()=>sum(a=>a.mass*dot(a.v,a.v))/(2*conv);
    // Reproducible starting velocities scaled to a target kinetic energy.
    for(const [i,a] of atoms.entries())a.v=xyz.map(j=>Math.sin((3*i+j+1)*1.71)/Math.sqrt(a.mass));
    const drift=momentum().map(v=>v/mass);
    for(const a of atoms)for(const j of xyz)a.v[j]-=drift[j];
    const scale=Math.sqrt((3*atoms.length-3)*kB*T/(2*kinetic()));
    for(const a of atoms)for(const j of xyz)a.v[j]*=scale;
    const state=()=>{
        for(const a of atoms)a.f.fill(0);
        const info=forces(atoms);
        return {...info,energy:info.potential+kinetic(),momentum:momentum(),angular:angular()};
    };
    const kick=()=>{
        for(const a of atoms)for(const j of xyz)a.v[j]+=.5*dt*conv*a.f[j]/a.mass;
    };
    const initial=state(),start=atoms.map(a=>a.p.slice());
    record?.(atoms,0);
    let last,maxError=0;
    for(let i=0;i<steps;i++){
        kick();
        for(const a of atoms)for(const j of xyz)a.p[j]+=dt*a.v[j];
        last=state();
        kick();
        last.energy=last.potential+kinetic();
        record?.(atoms,i+1);
        maxError=Math.max(maxError,Math.abs(last.energy-initial.energy));
    }
    last.momentum=momentum();last.angular=angular();
    const moved=Math.max(...atoms.map((a,i)=>Math.hypot(...a.p.map((x,j)=>x-start[i][j]))));
    return {initial,last,maxError,moved,charge:sum(a=>a.q),fs:steps*dt};
}

// A slowed, reversible replay of one isolated local sample. Salinity
// selects the presence of the ion pair, not a bulk concentration.
export function waterSample(kelvin,saline,material=null){
    if(!(Number.isFinite(kelvin)&&kelvin>=0&&kelvin<=1000))throw RangeError('initial temperature');
    // An isolated pair cannot have its own bulk phase transition. Initialise
    // the local sample from the phase fractions of its parent surface cell.
    // The solid and gas distances are illustrative nearest-neighbour and
    // separated-pair configurations. Ions are in the liquid fraction.
    const ice=material?.ice??0,vapour=material?.vapour??0;
    const salt=!!saline&&(!material||material.liquid>0);
    const separation=2.91-.15*ice+6.09*vapour;
    const atoms=waterPair(separation);
    if(!salt)atoms.length=6;
    const stride=atoms.length*3,positions=[];
    const result=evolve(atoms,electrolyte,kelvin,(atoms,i)=>{
        if(i%3===0)for(const a of atoms)positions.push(...a.p);
    });
    return {stride,positions:Float32Array.from(positions),duration:result.fs,
        kelvin,separation,salt,ice,vapour,error:result.maxError};
}
export function simulateBonds(T=293){
    if(!(T>=250&&T<=350))throw RangeError('initial temperature');
    const copper=[[0,0,0],[1,1,0],[1,0,1],[0,1,1]].map(p=>atom(63.546,p.map(x=>x*1.805)));
    const hydrogen=[atom(1.008,[0,0,0]),atom(1.008,[.75,0,0])];
    return {salt:evolve(waterPair(),electrolyte,T),cu:evolve(copper,metal,T),
        h2:evolve(hydrogen,([a,b])=>({potential:spring(edge(a,b),36,.7414)}),T)};
}
export function bondLabel(T=293){
    if(!(T>=250&&T<=350))return '@bindningar 293 · välj 250–350 K som starttemperatur';
    const {salt,cu,h2}=simulateBonds(T);
    const row=(name,r)=>name+' · energi '+r.last.energy.toFixed(5)+' eV · största |ΔE| '+r.maxError.toExponential(2)+' eV';
    return ['Molekyldynamik · isolerade modeller · '+T+' K vid start · '+salt.fs+' fs',
        row('2 H₂O + Na⁺ + Cl⁻',salt),'Vätebindningar (geometri) '+salt.initial.hBonds+' → '+salt.last.hBonds+
        ' · Coulomb '+salt.last.coulomb.toFixed(4)+' eV · Lennard-Jones '+salt.last.lj.toFixed(4)+' eV',
        row('Cu₄',cu),row('H₂',h2)].join('\n');
}
