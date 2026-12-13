/* Reproducible, bounded associative-memory experiment. This is a test harness,
 * not another application engine. Dense weights and recall are independent of
 * the production overlap-factor implementation. Geometry is an explicit extra
 * coding/readback path; it is never credited with the factorization's gains. */
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import * as N from '../../qml/components/engine/RelationCloudNeural.js';
import * as V from '../../qml/components/engine/RelationCloudNeuralView.js';
import * as G from '../../qml/components/engine/RelationCloudGeometry.js';
import {createModel as createCarrier} from '../../qml/components/engine/RelationCloudMath.js';

const clock=()=>performance.now();
export const DEFAULTS=Object.freeze({neurons:512,patterns:32,sweeps:8,replicates:2,seed:20261204});
const KINDS=['binary-orthogonal','ternary-common-zero-orthogonal','binary-random','ternary-independent-zero-random'];
const LEVELS=[...([0,.05,.1,.2,.3].map(fraction=>({kind:'flip',fraction}))),
    {kind:'erase',fraction:.25},{kind:'erase',fraction:.5}];
function randomSource(seed){let state=seed>>>0;return ()=>{state=(state+0x6d2b79f5)>>>0;let t=Math.imul(state^(state>>>15),1|state);t^=t+Math.imul(t^(t>>>7),61|t);return ((t^(t>>>14))>>>0)/4294967296;};}
function parity(x){x^=x>>>16;x^=x>>>8;x^=x>>>4;return(0x6996>>>(x&15))&1;}
function value(angle){return angle/90-1;}
function coded(v){return (v+1)*90;}
export function makePatterns(kind,{neurons=512,patterns=32,seed=20261204}={}){
    assert.ok(KINDS.includes(kind));assert.ok(neurons>=64&&neurons<=2048&&neurons%64===0);assert.ok(patterns>=1&&patterns<=32);
    const random=randomSource(seed);
    return Array.from({length:patterns},(_,mu)=>Uint8Array.from({length:neurons},(_,i)=>{
        if(kind==='binary-orthogonal')return parity(mu&i)?0:180;
        if(kind==='ternary-common-zero-orthogonal'){
            if(i%4===0)return 90;
            const active=Math.floor(i/4)*3+(i%4-1);return parity(mu&active)?0:180;
        }
        if(kind==='binary-random')return random()<.5?0:180;
        return [0,90,180][Math.floor(random()*3)];
    }));
}
export function corrupt(pattern,{kind='flip',fraction=.1,seed=1}={}){
    assert.ok(kind==='flip'||kind==='erase');assert.ok(fraction>=0&&fraction<=1);
    const random=randomSource(seed),indices=Uint16Array.from({length:pattern.length},(_,i)=>i),out=pattern.slice();
    const masked=Math.floor(pattern.length*fraction);let changed=0;
    for(let i=0;i<masked;i++){
        const j=i+Math.floor(random()*(indices.length-i)),chosen=indices[j];indices[j]=indices[i];indices[i]=chosen;
        const before=out[chosen];out[chosen]=kind==='erase'?90:before===90?(random()<.5?0:180):180-before;
        changed+=out[chosen]!==before;
    }
    return {input:out,selectedPositions:masked,changedPositions:changed};
}
export function denseTrain(patterns){
    const n=patterns[0].length,weights=new Int8Array(n*n);
    // At P<=32 each entry lies in [-32,32], so Int8 is sufficient. No
    // artificial Float32/Int32 inflation is used for the dense comparison.
    for(let i=0;i<n;i++)for(let j=i+1;j<n;j++){
        let w=0;for(const row of patterns)w+=value(row[i])*value(row[j]);
        weights[i*n+j]=w;weights[j*n+i]=w;
    }
    return weights;
}
export function denseRecall(weights,input,{sweeps=8,threshold=0}={}){
    const n=input.length;assert.equal(weights.length,n*n);
    const signed=Int8Array.from(input,value);let changes=0;
    for(let sweep=0;sweep<sweeps;sweep++)for(let i=0;i<n;i++){
        let field=0;for(let j=0;j<n;j++)field+=weights[i*n+j]*signed[j];
        const next=field>threshold?1:field<-threshold?-1:0;changes+=next!==signed[i];signed[i]=next;
    }
    return {states:Uint8Array.from(signed,coded),changes,neuronUpdates:n*sweeps};
}
export function denseEnergyTwice(weights,states,threshold=0){
    const n=states.length;let result=0;
    for(let i=0;i<n;i++){
        const s=value(states[i]);for(let j=0;j<n;j++)result-=weights[i*n+j]*s*value(states[j]);result+=2*threshold*s*s;
    }
    return result===0?0:result;
}
function factorTrain(patterns){
    const initial=N.createModel(patterns[0].length),result=N.referenceNeural(N.createRequest(initial,{operation:'train',patterns}));
    return {schema:N.MODEL_SCHEMA,neurons:result.neurons,factorCount:result.factorCount,factors:result.factors,states:result.states};
}
function factorRecall(model,input,{sweeps,threshold}){
    return N.referenceNeural(N.createRequest(model,{operation:'recall',input,sweeps,threshold}));
}
function typedBytes(object){return object?Object.values(object).reduce((sum,array)=>sum+(ArrayBuffer.isView(array)?array.byteLength:0),0):0;}
function same(a,b){if(a.length!==b.length)return false;for(let i=0;i<a.length;i++)if(a[i]!==b[i])return false;return true;}
function codecFactory(n){
    const carrierSource=G.createGeometry(createCarrier({clouds:9,pointsPerCloud:64,layout:'central',distribution:'volume'}),{normalize:true});
    const layout=V.createNeuralLayout(n,carrierSource.clouds),directions=new Float32Array(n*3);
    let carrier=null,physical=null,time=0;
    function at(t){time=t;carrier=G.observeGeometry(carrierSource,t,carrier);return carrier;}
    function write(codes){physical=V.projectNeuralGeometry(carrier,codes,layout,physical);return physical;}
    function read(){return N.readDirections(V.observeNeuralGeometry(physical,directions));}
    at(0);
    return {at,write,read,bytes:()=>({sourceGeometryBytes:G.storageBytes(carrierSource),layoutBytes:typedBytes(layout),
        carrierSnapshotBytes:typedBytes(carrier)+typedBytes(carrier?.pose),coordinateLayerBytes:typedBytes(physical),
        inverseDirectionBytes:directions.byteLength,time}),physical:()=>physical};
}
function geometricTrain(model,codec){
    const factors=new Uint8Array(model.factors.length);let projectedCodes=0;
    for(let mu=0;mu<model.factorCount;mu++){
        codec.at(mu*.03125);codec.write(model.factors.subarray(mu*model.neurons,(mu+1)*model.neurons));
        const decoded=codec.read();factors.set(decoded,mu*model.neurons);projectedCodes+=decoded.length;
    }
    assert.ok(same(factors,model.factors),'ALL trained factors must survive coordinate-only readback');
    return {model:{...model,factors,states:model.states.slice()},projectedCodes};
}
function geometricRecall(model,codec,input,{sweeps,threshold,time}){
    const start=clock();codec.at(time);const moved=clock();codec.write(input);const inputProjected=clock();
    const decoded=codec.read(),inputRead=clock();const result=factorRecall(model,decoded,{sweeps,threshold}),computed=clock();
    codec.write(result.states);const outputProjected=clock();const states=codec.read(),end=clock();
    return {...result,states,parts:{motionMs:moved-start,inputProjectionMs:inputProjected-moved,inputReadbackMs:inputRead-inputProjected,
        neuralMs:computed-inputRead,outputProjectionMs:outputProjected-computed,outputReadbackMs:end-outputProjected,
        geometryMs:(end-start)-(computed-inputRead),totalMs:end-start}};
}
function statistics(){return {exact:0,correctSymbols:0,totalSymbols:0,inputs:0,rejected:0};}
function addScore(stats,states,expected){
    stats.inputs++;if(!states){stats.rejected++;stats.totalSymbols+=expected.length;return;}
    let correct=0;for(let i=0;i<states.length;i++)correct+=states[i]===expected[i];
    stats.correctSymbols+=correct;stats.totalSymbols+=expected.length;stats.exact+=correct===expected.length;
}
function finished(stats){return {...stats,exactFraction:stats.exact/stats.inputs,symbolFraction:stats.correctSymbols/stats.totalSymbols};}
function median(values){const sorted=[...values].sort((a,b)=>a-b);return sorted.length%2?sorted[Math.floor(sorted.length/2)]:(sorted[sorted.length/2-1]+sorted[sorted.length/2])/2;}
function summary(values){return {medianMs:median(values),minMs:Math.min(...values),maxMs:Math.max(...values),samples:values.length};}
function processMemory(){const m=process.memoryUsage();return {rss:m.rss,heapUsed:m.heapUsed,external:m.external,arrayBuffers:m.arrayBuffers};}

