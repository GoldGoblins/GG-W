// Resolved light in a catalogue object's own frame. Units are fractions
// of its radius. LGGS fields use measured sky rays and estimated depth.
// The command and graphics workers rebuild the same small working set.
import {forming,cloudCores} from './RelationCloudNebula.js';
const tau=2*Math.PI;
function sequence(seed){
    let state=(Math.imul(seed,2654435761)+8191)>>>0;
    return ()=>((state=(Math.imul(state,1664525)+1013904223)>>>0)+.5)/4294967296;
}

// Keep synthetic IDs outside the packed survey and planet ranges. A path
// contains a catalogue root, a possible cluster member, then a point.
// Never cast a complete path to a WebGL int or send its field in a pose.
function id(root,member,slot){
    // Reserve the original [2^19, 2^20) range for fixed landmarks.
    // Extended survey rows must never alias the Milky Way's local stars.
    const row=root.dr1?30000000+root.dr1:root.index<=-524288?524288-root.index:root.index<0?-root.index:524288+root.index;
    return -(1048576+(row*256+member)*65536+slot);
}
function galaxy(root,member,local,radius,random){
    const type=random()<(member ? .48 : .23)?22:6;
    return {root,local,member,radius,type,index:id(root,member,0),method:3,
        p:root.p.map((x,j)=>x+local[j]),angle:.15+random()*5.9,value:170+760*random(),
        colour:type===22?0xffcd94:0xb6ceff,name:root.name+(member?' / G'+member:' / värd'),
        info:member?'modellerad medlem':'modellerad värdgalax'};
}
export function hostGalaxy(root,radius){
    return galaxy(root,0,[0,0,0],radius,sequence(root.index));
}
// LGGS 2016 tables 5 and 6. The name encodes the original position,
// while the corrected J2000 position uses the two published offsets.
function lggsName(t,i){
    function sexagesimal(n,k){
        const pad=n=>String(n).padStart(2,'0'),v=Math.floor(n/k);
        return pad(Math.floor(v/3600))+pad(Math.floor(v/60)%60)+pad(v%60)+'.'+String(k+n%k).slice(1);
    }
    const suffix=t.flags[i]>>2;
    return 'LGGS J'+sexagesimal(t.ra[i],100)+'+'+sexagesimal(t.dec[i],10)+(suffix?String.fromCharCode(64+suffix):'');
}
function sourceName(t,i){
    const name=lggsName(t,i);
    return i>0&&name===lggsName(t,i-1)?name+' #2':name;
}
function lggsField(o,frame,t){
    const count=t.n,rad=Math.PI/180;
    const [ra,dec,distance,radius,pa,inc]=o.name==='andromeda'?
        [10.685,41.269,2540000,110000,38,77]:[23.462,30.66,2730000,30000,21,49];
    const pos=new Float32Array(count*3),light=new Float32Array(count*3);
    const sin=Math.sin,cos=Math.cos,sd=sin(dec*rad),cd=cos(dec*rad),tilt=Math.tan(inc*rad);
    const west=tilt*cos(pa*rad),north=tilt*sin(pa*rad);
    const random=sequence(o.index);
    // Sources are RA sorted. Store small 3D bounding boxes to skip whole
    // spans during the per-tick nearest-neighbour and origin searches.
    const stride=128,bounds=new Float64Array(Math.ceil(count/stride)*6);
    for(let i=0,k=0;i<count;i++,k+=3){
        const a=((t.ra[i]+t.da[i])/24000-ra)*rad,b=(t.dec[i]+t.db[i])/36000*rad;
        const x=-sin(a)*cos(b),y=cd*sin(b)-sd*cos(b)*cos(a),w=sd*sin(b)+cd*cos(b)*cos(a);
        // Intersect the actual sky ray with an inclined disc (NW near).
        // The small reproducible thickness is a prior, never a parallax.
        const h=180*(random()+random()+random()-1.5);
        const d=(distance-h)/(w+west*x+north*y),z=distance-d*w;
        const m=Math.floor(i/stride)*6;
        for(let j=0;j<3;j++){
            pos[k+j]=(d*(x*frame[0][j]+y*frame[1][j])+z*frame[2][j])/radius;
            const v=pos[k+j];
            if(!(i%stride)||v<bounds[m+j])bounds[m+j]=v;
            if(!(i%stride)||v>bounds[m+3+j])bounds[m+3+j]=v;
        }
        // Ballesteros B−V approximation. Ignore extreme colours outside
        // the range of an ordinary photosphere when estimating temperature.
        const bv=t.bv[i]/1000,v=t.v[i]/1000;
        const colour=.92*Math.max(-.4,Math.min(2,bv));
        const temp=Math.round(4600*(1/(colour+1.7)+1/(colour+.62)));
        const absolute=v-5*Math.log10(d/32.615638);
        // V-band proxy for bolometric luminosity, with no dust correction.
        const amplitude=10**(.2*(4.83-absolute));
        light[k]=temp/5772;
        light[k+1]=amplitude*(.00038*110000/radius);
        light[k+2]=amplitude/(temp/5772)**2;
    }
    function point(i){
        if(!Number.isInteger(i)||i<0||i>=count)return null;
        const k=3*i,local=[0,1,2].map(j=>pos[k+j]*o.radius);
        const value=Math.round(light[k]*5772),member=t.flags[i]&3;
        const status=['medlemskap okänt','spektroskopisk medlem','möjlig medlem','medlemskap okänt'][member];
        return {name:sourceName(t,i),root:o,local,fieldIndex:o.index,slot:i,method:2,type:1,
            index:-(2**45+o.index*1048576+i),lggs:true,memberStatus:member,
            ra:(t.ra[i]+t.da[i])/24000,dec:(t.dec[i]+t.db[i])/36000,
            info:o.name+' · '+status+' · modelldjup · V '+t.v[i]/1000+' · B−V '+t.bv[i]/1000+' · ≈'+value+' K',
            p:o.p.map((x,j)=>x+local[j]),angle:i*2.4%tau,value,radius:light[k+2]*695700000,
            colour:value>9000?0xadcfff:value>6600?0xd9eaff:value>5100?0xffeed3:value>3850?0xffc692:0xff8552};
    }
    function find(name){
        const key=name.toUpperCase();
        let lo=0,hi=count;
        while(lo<hi){
            const mid=(lo+hi)>>1;
            if(sourceName(t,mid)<key)lo=mid+1;else hi=mid;
        }
        return lo<count&&sourceName(t,lo)===key?point(lo):null;
    }
    function nearest(x,y,z,best){
        let hit=-1;
        for(let m=0,i=0;m<bounds.length;m+=6,i+=stride){
            const a=Math.max(0,bounds[m]+x,-bounds[m+3]-x);
            const b=Math.max(0,bounds[m+1]+y,-bounds[m+4]-y);
            const c=Math.max(0,bounds[m+2]+z,-bounds[m+5]-z);
            if(a*a+b*b+c*c>=best)continue;
            for(let j=i,end=Math.min(count,i+stride);j<end;j++){
                const k=3*j,dx=x+pos[k],dy=y+pos[k+1],dz=z+pos[k+2];
                const r=dx*dx+dy*dy+dz*dz;
                if(r<best){best=r;hit=j;}
            }
        }
        return hit;
    }
    return {body:o,data:t,pos,light,point,count,galaxies:[],group:false,lggs:true,nearest,find};
}

