/* Bounded local-view telemetry. Counts actual rendered frames and explicit
 * completed CPU work. No GPU time, host CPU percentage or inferred VRAM.
 */
const MODES=['PAUSAD','VY ÄNDRAD','ANIMERAR','ARBETAR'];
const TOOLS=['point','dynamics','ai','matrix','data','program','merkle'];
const THEME_ROLES=['base','canvas','panel','raised','hover','selected','line','edge',
    'bright','text','muted','dim','accent','info','positive','warning','negative',
    'blue','cyan','purple','orange','pink'];
const WORK_NAMES={program:'Program',inverse:'Baklänges',readback:'Avläsning',
    read:'Läsning',write:'Skrivning',pack:'Packning',restore:'Återställning',
    benchmark:'CPU-prov','benchmark-median':'Provmedian','gpu-sync':'GPU-synk · CPU',save:'Sparning',load:'Laddning',
    dynamics:'Kopplad rörelse','dynamics-check':'Dynamik · CPU-kontroll',rotor:'Fasprogram · CPU-arbete',
    'ai-train':'AI · träning','ai-recall':'AI · återkallning','ai-check':'AI · CPU-kontroll',
    matrix:'Relationsmatris','matrix-check':'Matris · kontroll',
    'neural-train':'Neuralt minne · träning','neural-recall':'Neuralt minne · återkallning','neural-check':'Neuralt minne · kontroll',
    'language-train':'Språknät · träning','language-growth':'Språknät · tillväxtprov','language-generate':'Språknät · textgenerering',
    'geometric-train':'Geometrisk modell · träning','geometric-growth':'Geometrisk modell · tillväxtprov',
    'geometric-knowledge-train':'Gemensam AI · träning','geometric-knowledge-growth':'Gemensam AI · tillväxtprov'};

function finite(value,label) {
    if(!Number.isFinite(value)||value<0)throw new RangeError(label+' must be finite and nonnegative');
    return value;
}
function integer(value,max,label) {
    if(!Number.isInteger(value)||value<0||value>max)throw new RangeError(label+' outside bounds');
    return value;
}
function optionalCount(value,label) {
    return value===undefined||value===null?null:integer(value,Number.MAX_SAFE_INTEGER,label);
}

const PACK_ENGINES=['cpu','gpu','cpu-save'];
const PACK_COUNTS=['contentRecords','uniqueContentRecords','deduplicatedContentRecords',
    'hashedRecords','reusedRecords','hashedBytes','reusedBytes','hashBatches',
    'cacheEntries','cacheSerializedBytes'];

// Completed package wall time includes awaits, archive validation and copying.
// It has its own bounded series and is never presented as CPU work or GPU time.
export class PackHistory {
    constructor({capacity=32}={}) {
        integer(capacity,32,'pack capacity');
        if(!capacity)throw new RangeError('pack capacity must be positive');
        this.capacity=capacity;this.rows=[];this.total=0;
    }
    record(event) {
        if(!event||!PACK_ENGINES.includes(event.engine))throw new TypeError('pack engine invalid');
        for(const key of ['packMs','prepareMs','archiveMs'])finite(event[key],key);
        if(typeof event.compactReused!=='boolean'||!event.metrics||typeof event.metrics!=='object')
            throw new TypeError('pack metrics required');
        const metrics={};
        for(const key of PACK_COUNTS)metrics[key]=integer(event.metrics[key],Number.MAX_SAFE_INTEGER,key);
        const row={engine:event.engine,packMs:event.packMs,prepareMs:event.prepareMs,
            archiveMs:event.archiveMs,compactReused:event.compactReused,metrics};
        this.rows.push(row);if(this.rows.length>this.capacity)this.rows.shift();
        this.total++;return this.entries().at(-1);
    }
    entries() {return this.rows.map(row=>({...row,metrics:{...row.metrics}}));}
    status() {return {packCount:this.rows.length,totalPacks:this.total,lastPack:this.entries().at(-1)||null};}
}

