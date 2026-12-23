// ColonyTech instruments. All kernels have independent, import-free WASM
// memories. Input is a finite list of gate names and integers, never code.
const gateNames=['x','y','z','s','sdg','h','t','tdg','cx','cz','swap'];
const inverse=[0,1,2,4,3,5,7,6,8,9,10];
const radix=10n**15n,limit=radix*radix;
const parts=v=>[v/radix,v%radix];
function requireLab(condition,message='Provet avbröts. Föregående tillstånd finns kvar.'){
    if(!condition)throw Error(message);
}
function natural(s,max=limit){
    requireLab(/^\d{1,31}$/.test(s)&&BigInt(s)<=max,'Ange ett heltal mellan 0 och '+max+'.');
    return BigInt(s);
}
function checkGate(result){
    requireLab(result>=0,result===-2?'Registret är fullt. Prova en kortare krets.':'Ogiltig grind eller position.');
    return result;
}
const sampleQ=q=>new Uint8Array(q.memory.buffer,q.q_ptr(),q.q_bytes()).slice();
const equalBytes=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);
const percent=p=>(100*p).toLocaleString('sv-SE',{maximumFractionDigits:5})+' %';
const labels=(i,n)=>i.toString(2).padStart(n,'0');

export function exactCircuit(q,n,sequence,basis=0){
    requireLab(Number.isInteger(n)&&n>=1&&n<=7&&Number.isInteger(basis)&&basis>=0&&basis<2**n,
        'Exakt läge har 1–7 positioner. Den högra biten är position 0.');
    requireLab(sequence.length<=128,'Använd högst 128 grindar per krets.');
    const gates=sequence.map(token=>{
        const m=/^([a-z]+)@([0-6])(?:,([0-6]))?$/.exec(token);
        const op=m?gateNames.indexOf(m[1]):-1;
        requireLab(op>=0&&(op>=8)===(m[3]!==undefined)&&+m[2]<n&&
            (op<8||(+m[3]<n&&m[3]!==m[2])),'Kontrollera grinden '+token.slice(0,20)+'. Prova /qbit 2 h@0 cx@0,1');
        return [op,+m[2],Number(m[3]??0)];
    });
    checkGate(q.q_exact_init(n,basis));
    const initial=sampleQ(q);
    for(const g of gates)checkGate(q.q_exact_gate(...g));
    const k=q.q_exact_k(),rows=[],snapshot=sampleQ(q);
    let sum=0n,root=0n;
    for(let i=0;i<2**n;i++){
        const a=q.q_exact_prob(i,0),b=q.q_exact_prob(i,1);
        sum+=a;root+=b;
        if(!a&&!b)continue;
        const p=(Number(a)+Math.SQRT2*Number(b))/2**k;
        rows.push({bits:labels(i,n),p:Math.max(0,Math.min(1,p)),a,b,
            amplitudes:[0,1,2,3].map(j=>q.q_exact_coeff(i,j))});
    }
    requireLab(sum===1n<<BigInt(k)&&root===0n,'Summan av sannolikheterna blev fel.');
    // Check inverse gates against the initial representation. A long inverse
    // may hit the coefficient limit even when forward evaluation succeeded.
    let restored=true;
    for(const [op,a,b] of gates.reverse()){
        if(q.q_exact_gate(inverse[op],a,b)<0){restored=false;break;}
    }
    restored=restored&&equalBytes(initial,sampleQ(q));
    return {n,basis,sequence,rows,k,snapshot,restored,bytes:q.q_bytes(),memory:q.memory.buffer.byteLength};
}

// Verify all n single omissions. Each smaller marginal is obtained
// by summing a uniform marginal over further coordinates.
export function paritySequence(n){
    requireLab(Number.isInteger(n)&&n>=2&&n<=7,'Prova /qbit paritet 7 1');
    const ops=Array.from({length:n-1},(_,i)=>'h@'+(i+1));
    for(let size=1;size<n;size*=2)
        for(let i=0;i<size&&i+size<n;i++)ops.push('cx@'+(i+size)+','+i);
    return ops;
}
export function verifyParity(state){
    const {basis,rows,n}=state,count=1<<(n-1);
    requireLab(rows.length===count&&state.restored);
    for(let bit=0;bit<n;bit++){
        const seen=new Set();
        for(const row of rows){
            const value=parseInt(row.bits,2);
            requireLab(row.a*BigInt(count)===(1n<<BigInt(state.k))&&row.b===0n);
            requireLab([...row.bits].reduce((a,c)=>a^Number(c),0)===basis);
            seen.add(value&~(1<<bit));
        }
        requireLab(seen.size===count);
    }
    return n+' av '+n+' delprov · alla utfall lika sannolika när en position utelämnas.\n'+
        'Alla positioner tillsammans ger alltid paritet '+basis+' · '+Math.ceil(Math.log2(n))+' lager av CX.\n';
}
// Compile a reversible two-rail code once, in the actual Qbit kernel.
// Starting target 01 and controls (negative,positive) give 00,01,11.
// The Hamming distance of two such pairs is exactly |a-b|.
export function qbitRails(q){
    const codes=new Uint8Array(3);
    for(let i=0;i<3;i++){
        const control=[1,0,2][i];
        const gate=exactCircuit(q,4,['cx@2,0','cx@3,1'],4*control+1);
        requireLab(gate.restored&&gate.rows.length===1&&gate.rows[0].p===1);
        const value=parseInt(gate.rows[0].bits,2);
        requireLab((value>>2)===control);
        codes[i]=value&3;
    }
    requireLab(codes[0]===0&&codes[1]===1&&codes[2]===3);
    return codes;
}