export function probeKnownWrongAttractor(){
    // Independent stability lane used these different corruption seeds. Keep
    // its genuine failure visible instead of advertising ten percent noise as
    // universally recoverable from the favourable main trial's seed set.
    const patterns=makePatterns('ternary-common-zero-orthogonal'),model=factorTrain(patterns),weights=denseTrain(patterns),codec=codecFactory(512);
    const geometric=geometricTrain(model,codec),failures=[];let algorithmMismatches=0;
    for(let i=0;i<32;i++){
        const input=N.makeNoisyInput(patterns[i],.1,20261204+i),options={sweeps:8,threshold:0};
        const a=denseRecall(weights,input,options),b=factorRecall(model,input,options),c=geometricRecall(geometric.model,codec,input,{...options,time:i/32});
        if(!same(a.states,b.states)||!same(b.states,c.states))algorithmMismatches++;
        let incorrectSymbols=0;for(let j=0;j<512;j++)incorrectSymbols+=c.states[j]!==patterns[i][j];
        if(incorrectSymbols)failures.push({pattern:i,seed:20261204+i,incorrectSymbols});
    }
    return {patterns:32,neurons:512,noiseFraction:.1,sweeps:8,threshold:0,noiseGenerator:'production makeNoisyInput',
        failures,exact:32-failures.length,algorithmMismatches,expectedFailureDiagnostic:true};
}