const cache=new Map();
export function stellarField(o,frame,data){
    const key=o.index;
    let field=cache.get(key);
    if(field&&field.data===data&&field.body.name===o.name){
        cache.delete(key);cache.set(key,field);
        return field;
    }
    if(data?.flags){
        field=lggsField(o,frame,data);
        if(cache.size>=12)cache.delete(cache.keys().next().value);
        cache.set(key,field);
        return field;
    }
    const group=o.type===14,cluster=o.type===12||o.type===13;
    const nursery=forming(o);
    // Sample young associations only in gravitationally unstable model
    // cores. The small stellar multiplicity is an illustrative prescription.
    const birthSites=nursery?cloudCores(o,profiles).flatMap(c=>
        c.ratio>1?Array(Math.min(12,Math.ceil(2*c.ratio))).fill(c):[]):null;
    const count=nursery?birthSites.length:group?128:o.type===12?1536:cluster?8192:24576;
    const pos=new Float32Array(count*3),light=new Float32Array(count*3);
    const root=o.root??o,member=o.member??0;
    const random=sequence(root.index+member*1597334677);
    const scatter=()=>random()+random()+random()-1.5;
    const galaxies=[];
    function point(i){
        if(!Number.isInteger(i)||i<0||i>=count)return null;
        if(group)return galaxies[i];
        const k=i*3,temperature=Math.round(light[k]*5772);
        const local=posOffset(k);
        return {name:o.name+' / S'+(i+1),info:(nursery?'ung modellstjärna':'modellstjärna')+' · cirka '+temperature+' K',
            root,local,fieldIndex:key,slot:i,method:3,type:1,young:nursery,index:id(root,member,i+1),
            p:root.p.map((x,j)=>x+local[j]),angle:light[k+1]*4.71,
            value:temperature,radius:light[k+2]*695700000,colour:temperature>9000?0xadcfff:temperature>6600?0xd9eaff:
                temperature>5100?0xffeed3:temperature>3850?0xffc692:0xff8552};
    }
    function posOffset(k){
        return [0,1,2].map(j=>(o.local?.[j]??0)+pos[k+j]*o.radius);
    }
    const mw=o.name==='vintergatan';
    const plate=data&&profiles.get(o.name);
    const spiral=o.type===6;
    const s=Math.max(.08,Math.min(.99,(o.value||415)/1000)),c=Math.sqrt(1-s*s);
    const ca=Math.cos(o.angle),sa=Math.sin(o.angle);
    const arms=mw&&random()>=.7?3:2;
    // Sample the broad projected light of registered galaxies, then
    // assign model depth in the same orientation as the gas integral.
    // The energy of a pixel is a weight, never a measured star or range.
    function samplePlate(){
        const [tile,ox=.5,oy=.5,sx=.49,sy=-.49]=plate;
        for(let attempt=0;attempt<24;attempt++){
            const u=random(),v=random();
            const p=4*((Math.floor(tile/8)*320+Math.floor(v*320))*3072+(tile%8)*384+Math.floor(u*384));
            const weight=(data[p]+data[p+1]+data[p+2])/765;
            if(random()>weight*weight+.025)continue;
            let x=(u-ox)/sx,y=(v-oy)/sy;
            const z=.19*y+.105*scatter()+.06*Math.sin(8*x+7*y);
            if(tile!==55){x*=1-.39*z;y*=1-.39*z;}
            if(x*x+y*y+z*z<.97)return [x,y,z];
        }
    }
    for(let i=0,k=0;i<count;i++,k+=3){
        const angle=tau*random(),h=random()*2-1,w=Math.sqrt(1-h*h);
        let r=.96*random()**(group?1.38:cluster?1.12:1.55);
        let x=r*w*Math.cos(angle),y=r*h,z=r*w*Math.sin(angle);
        if(group){
            // Central galaxy plus satellites in three dimensions.
            if(i===0)x=y=z=0;
            const size=i===0 ? .025 : .0025+.014*random()**3;
            pos.set([x,y,z],k);
            const g=galaxy(o,i+1,posOffset(k),size*o.radius,random);
            galaxies.push(g);
            light.set([g.type===22?.79:1.35,size*72,size],k);
            continue;
        }
        let young=false;
        if(nursery){
            const core=birthSites[i];
            x=core.x+.108*scatter();y=core.y+.108*scatter();z=core.z+.134*scatter();
            young=true;
        }else if(plate&&!cluster&&random()<.86){
            const sample=samplePlate();
            if(sample)[x,y,z]=sample;
            young=spiral;
        }else if(spiral&&random()<.83){
            r=.97*Math.sqrt(random())*random()**.34;
            const phi=i%arms*tau/arms-(mw?2.4:4.8)*Math.log(.15+r)+scatter()*.61;
            const X=r*Math.cos(phi),Z=r*Math.sin(phi),Y=scatter()*(.033+.047*r);
            if(mw){x=X;y=Y;z=Z;}
            else{
                const projected=c*Y+s*Z;
                x=X*ca+projected*sa;y=-X*sa+projected*ca;z=c*Z-s*Y;
            }
            young=true;
        }else if(!cluster)y*=.68;
        for(let j=0;j<3;j++)pos[k+j]=x*frame[0][j]+y*frame[1][j]+z*frame[2][j];
        const hot=(young||o.type===12)&&random()<.14;
        const giant=!nursery&&!hot&&random()<.025;
        const mass=random();
        light[k]=hot?1.3+random()*2.2:giant?.65+.24*random():.51+.65*mass;
        light[k+1]=(.24+random()**5*2.7)*(hot?1.9:giant?2.45:.84);
        light[k+2]=hot?1.8+random()*6:giant?6+random()*32:.18+1.26*mass;
        if(nursery)light[k+1]=Math.min(13,light[k+2]*light[k]**2)*1.8;
    }
    field={body:o,data,pos,light,point,count,galaxies,group};
    if(cache.size>=12)cache.delete(cache.keys().next().value);
    cache.set(key,field);
    return field;
}

