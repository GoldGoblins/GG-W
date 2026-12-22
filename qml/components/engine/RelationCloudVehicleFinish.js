// Close vehicle finishes. Surface coordinates are in the same local metres as
// Coachwork. The RGB observations describe paint, not geometry behind the panel.
import {packedVolume} from './RelationCloudSplats.js';
import {panels} from './RelationCloudPaintSamples.js';

function references(c){
    if(c.kind==='motorcykel'||c.kind==='cross'||c.kind==='tuner')return [c.kind,c.kind];
    if(c.kind!=='rally')return null;
    if(c.code==='yaris')return ['yarisR','yarisL'];
    return c.code==='focus'?['focus','focus']:['rally','rally'];
}

// Fit a 3-bit-per-channel palette to the reference, with a disjoint fifth
// for validation. Repeated driving refines the same small palette in RAM.
// No per-frame photo decoding or gradient work after convergence.
export function fitPanel({width,height,rgb}){
    const colors=atob(rgb),count=width*height;
    if(colors.length!==3*count)throw RangeError('Fel antal lackprover');
    const bins=new Uint16Array(count),weight=new Float32Array(512*3);
    const sums=new Uint32Array(weight.length),hits=new Uint16Array(512);
    for(let i=0;i<512;i++){
        for(let c=0;c<3;c++)weight[3*i+c]=((i>>(6-3*c))&7)*32+15.5;
    }
    for(let i=0;i<count;i++){
        const j=i*3;
        const id=(colors.charCodeAt(j)>>5)*64+(colors.charCodeAt(j+1)>>5)*8+(colors.charCodeAt(j+2)>>5);
        bins[i]=id*3;
        if(i%5===0)continue;
        hits[id]++;
        for(let c=0;c<3;c++)sums[3*id+c]+=colors.charCodeAt(j+c);
    }
    function error(w){
        let e=0;
        for(let i=0;i<count;i+=5){
            for(let c=0;c<3;c++)e+=(w[bins[i]+c]-colors.charCodeAt(i*3+c))**2;
        }
        return Math.sqrt(e/(3*Math.ceil(count/5)));
    }
    const before=error(weight),next=new Float32Array(weight.length);
    let loss=before,steps=0,done=false;
    function learn(){
        if(done)return false;
        for(let i=0;i<weight.length;i++){
            const n=hits[Math.floor(i/3)];
            next[i]=n?weight[i]+.19*(sums[i]/n-weight[i]):weight[i];
        }
        const score=error(next);
        if(score>=loss-.0001){done=true;return false;}
        weight.set(next);loss=score;steps++;
        return true;
    }
    return {width,height,bins,weight,learn,report:()=>({before,loss,steps,done})};
}

function project(c,d,model,data,start){
    const {width:w,height:h}=model;
    const cross=c.kind==='cross',bike=c.kind==='motorcykel',q=c.axle/2-.393;
    const belt=c.street?.80:.91;
    const dx=(bike?.31:cross?.38:2*q)/w,dy=(bike?.49:cross?.29:belt-.222)/h;
    for(let j=0,k=start;j<h;j++){
        const v=(j+.5)/h;
        for(let i=0;i<w;i++,k+=14){
            // Preserve the reading direction of the numbers on the two doors.
            const u=(i+.5)/w, t=c.code==='focus'&&d<0?1-u:u;
            let x,y,z;
            if(cross){
                const s=t*(1-v);
                x=.008+.407*s+.237*v;y=.87+.073*s-.273*v;z=.192+.021*s-.031*v;
            }else if(bike){
                x=.302+.288*t-v*(.482-.072*t);
                y=.788+.125*t-v*(.468+.075*t);
                z=.255-.031*t+v*(-.05+.072*t)+.014*Math.sin(v*Math.PI);
            }else{
                x=(2*t-1)*q;
                y=.209+(belt-.222+.044*(1-t))*(1-v);
                z=.861+.021*v+.003*Math.sin(t*Math.PI);
            }
            data[k]=x;data[k+1]=y;data[k+2]=d*z;
            data[k+3]=.68*dx*(cross?1-v:.995);data[k+4]=.68*dy;data[k+5]=.0011;
            data[k+9]=bike||cross?.74:.83;
            const angle=d*(bike?.044:cross?-.07:.016);
            data[k+10]=Math.cos(angle);data[k+11]=Math.sin(angle);
        }
    }
}

export function vehicleFilm(scene){
    // Bounded by the seven source panels, independent of the number of seeds.
    const models=new Map();
    let mesh,code,nextStep=0,current=[],data;
    function release(){
        if(!mesh)return;
        scene.remove(mesh);mesh.geometry.dispose();mesh.material.dispose();
        current=[];data=mesh=code=null;
    }
    function paint(){
        let k=6;
        for(const m of current){
            for(const b of m.bins){
                for(let c=0;c<3;c++)data[k+c]=m.weight[b+c]/255;
                k+=14;
            }
        }
    }
    function update(car,transform,camera,uniforms,time){
        let changed=false;
        if(car.code!==code){
            release();
            const keys=references(car);
            if(!keys)return;
            code=car.code;
            current=keys.map(key=>{
                if(!models.has(key))models.set(key,fitPanel(panels[key]));
                return models.get(key);
            });
            const offset=current[0].bins.length*14;
            data=new Float32Array(offset+current[1].bins.length*14);
            project(car,1,current[0],data,0);project(car,-1,current[1],data,offset);
            paint();mesh=packedVolume(data,null,2);mesh.name='Fordonslack';
            scene.add(mesh);changed=true;nextStep=time+.25;
        }
        mesh.visible=transform.position.distanceToSquared(camera.position)<24**2;
        if(!mesh.visible)return;
        if(!uniforms.life?.frozen&&time>=nextStep){
            for(const m of new Set(current))changed=m.learn()||changed;
            if(changed)paint();
            nextStep=time+.25;
        }
        mesh.position.copy(transform.position);mesh.quaternion.copy(transform.quaternion);
        mesh.scale.copy(transform.scale);
        const phase=uniforms.phase?.value,light=.94-.75*(phase?.x??0);
        mesh.material.uniforms.exposure.value.set(light,light*(1-.09*(phase?.y??0)),light*(1-.19*(phase?.y??0)));
        mesh.userData.sort(camera,changed);
    }
    return {release,update,report:()=>Array.from(new Set(current),m=>m.report())};
}