export function runCorrectness(options={}){
    const config={...DEFAULTS,...options},rows=[],sets=[];let totalInputs=0,algorithmMismatches=0,geometryRejected=0,projectedFactorCodes=0;
    for(let setIndex=0;setIndex<KINDS.length;setIndex++){
        const kind=KINDS[setIndex],patterns=makePatterns(kind,config),model=factorTrain(patterns),weights=denseTrain(patterns),codec=codecFactory(config.neurons);
        const geometric=geometricTrain(model,codec);projectedFactorCodes+=geometric.projectedCodes;
        // Check a bounded, spread set of the independent dense entries against
        // the production weight accessor; report the count, not a full-matrix
        // audit that this experiment did not perform.
        const sampledPairWeightChecks=64;
        for(let pair=0;pair<sampledPairWeightChecks;pair++){
            const i=(pair*97)%config.neurons,j=(pair*193+pair%3)%config.neurons;
            assert.equal(weights[i*config.neurons+j],N.weightAt(geometric.model,i,j));
        }
        const threshold=kind==='ternary-independent-zero-random'?64:0;
        for(const level of LEVELS){
            const dense=statistics(),factor=statistics(),geometry=statistics();let changed=0,selected=0;
            for(let pattern=0;pattern<patterns.length;pattern++)for(let repeat=0;repeat<config.replicates;repeat++){
                const seed=(config.seed+setIndex*100003+pattern*997+repeat*6151+Math.round(level.fraction*1000)*31+(level.kind==='erase'?7907:0))>>>0;
                const stimulus=corrupt(patterns[pattern],{...level,seed});changed+=stimulus.changedPositions;selected+=stimulus.selectedPositions;
                const denseResult=denseRecall(weights,stimulus.input,{sweeps:config.sweeps,threshold});
                const factorResult=factorRecall(model,stimulus.input,{sweeps:config.sweeps,threshold});let geoResult;
                try{geoResult=geometricRecall(geometric.model,codec,stimulus.input,{sweeps:config.sweeps,threshold,time:(totalInputs%1024)/32});}
                catch(error){if(!/NEURAL_(GEOMETRY|VIEW_)/.test(error.message))throw error;geometryRejected++;}
                if(!same(denseResult.states,factorResult.states)||geoResult&&!same(factorResult.states,geoResult.states))algorithmMismatches++;
                assert.equal(denseResult.changes,factorResult.changes,'independent dense update order/threshold must agree');
                assert.equal(denseEnergyTwice(weights,factorResult.states,threshold),factorResult.energyAfter);
                addScore(dense,denseResult.states,patterns[pattern]);addScore(factor,factorResult.states,patterns[pattern]);addScore(geometry,geoResult?.states,patterns[pattern]);totalInputs++;
            }
            rows.push({set:kind,corruption:level.kind,fraction:level.fraction,threshold,selectedPositions:selected,changedPositions:changed,
                dense:finished(dense),factor:finished(factor),geometry:finished(geometry)});
        }
        const bytes=codec.bytes();sets.push({kind,neurons:config.neurons,patterns:config.patterns,threshold,modelFactorAndStateBytes:model.factors.byteLength+model.states.byteLength,
            denseWeightAndStateBytes:weights.byteLength+model.states.byteLength,denseWeightsInt8Bytes:weights.byteLength,
            symmetryPackedWeightsInt8Bytes:config.neurons*(config.neurons-1)/2,
            geometryBuffers:bytes,geometryExtraTypedBytes:bytes.sourceGeometryBytes+bytes.layoutBytes+bytes.carrierSnapshotBytes+bytes.coordinateLayerBytes+bytes.inverseDirectionBytes,
            geometricDecodedModelCopyBytes:geometric.model.factors.byteLength+geometric.model.states.byteLength,
            geometricExperimentResidentTypedBytes:model.factors.byteLength+model.states.byteLength+geometric.model.factors.byteLength+geometric.model.states.byteLength
                +bytes.sourceGeometryBytes+bytes.layoutBytes+bytes.carrierSnapshotBytes+bytes.coordinateLayerBytes+bytes.inverseDirectionBytes,
            allFactorLayersMaterialized3DBytes:model.factorCount*config.neurons*12*4,
            productionRecallEnumeratedTransientBytes:model.factors.byteLength+config.neurons*3+config.patterns*4,
            denseRecallStateScratchBytes:config.neurons*2,
            sampledPairWeightChecks});
    }
    assert.equal(algorithmMismatches,0);assert.equal(geometryRejected,0);
    return {status:'PASS',configuration:config,rows,sets,totalInputs,algorithmMismatches,geometryRejected,projectedFactorCodes,
        notes:['32 orthogonal primary memories and random diagnostics are different tasks; do not combine their accuracy.',
            'No expected prototype or example lookup is supplied during recall; expected patterns score completed outputs only.',
            'The geometry path decodes all learned factors once after training, then decodes stimulus and output through an actual moving 3D carrier for every recall.',
            'Factor and dense networks implement the identical Hebbian weight rule. Any factorization benefit is available without geometry.',
            'Random independently placed zero targets can fail even without corruption under the current ternary threshold rule.',
            'Typed-array byte counts are exact enumerated storage, not full process RAM, JS object size or GPU/render memory. This Node experiment has no renderer.']};
}