export const profiles=new Map([
    // Gaia fit on the 1808 x 2000 reference. Sgr A* at (714.53,1247.67).
    ['romanfältet',[14,715.035/1808,1248.168/2000,.92373,-.83505]],
    ['Taffy',[56,.5,.5,.5,-.548]],['Mystic Mountain',[57,.5,.5,.50,-.543]],
    ['Pennans front',[58,.5,.5,.50,-.506]],['NGC6543',[60]],['Cosmic Cliffs',[61,.5,.5,.5,-.864]],
    ['ESO 480-G11',[55,.5011,.47665,.3783,-.4287]],
    ['NGC4522',[53,.506,.551,.574,-.574]],
    ['Fish Head',[52,262.56/571,424.55/715,.7184,-.5737]],
    ['Mel022',[48,.507,.184,1.093,-1.498]],
    ['NGC2207',[0,.586,.599,.56,-.68]],['IC2163',[0,.34,.313,.39,-.47]],
    ['NGC4676A',[1,.57,.45,.34,-.74]],['NGC4676B',[1,.38,.45,.155,-.34]],
    ['IC63',[2]],['NGC1999',[3]],['M2-9',[4,.5,.5,.48,-.64]],
    ['andromeda',[5]],['IC486',[6]],['N44',[7]],['Pillars of Creation',[8]],
    ['ESO 350-40',[9,.387,.55,.416,-.416]],['Södra ringens halo',[11,.5,.5,.55,-.56]],['NGC2237',[12]],['NGC6357',[13]],
    ['Carinas hjärta',[16,.5,.5,.50,-1.49]],['Treasure Chest',[17,.5,.5,.684,-.52]],["Cat's Head",[18,.5,.5,1.31,-.52]],
    ['NGC7129',[20]],['MCXC J0454.1-0300',[21]],['IC348',[22]],['NGC3239',[23]],
    ['NGC3256',[24]],['NGC3034',[25]],['NGC1385',[26]],['NGC4594',[27,.5,.5,.43,-.92]],
    ['NGC5128',[28]],['NGC4258',[29]],['II Zw 96',[30]],['NGC1672',[31]],
    ['NGC2070',[32]],['IRS 3 Field',[33,.5,.5,.5,-.689]],['Lejonets halo',[34]],
    ['MACS J0553.4-3342',[37,.5,.5,.5,-1.2]],['FS Tau',[38]],['SNR G111.7-02.1',[39]],
    ['Tau 042021',[40]],['Oph 163131',[41]],['Terzan5',[42]],['OMC-2',[54,.5,.5,.5,-.888]],
    ['NGC2024',[44]],['Westerlund2',[45]],['M77 centrum',[46,.5,.56,.52,-.65]]
]);
