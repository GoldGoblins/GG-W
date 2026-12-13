"""Coordinate-only neural readback, moving carriers and bounded render buffers.

Installed Node runs the production modules in RAM. Literal rigid transforms
and a minimal Three.js fixture inspect actual mesh arrays without a renderer.
No captures, model dumps, scratch files or extra runtime are retained.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import unittest

PROJECT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node')


@unittest.skipUnless(NODE, 'Installed Node required for actual neural geometry checks')
class RelationCloudNeuralViewTests(unittest.TestCase):
    def run_js(self, body):
        script = """
import assert from 'node:assert/strict';
import * as V from './qml/components/engine/RelationCloudNeuralView.js';
import * as N from './qml/components/engine/RelationCloudNeural.js';
import * as G from './qml/components/engine/RelationCloudGeometry.js';
import {createModel} from './qml/components/engine/RelationCloudMath.js';
const near=(actual,expected,tolerance=3e-6)=>{
 assert.equal(actual.length,expected.length);
 for(let i=0;i<actual.length;i++)assert.ok(Math.abs(actual[i]-expected[i])<=tolerance,
  `coordinate ${i}: ${actual[i]} versus ${expected[i]}`);
};
function literalCarrier(){return {clouds:1,pointsPerCloud:1,time:0,
 positions:Float32Array.from([1,0,0]),pose:{centers:new Float32Array(3),
 frames:Float32Array.from([1,0,0,0,1,0,0,0,1])}};}
function carrierState(clouds=9,pointsPerCloud=32){
 return G.createGeometry(createModel({clouds,pointsPerCloud,layout:'central',distribution:'volume'}),{normalize:true});
}
function learnedModel(neurons=64){
 const model=N.createModel(neurons),trained=N.referenceNeural(N.createRequest(model,
  {operation:'train',patterns:N.defaultPatterns(neurons)}));
 return {schema:N.MODEL_SCHEMA,neurons,factorCount:trained.factorCount,
  factors:trained.factors,states:Uint8Array.from({length:neurons},(_,i)=>(i%3)*90)};
}
function observedOnly(snapshot){
 const clean={count:snapshot.count,positions:snapshot.positions,references:snapshot.references};
 for(const name of ['model','states','factors','layout','codes','expected','angle','pose','carrier'])
  Object.defineProperty(clean,name,{get(){throw Error('Hidden state read: '+name);}});
 return clean;
}
class Color{
 constructor(value='#ffffff'){this.set(value);}
 set(value='#ffffff'){
  const hex=parseInt(value.replace('#',''),16);this.r=((hex>>16)&255)/255;
  this.g=((hex>>8)&255)/255;this.b=(hex&255)/255;return this;
 }
 toArray(array,at=0){array[at]=this.r;array[at+1]=this.g;array[at+2]=this.b;return array;}
}
class Attribute{
 constructor(array,itemSize){this.array=array;this.itemSize=itemSize;this.count=array.length/itemSize;}
 setUsage(value){this.usage=value;return this;}
}
class Geometry{
 constructor(){this.attributes={};this.drawRange={start:0,count:Infinity};this.disposed=false;}
 setAttribute(name,value){this.attributes[name]=value;return this;}
 setDrawRange(start,count){this.drawRange={start,count};return this;}
 dispose(){this.disposed=true;}
}
class Material{
 constructor(options){Object.assign(this,options);this.color=new Color(options.color);this.disposed=false;}
 dispose(){this.disposed=true;}
}
class Object3D{
 constructor(geometry,material){this.geometry=geometry;this.material=material;this.visible=true;}
}
const THREE={Color,BufferAttribute:Attribute,BufferGeometry:Geometry,Points:Object3D,
 LineSegments:Object3D,PointsMaterial:Material,LineBasicMaterial:Material,DynamicDrawUsage:1};