// Restricted two-branch and paired registers, distinct from the dense circuit.
export function sparseCircuit(q,mode,args){
    const paired=mode!=='run',packed=mode==='packed';
    const split=(s,m)=>{const a=s.split(',');requireLab(a.length===m,'Kontrollera antalet värden.');return a;};
    const sizes=split(args[0]??(paired?'4,4':'4'),paired?2:1).map(s=>natural(s));
    requireLab(sizes.every(x=>x>0n)&&args.length<=129,'Välj minst en position och högst 128 grindar.');
    const position=(s,i)=>parts(natural(s,sizes[i]-1n));
    if(paired)checkGate((packed?q.q_pair_init:q.q_soft_init)(...parts(sizes[0]),...parts(sizes[1]),0,0));
    else checkGate(q.q_init(...parts(sizes[0]),0));
    const initial=sampleQ(q),undo=[];
    let prefix=sizes;
    for(const token of args.slice(1)){
        const [name,value]=splitAt(token),side=name.startsWith('b.')?1:0;
        if(name==='prefix'){
            prefix=split(value,sizes.length).map((s,i)=>natural(s,sizes[i]));
            continue;
        }
        let act;
        if(paired&&['link','mesh'].includes(name)){
            const at=split(value,2).flatMap((s,i)=>name==='mesh'?parts(natural(s,sizes[i])):position(s,i));
            act=()=>name==='mesh'?q.q_mesh(...at):q.q_link(...at);
        }else if(paired&&!packed&&['tick','a.tick','b.tick'].includes(name)){
            const t=Number(natural(value,2147483647n));
            act=back=>q.q_drive(name==='tick'?2:side,back?-t:t);
        }else{
            requireLab(paired?/^[ab]\./.test(name):!name.includes('.'),'Ange register a eller b, till exempel a.x@0.');
            const id=gateNames.indexOf(paired?name.slice(2):name);
            if(id===9){
                const sites=split(value,2);
                requireLab(natural(sites[0])!==natural(sites[1]),'Välj två skilda positioner.');
                const at=sites.flatMap(s=>position(s,side));
                act=()=>paired?q.q_pair_cz(side,...at):q.q_cz(...at);
            }else{
                requireLab(id>=0&&id<=4,'Grenläget stöder X Y Z S SDG och CZ.');
                const at=position(value,side);
                act=back=>paired?q.q_pair_gate(side,back?inverse[id]:id,...at):q.q_gate(back?inverse[id]:id,...at);
            }
        }
        checkGate(act(false));undo.push(act);
    }
    const pfx=prefix.flatMap(parts);
    const even=paired?null:checkGate(q.q_even(...pfx))/2;
    const probs=paired?[0,1,2,3].map(i=>checkGate(q.q_joint(...pfx,i))/4):[even,1-even];
    const out={sizes,prefix,probs,rank:paired?q.q_rank():null,used:q.q_used(),capacity:q.q_capacity(),bytes:q.q_bytes()};
    for(const act of undo.reverse())checkGate(act(true));
    out.restored=equalBytes(initial,sampleQ(q));
    return out;
}
function splitAt(token){
    const parts=token.split('@');
    requireLab(parts.length===2,'Skriv grind@position.');
    return parts;
}
function arena(a,kind,config){
    const p=a.memory.grow(1)*65536;
    new Uint32Array(a.memory.buffer,p,config.length).set(config);
    const size=a[kind+'_arena_bytes'](p);
    requireLab(size>0n&&size<=8n*1024n*1024n);
    const at=a.memory.grow(Math.ceil(Number(size)/65536))*65536;
    requireLab(a[kind+'_init'](at,size,p)===0);
    return p+128;
}
// One checkpoint per circuit step. Pbit stores the gate word, Softshell
// commits the visible step, then both rewind independently to their origin.
export function journal(p,s,words){
    requireLab(words.length<=128);
    const scratch=arena(s,'ss',[16,160,320,2,0,0]);
    const id=s.ss_mount_node(-1,1,0,0,0n,0);
    requireLab(id>=0&&s.ss_commit()>0);
    p.pbit_init(512n,0n);
    const data=new DataView(p.memory.buffer);
    const seen=()=>{requireLab(s.ss_read_node(id,scratch)===0);return new DataView(s.memory.buffer).getUint32(scratch+16,true);};
    const read=key=>data.getBigUint64(p.pbit_probe(0n,key)+40,true);
    const previous=[];
    for(const [i,w] of words.entries()){
        const key=p.pbit_hilbert48_encode(i,Number(w&65535n),Number(w>>16n&65535n));
        previous.push([key,read(key)]);
        requireLab(p.pbit_write(0n,key,w,2)===0&&read(key)===w);
        requireLab(s.ss_set_state(id,w,i+1,2)===0&&s.ss_commit()>0&&seen()===i+1);
    }
    while(previous.length){
        const [key,value]=previous.pop();
        requireLab(s.ss_rewind(1)===1&&seen()===previous.length&&p.pbit_rewind(1)===1&&read(key)===value);
    }
    return {count:words.length,slab:p.pbit_resident_slab_bytes(),bytes:p.memory.buffer.byteLength+s.memory.buffer.byteLength};
}

