import {createColonyTools} from './RelationCloudColony.js';
import {addressPage,pageAddress,relatePage} from './RelationCloudOmniBrain.js';
import {wasm} from './RelationCloudKernels.js';
import {attachOmni} from './RelationCloudBrain.js';
import {showWeights,runGate} from './RelationCloudWeightView.js';
import {showTrits} from './RelationCloudTritMemory.js';
import {createLabStream} from './RelationCloudStream.js';

// The terminal owns text, not permissions. Operations still use the same
// admissions, local workers and controls as the inspector.
export function connectLab({computer,computerView,model,qwen}){
    const $=id=>document.getElementById(id);
    const available=node=>!node.disabled&&!node.closest('[inert]');
    function requireReady(id){
        if(!available($(id)))throw Error('Funktionen väntar på modellen. Kontrollera /status.');
    }
    function modelView(){
        if(computer.status().task!=='geometric')throw Error('Välj Geometrisk dator under Avancerat.');
        if($('section-work').getAttribute('aria-selected')!=='true')computerView.showSection('work');
    }
    function summary(turn){
        computerView.refresh();
        turn.reply([$('computer-status').textContent,$('geom-context-live').textContent,$('geom-context-time').textContent,
            $('dynamics-observation').textContent].filter(Boolean).join('\n'),'STATUS');
    }
    const scene=(value,turn,kind)=>{
        modelView();
        const result=model.sendScene(value,turn,kind);
        if(!kind)return Promise.resolve(result).then(x=>{colony.visit(value);return x;});
        return result;
    };
    let pendingProbe=null;
    const colony=createColonyTools(wasm,async()=>(await import('../../../.runtime/aquarius-v5/colonyNotices.js')).default,
        async(key,start)=>{
            const {decimalWindow}=await import('./RelationCloudDecimals.js');
            return (await decimalWindow(key,start.toString())).digits;
        },{addressPage,pageAddress,relatePage});
    const brain=attachOmni(()=>{
        const state=computer.status();
        return state.active&&state.task==='geometric'&&model.omniActive();
    },model.omniQuestion,model.omniProgress,colony);
    const commands={
        ...brain.commands,...colony.commands,
        matris:['Kör matris · qwen · deepseek · fil',runGate],
        vikter:['Qwen3-235B och DeepSeek R1 · viktprov i XYZ',showWeights],
        trit:['Rotera XYZ-sida 0–105 · /trit 37+25',showTrits],
        status:['Visa modellens arbete',(_,turn)=>summary(turn)],
        start:['Starta eller fortsätt',(_,turn)=>{
            requireReady('computer-start');
            $('computer-start').click();
            summary(turn);
        }],
        paus:['Pausa modellen',(_,turn)=>{
            requireReady('computer-pause');
            $('computer-pause').click();
            if(pendingProbe)pendingProbe.reply('Avbrutet vid paus.');
            pendingProbe=null;summary(turn);
        }],
        stopp:['Avbryt GG:s svar',(_,turn)=>{qwen.stop();turn.reply($('qwen-status').textContent);}],
        fråga:['Ställ en fråga, även om den börjar med @',brain.ask(qwen.submit)],
        scen:['Beskriv en scen för Aquarius',scene],
        text:['Fortsätt text i textminnet',(v,t)=>scene(v,t,'generate')],
        läs:['Läs nästa byte med textminnet',(v,t)=>scene(v,t,'scan')],
        lär:['Lägg till en övning',async(value,turn)=>{
            modelView();requireReady('geom-add');
            if(!value)throw Error('Skriv /lär följt av en övning.');
            const result=await model.addMaterial(value);
            turn.reply(result.status==='QUEUED'?'Övningen ligger i modellens kö.':
                result.status==='PASS'&&result.admission?.accepted?'Övningen är tillagd.':
                'Ingen ny övning tillagd.','TRÄNING');
        }],
        prov:['96 separata prov, eller skicka egen indata',async(value,turn)=>{
            if(!value)return brain.commands.prov[1](value,turn);
            modelView();requireReady('geom-predict');
            if(value.length>512)throw Error('Skriv /prov följt av högst 512 tecken.');
            if(pendingProbe)throw Error('Ett prov pågår redan.');
            pendingProbe=turn;
            turn.reply('Väntar på modellens svar…','PROV');
            try{
                const result=await model.predict(value);
                if(result.status!=='QUEUED'&&pendingProbe===turn){
                    pendingProbe=null;
                    turn.reply(result.status==='PASS'?$('geom-answer').textContent:'Provet slutfördes inte.','PROV');
                }
            }catch(error){if(pendingProbe===turn)pendingProbe=null;throw error;}
        }],
        adress:['Slå upp en XYZ-adress i filregistret',async(value,turn)=>{
            if(!/^\d{1,978}$/.test(value))throw Error('Skriv /adress följt av ett heltal.');
            await scene('@återställ',turn);
            requireReady('restore-go');
            $('restore-key').value=value;
            $('restore-go').click();
            turn.reply($('restore-point').textContent||$('restore-state').textContent,'REGISTER');
        }]
    };
    const stream=createLabStream({commands,ask:brain.ask(qwen.submit),scene,stop:qwen.stop,
        intro:'/colony · /qbit · /softspace · Skriv en fråga till GG eller öppna @strand, @pi, @e och @återställ.',
        reset(){colony.reset();pendingProbe=null;model.clearScene();qwen.reset();}});
    for(const [id,prefix] of Object.entries({'geom-add':'/lär ','geom-predict':'/prov ',
        'geom-context-generate':'/text ','geom-context-document':'/läs '})){
        $(id).addEventListener('click',()=>stream.focus(prefix));
    }
    // A queued model prediction completes at a later training boundary.
    // The model signals completion even when the answer repeats verbatim.
    $('geom-answer').addEventListener('lab-result',event=>{
        if(pendingProbe)pendingProbe.reply(event.detail,'PROV');
        pendingProbe=null;
    });

    // Keep typed buffers and validation on their original tools. Editing a
    // program or data packet is separate from executing or importing it.
    for(const field of document.querySelectorAll('.tools textarea:not([readonly]),.tools input:is(:not([type]),[type=text])')){
        if(field.closest('#scene-composer')||field.inputMode==='numeric'&&field.id!=='restore-key')continue;
        const name=field.getAttribute('aria-label')||field.labels?.[0]?.textContent.trim().split('\n')[0]||field.id;
        const button=document.createElement('button');
        button.setAttribute('aria-controls',field.id);
        button.type='button';button.className='stream-field';
        button.textContent='↙ Redigera i chatten';
        button.title=name;
        const label=field.closest('label');
        (label??field).after(button);
        field.hidden=true;
        const sync=()=>{button.disabled=!available(field);};
        new MutationObserver(sync).observe(field,{attributes:true,attributeFilter:['disabled','inert']});
        sync();
        button.addEventListener('click',()=>{
            if(!available(field))return;
            const initial=field.value;
            stream.edit(name,initial,field.maxLength,value=>{
                if(!available(field)||field.value!==initial)throw Error('Fältet ändrades. Tryck Esc och öppna det igen.');
                if(field.tagName==='INPUT'&&/[\r\n]/.test(value))throw Error('Fältet tar en rad.');
                field.value=value;
                field.dispatchEvent(new Event('input',{bubbles:true}));
                field.dispatchEvent(new Event('change',{bubbles:true}));
                return 'Indata uppdaterad. Använd verktygets knapp för att fortsätta.';
            });
        });
    }
    return stream;
}