function fixture(source=carrierState()){
 const group={children:[],add(mesh){this.children.push(mesh);},remove(mesh){
  const i=this.children.indexOf(mesh);if(i>=0)this.children.splice(i,1);
 }};
 let palette={clouds:['#87afd7','#af87d7','#d78787','#87af87','#d7af87'],
  accent:'#87afd7',warning:'#ffff00',positive:'#00ff00',negative:'#ff0000'};
 const selections=[];
 const view=V.createNeuralView({THREE,group,geometry:()=>source,theme:()=>palette,
  onSelection:value=>selections.push(value)});
 return {view,group,selections,replaceSource(value){source=value;},palette(value){palette=value;}};
}
""" + body
        result = subprocess.run([NODE, '--input-type=module', '-e', script],
                                cwd=PROJECT, capture_output=True, text=True,
                                timeout=45, check=False)
        self.assertEqual(result.returncode, 0, result.stderr[-7000:])
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_literal_world_positions_and_rigid_rotation_have_independent_oracle(self):
        self.run_js("""
const carrier=literalCarrier(),layout=V.createNeuralLayout(3,1),codes=Uint8Array.from([0,90,180]);
const snapshot=V.projectNeuralGeometry(carrier,codes,layout);
for(let i=0;i<3;i++){
 const angle=codes[i]*Math.PI/180,r=layout.radii[i],h=layout.heights[i];
 const expected=[r*(Math.cos(angle)*layout.cos[i]-Math.sin(angle)*layout.sin[i]),
  r*(Math.cos(angle)*layout.sin[i]+Math.sin(angle)*layout.cos[i]),h];
 near(snapshot.positions.subarray(i*3,i*3+3),expected);
}
assert.deepEqual(N.readDirections(V.observeNeuralGeometry(observedOnly(snapshot))),codes);
const rotated={clouds:1,pointsPerCloud:1,time:17,
 positions:Float32Array.from([10,-4,2]),pose:{centers:Float32Array.from([10,-5,2]),
 frames:Float32Array.from([0,1,0,-1,0,0,0,0,1])}};
const next=V.projectNeuralGeometry(rotated,codes,layout);
for(let i=0;i<3;i++){
 const at=i*3;near(next.positions.subarray(at,at+3),
  [10-snapshot.positions[at+1],-5+snapshot.positions[at],2+snapshot.positions[at+2]]);
}
assert.deepEqual(N.readDirections(V.observeNeuralGeometry(observedOnly(next))),codes);
assert.equal(next.time,17);assert.deepEqual(carrier.positions,Float32Array.from([1,0,0]));
""")

    def test_shared_installation_publishes_only_explicit_commits_and_reads_edited_points(self):
        self.run_js("""
const source=carrierState(9,32);source.pointSpin.fill(0);source.cloudSpin.fill(0);source.cloudOrbit.fill(0);
const group={children:[],add(x){this.children.push(x);},remove(x){this.children.splice(this.children.indexOf(x),1);}},writes=[];
const sharedSnapshot=()=>G.observeGeometry(source,0);
function publishShared(value){
 const canonical=sharedSnapshot(),updates=[];for(let i=0;i<value.pointIds.length;i++){
  const id=value.pointIds[i],c=Math.floor(id/32),f=c*9,b=c*3,p=i*3,local=[];
  for(let axis=0;axis<3;axis++)local[axis]=[0,1,2].reduce((sum,a)=>sum+canonical.pose.frames[f+axis*3+a]*(value.positions[p+a]-canonical.pose.centers[b+a]),0);
  assert.ok(Math.hypot(...local)<=1+2e-7);updates.push([id,local]);
 }for(const [id,p] of updates){source.localPositions.set(p,id*3);source.pointSpin.fill(0,id*3,id*3+3);}writes.push(value.role);
}
const view=V.createNeuralView({THREE,group,geometry:()=>source,theme:()=>({clouds:['#aaaaaa'],warning:'#ffff00',positive:'#00ff00',negative:'#ff0000'}),sharedSnapshot,publishShared});
const model=learnedModel(64),before=JSON.stringify(source);view.setVisible(true);const initial=view.present(model);
assert.equal(initial.shared,true);assert.equal(writes.length,0);assert.equal(JSON.stringify(source),before);
const first=view.worldState();first.pointIds.forEach((id,i)=>assert.equal(id,(i%9)*32+Math.floor(i/9)));
view.present(model,{sharedCommit:true});assert.deepEqual(writes,['neural']);assert.deepEqual(view.readCodes(),model.states);
const state=view.worldState(),canonical=sharedSnapshot();state.pointIds.forEach((id,i)=>near(state.positions.subarray(i*3,i*3+3),canonical.positions.subarray(id*3,id*3+3),1e-6));
const id=state.pointIds[0],local=source.localPositions.subarray(id*3,id*3+3),radius=Math.hypot(local[0],local[1]);source.localPositions.set([0,radius,local[2]],id*3);
view.updateShared();assert.equal(view.readCodes()[0],90);assert.equal(view.select(0).pointId,id);
const mesh=view.mesh(),array=mesh.geometry.attributes.position.array;view.setLayer(0);view.retheme();view.setVisible(false);view.setVisible(true);for(let i=0;i<20;i++)view.updateShared();
assert.equal(view.mesh(),mesh);assert.equal(mesh.geometry.attributes.position.array,array);assert.equal(writes.length,1);
const saved=JSON.stringify(source),shown=view.worldState();assert.throws(()=>view.present(learnedModel(512),{sharedCommit:true}),/CAPACITY/);
assert.equal(JSON.stringify(source),saved);assert.deepEqual(view.worldState(),shown);assert.equal(writes.length,1);
""")

    def test_shared_frame_can_hide_an_oversized_retained_mesh_until_explicit_rebuild(self):
        self.run_js("""