// Float64 counters retain measured precision; absent frame durations are NaN
// internally and are exposed as null, never as an invented zero-duration frame.
export class TelemetryHistory {
    constructor({samples=60,operations=32}={}) {
        integer(samples,60,'sample capacity');integer(operations,32,'operation capacity');
        if(!samples||!operations)throw new RangeError('history capacities must be positive');
        this.capacity=samples;this.operationCapacity=operations;
        this.times=new Float64Array(samples);this.elapsed=new Float64Array(samples);
        this.fps=new Float64Array(samples);this.cpu=new Float64Array(samples);
        this.frames=new Uint32Array(samples);this.modes=new Uint8Array(samples);
        this.gaps=new Uint8Array(samples);this.gapPending=false;
        this.cpu.fill(NaN);
        this.workTimes=new Float64Array(operations);this.workCpu=new Float64Array(operations);
        this.workUnits=new Float64Array(operations);this.workErrors=new Float64Array(operations);
        this.workUnits.fill(NaN);this.workErrors.fill(NaN);this.workKinds=new Array(operations);
        this.count=0;this.next=0;this.workCount=0;this.workNext=0;this.totalOperations=0;
        this.active=false;this.windowStart=null;this.lastFrame=null;this.windowFrames=0;this.windowCpu=0;
    }
    setActive(value,timestamp) {
        if(typeof value!=='boolean')throw new TypeError('active must be boolean');
        finite(timestamp,'timestamp');
        if(value===this.active)return;
        if(!value&&this.count)this.gapPending=true;
        this.active=value;this.windowStart=value?timestamp:null;
        this.lastFrame=null;this.windowFrames=0;this.windowCpu=0;
    }
    recordFrame({timestamp,frameMs,rendered=true}) {
        finite(timestamp,'timestamp');finite(frameMs,'frameMs');
        if(typeof rendered!=='boolean')throw new TypeError('rendered must be boolean');
        if(!this.active||!rendered)return false;
        if(timestamp<this.windowStart||(this.lastFrame!==null&&timestamp<this.lastFrame))
            throw new RangeError('frame timestamp moved backwards');
        this.lastFrame=timestamp;this.windowFrames++;this.windowCpu+=frameMs;
        return true;
    }
    sample(timestamp,{playing=false,busy=false}={}) {
        finite(timestamp,'timestamp');
        if(!this.active)return null;
        const elapsedMs=timestamp-this.windowStart;
        if(elapsedMs<0)throw new RangeError('sample timestamp moved backwards');
        if(this.lastFrame!==null&&timestamp<this.lastFrame)
            throw new RangeError('sample precedes an observed frame');
        if(!elapsedMs)return null;
        const frames=this.windowFrames,frameMs=frames?this.windowCpu/frames:null;
        const mode=busy?3:playing?2:frames?1:0;
        const row={timestamp,elapsedMs,fps:frames*1000/elapsedMs,frameMs,frames,mode:MODES[mode],gapBefore:this.gapPending};
        const at=this.next;
        this.times[at]=timestamp;this.elapsed[at]=elapsedMs;this.fps[at]=row.fps;
        this.cpu[at]=frameMs===null?NaN:frameMs;this.frames[at]=frames;this.modes[at]=mode;
        this.gaps[at]=this.gapPending?1:0;this.gapPending=false;
        this.next=(at+1)%this.capacity;this.count=Math.min(this.count+1,this.capacity);
        this.windowStart=timestamp;this.windowFrames=0;this.windowCpu=0;
        return row;
    }
    recordOperation({kind,cpuMs,units,errors,timestamp=0}) {
        if(typeof kind!=='string'||!/^[a-z][a-z0-9_-]{0,31}$/i.test(kind))
            throw new TypeError('operation kind must be a short identifier');
        finite(cpuMs,'cpuMs');finite(timestamp,'timestamp');
        const safeUnits=optionalCount(units,'units'),safeErrors=optionalCount(errors,'errors'),at=this.workNext;
        this.workKinds[at]=kind;this.workCpu[at]=cpuMs;this.workTimes[at]=timestamp;
        this.workUnits[at]=safeUnits===null?NaN:safeUnits;
        this.workErrors[at]=safeErrors===null?NaN:safeErrors;
        this.workNext=(at+1)%this.operationCapacity;
        this.workCount=Math.min(this.workCount+1,this.operationCapacity);this.totalOperations++;
        return this.operations().at(-1);
    }
    samples() {
        const rows=[];
        for(let i=0;i<this.count;i++) {
            const at=(this.next-this.count+i+this.capacity)%this.capacity;
            rows.push({timestamp:this.times[at],elapsedMs:this.elapsed[at],fps:this.fps[at],
                frameMs:Number.isFinite(this.cpu[at])?this.cpu[at]:null,
                frames:this.frames[at],mode:MODES[this.modes[at]],gapBefore:!!this.gaps[at]});
        }
        return rows;
    }
    operations() {
        const rows=[];
        for(let i=0;i<this.workCount;i++) {
            const at=(this.workNext-this.workCount+i+this.operationCapacity)%this.operationCapacity;
            rows.push({timestamp:this.workTimes[at],kind:this.workKinds[at],cpuMs:this.workCpu[at],
                units:Number.isFinite(this.workUnits[at])?this.workUnits[at]:null,
                errors:Number.isFinite(this.workErrors[at])?this.workErrors[at]:null});
        }
        return rows;
    }
    status() {
        return {active:this.active,sampleCount:this.count,operationCount:this.workCount,
            totalOperations:this.totalOperations,latest:this.samples().at(-1)||null,
            lastOperation:this.operations().at(-1)||null};
    }
}