// Keep the frame small enough for the chat and release the WASM heap after
// copying the pixels. No remote renderer, display capture or persistent cache.
export function renderLight(a,phase=1){
    const w=320,h=180;
    requireLab(Number.isInteger(phase)&&phase>=0&&phase<=7);
    arena(a,'ll',[w,h,3,7,1536,2097152,1,0]);
    requireLab(a.ll_scene_glass_build(1024,314n)===1024&&a.ll_scene_ripple(1)===0);
    a.ll_frame_begin(phase);
    const active=a.ll_active_count();
    a.ll_observe_batch(0,active);a.ll_frame_end();
    a.ll_framebuffer_rebuild();
    const pixels=new Uint8ClampedArray(a.memory.buffer,a.ll_framebuffer(),w*h*4).slice();
    const undo=a.ll_undo_frame();
    return {w,h,pixels,title:'LiquidLight · glas och vatten',detail:'Fas '+phase+' · '+active+' aktiva bildpunkter · '+undo+' steg bakåt'};
}

const fractals={mandelbrot:0,ship:3,julia:4,tricorn:5,multibrot:6,newton:7};
export function renderBrot(a,name='mandelbrot',zoom=1,x,y=0){
    const w=320,h=180,scale=2.85/h/zoom,e=Math.floor(Math.log2(scale));
    x??=name==='mandelbrot'?-.75:0;
    requireLab(Object.hasOwn(fractals,name)&&zoom>=1&&zoom<=1e9&&Math.abs(x)<=4&&Math.abs(y)<=4,
        'Prova /brot mandelbrot 40 -0.745 0.113 eller /brot julia. Zoom 1–10⁹.');
    const u=new Float64Array(a.memory.buffer,a.ss_brot_uniforms_ptr(),38);
    u.set([fractals[name],2,w,h,x,y,Math.log10(zoom),1.425,256,0,-.8,.156,3,1,0,scale*2**(-e),e]);
    const ptr=a.memory.grow(Math.ceil(w*h*4/65536))*65536;
    const lit=a.ss_brot_render_rows(0,h,ptr);
    const pixels=new Uint8ClampedArray(a.memory.buffer,ptr,w*h*4).slice();
    return {w,h,pixels,title:'Brot · '+name,detail:'×'+zoom+' · '+lit+' ljusa bildpunkter'};
}

export function simulateWater(a,steps){
    requireLab(Number.isInteger(steps)&&steps>=1&&steps<=64,'Välj 1–64 delsteg.');
    const coord=name=>new Float32Array(a.memory.buffer,a['ss_wsim_p'+name+'_ptr'](),2048);
    const x=coord('x'),y=coord('y'),z=coord('z');
    for(let i=0;i<2048;i++){
        x[i]=((i&15)-7.5)*.081;y[i]=.32+(i>>8)*.081;z[i]=((i>>4&15)-7.5)*.081;
    }
    const divergence=a.ss_wsim_solenoidal_div_check();
    for(let t=0;t<steps;t++)a.ss_wsim_step_sub(.004,t,0,0,.7,.8,1.4,0,.015,0,0,0,0,0,0,0,0,1,0);
    const points=Array.from(y,(v,i)=>[x[i],v,z[i]]);
    requireLab(points.every(r=>r.every(Number.isFinite)));
    return {points,divergence,title:'Vatten · 2 048 partiklar',detail:steps+' delsteg · '+(steps*4)+
        ' ms simulering\nDivergensprov för hastighetsfältet · '+divergence.toExponential(3)};
}
function visual(turn,picture){
    const canvas=document.createElement('canvas');
    const {w=640,h=360,pixels,points,title}=picture;
    canvas.width=w;canvas.height=h;canvas.className='colony-image';
    canvas.setAttribute('aria-label',title);
    const ctx=canvas.getContext('2d');
    if(pixels)ctx.putImageData(new ImageData(pixels,w,h),0,0);
    else{
        const bg=ctx.createLinearGradient(0,0,0,h);
        bg.addColorStop(0,'#0c1016');bg.addColorStop(1,'#122d42');ctx.fillStyle=bg;ctx.fillRect(0,0,w,h);
        const view=points.map(([x,y,z])=>[.866*x+.5*z,.5*x-.866*z,y]).sort((a,b)=>a[1]-b[1]);
        const ratio=Math.min(...view.map(([x,z,y])=>Math.min(295/(.01+Math.abs(x)),148/(.01+Math.abs(y-.5-z*.28)))));
        ctx.globalCompositeOperation='lighter';
        for(const [x,z,y] of view){
            const r=Math.max(1.2,Math.min(4,ratio*.016));
            ctx.fillStyle=z>0?'#56caff9a':'#357adc77';
            ctx.beginPath();ctx.arc(w/2+x*ratio,h/2+(.5-y+z*.28)*ratio,r,0,Math.PI*2);ctx.fill();
        }
    }
    turn.attach(canvas);
}
function distribution(turn,state){
    const canvas=document.createElement('canvas'),rows=state.rows;
    const ordered=rows.slice().sort((a,b)=>b.p-a.p).slice(0,8);
    canvas.width=660;canvas.height=44+ordered.length*42;canvas.className='colony-image';
    canvas.setAttribute('aria-label','Utfallsfördelning för '+state.n+' positioner');
    const ctx=canvas.getContext('2d');
    ctx.fillStyle='#0c1016';ctx.fillRect(0,0,660,canvas.height);
    ctx.font='20px Consolas, monospace';ctx.fillStyle='#a5b3c5';
    ctx.fillText(rows.length>8?'STÖRSTA 8 AV '+rows.length+' UTFALL':'UTFALL',12,28);
    ctx.textAlign='right';ctx.fillText('SANNOLIKHET',644,28);
    ordered.forEach(({bits,p},i)=>{
        const y=43+i*42;
        ctx.fillStyle='#ecf4ff';ctx.textAlign='left';ctx.fillText('|'+bits+'⟩',12,y+23);
        ctx.fillStyle='#1b2b3a';ctx.fillRect(140,y+6,334,18);
        const bar=ctx.createLinearGradient(140,0,474,0);
        bar.addColorStop(0,'#8e78de');bar.addColorStop(1,'#6bf5da');
        ctx.fillStyle=bar;ctx.fillRect(140,y+6,334*p,18);
        ctx.fillStyle='#a4f3d9';ctx.textAlign='right';ctx.fillText(percent(p),644,y+23);
    });
    turn.attach(canvas);
}