export function runTiming(options={}){
    const config={...DEFAULTS,...options},patterns=makePatterns('ternary-common-zero-orthogonal',config);
    const beginFactor=clock(),model=factorTrain(patterns),endFactor=clock(),weights=denseTrain(patterns),endDense=clock(),codec=codecFactory(config.neurons);
    const beginGeometry=clock(),geometric=geometricTrain(model,codec),endGeometry=clock();
    const trainingFactor=[],trainingDense=[],trainingGeometry=[];
    for(let i=0;i<7;i++)for(let slot=0;slot<3;slot++){
        const kind=(i+slot)%3,started=clock();
        if(kind===0){factorTrain(patterns);trainingFactor.push(clock()-started);}
        else if(kind===1){denseTrain(patterns);trainingDense.push(clock()-started);}
        else{geometricTrain(model,codec);trainingGeometry.push(clock()-started);}
    }
    const inputs=Array.from({length:8},(_,i)=>corrupt(patterns[i],{kind:'flip',fraction:.1,seed:config.seed+i*997}).input);
    const fixed={sweeps:config.sweeps,threshold:0};
    for(let i=0;i<12;i++){
        denseRecall(weights,inputs[i%inputs.length],fixed);factorRecall(model,inputs[i%inputs.length],fixed);
        geometricRecall(geometric.model,codec,inputs[i%inputs.length],{...fixed,time:i/32});
    }
    globalThis.gc?.();const before=processMemory(),denseMs=[],factorMs=[],geometryMs=[],parts={motionMs:[],inputProjectionMs:[],inputReadbackMs:[],neuralMs:[],outputProjectionMs:[],outputReadbackMs:[],geometryMs:[]};
    const repeats=config.timingRepeats??17;
    for(let iteration=0;iteration<repeats;iteration++){
        const input=inputs[iteration%inputs.length],answers={};
        // Rotate ordering to avoid consistently charging a particular path for
        // first-position cache/JIT effects or neighbouring garbage collection.
        for(let slot=0;slot<3;slot++){
            const kind=(iteration+slot)%3,start=clock();
            if(kind===0){answers.dense=denseRecall(weights,input,fixed).states;denseMs.push(clock()-start);}
            else if(kind===1){answers.factor=factorRecall(model,input,fixed).states;factorMs.push(clock()-start);}
            else {const out=geometricRecall(geometric.model,codec,input,{...fixed,time:iteration/32});answers.geometry=out.states;geometryMs.push(clock()-start);for(const key of Object.keys(parts))parts[key].push(out.parts[key]);}
        }
        assert.ok(same(answers.dense,answers.factor)&&same(answers.factor,answers.geometry));
    }
    const after=processMemory();globalThis.gc?.();const afterGc=processMemory();
    return {status:'PASS',configuration:{...config,timingRepeats:repeats},training:{factorBatchMs:endFactor-beginFactor,denseMaterializeMs:endDense-endFactor,
            geometricFactorRoundtripMs:endGeometry-beginGeometry,initialSamplesAreCold:true,geometrySetupExcludedFromRecall:true,
            warmFactor:summary(trainingFactor),warmDenseMaterialization:summary(trainingDense),warmGeometricFactorRoundtrip:summary(trainingGeometry)},
        dense:summary(denseMs),factor:summary(factorMs),geometry:summary(geometryMs),geometryParts:Object.fromEntries(Object.entries(parts).map(([k,v])=>[k,summary(v)])),
        processMemory:{before,after,afterGc,gcExposed:typeof globalThis.gc==='function'},
        scope:'Same-process CPU Node/V8; 8 full sequential sweeps. Production factor timing includes request creation, validation and packing/decoding. Geometry includes moving-carrier update plus stimulus/output coding/readback and the same factor recall. Renderer/GPU are absent. Process memory is sampled, not an isolated model peak.'};
}

