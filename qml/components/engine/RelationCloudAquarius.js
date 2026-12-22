// Optional local release, built by packaging/build_aquarius.mjs from aquariuslab/plato.
// Only the context worker loads these modules. No network, generated-code execution,
// mutable upstream files or external inference. Terminating it releases the WASM heaps.
import {unpackIdentityCrystal,auditIdentitySeals,resealMonadPathway,queryMonadPathways} from '../../../.runtime/aquarius-v5/monadPathways.js';
import {ensurePersonalCrystalState} from '../../../.runtime/aquarius-v5/crystalMorphology.js';
import {buildCrystalGraphIndex,setCrystalSlabCore,crystallizeQuery} from '../../../.runtime/aquarius-v5/crystalCore.js';
import {initSoftspaceLawsWasmSync,lawHeapBytes} from '../../../.runtime/aquarius-v5/sphere144Settling.js';
import {loadSoftspaceCoreWasmSync} from '../../../.runtime/aquarius-v5/softspaceCoreWasm.js';
import {files,operators,release} from '../../../.runtime/aquarius-v5/catalog.js';
import components from '../../../.runtime/aquarius-v5/components.js';
import {coastPrompt} from './RelationCloudContext.js';

const encode=s=>new TextEncoder().encode(s);
const check=ok=>{if(!ok)throw Error('AQUARIUS_INVALID');};
const width=320,height=180,frameBytes=width*height*4;
const fireStepMs=44; // Two original 22 ms intervals, within World’s 45 ms limit.
import {unpack,wasm} from './RelationCloudKernels.js';
export {unpack,wasm};
const sizes=[320,256,192,160,128];
function render(fieldCamera,ex,program,{width:w=320,view,seconds=0,light,cameraOnly=false}={}){
    check(program.length===96&&program.every(Number.isFinite)&&sizes.includes(w)&&Number.isFinite(seconds));
    const h=w*9/16;
    const ptr=ex.ss_opt_rgba_ptr(frameBytes);check(ptr);
    const u=new Float32Array(ex.memory.buffer,ex.ss_opt_uniforms_ptr(),64);
    u.fill(0);u.set([2,w,h,1.25+seconds,.08,.36,1]);
    const p=new Float32Array(ex.memory.buffer,ex.ss_opt_harmonics_ptr(),96);
    p.set(program);
    if(light){
        const colors=[...light.sky,...light.horizon,...light.key.map(c=>c*light.energy)];
        check(colors.length===9&&colors.every(v=>Number.isFinite(v)&&v>=0&&v<=2));
        p.set(colors,4);
    }
    ex.ss_opt_prepare_scene();
    const home=fieldCamera(ex,w,h,view);
    if(!home&&view){
        check([view.yaw,view.pitch,view.zoom].every(Number.isFinite));
        u.set([view.yaw,view.pitch,view.zoom],4);ex.ss_opt_prepare_scene();
    }
    const camera=home?{home,ground:program.slice(16,48)}:{home:{yaw:.08,pitch:.36,zoom:1}};
    // The verified optics camera drives the islands. Its analytic solids
    // belong to the fallback renderer and must never be shown as @strand.
    if(cameraOnly){check(home);return {camera};}
    ex.ss_opt_render_rows(0,h,ptr);
    return {image:{width:w,height:h,pixels:new Uint8ClampedArray(ex.memory.buffer,ptr,w*h*4).slice()},camera};
}
// The world kernel's own bounded XOR history. No snapshots of the GG checkpoint.
// The pinned World v5 renderer reads just temperature, soot and embers.
// Validate the build's SsPyroState layout against its own native checksum
// before sharing any fields. Unknown layouts stay on the serial path.
function fireFields(ex){
    if(typeof ex.ss_pyro_state_checksum!=='function')return null;
    const cells=32*48*32,velocity=33*48*32+32*49*32+32*48*33;
    const offset=ex.ss_pyro_uniforms_ptr()+32*4+8;
    const embers=256*8*4,bytes=(velocity+4*cells+4)*4+embers;
    if(offset+bytes>ex.memory.buffer.byteLength)return null;
    const state=new Uint8Array(ex.memory.buffer,offset,bytes);
    let hash=2166136261;
    for(let i=0;i<state.length;i++)hash=Math.imul(hash^state[i],16777619);
    if(hash!==ex.ss_pyro_state_checksum())return null;
    const temp=offset+(velocity+cells)*4,sparks=offset+(velocity+4*cells)*4;
    return {
        // Pack a display-only RG8 volume once for both views, directly from
        // the checked solver. The 8-float ember records stay unquantized.
        display(){
            const f=new Float32Array(ex.memory.buffer,temp,2*cells);
            const fields=new Uint8Array(2*cells+embers+4);
            let energy=0;
            for(let i=0;i<cells;i++){
                const heat=Math.max(0,f[i]-300);
                fields[2*i]=Math.min(255,Math.round(heat*(255/6200)));
                fields[2*i+1]=Math.min(255,Math.max(0,Math.round(f[i+cells]*85)));
                energy+=heat;
            }
            fields.set(new Uint8Array(ex.memory.buffer,sparks,embers),2*cells);
            new Float32Array(fields.buffer,2*cells+embers)[0]=Math.min(1,energy/2000000);
            return fields;
        },
        read(){
            const fields=new Uint8Array(2*cells*4+embers);
            fields.set(new Uint8Array(ex.memory.buffer,temp,2*cells*4));
            fields.set(new Uint8Array(ex.memory.buffer,sparks,embers),2*cells*4);
            return fields;
        },
        write(fields){
            check(fields instanceof Uint8Array&&fields.length===2*cells*4+embers);
            new Uint8Array(ex.memory.buffer,temp,2*cells*4).set(fields.subarray(0,2*cells*4));
            new Uint8Array(ex.memory.buffer,sparks,embers).set(fields.subarray(2*cells*4));
        }
    };
}
function initFire(ex){
    const u=new Float32Array(ex.memory.buffer,ex.ss_pyro_uniforms_ptr(),32);
    u.fill(0);u.set([width,height,0,.14,1.05,0,0,1,1,1,1]);u.set([1,1.15,10],21);
    ex.ss_pyro_init(0,0x5059524f);
}
const fireHome={yaw:0,pitch:.14,zoom:1.05};
const winds=[{name:'lugn',wind:0},{name:'vänster',wind:-.28},{name:'höger',wind:.28}];
function drawFire(ex,w,view=fireHome){
    check(sizes.includes(w)&&[view.yaw,view.pitch,view.zoom].every(Number.isFinite));
    const h=w*9/16;
    new Float32Array(ex.memory.buffer,ex.ss_pyro_uniforms_ptr(),5).set([w,h,view.yaw,view.pitch,view.zoom]);
    ex.ss_pyro_prepare_render();
    const ptr=ex.ss_pyro_rgba_ptr(frameBytes);check(ptr);
    ex.ss_pyro_render_rows(0,h,ptr);
    return {width:w,height:h,pixels:new Uint8ClampedArray(ex.memory.buffer,ptr,w*h*4).slice()};
}
export async function createFirePainter(){
    const ex=await wasm('world');
    initFire(ex);
    const layout=fireFields(ex);
    check(layout&&ex.ss_pyro_rgba_ptr(frameBytes));
    return {bytes:ex.memory.buffer.byteLength,
        paint(fields,w,view){layout.write(fields);return drawFire(ex,w,view);}};
}
function pyro(ex,move,tick,layout,view,wind=0){
    // Keep the 3D grid and solver intact. Only the ray-marched viewport
    // changes during playback. A zero-step request redraws the paused state.
    if(tick){
        check(Number.isInteger(tick.steps)&&tick.steps>=0&&tick.steps<=3);
        for(let i=0;i<tick.steps;i++)ex.ss_pyro_step(fireStepMs/1000);
    }else if(!move){
        initFire(ex);
        new Float32Array(ex.memory.buffer,ex.ss_pyro_uniforms_ptr(),12)[11]=wind;
        for(let i=0;i<26;i++)ex.ss_pyro_step(.022);
    }else if(move>0){
        for(let i=0;i<6;i++)ex.ss_pyro_step(.022);
    }else check(ex.ss_pyro_checkpoint_rewind());
    const depth=move<0||tick?.steps===0?null:ex.ss_pyro_checkpoint_push();check(depth!==0);
    if(layout&&tick.parallel)return {depth,fields:tick.parallel==='display'?layout.display():layout.read()};
    return {depth,image:drawFire(ex,tick?.width??width,tick?.view??view)};
}
async function search(term){
    const {default:symbols}=await import('../../../.runtime/aquarius-v5/symbols.js');
    const q=term.trim().toLowerCase(),matches=new Set();
    for(let i=0;i<files.length;i++)if(files[i][0].toLowerCase().includes(q))matches.add(i);
    for(const [i,names] of symbols)if(names.toLowerCase().includes(q))matches.add(i);
    const paths=Array.from(matches).map(i=>files[i][0]+' · '+files[i][1]+' B');
    const sources=Array.from(matches,i=>files[i]).filter(entry=>entry.length===3);
    return {kind:'källregister',answer:paths.length+' av '+files.length+' filer\n'+paths.join('\n'),sources};
}
// A successful synthesis can still pick operators from unrelated domains.
// Check the public names, not comments inside the generated program. This
// screens obvious misses only. It never certifies or executes a program.
function programMatch(program,index,query){
    const words=new Set(query.toLowerCase().match(/[a-z][a-z0-9]{2,}/g)??[]);
    const labels=id=>{
        const node=index.byId.get(id);
        return [node?.op.name,node?.op.domain,...(node?.exportedSymbols??[])].join(' ');
    };
    const tags=ids=>new Set(ids.map(labels).join(' ').toLowerCase().match(/[a-z0-9]+/g));
    const all=tags(index.nodes.map(n=>n.op.id)),selected=tags(program.selectedOperatorIds);
    for(const word of words){
        if(['code','function','program','with','the','for','and','from','using','write','make','implement',
            'build','create','c11','javascript','typescript','python'].includes(word))continue;
        if(all.has(word))return selected.has(word);
    }
    return false;
}
// The conservative wave experiment starts with twelve equal-area strips.
// Their relative heights come from the upstream lattice, with the common
// displacement subtracted. Only dimensionless numbers leave this worker.
export async function waveProfile(){
    const w=await wasm('vessel12');
    w.ss_v12_init();
    const sample=t=>{
        w.ss_v12_set_sim_units(t,t/412.5);
        const q=Array.from(new Float64Array(w.memory.buffer,w.ss_v12_q_ptr(),12));
        const f=new Float64Array(w.memory.buffer,w.ss_v12_flux_ptr(),12);
        check(Math.abs(f.reduce((a,b)=>a+b,0))<1e-8);
        return q;
    };
    const q=sample(937),mean=q.reduce((a,b)=>a+b)/12;
    const amplitude=Math.max(...q.map(x=>Math.abs(x-mean)));
    check(amplitude>0);
    const round=sample(937+22500);
    check(q.every((x,i)=>x===round[i]));
    return q.map(x=>(x-mean)/amplitude);
}
export async function openAquarius(){
    const core=loadSoftspaceCoreWasmSync({wasmBytes:await unpack('core')});
    check(core?.backend==='wasm'&&core.importCount===0);
    setCrystalSlabCore(core);
    const status=initSoftspaceLawsWasmSync(await unpack('laws'));
    check(status.ready&&status.backend==='wasm'&&!status.importCount&&!status.selfcheck);
    const raw=unpackIdentityCrystal(await unpack('crystal'));check(raw);
    const audit=auditIdentitySeals(raw);check(audit.identitySealOk);
    const valid=raw.pathways.filter(p=>resealMonadPathway(p).sealHex===p.sealHex);
    check(valid.length===audit.pathwaySealsOk);
    // Keep the authenticated identity intact. Only individually validated
    // pathway descriptors enter GG. The operator graph reads the crystal.
    const identity=ensurePersonalCrystalState(raw),index=buildCrystalGraphIndex(identity);
    check(release===5&&index.nodes.length===operators&&operators===419&&files.length===1304);
    const rows=index.nodes.map(({op})=>op.name+' ['+op.domain+'] '+op.lawSummary);
    for(const p of valid)rows.push(p.name+' · '+p.dynamicsLaw+' · '+p.concepts.join(', '));
    rows.push(...components);
    const bytes=encode(rows.join('\n'));
    let optics,world,layout,history=0,fieldProgram,scene;
    const memory=()=>core.memory.buffer.byteLength+lawHeapBytes()+
        (optics?.memory.buffer.byteLength??0)+(world?.memory.buffer.byteLength??0);
    const info={operators,release,fireStepMs,wave:await waveProfile(),files:files.length,verified:index.execVerifiedCount,rows:[...new Set(rows)],
        valid:valid.length,paths:audit.pathways,wasmBytes:memory()};
    function fireTick(tick){
        check(world&&tick);
        if(tick.wind){
            const profile=winds.find(p=>p.name===tick.wind);check(profile);
            new Float32Array(world.memory.buffer,world.ss_pyro_uniforms_ptr(),12)[11]=profile.wind;
        }
        if(tick.parallel&&layout===undefined)layout=fireFields(world);
        const {image,depth,fields}=pyro(world,0,tick,layout);
        if(depth!==null)history=depth-1;
        return {image,fields,history};
    }
    function fieldTick(options){
        check(optics&&fieldProgram);
        return render(scene.fieldCamera,optics,fieldProgram,options);
    }
    async function resolve(query,choose,move=0,view,live=false){
        check(typeof query==='string'&&query.length<=512);
        let q=query.trim();check(q.length);
        const fire=/^@eld(?:\s+(?:vind\s+)?(vänster|höger|lugn))?$/i.exec(q);
        if(move||fire){
            check(!move||world&&(move===1||move===-1&&history>0));
            world??=await wasm('world');
            const selected=fire?.[1]?winds.find(p=>p.name===fire[1].toLowerCase()):
                live&&!move&&choose?choose(winds):null;
            const {image,depth}=pyro(world,move,null,null,view,selected?.wind);
            history=move<0?history-1:depth-1;
            return {kind:'World',answer:'Eld · '+history+' steg kan spolas tillbaka i simuleringen.',
                camera:{fire:true,home:fireHome},profile:selected?.name,ranked:!!selected&&!fire?.[1],
                history,image,wasmBytes:memory()};
        }
        const island=coastPrompt.test(q);
        if(island){
            // Score distinct cues. Two English program names share "sunl",
            // which used to make the third coast impossible to select.
            const options=[{cue:'beach',name:'sunlit beach beside a turquoise lagoon'},
                {cue:'tides',name:'sunny coast with ocean tides and grass'},{cue:'ocean',name:'sunlit ocean'}];
            q=(choose?choose(options):options[0]).name;
        }else if(q.toLowerCase()==='@landskap'){
            const variants=['sunlit meadow with wildflowers and a stream','mountain valley with a lake',
                'coast with green hills and ocean'].map(name=>({name}));
            q=(choose?choose(variants):variants[0]).name;
        }
        if(q.toLowerCase()==='@komponenter')return {kind:'komponenter',answer:components.join('\n\n')};
        if(q.startsWith('@'))return search(q.slice(1));
        const result=crystallizeQuery(identity,q,index);
        const {sphere144,field,program,manufacturable}=result;
        if(result.projection==='vessel'&&!field&&!program){
            const {best}=queryMonadPathways({pathways:valid},q);
            return {kind:'vessel',answer:best?best.name+' · '+best.dynamicsLaw+'\n'+best.concepts.join(', '):'Ingen träff.'};
        }
        const match=!program||manufacturable||programMatch(program,index,q);
        const ids=match&&!manufacturable?(program?.selectedOperatorIds??result.matchedOperators):[];
        const candidates=[...new Set(ids)].map(id=>index.byId.get(id)?.op)
            .filter(op=>op?.name&&op.lawSummary).slice(0,6);
        const selected=candidates.length?choose(candidates):null;
        const lesson=selected?selected.name+' ['+selected.domain+'] '+selected.lawSummary:'';
        let image,camera;
        if(field){
            // Analytic solids supply the same optical program without invoking Sphere144.
            check(manufacturable||sphere144?.wasmLawsExecuted&&sphere144.wasmPortCalls>0);
            // Load the world only for the first optical field. Subsequent
            // field ticks stay synchronous, including the island camera.
            scene??=await import('./RelationCloudSceneCamera.js');
            optics??=await wasm('optics');
            fieldProgram=Float32Array.from(field.program96);
            // The live renderer consumes the same verified optical program.
            // Mechanical cuts and unknown camera layouts stay in Optics.
            const supported=!manufacturable&&fieldProgram[16]>.5&&
                [48,56,64,72].every(i=>fieldProgram[i]>=0&&fieldProgram[i]<4.5);
            if(island)check(supported&&fieldProgram[32]>.5);
            ({image,camera}=fieldTick({cameraOnly:island}));
            if(camera.ground&&supported)camera.program=fieldProgram.slice();
            if(island){
                camera.island=true;
                camera.home={x:.25,y:scene.walkHeight(camera,.25,7.6)+1.52,z:7.6,yaw:-.065,pitch:-.135};
            }
        }
        let answer=result.replyText.replace(/ · seal [a-f0-9]+\./gi,'.');
        if(program&&!manufacturable){
            const names=program.selectedOperatorIds.map(id=>index.byId.get(id)?.op.name).filter(Boolean);
            answer=(match?'Otestat kodförslag':'Ingen tydlig träff i operatornamnen. Kontrollera kodförslaget')+
                ' · '+program.language+'\n'+names.join('\n');
        }
        return {kind:manufacturable?.kind??result.projection,answer,lesson,choices:candidates.length,
            code:program?.code,ports:sphere144?.wasmPortCalls??0,image,camera,wasmBytes:memory()};
    }
    return {bytes,info,resolve,fireTick,fieldTick};
}
