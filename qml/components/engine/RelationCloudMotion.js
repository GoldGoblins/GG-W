// Finite motion predictor for the geometric checkpoint. Fit a shared lead
// per kind of movement, using the last measured displacement to predict
// the following one. No camera coordinates, images or paths leave the view.
export const tracks=['herd','birds','fish','insects','dolphin','ray','boat','waves','wind','walk','swim','flight','orbit','resident','wolf'];
const n=tracks.length,limit=5;
export const validMotion=a=>Array.isArray(a)&&a.length===n&&Array.from(a).every(x=>Number.isInteger(x)&&x>=0&&x<limit);
export const lead=(policy,i)=>(policy?.[i]??2)*.5;

// One accumulator per displayed scene. t is measured in simulation seconds.
// Skip stale intervals, teleportation, source changes and the first two
// observations. A test interval never contributes to the fit.
export function motionSampler(){
    const last=Array(n),sums=new Float64Array(n*12);
    function observe(i,t,x,y,z,scope=0){
        if(!Number.isFinite(t+x+y+z))return;
        let a=last[i];
        if(a&&t>=a.t&&t-a.t<.18&&a.scope===scope)return;
        if(!a||a.scope!==scope||t<=a.t||t-a.t>.39){
            last[i]={t,x,y,z,scope,count:0};
            return;
        }
        const dt=t-a.t,dx=(x-a.x)/dt,dy=(y-a.y)/dt,dz=(z-a.z)/dt;
        const speed=Math.hypot(dx,dy,dz);
        if(a.count&&Math.max(speed,a.speed)>.00001&&
            (i<9||i>11||speed<[65,65,2e7][i-9])){
            const k=i*12+(a.count%3===0?6:0);
            const scale=Math.max(speed,a.speed);
            for(let j=0;j<limit;j++){
                const v=j*.5;
                sums[k+j]+=((dx-v*a.dx)**2+(dy-v*a.dy)**2+(dz-v*a.dz)**2)/(scale*scale);
            }
            sums[k+5]++;
        }
        Object.assign(a,{t,x,y,z,dx,dy,dz,speed,count:a.count+1});
    }
    function flush(){
        if(!sums.some(Boolean))return;
        const result=sums.slice();sums.fill(0);return result;
    }
    return {observe,flush,reset(){last.fill(null);sums.fill(0);}};
}

export function motionLearner(saved){
    const policy=validMotion(saved)?saved.slice():Array(n).fill(2);
    const scores=new Float64Array(n*12),examples=Array(n);
    let trials=0,accepted=0,intervals=0,cursor=0;
    const checks=Array(n).fill(null);
    function learn(batch){
        if(!(batch instanceof Float64Array)||batch.length!==scores.length)return false;
        for(let i=0;i<batch.length;i+=6){
            const count=batch[i+5];
            if(!Number.isInteger(count)||count<0||count>240)return false;
            for(let j=0;j<5;j++)if(!(batch[i+j]>=0&&batch[i+j]<=9.01*count))return false;
        }
        const before=accepted;
        for(let i=0;i<n;i++){
            const k=i*12;
            intervals+=batch[k+5]+batch[k+11];
            for(let j=k;j<k+12;j++)scores[j]+=batch[j];
            if(scores[k+5]<16||scores[k+11]<8)continue;
            trials++;
            const current=policy[i];
            let best=current;
            for(let j=0;j<5;j++)if(scores[k+j]<scores[k+best])best=j;
            if(scores[k+current]-scores[k+best]>.002*scores[k+5]&&
               scores[k+6+current]-scores[k+6+best]>.002*scores[k+11]){
                policy[i]=best;accepted++;
            }
            // Only replay a supported prediction. The full label is the
            // 200 ms lead bin, never a partial word or a held-out position.
            if(best===policy[i]&&scores[k+6+best]<=scores[k+8])
                examples[i]='move '+String(i).padStart(2,'0')+'='+best;
            // Compare both policies on exactly the same control intervals.
            const count=scores[k+11];
            checks[i]={track:tracks[i],count,before:scores[k+6+current]/count,
                after:scores[k+6+policy[i]]/count,changed:policy[i]!==current};
            scores.fill(0,k,k+12);
        }
        return accepted>before;
    }
    return {learn,get checks(){return checks.slice();},get memory(){return policy.slice();},get stats(){return {trials,accepted,intervals};},
        lesson(){
            for(let j=0;j<n;j++){
                const i=cursor++%n;
                if(examples[i]){const value=examples[i];examples[i]=null;return value;}
            }
        }};
}
