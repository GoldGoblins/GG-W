/* Primary workspace navigation and the one shared execution toolbar.
 * Existing diagnostic controls keep their IDs and live under Advanced. */
const TOOLS=['point','dynamics','ai','matrix','data','program','merkle'];
const TASK_TOOL={rotor:'dynamics',neural:'ai',language:'ai',geometric:'ai',matrix:'matrix'};
const NAMES={rotor:'Fasprogram',neural:'Mönsterminne',language:'OMNI',geometric:'GEOMETRISK DATOR',matrix:'Relationsanalys'};
const PHASES={idle:'REDO',starting:'FÖRBEREDER',running:'I DRIFT',pausing:'PAUSAR',completed:'KLAR',cancelled:'AVBRUTEN',error:'FEL'};
const ERRORS={COMPUTER_ENGINE_UNSUPPORTED:'Uppgiften använder CPU. Välj Auto eller CPU.',
    NEURAL_NOT_TRAINED:'Träna mönsterminnet innan du startar det.',COMPUTER_BUSY:'Invänta eller pausa pågående arbete.'};

export function createComputerView({computer,onInspect,notice,pack,release,isBusy=()=>false,document:doc=globalThis.document}){
    const $=id=>doc.getElementById(id),all=selector=>Array.from(doc.querySelectorAll(selector));
    let section='work',legacy=TASK_TOOL[computer.status().task]||'ai',lastTask=null,disposed=false;
    const deck=doc.querySelector('.tool-deck');
    for(const key of ['data','merkle','point'])$('tool-'+key).classList.toggle('data-inspection',true);
    function panel(id,shown){const p=$(id);if(!p)return;p.hidden=!shown;p.setAttribute('aria-hidden',shown?'false':'true');}
    function render(){
        if(disposed)return;
        const state=computer.status(),task=state.task;
        doc.body.classList.toggle('is-advanced',section==='advanced');
        for(const button of all('[data-section]')){
            const selected=button.dataset.section===section;
            button.setAttribute('aria-selected',selected?'true':'false');button.tabIndex=selected?0:-1;
        }
        for(const button of all('#advanced-tabs [data-tool]')){
            const selected=button.dataset.tool===legacy;
            button.setAttribute('aria-selected',selected?'true':'false');button.setAttribute('tabindex',selected?'0':'-1');
            button.classList.toggle('active',selected);
        }
        for(const key of ['data','merkle','point']){
            const host=section==='data'?$(key==='data'?'data-main-slot':key==='merkle'?'storage-main-slot':'point-main-slot'):deck;
            if($('tool-'+key).parentElement!==host)host.appendChild($('tool-'+key));
        }
        for(const tool of TOOLS)panel('tool-'+tool,section==='advanced'?tool===legacy:
            section==='work'?tool===TASK_TOOL[task]:['data','merkle','point'].includes(tool));
        panel('tool-system-data',section==='data');
        lastTask=task;onInspect({section,tool:section==='advanced'?legacy:section==='work'?TASK_TOOL[task]:'data',task});
    }
    function showSection(value){
        if(!['work','data','advanced'].includes(value))throw Error('COMPUTER_SECTION_INVALID');
        section=value;
        if(section==='advanced'&&computer.status().active)legacy=TASK_TOOL[computer.status().task];
        render();refresh();return status();
    }
    function activateLegacyTool(key){
        if(!TOOLS.includes(key))throw Error('COMPUTER_TOOL_INVALID');
        if((computer.status().active||computer.status().cleanupBlocked)&&key!==TASK_TOOL[computer.status().task]){
            render();notice('Pausa den gemensamma körningen före ett annat beräkningsprov.');return false;
        }
        legacy=key;section='advanced';render();refresh();return true;
    }
    const safe=fn=>()=>{try{const result=fn();result?.catch?.(e=>{notice(e.message||String(e));refresh();});}catch(e){notice(e.message||String(e));refresh();}};
    function configure(value){const result=computer.configure(value);render();refresh();return result;}
    function refresh(){
        if(disposed)return;
        const s=computer.status(),locked=s.active||s.cleanupBlocked||isBusy();
        if(lastTask!==s.task)render();
        for(const [id,value] of [['computer-task',s.task],['computer-engine',s.requestedEngine],['computer-budget',s.budgetSeconds]]){
            if(doc.activeElement!==$(id)||locked)$(id).value=String(value);$(id).disabled=locked;
        }
        $('computer-start').disabled=locked;
        $('computer-pause').disabled=!s.active||s.phase==='pausing';
        $('computer-train').hidden=section!=='advanced'||!['neural','language'].includes(s.task);$('computer-train').disabled=locked;
        $('computer-pack').disabled=locked;$('computer-release').disabled=s.active||isBusy();
        for(const id of ['computer-task-field','computer-engine-field','computer-budget-field','computer-release']){
            const node=$(id);if(node)node.hidden=section!=='advanced';
        }
        // Adding knowledge is not a second run. The managed learning service
        // snapshots queued material at a pass boundary; other owners and
        // uncertain cleanup still protect their state from mutation.
        const canFeed=!s.cleanupBlocked&&(!locked||s.active&&['language','geometric'].includes(s.task)&&s.phase!=='pausing');
        for(const id of ['omni-material','omni-add','geom-material','geom-add']){const node=$(id);if(node)node.inert=!canFeed;}
        // Moving an individual memory point is a state mutation. Only the
        // paused geometric computer owns that operation; retain native locks.
        for(const id of ['geom-point-id','geom-point-x','geom-point-y','geom-point-z','geom-point-read','geom-point-write','geom-program','geom-program-run']){
            const node=$(id);if(node)node.inert=locked;
        }
        for(const tab of all('#advanced-tabs [data-tool]'))tab.disabled=(s.active||s.cleanupBlocked)&&tab.dataset.tool!==TASK_TOOL[s.task];
        // Do not overwrite native disabled states (for example the fixed
        // centre's orbit). Inert is owned by this view and follows the original
        // nodes when moved, so switching sections cannot strand disabled inputs.
        for(const node of all('.data-inspection input,.data-inspection select,.data-inspection textarea,.data-inspection button'))node.inert=section==='data'&&locked;
        const engine=s.resolvedEngine?s.resolvedEngine.toUpperCase():s.requestedEngine==='auto'?'AUTO':s.requestedEngine.toUpperCase();
        const progress=s.progress;
        const detail=typeof progress==='string'?progress:progress&&typeof progress==='object'?
            Object.entries(progress).filter(([,v])=>typeof v==='number'||typeof v==='string').slice(0,3).map(([k,v])=>k+' '+v).join(' · '):'';
        const phase=s.active&&s.phase==='running'&&s.task==='language'&&s.progress?.läge==='väntar på nya uppgifter'?'VÄNTAR':PHASES[s.phase]||s.phase;
        const statusText=(!s.active&&isBusy()?'ARBETAR':phase+' · '+NAMES[s.task]+' · '+engine)
            +(s.elapsedMs?' · '+(s.elapsedMs/1000).toFixed(1)+' s':'')+(s.budgetSeconds===0?' · tills paus':'')+(detail?' · '+detail:'')
            +(s.error?' · '+(ERRORS[s.error]||s.error):'');
        if($('computer-status').textContent!==statusText)$('computer-status').textContent=statusText;
        $('computer-status').classList.toggle('bad',s.phase==='error');
        const startText=s.phase==='completed'||s.phase==='cancelled'?'FORTSÄTT':'STARTA';
        if($('computer-start').textContent!==startText)$('computer-start').textContent=startText;
    }
    for(const button of all('[data-section]')){
        button.addEventListener('click',safe(()=>showSection(button.dataset.section)));
        button.addEventListener('keydown',event=>{
            const keys=['work','data','advanced'],at=keys.indexOf(section);
            const next=event.key==='ArrowRight'?(at+1)%3:event.key==='ArrowLeft'?(at+2)%3:event.key==='Home'?0:event.key==='End'?2:null;
            if(next!==null){event.preventDefault();showSection(keys[next]);$('section-'+keys[next]).focus();}
        });
    }
    $('computer-task').addEventListener('change',safe(()=>configure({task:$('computer-task').value})));
    $('computer-engine').addEventListener('change',safe(()=>configure({engine:$('computer-engine').value})));
    $('computer-budget').addEventListener('change',safe(()=>{
        if(!String($('computer-budget').value).trim())throw Error('Ange en budget. 0 = tills du pausar.');
        return configure({budgetSeconds:Number($('computer-budget').value)});
    }));
    $('computer-start').addEventListener('click',safe(()=>computer.start()));
    $('computer-pause').addEventListener('click',safe(()=>computer.pause()));
    $('computer-train').addEventListener('click',safe(()=>computer.perform('train')));
    for(const [id,action] of [['lang-grow','grow'],['lang-evaluate','evaluate'],['lang-generate','generate']]){
        $(id)?.addEventListener('click',event=>{
            if(section==='advanced')return;
            event.stopImmediatePropagation();safe(()=>computer.perform(action))();
        },{capture:true});
    }
    $('computer-pack').addEventListener('click',safe(pack));$('computer-release').addEventListener('click',safe(release));
    function status(){return {section,advancedTool:legacy,task:computer.status().task};}
    render();refresh();
    return {showSection,activateLegacyTool,refresh,configure,status,dispose(){disposed=true;}};
}