let source=carrierState(9,256);source.pointSpin.fill(0);source.cloudSpin.fill(0);source.cloudOrbit.fill(0);
const group={children:[],add(x){this.children.push(x);},remove(x){this.children.splice(this.children.indexOf(x),1);}},view=V.createNeuralView({THREE,group,geometry:()=>source,
 theme:()=>({clouds:['#aaaaaa'],warning:'#ffff00',positive:'#00ff00',negative:'#ff0000'}),sharedSnapshot:()=>G.observeGeometry(source,0),publishShared:()=>{}});
view.setVisible(true);view.present(learnedModel(2048));source=carrierState(9,32);
assert.equal(view.setVisible(true),false);assert.equal(view.updateShared(),null);assert.ok(group.children.every(x=>!x.visible));
assert.throws(()=>view.readCodes(),/CAPACITY/);assert.throws(()=>view.present(learnedModel(2048)),/CAPACITY/);
view.present(learnedModel(64));assert.equal(view.setVisible(true),true);assert.ok(group.children.every(x=>x.visible));
""")

    def test_reader_uses_only_world_positions_and_reference_markers(self):
        self.run_js("""
const literal={count:3,positions:Float32Array.from([3,-3,4,2,-2,4,1,-3,4]),
 references:Float32Array.from([2,-3,4,3,-3,4,2,-2,4,2,-3,4,3,-3,4,2,-2,4,
  2,-3,4,3,-3,4,2,-2,4])};
near(V.observeNeuralGeometry(observedOnly(literal)),[1,0,0,0,1,0,-1,0,0]);
assert.deepEqual(N.readDirections(V.observeNeuralGeometry(observedOnly(literal))),Uint8Array.from([0,90,180]));
literal.positions.set([2,-2,4],0);
assert.deepEqual(N.readDirections(V.observeNeuralGeometry(observedOnly(literal))),Uint8Array.from([90,90,180]));
literal.positions[2]+=.1;
assert.throws(()=>N.readDirections(V.observeNeuralGeometry(observedOnly(literal))),/NEURAL_GEOMETRY_INVALID/);
// Reframing every measured point by the same translation preserves the result.
literal.positions[2]=4;
for(const a of [literal.positions,literal.references])for(let i=0;i<a.length;i+=3){a[i]+=7;a[i+1]-=11;a[i+2]+=.5;}
near(V.observeNeuralGeometry(observedOnly(literal)),[0,1,0,0,1,0,-1,0,0]);
""")

    def test_all_2048_ternary_states_roundtrip_after_actual_carrier_motion(self):
        result = self.run_js("""
const source=carrierState(),before=JSON.stringify(source),layout=V.createNeuralLayout(2048,source.clouds);
const codes=Uint8Array.from({length:2048},(_,i)=>(i%3)*90);let first,checks=0,snapshot,carrier;
for(const time of [0,.7,17,100,3599]){
 carrier=G.observeGeometry(source,time,carrier);snapshot=V.projectNeuralGeometry(carrier,codes,layout,snapshot);
 assert.deepEqual(N.readDirections(V.observeNeuralGeometry(observedOnly(snapshot))),codes);checks+=codes.length;
 if(!first)first=new Float32Array(snapshot.positions);else assert.notDeepEqual(snapshot.positions,first);
}
assert.equal(JSON.stringify(source),before);
console.log(JSON.stringify({checks,visiblePoints:snapshot.count}));
""")
        self.assertEqual(result, {'checks': 10240, 'visiblePoints': 2048})

    def test_volume_slots_stay_unique_when_carrier_has_only_32_points(self):
        self.run_js("""