// Null separates observations with no measured duration. The path never joins
// a missing observation to a measured one, or substitutes fabricated values.
export function seriesPath(values,{width=300,height=48,floor=1,breakBefore=[]}={}) {
    if(!Array.isArray(values)||values.length>60)throw new RangeError('series must contain at most 60 observations');
    finite(width,'width');finite(height,'height');finite(floor,'floor');
    if(!width||!height||!floor)throw new RangeError('plot dimensions and floor must be positive');
    if(!Array.isArray(breakBefore)||breakBefore.length>values.length
            ||breakBefore.some(x=>typeof x!=='boolean'))throw new TypeError('plot breaks must be booleans');
    const observed=values.filter(x=>x!==null);
    for(const value of observed)finite(value,'series value');
    const max=Math.max(floor,...observed),pad=2,span=Math.max(1,values.length-1);
    let path='',pen=false;
    for(let i=0;i<values.length;i++) {
        if(breakBefore[i])pen=false;
        if(values[i]===null){pen=false;continue;}
        const x=pad+(width-pad*2)*i/span;
        const y=height-pad-(height-pad*2)*values[i]/max;
        path+=(pen?' L':' M')+x.toFixed(2)+' '+y.toFixed(2);pen=true;
    }
    return {path:path.trim(),max,observations:observed.length};
}