// One Hilbert cube of 8 × 8 × 8 words. Each register owns its WASM
// instance, never the material log or an OS file. A rejected transition
// restores the occupied words and the previous logical length.
export function pbitVolume(api){
    const keys=Array.from({length:512},(_,i)=>api.pbit_hilbert48_encode(i&7,(i>>3)&7,i>>6));
    const data=new DataView(api.memory.buffer);
    let length=0,writes=0,reads=0,rewinds=0;
    api.pbit_init(512n,0n);
    function read(){
        const words=new DataView(new ArrayBuffer(Math.ceil(length/8)*8));
        for(let i=0;i<words.byteLength/8;i++){
            const ptr=api.pbit_probe(0n,keys[i]);
            requireLab(ptr>0&&data.getUint32(ptr+64,true)===1);
            words.setBigUint64(8*i,data.getBigUint64(ptr+40,true),true);
        }
        reads++;
        return new Uint8Array(words.buffer,0,length);
    }
    function clear(){
        const n=Math.ceil(length/8);
        if(n){
            requireLab(api.pbit_rewind(n)===n&&api.pbit_undo_depth()===0);
            rewinds++;
        }
        length=0;
    }
    function write(bytes){
        const copy=new Uint8Array(Math.ceil(bytes.length/8)*8);
        copy.set(bytes);
        const view=new DataView(copy.buffer);
        for(let i=0;i<copy.length/8;i++){
            requireLab(api.pbit_write(0n,keys[i],view.getBigUint64(i*8,true),2)===0);
            length=Math.min(bytes.length,8*(i+1));
        }
        const seen=read();
        requireLab(equalBytes(bytes,seen),'Pbit · återläsningen avvek.');
        return seen;
    }
    function put(bytes,accept=()=>{}){
        requireLab(bytes instanceof Uint8Array&&bytes.length>0&&bytes.length<=4096,'Pbit · välj 1–4 096 byte per kub.');
        const old=length?read():null;
        clear();
        try{
            const next=write(bytes);
            accept(next);
            writes++;
            return next;
        }catch(e){
            clear();
            if(old)write(old);
            throw e;
        }
    }
    return {read,put,clear,stats:()=>({length,writes,reads,rewinds,bytes:api.memory.buffer.byteLength,
        slab:api.pbit_resident_slab_bytes(),words:Math.ceil(length/8)})};
}

const choices=[['Bell','/qbit bell'],['Interferens','/qbit interferens'],['GHZ','/qbit ghz'],['Paritet','/qbit paritet 7 1'],
    ['Koppla A + B','/qbit pair 4,4 link@0,0'],['XYZ-minne','/softspace'],['Ljus','/liquidlight'],
    ['Fraktaler','/brot'],['Vatten','/vattenprov'],['Toner från π','/musik pi'],['Grindar','/qbit hjälp']];