const source=carrierState(1,32),layout=V.createNeuralLayout(2048,1),codes=new Uint8Array(2048);
const carrier=G.observeGeometry(source,1.3),snapshot=V.projectNeuralGeometry(carrier,codes,layout);
const world=new Set(),radii=new Set();
for(let i=0;i<2048;i++){
 const at=i*3;world.add(Array.from(snapshot.positions.subarray(at,at+3)).join(','));
 const radius=Math.hypot(layout.radii[i],layout.heights[i]);radii.add(radius);
 assert.ok(radius>.3&&radius<.981);
 const c=carrier.pose.centers;
 assert.ok(Math.abs(Math.hypot(snapshot.positions[at]-c[0],snapshot.positions[at+1]-c[1],snapshot.positions[at+2]-c[2])-radius)<3e-6);
}
assert.equal(world.size,2048);assert.equal(radii.size,2048);
assert.deepEqual(N.readDirections(V.observeNeuralGeometry(observedOnly(snapshot))),codes);
// Zero source displacement and source directions parallel to the cloud normal
// use other carrier axes; they do not borrow a neural answer.
for(const point of [[0,0,0],[0,0,1]]){
 const literal=literalCarrier();literal.positions.set(point);
 const next=V.projectNeuralGeometry(literal,Uint8Array.from([0,90,180]),V.createNeuralLayout(3,1));
 assert.deepEqual(N.readDirections(V.observeNeuralGeometry(observedOnly(next))),Uint8Array.from([0,90,180]));
}
""")

    def test_one_visible_layer_bounded_actual_edges_and_model_isolation(self):
        self.run_js("""
const {view,group,selections}=fixture(),model=learnedModel(),before=JSON.stringify(model);
const publication=view.present(model);assert.deepEqual(N.readDirections(publication.directions),model.states);
assert.equal(group.children.length,3);assert.ok(group.children.every(mesh=>!mesh.visible));view.setVisible(true);
const mesh=view.mesh(),points=mesh.geometry.attributes.position.array;
assert.equal(mesh.geometry.attributes.position.count,model.neurons);
assert.equal(view.status().modelAngleCount,model.neurons*(model.factorCount+1));
assert.ok(group.children.every(child=>child.visible));view.select(1);
assert.equal(selections.length,1);assert.equal(selections[0].angle,model.states[1]);
const edges=group.children[1],edgePositions=edges.geometry.attributes.position.array;
const edgeCount=view.status().edgeCount;assert.ok(edgeCount>0&&edgeCount<=64);
assert.equal(edges.geometry.drawRange.count,edgeCount*2);
let nonlocal=false;
for(let e=0;e<edgeCount;e++){
 near(edgePositions.subarray(e*6,e*6+3),points.subarray(3,6));let target=-1;
 for(let j=0;j<model.neurons;j++)if([0,1,2].every(a=>edgePositions[e*6+3+a]===points[j*3+a])){target=j;break;}
 assert.ok(target>=0&&target!==1);const weight=N.weightAt(model,1,target);assert.notEqual(weight,0);
 const colors=edges.geometry.attributes.color.array;
 near(colors.subarray(e*6,e*6+3),weight>0?[0,1,0]:[1,0,0]);
 if(target%9!==1%9)nonlocal=true;
}
assert.ok(nonlocal,'Actual learned connections cross the carrier cloud groups');
view.setLayer(0,1);assert.equal(view.status().edgeCount,0);assert.equal(view.status().pointCount,64);
assert.deepEqual(N.readDirections(view.observe()),model.factors.subarray(0,64));assert.equal(view.mesh(),mesh);
view.setLayer(-1,2);assert.deepEqual(N.readDirections(view.observe()),model.states);
assert.equal(JSON.stringify(model),before);
// Caller changes cannot silently change the retained presented model.
model.states.fill(90);model.factors.fill(90);view.update(3);
assert.notDeepEqual(N.readDirections(view.observe()),model.states);
""")

    def test_60_updates_reuse_render_arrays_and_report_all_retained_typed_bytes(self):
        self.run_js("""
