"""Exercise primary navigation against the production view with retained DOM nodes.

Installed Node runs the module in RAM. The fixture records execution calls and
node identity; no browser captures, generated packages or scratch are retained.
"""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node')


@unittest.skipUnless(NODE, 'Installed Node required for computer view checks')
class RelationCloudComputerViewTests(unittest.TestCase):
    def run_js(self, body):
        script = """
import assert from 'node:assert/strict';
import {createComputerView} from './qml/components/engine/RelationCloudComputerView.js';
class Element {
 constructor(id,tagName='DIV'){
  Object.assign(this,{id,tagName,children:[],parentElement:null,hidden:false,disabled:false,
   value:'',textContent:'',tabIndex:0,dataset:{},attributes:{},listeners:{}});
  const classes=new Set();this.classList={toggle(name,on){if(on)classes.add(name);else classes.delete(name);},contains:name=>classes.has(name)};
 }
 appendChild(node){if(node.parentElement){const siblings=node.parentElement.children;siblings.splice(siblings.indexOf(node),1);}this.children.push(node);node.parentElement=this;return node;}
 setAttribute(name,value){this.attributes[name]=String(value);}
 getAttribute(name){return this.attributes[name]??null;}
 addEventListener(name,fn){(this.listeners[name]??=[]).push(fn);}
 emit(name,event={}){for(const fn of this.listeners[name]??[])fn(event);}
 focus(){document.activeElement=this;}
 contains(node){return this===node||this.children.some(child=>child.contains(node));}
}
function fixture(initial={},create=createComputerView){
 const nodes=new Map(),add=(id,tag='DIV')=>{const el=new Element(id,tag);nodes.set(id,el);return el;};
 const body=add('body'),deck=add('deck'),sections=[],tabs=[];body.appendChild(deck);
 for(const key of ['work','data','advanced']){const el=add('section-'+key,'BUTTON');el.dataset.section=key;sections.push(el);}
 for(const key of ['point','dynamics','ai','matrix','data','program','merkle']){
  const tab=add('tab-'+key,'BUTTON');tab.dataset.tool=key;tabs.push(tab);deck.appendChild(add('tool-'+key));
 }
 nodes.get('tool-ai').appendChild(add('geometric-lab'));
 const system=add('tool-system-data');deck.appendChild(system);
 for(const key of ['data','storage','point']){
  const details=add(key+'-main-details','DETAILS');system.appendChild(details);details.appendChild(add(key+'-main-slot'));
 }
 for(const id of ['computer-task','computer-engine','computer-budget','computer-start','computer-pause','computer-train','computer-pack','computer-release','computer-status',
  'computer-task-field','computer-engine-field','computer-budget-field'])add(id);
 for(const [id,tag] of [['omni-material','TEXTAREA'],['omni-add','BUTTON'],['omni-status','P'],['omni-model','P']])nodes.get('tool-ai').appendChild(add(id,tag));
 const payload=add('payload-text','TEXTAREA'),save=add('save','BUTTON');nodes.get('tool-data').appendChild(payload);nodes.get('tool-merkle').appendChild(save);
 const underSystem=()=>[...nodes.values()].filter(el=>system.contains(el)&&['INPUT','SELECT','TEXTAREA','BUTTON'].includes(el.tagName));
 globalThis.document={body,activeElement:null,getElementById:id=>nodes.get(id),querySelector:selector=>selector==='.tool-deck'?deck:null,
  querySelectorAll:selector=>selector==='[data-section]'?sections:selector==='#advanced-tabs [data-tool]'?tabs:selector.startsWith('.data-inspection ')?[...nodes.values()].filter(el=>['INPUT','SELECT','TEXTAREA','BUTTON'].includes(el.tagName)&&['data','merkle','point'].some(k=>nodes.get('tool-'+k).contains(el))):selector.startsWith('#tool-system-data ')?underSystem():[]};
 const state={phase:'idle',task:'language',requestedEngine:'auto',resolvedEngine:null,active:false,working:false,budgetSeconds:0,elapsedMs:0,progress:null,error:null,...initial},calls=[],inspections=[],notices=[];
 let busy=false;
 const computer={status:()=>({...state}),configure(value){calls.push(['configure',value]);if(state.active)throw Error('COMPUTER_BUSY');Object.assign(state,
   {task:value.task??state.task,requestedEngine:value.engine??state.requestedEngine,budgetSeconds:value.budgetSeconds??state.budgetSeconds});return {...state};},
  start(){calls.push(['start']);state.active=true;state.phase='running';return Promise.resolve({...state});},
  pause(){calls.push(['pause']);state.active=false;state.phase='completed';return Promise.resolve({...state});},
  perform(action){calls.push(['perform',action]);return Promise.resolve({...state});}};
 const view=create({computer,onInspect:value=>inspections.push(value),notice:value=>notices.push(value),
  pack:()=>calls.push(['pack']),release:()=>calls.push(['release']),isBusy:()=>busy});
 return {view,state,calls,inspections,notices,nodes,deck,system,sections,tabs,document:globalThis.document,setBusy:value=>busy=value};
}
""" + body
        result = subprocess.run([NODE, '--input-type=module', '-e', script],
                                cwd=PROJECT, capture_output=True, text=True,
                                timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr[-7000:])

    def test_refresh_matches_prior_text_and_callbacks_across_states_without_stable_text_replacements(self):
        self.run_js(r"""
const {readFile}=await import('node:fs/promises');
const source=(await readFile('./qml/components/engine/RelationCloudComputerView.js','utf8')).replace(/\r\n/g,'\n');
// Recreate the preceding two unconditional assignments in RAM, keeping the
// actual production constructor, navigation and phase logic for both sides.
let previous=source.replace('const statusText=',"$('computer-status').textContent=")
 .replace("        if($('computer-status').textContent!==statusText)$('computer-status').textContent=statusText;\n",'')
 .replace('const startText=',"$('computer-start').textContent=")
 .replace("        if($('computer-start').textContent!==startText)$('computer-start').textContent=startText;\n",'');
assert.notEqual(previous,source);assert.ok(!previous.includes('const statusText='));assert.ok(!previous.includes('const startText='));
const prior=(await import('data:text/javascript;base64,'+Buffer.from(previous).toString('base64'))).createComputerView;
const traces=[[],[]],wrap=(create,index)=>options=>create({...options,computer:{...options.computer,
 status(){traces[index].push('status');return options.computer.status();}},
 isBusy(){const result=options.isBusy();traces[index].push(['busy',result]);return result;}});
const fixtures=[fixture({},wrap(prior,0)),fixture({},wrap(createComputerView,1))];
for(const f of fixtures){f.textWrites=[];for(const [id,node] of f.nodes){let text=node.textContent;
 Object.defineProperty(node,'textContent',{get:()=>text,set:value=>{f.textWrites.push(id);text=String(value);}});}}
const snapshot=f=>({nodes:[...f.nodes].map(([id,node])=>({id,text:node.textContent,value:node.value,
 hidden:node.hidden,disabled:node.disabled,inert:node.inert,tabIndex:node.tabIndex,attributes:node.attributes,
 parent:node.parentElement?.id,children:node.children.map(child=>child.id),
 classes:['data-inspection','active','bad','is-advanced'].filter(name=>node.classList.contains(name))})),
 calls:f.calls,inspections:f.inspections,notices:f.notices,focus:f.document.activeElement?.id,status:f.view.status()});
function compare(action){for(let i=0;i<fixtures.length;i++){const f=fixtures[i];globalThis.document=f.document;traces[i].length=0;action(f);}
 assert.deepEqual(snapshot(fixtures[1]),snapshot(fixtures[0]));assert.deepEqual(traces[1],traces[0]);}
let checked=0;
for(const task of ['rotor','neural','language','geometric','matrix'])for(const phase of ['idle','starting','running','pausing','completed','cancelled','error'])
 for(const section of ['work','data','advanced'])for(const mode of [0,1,2,3]){
  compare(f=>{Object.assign(f.state,{task,phase,active:['starting','running','pausing'].includes(phase),cleanupBlocked:mode===3,
   requestedEngine:mode===1?'cpu':mode===2?'gpu':'auto',resolvedEngine:mode===1?'cpu':null,budgetSeconds:mode===0?0:10,
   elapsedMs:mode===2?1234:0,error:phase==='error'?(mode===0?'COMPUTER_ENGINE_UNSUPPORTED':'CUSTOM_FAILURE'):null,
   progress:mode===0?null:mode===1?'gästprogram':mode===2?{läge:'väntar på nya uppgifter',pass:2,ignored:{}}:{läge:'utforskar',pass:4,försökssteg:40}});
   f.setBusy(mode===2);f.view.showSection(section);
   f.document.activeElement=f.nodes.get(mode===1?'computer-budget':mode===2?'computer-engine':'computer-task');
   f.document.activeElement.value='unsaved focused value';f.view.refresh();});
  compare(f=>{f.textWrites.length=0;f.view.refresh();});
  assert.deepEqual(fixtures[1].textWrites,[],'Stable refresh must retain both text nodes');
  assert.deepEqual(fixtures[0].textWrites,['computer-status','computer-start']);checked++;
 }
assert.equal(checked,420);
compare(f=>{f.state.active=false;f.state.cleanupBlocked=false;f.setBusy(false);f.state.phase='completed';f.view.activateLegacyTool('program');});
compare(f=>{f.view.dispose();f.textWrites.length=0;f.state.phase='error';f.view.refresh();});
assert.deepEqual(fixtures[1].textWrites,[]);assert.deepEqual(fixtures[0].textWrites,[]);
""")

    def test_primary_data_moves_original_panels_without_execution_or_identity_loss(self):
        self.run_js("""
const f=fixture({task:'rotor',budgetSeconds:10}),data=f.nodes.get('tool-data'),point=f.nodes.get('tool-point'),storage=f.nodes.get('tool-merkle');
let reads=0;f.nodes.get('payload-text').addEventListener('change',()=>reads++);
assert.deepEqual(f.view.status(),{section:'work',advancedTool:'dynamics',task:'rotor'});
assert.equal(f.nodes.get('tool-dynamics').hidden,false);assert.equal(data.hidden,true);
f.state.active=true;f.state.phase='running';f.state.resolvedEngine='cpu';f.view.refresh();
for(let i=0;i<3;i++){
 f.view.showSection('data');assert.equal(data.parentElement,f.nodes.get('data-main-slot'));
 assert.equal(storage.parentElement,f.nodes.get('storage-main-slot'));assert.equal(point.parentElement,f.nodes.get('point-main-slot'));
 assert.ok(!data.hidden&&!storage.hidden&&!point.hidden&&!f.system.hidden);
 f.nodes.get('payload-text').emit('change');assert.equal(reads,i+1);
 f.view.showSection('work');assert.equal(data.parentElement,f.deck);assert.equal(f.nodes.get('tool-dynamics').hidden,false);
}
assert.deepEqual(f.calls,[]);assert.ok(f.state.active);assert.equal(f.nodes.get('tool-data'),data);
assert.throws(()=>f.view.showSection('missing'),/COMPUTER_SECTION_INVALID/);
""")

    def test_primary_omni_keeps_diagnostic_choices_out_of_normal_work_without_reset(self):
        self.run_js("""
const f=fixture(),material=f.nodes.get('omni-material');material.value='Ny kunskap som ska läggas till';
assert.deepEqual(f.view.status(),{section:'work',advancedTool:'ai',task:'language'});
assert.equal(f.nodes.get('tool-ai').hidden,false);assert.equal(f.nodes.get('tool-dynamics').hidden,true);
for(const id of ['computer-task-field','computer-engine-field','computer-budget-field','computer-release','computer-train'])assert.equal(f.nodes.get(id).hidden,true,id);
assert.equal(f.nodes.get('computer-start').disabled,false);assert.equal(f.nodes.get('omni-add').disabled,false);
assert.ok(f.nodes.get('computer-status').textContent.includes('OMNI'));
f.view.showSection('advanced');
for(const id of ['computer-task-field','computer-engine-field','computer-budget-field','computer-release','computer-train'])assert.equal(f.nodes.get(id).hidden,false,id);
f.view.showSection('data');f.view.showSection('work');
assert.equal(f.state.task,'language');assert.equal(f.state.budgetSeconds,0);assert.equal(f.nodes.get('omni-material'),material);
assert.equal(material.value,'Ny kunskap som ska läggas till');assert.deepEqual(f.calls,[]);
""")

    def test_geometric_owner_uses_same_ai_panel_and_keeps_material_admission_during_run(self):
        self.run_js("""
const f=fixture({task:'geometric'});
assert.deepEqual(f.view.status(),{section:'work',advancedTool:'ai',task:'geometric'});
assert.equal(f.nodes.get('tool-ai').hidden,false);
assert.ok(f.nodes.get('computer-status').textContent.includes('GEOMETRISK DATOR'));
f.state.active=true;f.state.phase='running';f.setBusy(true);f.view.refresh();
assert.equal(f.nodes.get('omni-material').inert,false);
assert.equal(f.nodes.get('computer-start').disabled,true);
f.view.showSection('data');f.view.showSection('work');
assert.equal(f.state.task,'geometric');assert.deepEqual(f.calls,[]);
f.state.phase='pausing';f.view.refresh();assert.equal(f.nodes.get('omni-material').inert,true);
""")

    def test_geometric_data_and_keyboard_follow_the_visible_workspace(self):
        self.run_js("""
const f=fixture({task:'geometric'}),get=id=>f.nodes.get(id),input=get('payload-text');
const press=(tab,key)=>get('section-'+tab).emit('keydown',{key,preventDefault(){}});
assert.ok(get('section-data').hidden&&get('geometric-lab').contains(input));
assert.ok(!get('data-main-details').open&&!get('storage-main-details').open);
get('storage-main-details').open=true;input.value='Osparad text';
press('work','ArrowRight');
assert.equal(f.document.activeElement,get('section-advanced'));
assert.equal(get('tool-data').parentElement,f.deck);
press('advanced','ArrowLeft');
assert.equal(f.document.activeElement,get('section-work'));
assert.ok(get('geometric-lab').contains(input)&&get('storage-main-details').open);
assert.equal(input.value,'Osparad text');
f.state.active=true;f.view.refresh();
assert.ok(input.inert&&get('save').inert&&get('computer-pack').disabled);
f.state.active=false;f.view.refresh();
assert.ok(!input.inert&&!get('save').inert&&!get('computer-pack').disabled);
assert.deepEqual(f.calls,[]);
f.view.configure({task:'rotor'});press('work','ArrowRight');
assert.equal(f.document.activeElement,get('section-data'));
assert.ok(!get('section-data').hidden&&get('data-main-details').open);
assert.ok(get('tool-system-data').contains(input)&&!get('geometric-lab').contains(input));
""")

    def test_knowledge_input_stays_available_to_its_language_owner_and_locks_for_other_work(self):
        self.run_js("""
const f=fixture(),input=f.nodes.get('omni-material'),add=f.nodes.get('omni-add');
input.value='Behåll materialet';f.state.active=true;f.state.phase='running';f.setBusy(true);f.view.refresh();
assert.equal(input.disabled,false);assert.equal(add.disabled,false);assert.equal(f.nodes.get('computer-start').disabled,true);
f.view.showSection('data');f.view.showSection('work');assert.equal(input.value,'Behåll materialet');
f.state.phase='pausing';f.view.refresh();assert.equal(input.inert,true);assert.equal(add.inert,true);
f.state.phase='running';f.state.task='rotor';f.view.refresh();assert.equal(input.inert,true);assert.equal(add.inert,true);
f.state.active=false;f.state.task='language';f.state.cleanupBlocked=true;f.setBusy(false);f.view.refresh();
assert.equal(input.inert,true);assert.equal(add.inert,true);
f.state.cleanupBlocked=false;f.state.phase='completed';f.view.refresh();assert.equal(input.inert,false);assert.equal(add.inert,false);
add.disabled=true;f.view.refresh();assert.equal(add.disabled,true,'unverified startup state stays locked by workbench');
assert.equal(input.value,'Behåll materialet');assert.deepEqual(f.calls,[]);
""")

    def test_explicit_zero_budget_shows_until_pause_but_empty_budget_is_not_zero(self):
        self.run_js("""
const f=fixture({budgetSeconds:10}),budget=f.nodes.get('computer-budget');
for(const value of ['', '   ']){
 budget.value=value;budget.emit('change');assert.equal(f.calls.length,0);assert.equal(f.state.budgetSeconds,10);
}
assert.equal(f.notices.length,2);assert.ok(f.notices.every(x=>x.includes('0 =')));
budget.value='0';budget.emit('change');assert.equal(f.state.budgetSeconds,0);
assert.equal(f.calls.length,1);assert.ok(f.nodes.get('computer-status').textContent.includes('tills paus'));
""")

    def test_waiting_learning_is_labelled_waiting_and_exploration_still_runs(self):
        self.run_js("""
const f=fixture();f.state.task='language';f.state.phase='running';f.state.active=true;
f.state.progress={läge:'väntar på nya uppgifter',pass:2};f.view.refresh();
assert.ok(f.nodes.get('computer-status').textContent.startsWith('VÄNTAR · OMNI'));
assert.equal(f.nodes.get('computer-pause').disabled,false);
f.state.progress={läge:'utforskar',pass:4,försökssteg:40};f.view.refresh();
assert.ok(f.nodes.get('computer-status').textContent.startsWith('I DRIFT · OMNI'));
assert.ok(f.nodes.get('computer-status').textContent.includes('utforskar'));
""")

    def test_active_owner_locks_mutations_while_allowing_primary_navigation(self):
        self.run_js("""
const f=fixture();f.state.active=true;f.state.phase='running';f.state.task='neural';f.state.resolvedEngine='cpu';
f.view.showSection('data');
for(const id of ['computer-task','computer-engine','computer-budget','computer-start','computer-train','computer-pack','computer-release'])assert.equal(f.nodes.get(id).disabled,true,id);
assert.equal(f.nodes.get('computer-pause').disabled,false);assert.equal(f.nodes.get('payload-text').inert,true);assert.equal(f.nodes.get('save').inert,true);
assert.ok(f.sections.every(button=>!button.disabled));
assert.equal(f.view.activateLegacyTool('matrix'),false);assert.equal(f.view.status().section,'data');assert.equal(f.calls.length,0);
assert.equal(f.notices.length,1);assert.ok(f.state.active);
assert.equal(f.view.activateLegacyTool('ai'),true);assert.ok(document.body.classList.contains('is-advanced'));
assert.ok(f.tabs.every(tab=>tab.disabled===(tab.dataset.tool!=='ai')));
f.state.phase='pausing';f.view.refresh();assert.equal(f.nodes.get('computer-pause').disabled,true);
f.state.active=false;f.state.phase='completed';f.view.refresh();
assert.equal(f.nodes.get('computer-start').disabled,false);assert.equal(f.nodes.get('computer-start').textContent,'FORTSÄTT');
f.view.showSection('data');assert.equal(f.nodes.get('payload-text').disabled,false);assert.equal(f.nodes.get('save').disabled,false);
f.setBusy(true);f.view.refresh();assert.equal(f.nodes.get('computer-start').disabled,true);assert.equal(f.nodes.get('save').inert,true);
""")

    def test_data_navigation_releases_view_lock_without_overriding_native_disabled_state(self):
        self.run_js("""
const f=fixture({task:'rotor'});f.nodes.get('save').disabled=true;
f.state.active=true;f.state.phase='running';f.view.showSection('data');
assert.equal(f.nodes.get('payload-text').inert,true);assert.equal(f.nodes.get('save').disabled,true);
f.view.showSection('work');assert.equal(f.nodes.get('payload-text').inert,false);
f.state.active=false;f.state.phase='completed';f.view.refresh();f.view.activateLegacyTool('data');
assert.equal(f.nodes.get('payload-text').disabled,false);assert.equal(f.nodes.get('payload-text').inert,false);
assert.equal(f.nodes.get('save').disabled,true);f.view.showSection('data');assert.equal(f.nodes.get('save').disabled,true);
f.state.cleanupBlocked=true;f.state.phase='error';f.view.refresh();
assert.equal(f.nodes.get('computer-start').disabled,true);assert.equal(f.nodes.get('computer-task').disabled,true);
assert.equal(f.nodes.get('computer-release').disabled,false);assert.equal(f.nodes.get('payload-text').inert,true);
assert.equal(f.view.activateLegacyTool('ai'),false);
""")

    def test_common_controls_route_one_action_and_preserve_requested_configuration(self):
        self.run_js("""
const f=fixture();
f.nodes.get('computer-task').value='neural';f.nodes.get('computer-task').emit('change');
assert.equal(f.state.task,'neural');assert.equal(f.nodes.get('computer-train').hidden,true);
assert.equal(f.nodes.get('tool-ai').hidden,false);
f.nodes.get('computer-engine').value='gpu';f.nodes.get('computer-engine').emit('change');
f.nodes.get('computer-budget').value='7';f.nodes.get('computer-budget').emit('change');
assert.equal(f.state.requestedEngine,'gpu');assert.equal(f.state.budgetSeconds,7);
f.nodes.get('computer-train').emit('click');f.nodes.get('computer-start').emit('click');f.nodes.get('computer-pause').emit('click');
f.nodes.get('computer-pack').emit('click');f.nodes.get('computer-release').emit('click');
assert.deepEqual(f.calls.slice(3),[['perform','train'],['start'],['pause'],['pack'],['release']]);
f.state.active=true;f.nodes.get('computer-task').value='matrix';f.nodes.get('computer-task').emit('change');
assert.equal(f.state.task,'neural');assert.equal(f.nodes.get('computer-task').value,'neural');assert.deepEqual(f.notices,['COMPUTER_BUSY']);
f.state.error='COMPUTER_ENGINE_UNSUPPORTED';f.state.phase='error';f.view.refresh();
assert.ok(f.nodes.get('computer-status').textContent.includes('Välj Auto eller CPU'));assert.equal(f.state.error,'COMPUTER_ENGINE_UNSUPPORTED');assert.ok(f.nodes.get('computer-status').classList.contains('bad'));
""")

    def test_keyboard_primary_tabs_and_legacy_navigation_keep_accessible_selection(self):
        self.run_js("""
const f=fixture();let prevented=0;
f.nodes.get('section-work').emit('keydown',{key:'ArrowRight',preventDefault(){prevented++;}});
assert.equal(f.view.status().section,'data');assert.equal(document.activeElement,f.nodes.get('section-data'));
assert.deepEqual(f.sections.map(e=>e.getAttribute('aria-selected')),['false','true','false']);
assert.deepEqual(f.sections.map(e=>e.tabIndex),[-1,0,-1]);
f.nodes.get('section-data').emit('keydown',{key:'End',preventDefault(){prevented++;}});
assert.equal(f.view.status().section,'advanced');assert.ok(document.body.classList.contains('is-advanced'));
assert.equal(f.view.activateLegacyTool('merkle'),true);assert.equal(f.nodes.get('tool-merkle').hidden,false);
assert.equal(f.nodes.get('tool-merkle').parentElement,f.deck);assert.equal(f.view.status().advancedTool,'merkle');
assert.deepEqual(f.tabs.filter(t=>t.getAttribute('aria-selected')==='true').map(t=>t.dataset.tool),['merkle']);
assert.equal(f.tabs.find(t=>t.dataset.tool==='merkle').getAttribute('tabindex'),'0');
f.nodes.get('section-advanced').emit('keydown',{key:'Home',preventDefault(){prevented++;}});
assert.equal(f.view.status().section,'work');assert.equal(prevented,3);assert.equal(f.calls.length,0);
assert.throws(()=>f.view.activateLegacyTool('missing'),/COMPUTER_TOOL_INVALID/);
""")


if __name__ == '__main__':
    unittest.main()