const usage=['/qbit 2 h@0 cx@0,1 · position 0 är biten till höger',
    '/qbit 3 bas@101 x@1 · /qbit steg z@1 · /qbit ångra',
    'Grindar · X Y Z S SDG H T TDG CX CZ SWAP',
    '/qbit paritet 7 1 · läs alla utgångar tillsammans',
    '/qbit utfall · exakta sannolikheter för senaste kretsen',
    '/qbit run 10000 x@7 s@4 prefix@6',
    '/qbit pair 8,8 a.x@1 link@0,0 tick@4',
    '/qbit packed 10,10 mesh@3,5',
    'Run och pair använder särskilda grenar med upp till 10³⁰ positioner per register. Exakta allmänna kretsar har 1–7 positioner.'].join('\n');

// Two records in one independent 4 KiB Pbit cube. No decoded copy or disk
// storage. Only scene addresses from a fixed grammar may become buttons.
const address=/^@(?:sol|universum|nätet|rymd|strand|landskap|eld|kurvan?|jord(?:en)?|månen|mars|gaia|desi|pi|π|e)(?: [0-9]{1,978})?$/i;
export function softspaceBook(volume){
    const encode=new TextEncoder(),decode=new TextDecoder('utf-8',{fatal:true});
    function read(){
        const raw=volume.read();
        if(!raw.length)return ['',''];
        const split=2+new DataView(raw.buffer,raw.byteOffset,2).getUint16(0,true);
        requireLab(split<=raw.length);
        return [decode.decode(raw.subarray(2,split)),decode.decode(raw.subarray(split))];
    }
    function write(text,previous){
        const a=encode.encode(text),b=encode.encode(previous);
        requireLab(a.length>0&&2+a.length+b.length<=4096,'De två senaste posterna får rymma 4 094 byte tillsammans. Rensa först eller korta texten.');
        const bytes=new Uint8Array(2+a.length+b.length);
        new DataView(bytes.buffer).setUint16(0,a.length,true);
        bytes.set(a,2);bytes.set(b,2+a.length);
        volume.put(bytes);
    }
    return {read,save:text=>write(text,read()[0]),undo(){
        const [,previous]=read();
        requireLab(previous,'Det finns ingen äldre post.');
        write(previous,'');
    },clear:volume.clear,stats:volume.stats};
}

// Short local sonification. Release oscillator nodes and the audio context
// after each phrase. Never start sound from the training loop.
function playPhrase(notes,ctx){
    const degrees=[0,2,4,7,9,12,14,16,19,21],t=ctx.currentTime+.04;
    const gain=ctx.createGain();
    gain.gain.value=.065;gain.connect(ctx.destination);
    notes.forEach((value,i)=>{
        const at=t+i*.18,osc=ctx.createOscillator(),env=ctx.createGain();
        osc.type='sine';osc.frequency.value=220*2**(degrees[value]/12);
        env.gain.setValueAtTime(0,at);
        env.gain.linearRampToValueAtTime(1,at+.013);
        env.gain.exponentialRampToValueAtTime(.0001,at+.43);
        osc.connect(env);env.connect(gain);osc.start(at);osc.stop(at+.44);
        if(i===notes.length-1)osc.onended=()=>{if(ctx.state!=='closed')ctx.close().catch(()=>{});};
    });
}

