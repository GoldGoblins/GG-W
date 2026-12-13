"""Actual language geometry and activation markers, without a browser/GPU.

Reuses the existing small Three.js fixture; installed Node loads production
modules in RAM. No profiles, model files or captures are retained.
"""
import unittest
from tests import test_game_engine_cloud_neural_view as neural_fixture
NODE = neural_fixture.NODE


@unittest.skipUnless(NODE, 'Installed Node required')
class RelationCloudLanguageViewTests(unittest.TestCase):
    def run_js(self, body):
        return neural_fixture.RelationCloudNeuralViewTests.run_js(self, """
import * as LV from './qml/components/engine/RelationCloudLanguageView.js';
import * as L from './qml/components/engine/RelationCloudLanguage.js';
import * as S from './qml/components/engine/RelationCloudLanguageScene.js';
function languageFixture(options={}){
 const group={children:[],add(x){this.children.push(x);},remove(x){this.children.splice(this.children.indexOf(x),1);}};
 let palette={dim:'#555555',accent:'#87afd7',warning:'#d7d787',positive:'#87af87',negative:'#d78787'};
 const chosen=[];const view=LV.createLanguageView({THREE,group,theme:()=>palette,onSelection:x=>chosen.push(x),...options});
 return {view,group,chosen,palette:x=>{palette=x;}};
}
""" + body)

    def test_literal_coordinate_inverse_and_reference_tampering(self):
        self.run_js("""
const p=Float32Array.from([.4,-.8,.2,-.5,.1,.7,0,0,0]);
const markers=Float32Array.from([.4,-.8,.2,-.5,.22,.7,0,.24,0]);
near(LV.observeLanguageState(p,markers),[-1,0,1],1e-6);
const values=Float32Array.from([-1,0,1]),written=LV.encodeLanguageState(p,values);
near(written,markers,1e-7);assert.throws(()=>LV.encodeLanguageState(p,values,p),/ALIAS/);
const changed=markers.slice();changed[0]+=.01;assert.throws(()=>LV.observeLanguageState(p,changed),/REFERENCE_MISMATCH/);
const bad=values.slice();bad[0]=1.01;assert.throws(()=>LV.encodeLanguageState(p,bad),/ACTIVATIONS/);
""")

    def test_network_snapshot_uses_real_nodes_and_observed_activation_markers(self):
        self.run_js("""
const m=L.createModel(['�','a','b',' '],{hidden:16,context:2}),s=L.snapshot(m,'ab'),f=languageFixture();
f.view.setVisible(true);const observed=f.view.present(m,s);
assert.deepEqual(Array.from(observed.positions),Array.from(m.positions));near(observed.activations,s.activations,1e-5);
assert.equal(f.view.status().hidden,16);assert.ok(f.view.status().edgeCount>0);assert.ok(f.view.status().edgeCount<=64);
assert.equal(f.group.children.length,6);assert.ok(f.group.children.every(x=>x.visible));
const before=f.view.status().renderBytes,arrays=f.group.children.map(x=>x.geometry.attributes.position.array);
for(let i=0;i<60;i++)f.view.present(m,L.snapshot(m,i%2?'aa':'bb'));
f.group.children.forEach((x,i)=>assert.equal(x.geometry.attributes.position.array,arrays[i]));
assert.equal(f.view.status().renderBytes,before);
const expected=L.snapshot(m,'aa');near(f.view.observe().activations,expected.activations,1e-5);
f.view.select(3);assert.equal(f.chosen.at(-1).index,3);assert.equal(f.view.status().selected,3);
f.palette({dim:'#777777',accent:'#0000ff',warning:'#ffff00',positive:'#00ff00',negative:'#ff0000'});f.view.retheme();
near(f.view.observe().activations,expected.activations,1e-5);
f.view.setVisible(false);assert.ok(f.group.children.every(x=>!x.visible));
f.view.dispose();assert.equal(f.group.children.length,0);assert.equal(f.view.renderBytes(),0);assert.equal(f.view.observe(),null);
""")

    def test_shared_nodes_follow_actual_canonical_world_and_decode_rotating_markers(self):
        self.run_js("""
const geometry=G.createGeometry(createModel({clouds:9,pointsPerCloud:32,layout:'central',distribution:'volume'}),{normalize:true});
const scene=S.captureScene(geometry,.2),m=S.installModelGeometry(L.createModel(['�','a','b',' '],{hidden:16,context:2}),scene),sample=L.snapshot(m,'ab');
let time=.2,world=G.observeGeometry(geometry,time);world.time=time;
const f=languageFixture({sharedSnapshot:()=>world});f.view.setVisible(true);f.view.present(m,sample);
const ids=S.captureOperands(scene,m).hiddenIds,check=()=>{const observed=f.view.observe();near(observed.activations,sample.activations,1e-4);
 assert.deepEqual(observed.positions,m.positions);assert.deepEqual(observed.pointIds,ids);
 for(let i=0;i<16;i++)assert.deepEqual(Array.from(observed.worldPositions.subarray(i*3,i*3+3)),Array.from(world.positions.subarray(ids[i]*3,ids[i]*3+3)));
};check();assert.equal(f.view.status().shared,true);assert.equal(f.group.children[0].visible,false);
const before=f.view.renderBytes(),arrays=f.group.children.map(o=>o.geometry.attributes.position.array);
for(let frame=1;frame<=60;frame++){time=.2+frame/60;world=G.observeGeometry(geometry,time);world.time=time;assert.equal(f.view.updateShared(),true);check();}
assert.equal(f.view.status().captureTime,.2);assert.equal(f.view.status().currentTime,1.2);assert.equal(f.view.renderBytes(),before);
f.group.children.forEach((o,i)=>assert.equal(o.geometry.attributes.position.array,arrays[i]));
const selected=f.view.select(7);assert.equal(selected.pointId,ids[7]);assert.equal(f.chosen.at(-1).pointId,ids[7]);
const marker=f.view.mesh().geometry.attributes.position.array;marker[0]+=.01;assert.throws(()=>f.view.observe(),/REFERENCE|READOUT/);
f.view.updateShared();check();f.view.dispose();
""")

    def test_invalid_candidate_does_not_replace_visible_geometry(self):
        self.run_js("""
const m=L.createModel(['�','a','b'],{hidden:8,context:2}),s=L.snapshot(m,'ab'),f=languageFixture();f.view.present(m,s);
const before=Array.from(f.view.observe().positions),states=Array.from(f.view.observe().activations);
const bad={...s,activations:s.activations.slice()};bad.activations[1]=5;
assert.throws(()=>f.view.present(m,bad),/ACTIVATIONS/);assert.deepEqual(Array.from(f.view.observe().positions),before);
assert.deepEqual(Array.from(f.view.observe().activations),states);
const changed={...s,positions:s.positions.slice()};changed.positions[0]+=.1;
assert.throws(()=>f.view.present(m,changed),/POSITION_MISMATCH/);
assert.deepEqual(Array.from(f.view.observe().positions),before);
""")

    def test_larger_language_shape_observes_every_neuron_and_rejects_above_limit(self):
        self.run_js("""
const f=languageFixture(),m=L.createModel(['�','a','b'],{hidden:1024,context:2}),s=L.snapshot(m,'ab');
f.view.present(m,s);assert.equal(f.view.status().hidden,1024);assert.equal(f.view.observe().positions.length,3072);
near(f.view.observe().activations,s.activations,1e-5);assert.ok(f.view.status().edgeCount<=64);
assert.throws(()=>f.view.present({...m,hidden:1025},s),/SHAPE/);
assert.equal(f.view.status().hidden,1024);f.view.dispose();
""")

    def test_growth_releases_old_meshes_and_has_finite_separate_memory_counts(self):
        self.run_js("""
const f=languageFixture(),m=L.createModel(['�','a','b'],{hidden:4,context:2});f.view.present(m,L.snapshot(m,'aa'));
const old=[...f.group.children],larger=L.expandModel(m,12);f.view.present(larger,L.snapshot(larger,'ab'));
assert.equal(f.view.status().hidden,16);assert.equal(f.group.children.length,6);
assert.ok(old.every(x=>x.geometry.disposed&&x.material.disposed));
assert.ok(f.view.status().renderBytes>0);assert.equal(f.view.status().observerBytes,16*4+64);
near(f.view.observe().activations,L.snapshot(larger,'ab').activations,1e-5);
""")


if __name__ == '__main__':
    unittest.main()
