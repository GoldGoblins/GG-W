/* Bounded presentation of verified angle changes. No simulation, renderer,
 * scheduler, or GPU calls live here. The caller owns when frames are drawn. */
const CAPACITY=64,MAX_POINTS=8192;
const defaultNow=()=>globalThis.performance?.now?.()??Date.now();
function requireValue(ok,code){if(!ok)throw new RangeError(code);}
function stamp(value){requireValue(typeof value==='number'&&Number.isFinite(value)&&value>=0,'WORK_MOTION_TIME_INVALID');return value;}
function sequence(value){return Array.isArray(value)||(ArrayBuffer.isView(value)&&typeof value.length==='number');}
function degree(value){return Number.isInteger(value)&&value>=0&&value<=359;}
const wrap=value=>((value%360)+360)%360;

export function createWorkMotion({limit=64,durationMs=480,now=defaultNow}={}){
    requireValue(Number.isInteger(limit)&&limit>=1&&limit<=CAPACITY,'WORK_MOTION_LIMIT_INVALID');
    requireValue(typeof durationMs==='number'&&Number.isFinite(durationMs)&&durationMs>0&&durationMs<=480,
        'WORK_MOTION_DURATION_INVALID');
    requireValue(typeof now==='function','WORK_MOTION_CLOCK_INVALID');
    const indices=new Uint16Array(CAPACITY),angles=new Float32Array(CAPACITY);
    const from=new Float32Array(CAPACITY),to=new Float32Array(CAPACITY),middle=new Float32Array(CAPACITY);
    const output={active:false,kind:'idle',count:0,indices,angles,opacity:0,progress:0};
    let enabled=true,working=false,transitioning=false,hasVia=false,count=0,changedCount=0;
    let began=0,expires=0,sourceKind=null,transitions=0;

    function clearTransition(){transitioning=false;hasVia=false;count=0;changedCount=0;began=0;expires=0;sourceKind=null;}
    function kindAt(at){
        if(transitioning&&at>=expires)clearTransition();
        return !enabled?'idle':transitioning?'transition':working?'working':'idle';
    }
    function active(at=now()){return kindAt(stamp(at))!=='idle';}
    function sample(at=now()){
        at=stamp(at);const kind=kindAt(at);
        output.kind=kind;output.active=kind!=='idle';output.count=kind==='transition'?count:0;
        if(kind==='transition'){
            const progress=Math.max(0,Math.min(1,(at-began)/durationMs));
            for(let i=0;i<count;i++){
                const first=hasVia&&progress<1/3;
                const begin=hasVia&&!first?middle[i]:from[i],end=first?middle[i]:to[i];
                const fraction=hasVia?(first?progress*3:(progress-1/3)*1.5):progress;
                const delta=wrap(end-begin+180)-180;
                angles[i]=wrap(begin+delta*fraction);
            }
            output.opacity=1-progress;output.progress=progress;
        }else{
            // This changes intensity only. It never invents moved coordinates
            // or a completion percentage for work whose duration is unknown.
            output.opacity=kind==='working'?.3+.4*Math.sin(at/120)**2:0;
            output.progress=0;
        }
        return output;
    }
    function transition(previous,next,{kind='verified-transition',indices:mapping=null,via=null}={}){
        requireValue(sequence(previous)&&sequence(next)&&previous.length===next.length
            &&Number.isInteger(previous.length)&&previous.length<=MAX_POINTS,'WORK_MOTION_STATE_SHAPE_INVALID');
        requireValue(mapping===null||(sequence(mapping)&&mapping.length===previous.length),'WORK_MOTION_INDEX_SHAPE_INVALID');
        requireValue(via===null||(sequence(via)&&via.length===previous.length),'WORK_MOTION_VIA_SHAPE_INVALID');
        requireValue(typeof kind==='string'&&kind.length>0&&kind.length<=80,'WORK_MOTION_KIND_INVALID');
        let changed=0;
        // Validate before replacing a pending transition. A bad presentation
        // request cannot damage the existing verified presentation.
        for(let i=0;i<previous.length;i++){
            requireValue(degree(previous[i])&&degree(next[i]),'WORK_MOTION_DEGREE_INVALID');
            if(via!==null)requireValue(degree(via[i]),'WORK_MOTION_DEGREE_INVALID');
            if(mapping!==null)requireValue(Number.isInteger(mapping[i])&&mapping[i]>=0&&mapping[i]<MAX_POINTS,
                'WORK_MOTION_INDEX_INVALID');
            if(previous[i]!==next[i]||(via!==null&&(previous[i]!==via[i]||via[i]!==next[i])))changed++;
        }
        const at=stamp(now());clearTransition();
        if(!enabled||changed===0)return sample(at);
        count=Math.min(limit,changed);changedCount=changed;
        // Two scans avoid allocating an O(state-size) list of changed entries.
        // Include both ends when more than one representative is displayed.
        let selected=0,ordinal=0;
        for(let i=0;i<previous.length&&selected<count;i++)if(previous[i]!==next[i]||(via!==null&&(previous[i]!==via[i]||via[i]!==next[i]))){
            const rank=count===1?Math.floor((changed-1)/2):Math.round(selected*(changed-1)/(count-1));
            if(ordinal===rank){
                indices[selected]=mapping===null?i:mapping[i];
                from[selected]=previous[i];to[selected]=next[i];middle[selected]=via===null?0:via[i];
                angles[selected]=previous[i];selected++;
            }
            ordinal++;
        }
        began=at;expires=at+durationMs;sourceKind=kind;hasVia=via!==null;transitioning=true;transitions++;
        return sample(at);
    }
    function setEnabled(value){
        requireValue(typeof value==='boolean','WORK_MOTION_ENABLED_INVALID');enabled=value;
        if(!enabled)clearTransition();return sample();
    }
    function setWorking(value){
        requireValue(typeof value==='boolean','WORK_MOTION_WORKING_INVALID');working=value;return sample();
    }
    function cancel(){working=false;clearTransition();return sample();}
    function status(){
        const at=stamp(now()),kind=kindAt(at);
        return {enabled,working,active:kind!=='idle',kind,count:kind==='transition'?count:0,
            changedCount:kind==='transition'?changedCount:0,maxPoints:limit,capacity:CAPACITY,durationMs,
            sourceKind,viaCheckpoint:hasVia,startedAt:transitioning?began:null,expiresAt:transitioning?expires:null,transitions,
            bufferBytes:indices.byteLength+angles.byteLength+from.byteLength+to.byteLength+middle.byteLength};
    }
    return {setEnabled,setWorking,transition,cancel,active,sample,status};
}