const {view,group}=fixture(),model=learnedModel(2048);view.present(model);view.setVisible(true);
const meshes=group.children.slice(),arrays=meshes.flatMap(mesh=>Object.values(mesh.geometry.attributes).map(a=>a.array));
const status=view.status();assert.equal(status.renderBytes,24*2048+3120);
assert.equal(status.observerBytes,124*2048+256);assert.equal(status.scratchBytes,48*2048);
assert.equal(status.modelBytes,2048*4);assert.equal(status.carrierBytes,12*9*32+84*9);
const first=new Float32Array(view.mesh().geometry.attributes.position.array),directions=view.observe();
for(let frame=1;frame<=60;frame++){
 view.update(frame/60);
 assert.deepEqual(group.children,meshes);
 const next=meshes.flatMap(mesh=>Object.values(mesh.geometry.attributes).map(a=>a.array));
 assert.ok(next.every((array,i)=>array===arrays[i]));
 assert.equal(view.observe(),directions);assert.deepEqual(N.readDirections(directions),model.states);
 assert.equal(view.status().observerBytes,status.observerBytes);assert.equal(view.renderBytes(),status.renderBytes);
}
assert.notDeepEqual(view.mesh().geometry.attributes.position.array,first);
view.present(model,{time:2});assert.equal(view.mesh(),meshes[0]);assert.equal(view.mesh().geometry.attributes.position.array,arrays[0]);
""")

    def test_sparse_2048_and_32_neuron_models_show_truthful_nonzero_connections(self):
        self.run_js("""
for(const neurons of [32,2048]){
 const f=fixture(),model=learnedModel(neurons);f.view.present(N.createModel(neurons));
 assert.equal(f.view.status().selected,0);
 f.view.present(model);assert.equal(f.view.status().selected,1,'First training selects a learned factor slot');
 f.view.select(1);const status=f.view.status(),edges=f.group.children[1],points=f.view.mesh().geometry.attributes.position.array;
 assert.ok(status.edgeCount>0&&status.edgeCount<=64,status.edgeCount);
 const targets=new Set(),clouds=new Set();
 for(let e=0;e<status.edgeCount;e++){
  const coordinates=edges.geometry.attributes.position.array;let target=-1;
  for(let j=0;j<neurons;j++)if([0,1,2].every(a=>coordinates[e*6+3+a]===points[j*3+a])){target=j;break;}
  assert.ok(target>=0&&target!==1);assert.ok(!targets.has(target));targets.add(target);clouds.add(target%9);
  const weight=N.weightAt(model,1,target);assert.notEqual(weight,0);
  near(coordinates.subarray(e*6,e*6+3),points.subarray(3,6));
  near(edges.geometry.attributes.color.array.subarray(e*6,e*6+3),weight>0?[0,1,0]:[1,0,0]);
 }
 assert.ok(clouds.size>=8,'Selected real connections are distributed across the carrier clouds');
 // After the first training, an explicit user's selection of a zero-factor
 // neuron must survive presentation, layer changes and later model updates.
 f.view.select(4);assert.equal(f.view.status().edgeCount,0);f.view.present(model);
 assert.equal(f.view.status().selected,4);f.view.setLayer(0);f.view.setLayer(-1);
 assert.equal(f.view.status().selected,4);f.view.dispose();
 const allZero={schema:N.MODEL_SCHEMA,neurons,factorCount:1,factors:new Uint8Array(neurons).fill(90),states:new Uint8Array(neurons).fill(90)};
 f.view.present(allZero);assert.equal(f.view.status().selected,0);assert.equal(f.view.status().edgeCount,0);
}
""")

    def test_geometry_source_replacement_and_neuron_resize_keep_selection_valid(self):
        self.run_js("""