export function createColonyTools(load,notices,readDigits,codec){
    let current=null,model=null,ready=null,generation=0,busy=false;
    const start=omni=>{
        model=omni;
        if(!ready)ready=Promise.all([
            load('pbitNext').then(api=>omni.installVolume(pbitVolume(api))).then(()=>true,()=>false),
            load('pbitNext').then(api=>omni.router.installVolume(pbitVolume(api))).then(()=>true,()=>false),
            load('qbit').then(api=>omni.installRails(qbitRails(api))).then(()=>true,()=>false)
        ]).then(parts=>parts.every(Boolean));
        return ready;
    };
    let book=null,places=null,audio=null;
    const stopAudio=()=>{if(audio&&audio.state!=='closed')audio.close().catch(()=>{});audio=null;};
    const reset=()=>{
        generation++;current=null;stopAudio();
        book?.clear();places?.clear();book=places=null;
    };
    const newBook=async()=>softspaceBook(pbitVolume(await load('pbitNext')));
    // Record a destination, never a free-text prompt, camera frame or texture.
    let routeTask=Promise.resolve();
    function visit(line){
        if(!address.test(line))return;
        const gen=generation;
        routeTask=routeTask.then(async()=>{
            if(gen!==generation)return;
            const target=places??await newBook();
            if(gen!==generation)return;
            places=target;
            if(places.read()[0]!==line)places.save(line);
        }).catch(()=>{places=null;});
    }
    function register(value,turn){
        if(!value.trim())return showMemory('',turn);
        return instrument(async(_,raw,gen)=>{
            const op=raw.split(/\s/,1)[0],cmd=op.toLowerCase();
            if(cmd==='adress'){
                const value=raw.slice(op.length).trim();
                const n=['max','3^2048','3²⁰⁴⁸'].includes(value)?3n**2048n:
                    /^[0-9]{1,978}$/.test(value)?BigInt(value):0n;
                const volume=pbitVolume(await load('pbitNext'));
                const data=volume.put(codec.addressPage(n)),seen=codec.pageAddress(data);
                volume.clear();
                requireLab(n===seen);
                return {title:'TRITADRESS · 512 byte',text:'Position '+seen+'\n2 048 tritar · återläst exakt via Pbit.',
                    buttons:[['Första','/softspace adress 1'],['Sista','/softspace adress max'],['Viktsidor','/softspace sida 0']]};
            }
            if(cmd==='sida'){
                if(ready)await ready;
                requireLab(model,'Tryck Starta för att läsa vikterna i Pbit.');
                const slot=Number(natural(raw.slice(op.length).trim()||'0',7n));
                const s=model.weightPage(slot);
                const temp=pbitVolume(await load('pbitNext'));
                const linked=codec.relatePage(s.page);
                const restored=codec.relatePage(temp.put(linked.page),true);
                temp.clear();
                requireLab(restored.first===linked.total&&equalBytes(s.page,restored.page));
                return {title:'VIKTSIDA '+s.index+' · '+s.name,text:'11 lager · 2 048 tritar · summa modulo 3 = '+linked.total+' · ursprunglig trit '+restored.first+'\nPosition '+s.rank+'\nÅterskapad från adressen · 512 av 512 byte stämmer.',
                    buttons:[['Föregående','/softspace sida '+((slot+s.count-1)%s.count)],['Nästa','/softspace sida '+((slot+1)%s.count)],
                        ['Kontrollera','/softspace adress '+s.rank],['Minne','/softspace']]};
            }
            if(cmd==='platser'){
                await routeTask;
                const list=(places?.read()??[]).filter(Boolean);
                return {title:'SOFTSPACE · ADRESSER',text:list.join('\n')||'Öppna en vy, till exempel @sol eller @pi 100.',
                    buttons:list.filter(x=>address.test(x)).map((x,i)=>[i?'Föregående':'Senaste',x])};
            }
            if(cmd==='rensa'&&raw.trim().toLowerCase()==='rensa'){
                book?.clear();book=null;
                return {title:'SOFTSPACE',text:'Textregistret är tomt.'};
            }
            requireLab(['spara','läs','ångra'].includes(cmd),'/softspace sida 0 · adress max · spara text · läs · ångra · rensa · platser');
            const local=book??await newBook();
            if(gen!==generation)return;
            book=local;
            if(cmd==='spara')book.save(raw.slice(op.length+1));
            if(cmd==='ångra')book.undo();
            const [text,previous]=book.read(),s=book.stats();
            const buttons=[['Läs','/softspace läs'],['Minne','/softspace']];
            if(previous)buttons.push(['Ångra','/softspace ångra']);
            if(address.test(text))buttons.push(['Öppna',text]);
            return {title:'SOFTSPACE · '+s.length+' / 4 096 byte',text:text||'Tomt register.',buttons};
        })(value,turn);
    }
    const music=(v,t)=>{
        stopAudio();
        if(v.trim().toLowerCase()==='stopp'){t.reply('Slingan är stoppad.','MUSIK');return;}
        return instrument(async(args,raw,gen)=>{
            const [key='omni',at='1']=args;
            requireLab(['pi','e','omni','qbit'].includes(key)&&args.length<=2,'/musik pi 1 · e 1 · omni · qbit · stopp');
            const start=/^\d{1,978}$/.test(at)?BigInt(at):0n;
            requireLab(start<=3n**2048n,'Utanför adressrymden.');
            requireLab(start>0n,'Första decimalen har position 1.');
            let notes;
            if(key==='omni'){
                const signal=model?.signal;
                requireLab(signal,'Tryck Starta för att spela Omnis aktivering.');
                notes=Uint8Array.from(signal.response.subarray(0,16),x=>Math.abs(x)%10);
            }else if(key==='qbit'){
                requireLab(current,'Kör /qbit bell först.');
                notes=Uint8Array.from(current.rows.slice(0,16),r=>parseInt(r.bits,2)%10);
            }
            requireLab(typeof AudioContext!=='undefined','Ljud stöds inte i denna vy.');
            const ctx=audio=new AudioContext();
            try{
                let timer;
                try{
                    await Promise.race([ctx.resume(),new Promise((_,reject)=>{
                        timer=setTimeout(()=>reject(Error('Aktivera ljud i vyn och prova igen.')),2000);
                    })]);
                }finally{clearTimeout(timer);}
                if(gen!==generation||ctx!==audio)return;
                if(!notes){
                    const digits=await readDigits(key,start);
                    requireLab(typeof digits==='string'&&/^[0-9]+$/.test(digits),'Inga läsbara siffror vid den adressen.');
                    notes=Uint8Array.from(digits.slice(0,16),Number);
                }
                const data=pbitVolume(await load('pbitNext'));
                if(gen!==generation||ctx!==audio)return;
                const sequence=data.put(notes);
                data.clear();
                playPhrase(sequence,ctx);
                return {title:'MUSIK · '+key.toUpperCase(),text:'Toner · '+sequence.join(' ')+' · pentatonisk skala',
                    buttons:[['π','/musik pi'],['e','/musik e'],['Omni','/musik omni'],['Stopp','/musik stopp']]};
            }catch(e){if(audio===ctx)stopAudio();throw e;}
        })(v,t);
    };
    function instrument(fn){
        return async(value,turn)=>{
            requireLab(!busy,'Låt pågående prov bli klart först.');
            requireLab(value.length<=5000,'Provet är för långt.');
            const gen=generation;
            const args=value.trim().toLowerCase().split(/\s+/).filter(Boolean);
            busy=true;
            const t=performance.now();
            try{
                const r=await fn(args,value,gen);
                if(gen!==generation)return;
                if(r.state)current=r.state;
                const timing=r.timed?' · '+(performance.now()-t).toFixed(1)+' ms':'';
                turn.reply(r.text,r.title+timing);
                if(r.picture)visual(turn,r.picture);
                if(r.state)distribution(turn,current);
                if(r.buttons)turn.choices(r.buttons);
            }catch(error){
                if(error instanceof TypeError||error instanceof WebAssembly.CompileError)
                    throw Error('Kunde inte läsa beräkningsmodulen. Kontrollera installationen av ColonyTech.');
                throw error;
            }finally{busy=false;}
        };
    }
    const showMemory=instrument(async()=>{
        if(ready)await ready;
        const s=model?.checkVolume();
        const net=model?.stats();
        const header=net?.qbit?'Qbit · tritkodning för '+net.neurons+' neuroner · två bitar per trit\n':'';
        const controls='\nText · '+(book?.stats().length??0)+' / 4 096 byte · försvinner vid Ny chatt\n/softspace spara text · läs · ångra · rensa · platser';
        return {title:'SOFTSPACE · XYZ',text:header+(s?
            'Omni · '+s.length+' / 4 096 byte · '+s.words+' av 512 ord\n'+
            'Qwen, DeepSeek och Phi · 768 byte elevvikter · '+s.weightPages+' viktsidor med Omni\nPbit och XYZ stämmer byte för byte.\n'+s.writes+' skrivningar · '+s.reads+' läsningar · '+s.rewinds+' återgångar\n'+
            'Pbit · '+s.slab+' byte intern struktur · '+s.bytes+' byte WASM-minne.':
            ready?'Pbit kunde inte laddas. XYZ-minnet är kvar.':'Tryck Starta för att koppla in Omnis XYZ-minne.')+controls,
            buttons:[['Viktsidor','/softspace sida 0'],['3²⁰⁴⁸','/softspace adress max'],['Platser','/softspace platser'],['Läs text','/softspace läs'],['Prova en kub','/pbit'],['Ångra i Softshell','/softshell'],['Alla verktyg','/colony']]};
    });
    const checkMemory=instrument(async args=>{
        requireLab(args.length<=1,'Prova /pbit 42');
        const seed=natural(args[0]??'42',(1n<<64n)-1n);
        const [p,s]=await Promise.all([load('pbitNext'),load('softshell')]);
        const values=Array.from({length:64},(_,i)=>seed^BigInt(i));
        const result=journal(p,s,values);
        return {title:'PBIT + SOFTSHELL',timed:true,text:'Provregister · '+result.count+
            ' tillstånd med startvärde '+seed+'.\nAlla steg skrevs, lästes och återställdes i omvänd ordning.\nPbit · '+result.slab+' byte.',buttons:choices.slice(0,3)};
    });
    const run=instrument(async args=>{
        const cmd=args.shift()??'bell';
        if(cmd==='hjälp'||cmd==='help')return {title:'QBIT · KOMMANDON',text:usage,buttons:choices.slice(0,4)};
        if(cmd==='utfall'){
            requireLab(current,'Kör en krets först.');
            const {rows,k}=current;
            return {title:'QBIT · EXAKT',text:'Sannolikhet (a + b√2) / 2^'+k+'\n'+rows.map(v=>
                '|'+v.bits+'⟩ · a '+v.a+' · b '+v.b+' · '+percent(v.p)).join('\n')};
        }
        const q=await load('qbit');
        if(['run','pair','packed'].includes(cmd)){
            const a=sparseCircuit(q,cmd,args);
            const parity=cmd!=='run'?['jämn/jämn','jämn/udda','udda/jämn','udda/udda']:['jämn','udda'];
            return {title:'QBIT · GRENLÄGE',timed:true,text:'Positioner · '+a.sizes.join(' och ')+'\n'+
                'Vändningar · '+a.used+'/'+a.capacity+' · '+a.bytes+' byte'+(a.rank?' · rang '+a.rank:'')+'\n'+
                'Paritet för prefix '+a.prefix.join(', ')+'\n'+parity.map((label,i)=>label+' '+percent(a.probs[i])).join(' · ')+
                '\n'+(a.restored?'Återgång verifierad.':'Återgången avvek.'),buttons:choices.slice(0,4)};
        }
        let n=2,basis=0,sequence;
        if(cmd==='bell')sequence=['h@0','cx@0,1'];
        else if(cmd==='paritet'){
            n=Number(natural(args.shift()??'7',7n));
            basis=Number(natural(args.shift()??'1',1n));
            sequence=paritySequence(n);
        }else if(cmd==='ghz'){
            n=Number(natural(args.shift()??'3',7n));requireLab(n>=2,'Välj 2–7 positioner.');
            sequence=['h@0',...Array.from({length:n-1},(_,i)=>'cx@0,'+(i+1))];
        }else if(cmd==='interferens'){n=1;sequence=['h@0','z@0','h@0'];}
        else if(cmd==='steg'||cmd==='ångra'){
            requireLab(current,'Kör en krets först.');
            ({n,basis}=current);
            if(cmd==='ångra'){
                requireLab(current.sequence.length,'Du är redan i startläget.');
                sequence=current.sequence.slice(0,-1);
            }else{
                requireLab(args.length,'Ange minst en grind, till exempel /qbit steg x@0.');
                sequence=current.sequence.concat(args.splice(0));
            }
        }else{
            n=Number(natural(cmd,7n));
            if(args[0]?.startsWith('bas@')){
                const bits=args.shift().slice(4);
                requireLab(/^[01]+$/.test(bits)&&bits.length===n,'Ange en basbit per position.');
                basis=parseInt(bits,2);
            }
            sequence=args.splice(0);
        }
        requireLab(!args.length,'Oväntade argument. Skriv /qbit hjälp.');
        const state=exactCircuit(q,n,sequence,basis);
        const proof=cmd==='paritet'?verifyParity(state):'';
        const [p,s]=await Promise.all([load('pbitNext'),load('softshell')]);
        const volume=pbitVolume(p);
        volume.put(state.snapshot);
        state.snapshot=volume.read();
        volume.clear();
        const words=sequence.map(token=>{
            const [op,at]=splitAt(token),[i,j=0]=at.split(',').map(Number);
            return BigInt(gateNames.indexOf(op)*64+i*8+j);
        });
        journal(p,s,words);
        const buttons=[['+ H₀','/qbit steg h@0'],['+ X₀','/qbit steg x@0'],['+ T₀','/qbit steg t@0']];
        if(sequence.length)buttons.push(['↶ Ångra','/qbit ångra']);
        buttons.push(['Exakta tal','/qbit utfall'],['Meny','/colony']);
        const brief=sequence.length>7?'… '+sequence.slice(-7).join(' '):sequence.join(' ');
        return {title:'QBIT · EXAKT',state,timed:true,buttons,
            text:proof+'|'+labels(basis,n)+'⟩  '+brief.toUpperCase()+'\n'+sequence.length+(sequence.length===1?' grind · ':' grindar · ')+state.rows.length+' utfall · summa 100 %\n'+
                'Pbit · '+state.bytes+' byte verifierade · Softshell ↶ '+sequence.length+
                '\n'+(state.restored?'Qbit återställt byte för byte.':'Omvänd krets kunde inte verifieras.')};
    });
    function imageAction(name,draw,buttons){
        return instrument(async args=>{
            const frame=draw(await load(name),args);
            return {title:frame.title,text:frame.detail,picture:frame,timed:true,buttons};
        });
    }
    const commands={
        colony:['Öppna ColonyTech · instrument och minne',instrument(async args=>{
            if(args[0]==='licenser')return {title:'COLONYTECH',text:await notices()};
            return {title:'COLONYTECH · LOGIKLABB',buttons:choices,text:
                'Qbit · kretsar och sannolikheter\nPbit · 3D-minne och återgång med Softshell\nLiquidLight · optik, Brot · fraktaler och vattenprov\n/colony licenser'};
        })],
        qbit:['Bell, GHZ och egna kretsar · /qbit hjälp',run],
        softspace:['XYZ-register · sida 0 · adress max · spara text · läs · ångra · rensa · platser',register],
        musik:['Toner från Omni, π, e eller Qbit · stopp',music],
        pbit:['Provskriv och backa en separat kub',checkMemory],
        softshell:['Kontrollera gemensam återgång',checkMemory],
        liquidlight:['Rendera glas och vatten · fas 0–7',imageAction('liquidlight',
            (a,args)=>renderLight(a,Number(natural(args[0]??'1',7n))),[0,2,4,6].map(i=>['Fas '+i,'/liquidlight '+i]))],
        brot:['Mandelbrot, Julia, Ship, Tricorn, Multibrot och Newton',imageAction('brot',
            (a,[name,z,x,y])=>renderBrot(a,name,...[z,x,y].map(v=>v===undefined?undefined:Number(v.replace(',','.')))),
            Object.keys(fractals).map(name=>[name,'/brot '+name]))],
        vattenprov:['Simulera 2 048 partiklar · 1–64 steg',imageAction('droplets',
            (a,args)=>simulateWater(a,Number(natural(args[0]??'16',64n))),[1,8,32,64].map(i=>[i+' steg','/vattenprov '+i]))]
    };
    async function languagePort(){
        const [p,q]=await Promise.all([load('pbitNext'),load('qbit')]);
        return {cube:pbitVolume(p),rails:qbitRails(q)};
    }
    return {start,commands,reset,visit,languagePort};
}