const SCALING_SIZES=[128,256,512,1024,2048];
function scalingConfig(options){
    const config={sizes:SCALING_SIZES,timingRepeats:17,warmupIterations:12,inputCount:8,measure:true,...options};
    assert.ok(Array.isArray(config.sizes)&&config.sizes.length>=1&&config.sizes.length<=5);
    assert.equal(new Set(config.sizes).size,config.sizes.length);
    for(const n of config.sizes)assert.ok(Number.isInteger(n)&&n>=128&&n<=N.MAX_NEURONS&&(n&(n-1))===0,'SCALING_OUTSIDE_CURRENT_APPLICATION_LIMIT');
    for(const [key,min,max] of [['timingRepeats',3,31],['warmupIterations',3,20],['inputCount',1,8]])
        assert.ok(Number.isInteger(config[key])&&config[key]>=min&&config[key]<=max);
    assert.equal(typeof config.measure,'boolean');return config;
}
function descriptiveLinearFit(points){
    const count=points.length;if(count<2)return null;
    const mx=points.reduce((s,p)=>s+p[0],0)/count,my=points.reduce((s,p)=>s+p[1],0)/count;
    let covariance=0,variance=0;for(const [x,y] of points){covariance+=(x-mx)*(y-my);variance+=(x-mx)**2;}
    const slope=variance?covariance/variance:0,intercept=my-slope*mx;
    let residual=0,total=0;for(const [x,y] of points){residual+=(y-intercept-slope*x)**2;total+=(y-my)**2;}
    return {interceptMs:intercept,slopeMsPerPoint:slope,rSquared:total?1-residual/total:1,
        scope:'Descriptive least-squares line over these measured sizes only; intercept is not an independently measured startup cost and no extrapolation is validated.'};
}

/* Scaling does not change model semantics or bypass the app contract. N is
 * input/state vector length, not an independent hidden-neuron dimension. The
 * exact same 32 memories, update rule and eight full sweeps are used at each N.
 * Renderer/browser startup remain absent, so a faster large run cannot simply
 * be credited to amortizing a visual browser launch. */