const f=fixture(),model=learnedModel();f.view.present(model);f.view.select(63);
const mesh=f.view.mesh(),points=mesh.geometry.attributes.position.array;
for(const [clouds,count] of [[4,16],[4,32],[9,32],[1,8]]){
 const source=carrierState(clouds,count),before=JSON.stringify(source);f.replaceSource(source);f.view.update(4);
 assert.equal(f.view.mesh(),mesh);assert.equal(f.view.mesh().geometry.attributes.position.array,points);
 assert.deepEqual(N.readDirections(f.view.observe()),model.states);assert.equal(JSON.stringify(source),before);
 assert.equal(f.view.pose().centers.length,clouds*3);
}
f.view.present(learnedModel(16),{time:5});assert.equal(f.view.status().selected,15);
assert.equal(f.view.status().pointCount,16);assert.equal(f.group.children.length,3);
assert.ok(mesh.geometry.disposed&&mesh.material.disposed);
assert.deepEqual(N.readDirections(f.view.observe()),learnedModel(16).states);
""")

    def test_retheme_visibility_and_disposal_do_not_change_the_computation(self):
        self.run_js("""
const f=fixture(),model=learnedModel();f.view.present(model);f.view.setVisible(true);f.view.select(1);
const mesh=f.view.mesh(),points=new Float32Array(mesh.geometry.attributes.position.array),state=f.view.observe().slice();
const colors=mesh.geometry.attributes.color.array.slice();f.palette({clouds:['#0000ff'],warning:'#ff00ff',positive:'#ffff00',negative:'#00ffff'});
f.view.retheme();assert.deepEqual(mesh.geometry.attributes.position.array,points);
assert.deepEqual(f.view.observe(),state);assert.notDeepEqual(mesh.geometry.attributes.color.array,colors);
near([f.group.children[2].material.color.r,f.group.children[2].material.color.g,f.group.children[2].material.color.b],[1,0,1]);
f.view.setVisible(false);f.view.update(1);assert.ok(f.group.children.every(mesh=>!mesh.visible));
const meshes=f.group.children.slice();f.view.dispose();assert.equal(f.group.children.length,0);
assert.ok(meshes.every(mesh=>mesh.geometry.disposed&&mesh.material.disposed));
assert.equal(f.view.status().pointCount,0);assert.equal(f.view.renderBytes(),0);assert.equal(f.view.observe(),null);
assert.equal(f.view.update(2),null);f.view.dispose();f.view.present(model,{time:3});assert.equal(f.group.children.length,3);
""")

    def test_invalid_publication_keeps_previous_mesh_and_reader_rejects_bad_frames(self):
        self.run_js("""
const f=fixture(),model=learnedModel();f.view.present(model);const mesh=f.view.mesh(),before=mesh.geometry.attributes.position.array.slice();
for(const candidate of [{...model,states:new Uint8Array(63)},{...model,factorCount:4},
 {...model,states:Uint8Array.from({length:64},()=>1)}])assert.throws(()=>f.view.present(candidate));
assert.throws(()=>f.view.setLayer(4),/NEURAL_VIEW_LAYER_INVALID/);
assert.throws(()=>f.view.select(64),/NEURAL_VIEW_SELECTION_INVALID/);
assert.equal(f.view.mesh(),mesh);assert.deepEqual(mesh.geometry.attributes.position.array,before);
const valid={count:1,positions:Float32Array.from([1,0,0]),references:Float32Array.from([0,0,0,1,0,0,0,1,0])};
for(const change of [{positions:[1,0,0]},{positions:new Float32Array(6)},
 {references:new Float64Array(9)},{references:new Float32Array(6)},{count:2}])
 assert.throws(()=>V.observeNeuralGeometry({...valid,...change}));
for(const refs of [[0,0,0,0,0,0,0,1,0],[0,0,0,1,0,0,2,0,0],[0,0,0,NaN,0,0,0,1,0]])
 assert.throws(()=>V.observeNeuralGeometry({...valid,references:Float32Array.from(refs)}));
assert.throws(()=>V.observeNeuralGeometry(valid,valid.positions),/NEURAL_VIEW_ALIAS_INVALID/);
assert.throws(()=>V.projectNeuralGeometry(literalCarrier(),Uint8Array.from([1]),V.createNeuralLayout(1,1)),/NEURAL_VIEW_CODES_INVALID/);
const bad=carrierState();bad.localPositions[0]=NaN;f.replaceSource(bad);
assert.throws(()=>f.view.update(1));assert.deepEqual(mesh.geometry.attributes.position.array,before);
""")


if __name__ == '__main__':
    unittest.main()
