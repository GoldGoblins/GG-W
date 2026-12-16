// A bounded, self-adapting search over the nine control points of the
// coastal ridge. The policy is part of the geometric rehearsal checkpoint.
// The active landscape is immutable. A new scene takes the latest policy.
import {islandHeight,reefPoint,walkHeight,beaconPoint} from './RelationCloudSceneCamera.js';

export const coastPrompt=/^@(strand|lagun|atoll|ny ö|ö [0-9]{1,6})$/i;
export const coastSeed=(base,serial)=>(base[31]+serial*2.39996323)%(2*Math.PI);
export const reefArrival=id=>id?1.18:1.93;
export function coastSerial(query,edition){
    const name=query.toLowerCase();
    return name==='@ny ö'?edition+1:name.startsWith('@ö ')?Number(name.slice(3)):0;
}

export function coastGround(base,policy,seed){
    const g=new Float32Array(42);
    g.set(base.subarray(0,32));
    if(policy)g.set(policy.slice(0,9),32);
    g[41]=seed;
    return g;
}

// Nine height bins fit the existing byte decoder. Use exactly the same
// prefix for inference and for the opt-in, protected Aquarius lesson.
export function coastProfile(g){
    let profile='kust ';
    for(let i=0;i<9;i++){
        const a=2*Math.PI*(i/9-.5);
        const sample=id=>islandHeight(g,...reefPoint(g,id,a))-g[17];
        const h=Math.abs(a)>2.33?sample(1):Math.min(sample(0),sample(1));
        profile+=Math.max(0,Math.min(9,Math.floor(h*12)+1));
    }
    return profile+'=';
}

export function rankRidges(votes){
    // The target bytes are the digits 1..9. Never drop a sector on a tie.
    return Array.from({length:9},(_,i)=>i).sort((a,b)=>votes[49+b]-votes[49+a]);
}

// The inverse restores a proposed integer displacement before admitting it.
// Lossy sampling and the display are outside this reversible transition.
export function shiftRidge(g,i,delta){
    if(!Number.isInteger(i)||i<0||i>8||!Number.isInteger(delta)||Math.abs(delta)>8||
       !Number.isInteger(g[32+i])||Math.abs(g[32+i]+delta)>48)throw Error('COAST_STEP_INVALID');
    g[32+i]+=delta;
}

export function survey(g,check){
    let loss=0,wet=0,steep=0;
    for(let id=0;id<2;id++){
        const span=id?Math.PI:2.33;
        let last;
        // Interleave distinct path samples and test both shoulders at
        // high water. Do not select candidates using the render frame rate.
        for(let j=0;j<36;j++){
            const angle=span*((j+(check?.75:.25))/18-1);
            const [x,z]=reefPoint(g,id,angle,check?.18:-.18);
            const h=islandHeight(g,x,z)-g[17];
            const grade=last?Math.abs(h-last.h)/Math.hypot(x-last.x,z-last.z):0;
            const deficit=Math.max(0,.18-h),excess=Math.max(0,h-.58);
            loss+=8*deficit*deficit+excess*excess+.4*grade*grade+.11*(h-.36)**2;
            if(h<.18)wet++;
            if(grade>.35)steep++;
            last={h,x,z};
        }
    }
    return {loss:loss/72,wet,steep};
}

function preserves(next,base){
    return next.loss<=base.loss&&next.wet<=base.wet&&next.steep<=base.steep;
}

// Test transfer against the unmodified bed, even when the policy came from
// another Sphere144 program. The checkpoint itself remains untouched.
export function transferCoast(base,seed,memory){
    if(!memory)return null;
    const original=coastGround(base,null,seed);
    const train=survey(original,false),control=survey(original,true);
    for(const scale of [1,.5,.25]){
        const proposal=memory.map((n,i)=>i<9?Math.round(n*scale)||0:n);
        const g=coastGround(base,proposal,seed);
        if(survey(g,false).loss<=train.loss&&preserves(survey(g,true),control))return proposal;
    }
    return [...Array(9).fill(0),...memory.slice(9)];
}

export function coastLearner(base,seed,memory,referenceSeed=seed,priority=null){
    const state=memory?memory.slice():[...Array(9).fill(0),...Array(9).fill(4)];
    const g=coastGround(base,state,seed);
    const anchor=seed===referenceSeed?null:coastGround(base,state,referenceSeed);
    let protectedScore=anchor?survey(anchor,true):null;
    let train=survey(g,false),control=survey(g,true),attempts=0,accepted=0,lesson='';
    const start=control;
    function advance(count){
        const before=accepted;
        const profile=coastProfile(g);
        let bestGain=0;
        for(let n=0;n<count&&attempts<90;n++){
            // GG can prioritize a ridge but cannot skip the other eight or
            // bypass measurement. Unseen background islands rotate sectors.
            const i=priority?priority[attempts%9]:(Math.floor(Math.abs(seed)*13)+attempts*5)%9;
            attempts++;
            const old=state[i],stride=state[9+i];
            const step=Math.abs(old+stride)>48?-stride:stride;
            shiftRidge(g,i,step);
            const trial=survey(g,false);
            const test=trial.loss<train.loss?survey(g,true):null;
            shiftRidge(g,i,-step);
            if(g[32+i]!==old)throw Error('COAST_INVERSE_FAILED');
            let keep=test&&test.loss<control.loss&&preserves(test,control);
            if(keep&&anchor){
                shiftRidge(anchor,i,step);
                const next=survey(anchor,true);
                keep=preserves(next,protectedScore);
                if(keep)protectedScore=next;
                else shiftRidge(anchor,i,-step);
            }
            if(keep){
                shiftRidge(g,i,step);
                state[i]=old+step;
                state[9+i]=Math.sign(step)*Math.min(8,Math.abs(step)+1);
                if(control.loss-test.loss>bestGain){
                    bestGain=control.loss-test.loss;
                    lesson=profile+(i+1);
                }
                train=trial;control=test;accepted++;
            }else{
                state[9+i]=-Math.sign(step)*Math.max(1,Math.ceil(Math.abs(step)/2));
            }
        }
        return accepted>before;
    }
    return {advance,bytes:g.byteLength+(anchor?.byteLength??0),get memory(){return state.slice();},get ground(){return g.slice();},
        get stats(){return {attempts,accepted,lesson,start,control};}};
}

export function coastHome(camera,id){
    const a=reefArrival(id);
    const [x,z]=reefPoint(camera.ground,id,a,-.24);
    const [tx,tz]=beaconPoint(camera.ground,id);
    const y=walkHeight(camera,x,z)+1.52;
    const top=islandHeight(camera.ground,tx,tz)+6.43;
    const pitch=Math.max(-.053,Math.atan2(top-y,Math.hypot(tx-x,tz-z))-.40);
    return {x,z,y,yaw:Math.atan2(tx-x,z-tz)-.37,pitch};
}