export function createDashboard({status:getState,isLive=()=>true,now=()=>performance.now(),
                                 document:doc=globalThis.document,
                                 setTimer=globalThis.setInterval,clearTimer=globalThis.clearInterval,
                                 clearPackCache=null,onToolChanged=null}={}) {
    if(typeof getState!=='function'||typeof isLive!=='function'||typeof now!=='function'
            ||typeof setTimer!=='function'||typeof clearTimer!=='function'||!doc
            ||(clearPackCache!==null&&typeof clearPackCache!=='function')
            ||(onToolChanged!==null&&typeof onToolChanged!=='function'))
        throw new TypeError('dashboard callbacks and document required');
    const history=new TelemetryHistory(),packs=new PackHistory(),listeners=[];
    // Actual rendered frames only. Reused plot bins bound both retained RAM
    // and SVG work; moving the viewport never creates another observation.
    // One extra bin covers the two partial edge buckets. Bucket boundaries
    // belong to measured time, not to the sliding viewport.
    const liveCapacity=1200,plotBins=91,plotWindowMs=3000,workWindowMs=10000,plotBinMs=plotWindowMs/(plotBins-1),
        workBinMs=workWindowMs/60,workBucketCapacity=62,workPlotCapacity=workBucketCapacity*4,
        chartPeriod=1000/60,chartToleranceMs=.5,counterPeriod=250,
        liveTimes=new Float64Array(liveCapacity),liveCpu=new Float64Array(liveCapacity),
        liveIntervals=new Float64Array(liveCapacity),liveBreaks=new Uint8Array(liveCapacity),
        fpsTimes=new Float64Array(plotBins),fpsValues=new Float64Array(plotBins),
        cpuTimes=new Float64Array(plotBins),cpuValues=new Float64Array(plotBins),plotBreaks=new Uint8Array(plotBins),
        workBuckets=new Float64Array(workBucketCapacity),workPointTimes=new Float64Array(workPlotCapacity),
        workPointValues=new Float64Array(workPlotCapacity),workPointIds=new Float64Array(workPlotCapacity),
        workTimes=new Float64Array(workPlotCapacity),workValues=new Float64Array(workPlotCapacity),workOrder=new Uint16Array(4),timedCharts=new Map();
    workBuckets.fill(NaN);
    let requestedActive=true,timer=null,disposed=false,activeTool='point',cachedState={},latestSample=null,
        liveCount=0,liveNext=0,latestFrame=null,nextChartTime=null,nextCounterTime=null,chartPaintCount=0,lastChartTimestamp=null;
    const node=id=>doc.getElementById(id);
    const text=(id,value)=>{const target=node(id),content=String(value);if(target&&target.textContent!==content)target.textContent=content;};
    const all=selector=>Array.from(doc.querySelectorAll(selector));
    function listen(target,name,handler) {
        target.addEventListener(name,handler);listeners.push(()=>target.removeEventListener(name,handler));
    }
    function plot(id,values,floor,label,breakBefore=[]) {
        const svg=node(id);if(!svg)return;
        let line=svg.querySelector('[data-series="primary"]');
        if(!line){line=doc.createElementNS('http://www.w3.org/2000/svg','path');line.setAttribute('data-series','primary');line.setAttribute('class','chart-series');svg.appendChild(line);}
        const rendered=seriesPath(values,{floor,breakBefore});
        line.setAttribute('d',rendered.path);line.setAttribute('fill','none');
        line.setAttribute('stroke','currentColor');line.setAttribute('stroke-width','1.5');
        svg.setAttribute('viewBox','0 0 300 48');svg.setAttribute('aria-label',label);
        svg.setAttribute('data-observations',String(rendered.observations));
        let marker=svg.querySelector('[data-last-point]');
        if(!marker){marker=doc.createElementNS('http://www.w3.org/2000/svg','circle');marker.setAttribute('data-last-point','');marker.setAttribute('class','chart-series');marker.setAttribute('r','2');svg.appendChild(marker);}
        const last=values.findLastIndex(Number.isFinite);
        marker.setAttribute('visibility',last<0?'hidden':'visible');
        if(last>=0){marker.setAttribute('cx',String(2+296*last/Math.max(1,values.length-1)));
            marker.setAttribute('cy',String(46-44*values[last]/rendered.max));}
        return rendered;
    }
    function timedPlot(id,times,values,count,floor,timestamp,label,{breaks=null,windowMs=plotWindowMs}={}) {
        let slot=timedCharts.get(id);
        if(!slot){
            const svg=node(id);if(!svg)return;
            let line=svg.querySelector('[data-series="primary"]'),marker=svg.querySelector('[data-last-point]');
            if(!line){line=doc.createElementNS('http://www.w3.org/2000/svg','path');line.setAttribute('data-series','primary');line.setAttribute('class','chart-series');svg.appendChild(line);}
            if(!marker){marker=doc.createElementNS('http://www.w3.org/2000/svg','circle');marker.setAttribute('data-last-point','');marker.setAttribute('class','chart-series');marker.setAttribute('r','2');svg.appendChild(marker);}
            const area=doc.createElementNS('http://www.w3.org/2000/svg','path');area.setAttribute('class','chart-area');
            area.setAttribute('aria-hidden','true');svg.insertBefore(area,line);
            line.setAttribute('fill','none');line.setAttribute('stroke','currentColor');line.setAttribute('stroke-width','2');line.setAttribute('stroke-linecap','round');line.setAttribute('stroke-linejoin','round');
            svg.setAttribute('viewBox','0 0 300 48');svg.setAttribute('aria-label',label);
            slot={svg,line,marker,area,max:floor,velocity:0,scaleTime:null};timedCharts.set(id,slot);
        }
        const start=timestamp-windowMs;let peak=0,observations=0,last=-1,path='',fill='',pen=false,firstX=0,prevX=0,prevY=0;
        for(let i=0;i<count;i++)if(Number.isFinite(values[i])&&times[i]>=start&&times[i]<=timestamp)peak=Math.max(peak,values[i]);
        const target=Math.max(floor,Math.min(Number.MAX_VALUE,peak*1.2)),
            dt=slot.scaleTime===null?0:Math.min(.05,Math.max(0,(timestamp-slot.scaleTime)/1000));
        // TMOG's exact critically damped spring, applied to presentation scale
        // only. Real observations never move or acquire fabricated oscillation.
        if(slot.scaleTime===null){slot.max=target;slot.velocity=0;}
        else if(dt>0){
            // Normalize before the exact step so every admitted finite value
            // stays representable, including unusually large imported timings.
            const norm=Math.max(target,slot.max,Math.abs(slot.velocity)),omega=target>slot.max?12:9,
                offset=slot.max/norm-target/norm,velocity=slot.velocity/norm,
                impulse=velocity+omega*offset,decay=Math.exp(-omega*dt),
                position=target/norm+(offset+impulse*dt)*decay,
                speed=(velocity-omega*impulse*dt)*decay,limit=Number.MAX_VALUE/norm;
            slot.max=Math.min(limit,Math.max(0,position))*norm;
            slot.velocity=Math.sign(speed)*Math.min(limit,Math.abs(speed))*norm;
        }
        slot.scaleTime=timestamp;
        // Immediate containment keeps a new real peak visible while the
        // remaining headroom opens softly. Release follows the spring.
        if(slot.max<Math.max(floor,peak)){slot.max=Math.max(floor,peak);slot.velocity=0;}
        const max=slot.max;
        function closeFill(){if(pen)fill+=' L'+prevX.toFixed(2)+' 46 L'+firstX.toFixed(2)+' 46 Z';}
        for(let i=0;i<count;i++){
            if(breaks?.[i]){closeFill();pen=false;}
            // Empty reduction buckets are not extra observations or pauses.
            // Explicit visibility/long-frame breaks still split measured runs.
            if(!Number.isFinite(values[i])||times[i]<start||times[i]>timestamp)continue;
            const x=2+296*(times[i]-start)/windowMs,y=46-44*(values[i]/max);
            // Bounded cubic handles stay between the two measured endpoints:
            // softer hills through every observation, without extra extrema.
            const segment=pen?' C'+(prevX+(x-prevX)/3).toFixed(2)+' '+prevY.toFixed(2)+' '
                +(x-(x-prevX)/3).toFixed(2)+' '+y.toFixed(2)+' '+x.toFixed(2)+' '+y.toFixed(2)
                :' M'+x.toFixed(2)+' '+y.toFixed(2);
            if(!pen)firstX=x;
            path+=segment;fill+=segment;prevX=x;prevY=y;pen=true;
            observations++;last=i;
        }
        closeFill();slot.area.setAttribute('d',fill.trim());
        slot.line.setAttribute('d',path.trim());slot.svg.setAttribute('data-observations',String(observations));
        slot.svg.setAttribute('data-window-ms',String(windowMs));slot.svg.setAttribute('data-window-end',String(timestamp));
        slot.svg.setAttribute('data-scale-max',String(max));
        slot.svg.setAttribute('aria-label',label+' Skala 0–'+max+'.');
        slot.marker.setAttribute('visibility',last<0?'hidden':'visible');
        if(last>=0){slot.marker.setAttribute('cx',String(2+296*(times[last]-start)/windowMs));slot.marker.setAttribute('cy',String(46-44*(values[last]/max)));}
    }
    function frameCounters(timestamp=now(),force=false) {
        if(!force&&nextCounterTime!==null&&timestamp+chartToleranceMs<nextCounterTime)return;
        nextCounterTime=timestamp+counterPeriod;
        if(latestFrame){
            let frames=0,intervals=0,elapsed=0,cpu=0;
            for(let i=0;i<liveCount;i++){
                const at=(liveNext-1-i+liveCapacity)%liveCapacity;
                if(liveTimes[at]<timestamp-1000)break;
                frames++;cpu+=liveCpu[at];
                if(liveIntervals[at]>0){intervals++;elapsed+=liveIntervals[at];}
                if(liveBreaks[at])break;
            }
            text('frame-value',intervals?(intervals*1000/elapsed).toFixed(1):frames?'—':'0.0');
            text('frame-note',intervals?'1 s snitt · '+(elapsed/intervals).toFixed(2)+' ms/bild · kurva 3 s':frames?'Första ritade bilden · kurva 3 s':'Inga nya bildrutor · kurva 3 s');
            text('time-value',frames?(cpu/frames).toFixed(2):'—');text('time-note','1 s snitt · JS + WebGL-inlämning · kurva 3 s');
        }else{
            text('frame-value',latestSample?latestSample.fps.toFixed(1):'—');
            text('frame-note',latestSample?latestSample.mode+' · 3 s':'Väntar på första ritade bilden · 3 s');
            text('time-value','—');text('time-note','Inga nya bildrutor');
        }
        const scale=id=>{const value=timedCharts.get(id+'-chart')?.max??1;return value.toFixed(value>=100?0:value>=10?1:2);};
        text('frame-scale','0–'+scale('frame'));
        text('time-scale','0–'+scale('time'));
        text('work-scale','0–'+scale('work'));
    }
    function recordWorkGraph(row) {
        const bucket=Math.floor(row.timestamp/workBinMs),slot=bucket%workBucketCapacity,at=slot*4,id=history.totalOperations;
        // Diagnostic history still retains32 operations. Plot retention is
        // bounded by TIME instead: first/min/max/last actual job per fixed
        // bucket. Faster completions cannot shrink its10s coverage to32 jobs.
        if(workBuckets[slot]!==bucket){
            if(workBuckets[slot]>bucket)return;
            workBuckets[slot]=bucket;
            for(let offset=0;offset<4;offset++){
                workPointTimes[at+offset]=row.timestamp;workPointValues[at+offset]=row.cpuMs;workPointIds[at+offset]=id;
            }
        }else{
            if(row.cpuMs<workPointValues[at+1]){
                workPointTimes[at+1]=row.timestamp;workPointValues[at+1]=row.cpuMs;workPointIds[at+1]=id;
            }
            if(row.cpuMs>workPointValues[at+2]){
                workPointTimes[at+2]=row.timestamp;workPointValues[at+2]=row.cpuMs;workPointIds[at+2]=id;
            }
            workPointTimes[at+3]=row.timestamp;workPointValues[at+3]=row.cpuMs;workPointIds[at+3]=id;
        }
    }
    function collectWorkGraph(timestamp) {
        const start=timestamp-workWindowMs,first=Math.max(0,Math.floor(start/workBinMs)),last=Math.floor(timestamp/workBinMs);
        let count=0;
        const firstSlot=first%workBucketCapacity;
        for(let offset=0;offset<workBucketCapacity;offset++){
            const slot=(firstSlot+offset)%workBucketCapacity,bucket=workBuckets[slot];
            if(!Number.isFinite(bucket)||bucket<first||bucket>last)continue;
            const at=slot*4;let length=0;
            for(let offset=0;offset<4;offset++){
                const index=at+offset,time=workPointTimes[index],id=workPointIds[index];
                if(time<start||time>timestamp)continue;
                let position=length,duplicate=false;
                for(let previous=0;previous<length;previous++)if(workPointIds[workOrder[previous]]===id){duplicate=true;break;}
                if(duplicate)continue;
                while(position>0){const previous=workOrder[position-1];
                    if(workPointTimes[previous]<time||workPointTimes[previous]===time&&workPointIds[previous]<id)break;
                    workOrder[position]=previous;position--;
                }
                workOrder[position]=index;length++;
            }
            for(let index=0;index<length;index++){
                const point=workOrder[index];workTimes[count]=workPointTimes[point];workValues[count++]=workPointValues[point];
            }
        }
        return count;
    }
    function refreshCharts(timestamp) {
        fpsValues.fill(NaN);cpuValues.fill(NaN);plotBreaks.fill(0);
        const start=timestamp-plotWindowMs,startBin=Math.floor(start/plotBinMs);
        for(let i=0;i<liveCount;i++){
            const at=(liveNext-liveCount+i+liveCapacity)%liveCapacity,time=liveTimes[at];
            if(time<start||time>timestamp)continue;
            const bin=Math.floor(time/plotBinMs)-startBin,
                fps=liveIntervals[at]>0?1000/liveIntervals[at]:NaN;
            // A short hide/resume can share a bucket with the previous run.
            // Its earlier peak must not become the resumed run's endpoint.
            if(liveBreaks[at]){fpsValues[bin]=cpuValues[bin]=NaN;plotBreaks[bin]=1;}
            // Retain the slow frame / CPU spike in each fixed time bucket.
            // New frames cannot erase a measured peak inside that bucket.
            if(Number.isFinite(fps)&&(!Number.isFinite(fpsValues[bin])||fps<fpsValues[bin])){fpsTimes[bin]=time;fpsValues[bin]=fps;}
            if(!Number.isFinite(cpuValues[bin])||liveCpu[at]>cpuValues[bin]){cpuTimes[bin]=time;cpuValues[bin]=liveCpu[at];}
        }
        timedPlot('frame-chart',fpsTimes,fpsValues,plotBins,Number.isFinite(cachedState.targetHz)&&cachedState.targetHz>0?cachedState.targetHz:60,timestamp,
            'Faktiska intervall mellan ritade bilder. Rörlig tidsaxel: senaste 3 sekunder; luckor saknar nya bilder.',{breaks:plotBreaks});
        timedPlot('time-chart',cpuTimes,cpuValues,plotBins,.1,timestamp,
            'Uppmätt JS-tid och WebGL-inlämning för faktiskt ritade bilder. Senaste 3 sekunder; ingen GPU-tid.',{breaks:plotBreaks});
        const count=collectWorkGraph(timestamp);
        timedPlot('work-chart',workTimes,workValues,count,1,timestamp,
            'Kurva mellan verkliga jobbslut. Första, lägsta, högsta och sista jobbet per fast tidsintervall bevaras. Senaste 10 sekunder; linjen visar jobbtider, inte löpande CPU-belastning.',{windowMs:workWindowMs});
        frameCounters(timestamp);chartPaintCount++;lastChartTimestamp=timestamp;
    }
    function tick(timestamp=now()) {
        finite(timestamp,'chart timestamp');
        if(disposed||!history.active)return false;
        if(!isLive()||doc.hidden){synchronize();return false;}
        if(lastChartTimestamp!==null&&timestamp<lastChartTimestamp)return false;
        // Renderer clocks are quantized and display callbacks can arrive a
        // fraction before their nominal slot. Keep that slot rather than
        // aliasing a steady60Hz callback into alternating missed paints.
        if(nextChartTime!==null&&timestamp+chartToleranceMs<nextChartTime)return false;
        const due=nextChartTime;
        nextChartTime=due===null?timestamp+chartPeriod:due+Math.max(1,Math.floor((timestamp-due)/chartPeriod)+1)*chartPeriod;
        refreshCharts(timestamp);return true;
    }
    function refreshPacks(state) {
        const rows=packs.entries(),last=rows.at(-1),cache=state.packCache||null;
        const amount=value=>value>=1048576?(value/1048576).toFixed(2)+' MiB'
            :value>=1024?(value/1024).toFixed(1)+' KiB':value+' B';
        const known=value=>Number.isSafeInteger(value)&&value>=0;
        const compact=known(cache?.compactSerializedBytes)?cache.compactSerializedBytes:0;
        const clear=node('clear-pack-cache');
        if(clear)clear.disabled=!!state.busy||!clearPackCache
            ||!known(cache?.serializedBytes)||(cache.serializedBytes===0&&compact===0);
        text('pack-cache-size',known(cache?.serializedBytes)
            ?'Återbruk '+amount(cache.serializedBytes)+' · paketcache '+amount(compact)
            :'Återbruk ej tillgängligt');
        text('pack-total-value',last?last.packMs.toFixed(2)+' ms':'—');
        if(last){
            const m=last.metrics,gpuBatches=last.engine==='gpu'?m.hashBatches:0;
            text('pack-summary','Senast: '+m.hashedRecords+' nyhashade · '+m.reusedRecords+' återanvända · '
                +m.deduplicatedContentRecords+' delade\nGPU-jobb '+gpuBatches+' · ny hashindata '+amount(m.hashedBytes));
        }else text('pack-summary','Ingen packning mätt ännu. Oförändrade verifierade noder kan återanvändas.');
        const chart=plot('pack-total-chart',rows.map(row=>row.packMs),1,
            'Total väggtid för de senaste högst 32 slutförda packningarna, i körningsordning. Inklusive väntan och arkivarbete; ingen CPU- eller GPU-tidsmätning.');
        const engine=last?(last.engine==='gpu'?'GPU-val':last.engine==='cpu-save'?'CPU · spara':'CPU'):'';
        text('pack-total-note',last?engine+' · '+last.prepareMs.toFixed(2)+' ms förberedning · '
            +last.archiveMs.toFixed(2)+' ms arkiv'+(last.compactReused?' · paket återanvänt':'')
            +'\n'+rows.length+' av högst 32 packningar · skala 0–'+(chart?.max||1).toFixed(2)+' ms'
            :'Endast slutförda packningar. Ingen automatisk provkörning.');
    }
    function refresh() {
        if(disposed||!history.active)return;
        const state=cachedState=getState()||{},work=history.operations();
        refreshPacks(state);
        const lastWork=work.at(-1);
        frameCounters(now(),!latestFrame);
        text('work-value',lastWork?lastWork.cpuMs.toFixed(2):'—');
        text('work-note',lastWork?(WORK_NAMES[lastWork.kind]||lastWork.kind)+' · '+history.totalOperations
            +(lastWork.kind==='benchmark-median'?' mätningar · median':' körningar')+' · slutförda jobb · 10 s':'Inga körningar ännu');
        tick(now());
        const components={model:state.bytes?.typedArrayBytes,packed:state.bytes?.packedPayloadBytes,
            render:state.renderBytes,archive:state.archiveBytes>0?state.archiveBytes:undefined};
        const max=Math.max(1,...Object.values(components).filter(Number.isFinite));
        for(const bar of all('[data-byte-value]')) {
            const value=components[bar.getAttribute('data-byte-value')];
            bar.style.width=Number.isFinite(value)&&value>=0?(value/max*100).toFixed(2)+'%':'0%';
            bar.setAttribute('data-known',Number.isFinite(value)?'true':'false');
        }
    }
    function sample(timestamp=now()) {
        if(disposed||!history.active)return null;
        if(!isLive()||doc.hidden){synchronize();return null;}
        const state=getState()||{},row=history.sample(timestamp,{playing:!!state.playing,busy:!!state.busy});
        if(row){latestSample=row;if(!row.frames)latestFrame=null;}
        refresh();return row;
    }
    function synchronize() {
        const enabled=!disposed&&requestedActive&&!!isLive()&&!doc.hidden;
        if(enabled!==history.active){
            nextChartTime=nextCounterTime=null;latestFrame=latestSample=null;frameCounters(now(),true);
        }
        history.setActive(enabled,now());
        if(enabled&&timer===null)timer=setTimer(()=>sample(),1000);
        if(!enabled&&timer!==null){clearTimer(timer);timer=null;}
        text('telemetry-state',enabled?'LIVE · grafer upp till 60 Hz':'VILAR · mätning pausad');
        if(enabled)refresh();
    }
    function setActive(value) {
        if(typeof value!=='boolean')throw new TypeError('active must be boolean');
        requestedActive=value;synchronize();return history.active;
    }
    function activateTool(key) {
        if(!TOOLS.includes(key))throw new RangeError('unknown tool');
        if(disposed)return false;
        activeTool=key;
        for(const button of all('[data-tool]')) {
            const selected=button.getAttribute('data-tool')===key;
            button.setAttribute('aria-selected',selected?'true':'false');
            button.setAttribute('tabindex',selected?'0':'-1');
            button.classList.toggle('active',selected);
        }
        for(const tool of TOOLS) {
            const panel=node('tool-'+tool);if(!panel)continue;
            const selected=tool===key;panel.hidden=!selected;
            panel.setAttribute('aria-hidden',selected?'false':'true');
        }
        onToolChanged?.(key);
        return true;
    }
    for(const button of all('[data-tool]')) {
        const key=button.getAttribute('data-tool');
        listen(button,'click',()=>activateTool(key));
        listen(button,'keydown',event=>{
            const at=TOOLS.indexOf(key);let next=null;
            if(event.key==='ArrowRight')next=(at+1)%TOOLS.length;
            else if(event.key==='ArrowLeft')next=(at+TOOLS.length-1)%TOOLS.length;
            else if(event.key==='Home')next=0;
            else if(event.key==='End')next=TOOLS.length-1;
            if(next===null)return;
            event.preventDefault();activateTool(TOOLS[next]);
            const target=all('[data-tool]').find(x=>x.getAttribute('data-tool')===TOOLS[next]);
            target?.focus();
        });
    }
    const clearPack=node('clear-pack-cache');
    if(clearPack)listen(clearPack,'click',()=>{
        const state=getState()||{};
        if(disposed||state.busy||!clearPackCache||doc.hidden||!isLive())return;
        try{clearPackCache();refresh();}
        catch{text('pack-cache-size','Återbruk kunde inte tömmas. Försök igen när arbetet är klart.');}
    });
    listen(doc,'visibilitychange',synchronize);
    activateTool('point');synchronize();
    return {
        recordFrame(event){
            if(disposed)return false;
            const previous=history.lastFrame;if(!history.recordFrame(event))return false;
            const at=liveNext;
            liveTimes[at]=event.timestamp;liveCpu[at]=event.frameMs;
            liveIntervals[at]=previous===null?NaN:event.timestamp-previous;
            liveBreaks[at]=(previous===null&&liveCount>0)||(previous!==null&&event.timestamp-previous>250)?1:0;
            liveNext=(at+1)%liveCapacity;liveCount=Math.min(liveCount+1,liveCapacity);
            if(!latestFrame)latestFrame={timestamp:0,frameMs:0,interval:null};
            latestFrame.timestamp=event.timestamp;latestFrame.frameMs=event.frameMs;
            latestFrame.interval=previous===null?null:event.timestamp-previous;
            frameCounters(event.timestamp);return true;
        },
        recordOperation(event){
            if(disposed)return null;
            const result=history.recordOperation({...event,timestamp:event.timestamp??now()});
            recordWorkGraph(result);
            refresh();return result;
        },
        recordPack(event){
            if(disposed)return null;
            const result=packs.record(event);refresh();return result;
        },
        sample,setActive,activateTool,refresh,tick,
        setTheme(palette) {
            if(!palette||typeof palette!=='object')return 0;
            let applied=0;
            for(const role of THEME_ROLES)if(typeof palette[role]==='string'&&/^#[0-9a-f]{6}$/i.test(palette[role])) {
                doc.documentElement.style.setProperty('--'+role,palette[role]);applied++;
            }
            return applied;
        },
        status:()=>({...history.status(),...packs.status(),timerActive:timer!==null,activeTool,
            graphPaintCount:chartPaintCount,lastGraphTimestamp:lastChartTimestamp,graphFrameSamples:liveCount,graphWindowMs:plotWindowMs,
            graphWorkWindowMs:workWindowMs,graphWorkPointCapacity:workPlotCapacity,graphWorkHistoryBytes:workBuckets.byteLength+workPointTimes.byteLength
                +workPointValues.byteLength+workPointIds.byteLength+workTimes.byteLength+workValues.byteLength+workOrder.byteLength}),
        dispose(){
            if(disposed)return;
            requestedActive=false;disposed=true;history.setActive(false,now());
            if(timer!==null){clearTimer(timer);timer=null;}
            nextChartTime=null;timedCharts.clear();
            for(const remove of listeners)remove();
        }
    };
}