export function runScaling(options={}){
    const config=scalingConfig(options),before=processMemory(),cases=[],fixed={sweeps:8,threshold:0};
    let residentTotal=0;
    for(const neurons of config.sizes){
        const patternBegin=clock(),patterns=makePatterns('ternary-common-zero-orthogonal',{neurons,patterns:32,seed:DEFAULTS.seed}),patternEnd=clock();
        for(let i=0;i<32;i++)for(let j=i;j<32;j++){
            let dot=0;for(let k=0;k<neurons;k++)dot+=value(patterns[i][k])*value(patterns[j][k]);
            assert.equal(dot,i===j?neurons*.75:0,'ALL scaling memory families must be orthogonal');
        }
        const factorBegin=clock(),model=factorTrain(patterns),factorEnd=clock(),weights=denseTrain(patterns),denseEnd=clock();
        const geometryBegin=clock(),codec=codecFactory(neurons),geometric=geometricTrain(model,codec),geometryEnd=clock();
        const inputs=Array.from({length:config.inputCount},(_,i)=>corrupt(patterns[i],{kind:'flip',fraction:.1,seed:DEFAULTS.seed+i*997}).input);
        const quality={inputs:inputs.length,exact:0,correctSymbols:0,totalSymbols:neurons*inputs.length,algorithmMismatches:0,geometricFactorCodesDecoded:geometric.projectedCodes};
        for(let i=0;i<inputs.length;i++){
            const a=denseRecall(weights,inputs[i],fixed),b=factorRecall(model,inputs[i],fixed),c=geometricRecall(geometric.model,codec,inputs[i],{...fixed,time:i/32});
            assert.ok(same(a.states,b.states)&&same(b.states,c.states),'Scaling paths must agree exactly');
            assert.equal(a.changes,b.changes);assert.equal(denseEnergyTwice(weights,b.states),b.energyAfter);
            let correct=0;for(let j=0;j<neurons;j++)correct+=b.states[j]===patterns[i][j];
            quality.correctSymbols+=correct;quality.exact+=correct===neurons;
        }
        const buffers=codec.bytes(),geometryBytes=buffers.sourceGeometryBytes+buffers.layoutBytes+buffers.carrierSnapshotBytes+buffers.coordinateLayerBytes+buffers.inverseDirectionBytes;
        const resident={factorModelAndStateBytes:model.factors.byteLength+model.states.byteLength,
            denseInt8WeightsAndStateBytes:weights.byteLength+model.states.byteLength,
            geometricDecodedModelCopyBytes:geometric.model.factors.byteLength+geometric.model.states.byteLength,
            geometryTypedBytes:geometryBytes,geometryBuffers:buffers,
            harnessPatternCorpusBytes:neurons*32,harnessStimuliBytes:neurons*inputs.length};
        residentTotal+=resident.factorModelAndStateBytes+resident.denseInt8WeightsAndStateBytes+resident.geometricDecodedModelCopyBytes
            +resident.geometryTypedBytes+resident.harnessPatternCorpusBytes+resident.harnessStimuliBytes;
        assert.ok(residentTotal<=128*1024*1024,'SCALING_TYPED_ARRAY_BUDGET_EXCEEDED');
        cases.push({neurons,model,weights,codec,geometric,inputs,quality,resident,setup:{patternGenerationMs:patternEnd-patternBegin,
            factorTrainingMs:factorEnd-factorBegin,denseMaterializationMs:denseEnd-factorEnd,geometrySetupAndAllFactorRoundtripMs:geometryEnd-geometryBegin},
            times:{dense:[],factor:[],geometry:[],geometryOnly:[],neuralWithinGeometry:[]}});
    }
    globalThis.gc?.();const afterSetup=processMemory();
    function execute(c,kind,iteration,record){
        const input=c.inputs[iteration%c.inputs.length],started=clock();let result;
        if(kind===0)result=denseRecall(c.weights,input,fixed);
        else if(kind===1)result=factorRecall(c.model,input,fixed);
        else result=geometricRecall(c.geometric.model,c.codec,input,{...fixed,time:(iteration%1024)/32});
        const duration=clock()-started;
        if(record){c.times[['dense','factor','geometry'][kind]].push(duration);
            if(kind===2){c.times.geometryOnly.push(result.parts.motionMs+result.parts.inputProjectionMs+result.parts.inputReadbackMs+result.parts.outputProjectionMs+result.parts.outputReadbackMs);
                c.times.neuralWithinGeometry.push(result.parts.neuralMs);}}
        return result.states;
    }
    if(config.measure){
        // Alternate size traversal and rotate path order. No size/path always
        // receives the first cache/JIT/GC position in a measurement round.
        for(let iteration=0;iteration<config.warmupIterations;iteration++){
            const ordered=iteration%2?[...cases].reverse():cases;
            for(const c of ordered)for(let slot=0;slot<3;slot++)execute(c,(iteration+slot)%3,iteration,false);
        }
        globalThis.gc?.();
        for(let iteration=0;iteration<config.timingRepeats;iteration++){
            for(let at=0;at<cases.length;at++){
                const c=cases[(at+iteration)%cases.length],answers={};
                for(let slot=0;slot<3;slot++){const kind=(iteration+slot)%3;answers[kind]=execute(c,kind,iteration,true);}
                assert.ok(same(answers[0],answers[1])&&same(answers[1],answers[2]),'Measured outputs must also remain equal');
            }
        }
    }
    const rows=cases.map(c=>({neurons:c.neurons,patterns:32,sweeps:8,derivedMatrixEntries:c.neurons*c.neurons,
        setup:c.setup,quality:{...c.quality,exactFraction:c.quality.exact/c.quality.inputs,symbolFraction:c.quality.correctSymbols/c.quality.totalSymbols},
        resident:c.resident,...(config.measure?{timings:Object.fromEntries(Object.entries(c.times).map(([k,v])=>[k,summary(v)])),
            geometryToFactorRatio:median(c.times.geometry)/median(c.times.factor),denseToFactorRatio:median(c.times.dense)/median(c.times.factor)}:{})}));
    const after=processMemory();globalThis.gc?.();const afterGc=processMemory();
    return {status:'PASS',configuration:{...config,patterns:32,sweeps:8,seed:DEFAULTS.seed,inputNoiseFraction:.1,currentApplicationMaximumNeurons:N.MAX_NEURONS},
        rows,descriptiveFits:config.measure?{
            factor:descriptiveLinearFit(rows.map(r=>[r.neurons,r.timings.factor.medianMs])),
            geometryTotal:descriptiveLinearFit(rows.map(r=>[r.neurons,r.timings.geometry.medianMs])),
            geometryOnly:descriptiveLinearFit(rows.map(r=>[r.neurons,r.timings.geometryOnly.medianMs]))}:null,
        processMemory:{before,afterSetup,after,afterGc,gcExposed:typeof globalThis.gc==='function'},enumeratedHarnessResidentBytes:residentTotal,
        limitations:['N is pattern/state length in this existing model; increasing it does not add an independent hidden-layer dimension or more than 32 memories.',
            'No application MAX_NEURONS or request/work limit is changed or bypassed. Sizes beyond 2048 are not tested by this existing path.',
            'All paths run the same eight sequential sweeps and the same learned matrix. Correctness is equality of algorithm outputs, not a guarantee of recalling every noisy input.',
            'Same-process Node CPU probe without renderer, browser startup or GPU. Factor timing includes production request preparation/validation and code transport.',
            'Setup and trained-factor coordinate roundtrip are separate from steady per-query recall. Intercepts of fitted lines are descriptive, not isolated physical fixed costs.',
            'Exact typed-array resident counts omit objects, temporary allocations and runtime overhead; process snapshots are not model-specific peak RAM.']};
}

if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
    const mode=process.argv.find(x=>x.startsWith('--mode='))?.slice(7)||'correctness';
    if(mode==='correctness')console.log(JSON.stringify(runCorrectness()));
    else if(mode==='timing')console.log(JSON.stringify(runTiming()));
    else if(mode==='known-attractor')console.log(JSON.stringify(probeKnownWrongAttractor()));
    else if(mode==='scaling-correctness')console.log(JSON.stringify(runScaling({measure:false})));
    else if(mode==='scaling')console.log(JSON.stringify(runScaling()));
    else throw new Error('BENCHMARK_MODE_INVALID');
}
