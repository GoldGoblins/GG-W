"""Opt-in WebGL2 integration check using the production Logiklabb light pass."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
# Use a child process so no Qt application or GPU context escapes into the suite.
# Compare the linear buffer AND the presentation, so bloom alone cannot pass.
PROBE = r"""
(async()=>{
const T=await import('./../../knowledge-cell/vendor/three.module.js');
const {lightPass}=await import('./RelationCloudLightPass.js');
const w=320,h=180,canvas=new OffscreenCanvas(w,h);
const renderer=new T.WebGLRenderer({canvas,antialias:false});renderer.outputColorSpace=T.LinearSRGBColorSpace;
const gl=renderer.getContext();const camera=new T.PerspectiveCamera(54,w/h,.025,9200),scene=new T.Scene();
renderer.debug.onShaderError=(gl,p,v,f)=>{throw Error(gl.getShaderInfoLog(f))};
const pass=lightPass(w,h,0,T.HalfFloatType);
scene.userData.optics={air:0};
function panel(x,z,span,angle,col){
 const m=new T.Mesh(new T.PlaneGeometry(span,3),new T.MeshBasicMaterial({side:T.DoubleSide}));
 m.material.color.setRGB(...col);
 m.position.set(x,0,z);m.rotation.y=angle;scene.add(m);return m;
}
panel(0,-2,5,0,[.13,.13,.13]);
const wall=panel(-.64,-1.15,1.7,Math.PI*.5,[1,.01,.01]);
let bounce;
const set=renderer.setRenderTarget.bind(renderer);
renderer.setRenderTarget=t=>{set(t);if(t?.width===w/2&&t.height===h/2)bounce=t;};
function measure(label){
 pass.draw(renderer,scene,camera,null);
 const field=new Uint16Array(w*h),pixel=new Uint8Array(4*w*h);
 gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
 renderer.readRenderTargetPixels(bounce,0,0,w/2,h/2,field);
 const m=[0,0,0],b=[0,0,0];let count=0;
 for(let x=112;x<136;x++)for(let y=36;y<144;y++){
    for(let i=0;i<3;i++){m[i]+=pixel[4*(y*w+x)+i];b[i]+=T.DataUtils.fromHalfFloat(field[4*((y>>1)*w/2+(x>>1))+i]);}
    count++;
 }
 const mean=a=>a.map(c=>+(c/count).toFixed(4));
 if(gl.getError()!==gl.NO_ERROR)throw Error('WebGL readback');
 if(!b.every(Number.isFinite)||!m.every(Number.isFinite))throw Error('invalid pixels');
 console.log(label,'linear',JSON.stringify(mean(b)),'screen',JSON.stringify(mean(m)));
 return {flux:mean(b),screen:mean(m)};
}
const red=measure('red');
wall.material.color.setRGB(.01,.01,1);
const blue=measure('blue');
wall.visible=false;
const blank=measure('blank');
const lamp=new T.OrthographicCamera(-3,3,3,-3,.1,8);lamp.position.set(0,0,2);lamp.lookAt(0,0,-1);
const lightScene=new T.Scene(),bouncePanel=new T.Mesh(new T.PlaneGeometry(6,6),new T.MeshBasicMaterial({color:0x00ff00}));bouncePanel.position.z=-1.85;lightScene.add(bouncePanel);
const rt=new T.WebGLRenderTarget(128,128,{depthTexture:new T.DepthTexture(128,128)});
set(rt);renderer.render(lightScene,lamp);set(null);
scene.userData.incident={span:7.9,projection:new T.Matrix4().multiplyMatrices(lamp.projectionMatrix,lamp.matrixWorldInverse),depth:rt.depthTexture,flux:rt.texture,energy:1};
const leak=measure('behind');
if(Math.max(...blank.flux)>.001||Math.max(...leak.flux)>.001||leak.screen[1]>blank.screen[1]+1)throw Error('wrong side of wall');
lamp.position.set(3,0,-1);lamp.lookAt(-.6,0,-1);
bouncePanel.position.set(-.64,0,-1.15);bouncePanel.rotation.y=Math.PI/2;
set(rt);renderer.render(lightScene,lamp);set(null);
scene.userData.incident.projection.multiplyMatrices(lamp.projectionMatrix,lamp.matrixWorldInverse);
const env=measure('sun-only');
if(red.flux[0]<.025||blue.flux[2]<.025||env.flux[1]<.025||
   red.flux[0]<5*red.flux[2]||blue.flux[2]<5*blue.flux[0]||
   red.screen[0]<=blue.screen[0]+1||blue.screen[2]<=red.screen[2]+1||
   env.screen[1]<=blank.screen[1]+1)throw Error('colour transport');
// A diffuse receiver, a rectangular emitter perpendicular to it and a
// black occluder. Move the eye independently of the light's view. The
// geometry here is in metres. Only read the linear intermediate buffer.
(function referencePanel(){
const w=512,h=288;
renderer.setSize(w,h,false);
const pass=lightPass(w,h,0,T.HalfFloatType),scene=new T.Scene();
scene.userData.optics={air:0};
const back=new T.Mesh(new T.PlaneGeometry(200,200),new T.MeshBasicMaterial({side:T.DoubleSide}));
back.material.color.setRGB(.115,.115,.115);
back.position.z=-2;
scene.add(back);
const lamp=new T.OrthographicCamera(-12,12,12,-12,.1,40);
const lightScene=new T.Scene();
const box=(c)=>new T.Mesh(new T.PlaneGeometry(1,1),new T.MeshBasicMaterial({color:c,side:T.DoubleSide}));
const red=box(0xff0000),black=box(0);
lightScene.add(red);
const rt=new T.WebGLRenderTarget(1024,1024,{depthTexture:new T.DepthTexture(1024,1024)});
const s=scene.userData.incident={span:39.9,projection:new T.Matrix4(),depth:rt.depthTexture,flux:rt.texture,energy:1};
let bounce;
renderer.setRenderTarget=t=>{set(t);if(t?.width===w/2&&t.height===h/2)bounce=t;};
function measure(X,H,D,Y,N,screen=false,block=false){
   const f=new T.Vector3(Math.cos(N),Math.sin(N),0);
   back.position.z=-D;
   lamp.position.copy(f).multiplyScalar(-14);lamp.position.z=H*.5-D;
   lamp.up.set(-f.y,f.x,0);lamp.lookAt(0,0,H*.5-D);
   for(const [m,d] of [[red,X],[black,X*.5]]){
     m.quaternion.copy(lamp.quaternion);
     m.position.copy(f).multiplyScalar(d);m.position.z=H*.5-D;
     m.scale.set(H,2*Y,1);
   }
   if(block)scene.add(black);else scene.remove(black);
   set(rt);renderer.render(lightScene,lamp);set(null);
   s.projection.multiplyMatrices(lamp.projectionMatrix,lamp.matrixWorldInverse);
   if(screen){scene.add(red);scene.userData.incident=null;}
   else scene.userData.incident=s;
   pass.draw(renderer,scene,camera,null);
   if(screen)lightScene.add(red);
   const p=new Uint16Array(4*16*16);
   renderer.readRenderTargetPixels(bounce, w/4-8,h/4-8,16,16,p);
   let k=0;
   for(let j=0;j<p.length;j+=4)k+=T.DataUtils.fromHalfFloat(p[j]);
   return 100*k/(16*16);
}
// For X, Y, Z the distance, half-width and height, integrate the
// Lambertian kernel X z / (pi (X² + y² + z²)²) over the rectangle.
const mean=a=>a.reduce((s,v)=>s+v,0)/a.length;
const rows=[];
for(const [x,z,D,y] of [[.22,.25,1,.28],[.5,.4,2,2],[.6,1,2,2],[1,1.5,2,2],
                         [1,1.5,8,2],[2,2.5,8,3],[3,4,8,4],[4,4,8,4]]){
   const a=Math.hypot(x,z);
   const ideal=100*(Math.atan(y/x)-x/a*Math.atan(y/a))/Math.PI;
   const circle=(eye,block)=>Array.from({length:8},(_,j)=>measure(x,z,D,y,Math.PI*j*.25,eye,block));
   const actual=circle(false,false),shadow=circle(false,true);
   const value=mean(actual),leak=mean(shadow);
   // A finite central patch and angular quadrature approximate a point.
   if(![...actual,...shadow].every(Number.isFinite)||Math.abs(value-ideal)>2||
      Math.max(...actual.map(q=>Math.abs(q-ideal)))>7||leak>2.5||Math.max(...shadow)>5)
       throw Error('projected solid angle '+[x,D,ideal,value,leak]);
   if(x===.22||x===2){
       const visible=mean(circle(true,false));
       if(Math.abs(visible-ideal)>3)throw Error('eye occlusion '+visible);
   }
   rows.push(value);
   console.log('panel',x,D,'reference',ideal.toFixed(2),'integrated',value.toFixed(2),'blocked',leak.toFixed(2));
}
// The last lookup in the multi-resolution field must not leave the
// sample lattice visible on an almost uniform receiver. Check the actual
// 8-bit output in addition to the linear transfer above.
measure(1,1.5,2,2,0);
const samples=new Uint8Array(32*32*4);
gl.readPixels(w/2-16,h/2-16,32,32,gl.RGBA,gl.UNSIGNED_BYTE,samples);
let delta2=0;
for(let i=0;i<31;i++)for(let j=0;j<31;j++){
    const a=4*(i+32*j);
    delta2+=(samples[a]-samples[a+4])**2+(samples[a]-samples[a+128])**2;
}
const rms=Math.sqrt(delta2/(31*31*2));
console.log('panel adjacent pixel RMS',rms.toFixed(2));
if(!Number.isFinite(rms)||rms>=1.8)throw Error('illumination lattice');

if(Math.abs(rows[3]-rows[4])>2||gl.getError()!==gl.NO_ERROR)throw Error('view-dependent bounce');
renderer.setRenderTarget=set;
})();

window.done=true;
})().catch(e=>{console.error(e.message,e.stack);window.fail=true})
"""


SKY_SETUP = r"""
(async()=>{
const T=await import('./../../knowledge-cell/vendor/three.module.js');
const {lightPass}=await import('./RelationCloudLightPass.js');
const {materialVolume}=await import('./RelationCloudVolume.js');
const {spaceView}=await import('./RelationCloudSpaceView.js');
const {loadSurvey}=await import('./RelationCloudSurvey.js');
const C=await import('./RelationCloudCosmos.js');
const w=1280,h=720,canvas=document.createElement('canvas');canvas.width=w;canvas.height=h;
const renderer=new T.WebGLRenderer({canvas,antialias:false,preserveDrawingBuffer:true});renderer.outputColorSpace=T.LinearSRGBColorSpace;
const gl=renderer.getContext();
renderer.debug.onShaderError=(gl,p,v,f)=>{throw Error(gl.getShaderInfoLog(v)+' '+gl.getShaderInfoLog(f))};
const pass=lightPass(w,h,0,T.HalfFloatType);
const data=await loadSurvey();if(!data)throw Error('survey missing');
const sky=spaceView({value:materialVolume()},()=>{},{width:w,height:h,type:T.HalfFloatType});
"""

SKY_LAB = SKY_SETUP.replace("w=1280,h=720", "w=640,h=360") + r"""
const {skyStudy,tuneSky}=await import('./RelationCloudSkyStudy.js');
const view=C.approach('sol'),s=view.space;
view.yaw=2.1;
const {weights}=await tuneSky(skyStudy().weights);
s.gaiaWeights=weights;
function image(mode){
    s.gaiaMode=mode;
    sky.update(view,1);sky.render(renderer);pass.drawSpace(renderer,sky.texture,sky.camera);
    const bytes=new Uint8Array(w*h*4);
    gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,bytes);
    if(gl.getError()!==gl.NO_ERROR)throw Error('sky GL');
    return bytes;
}
const delta=(a,b)=>a.reduce((n,x,i)=>n+(x!==b[i]),0);
image('off');image('off');
const control=image('off'),observed=image('observed'),model=image('model'),error=image('error');
const diff=[delta(control,observed),delta(observed,model),delta(model,error)];
if(diff.some(d=>d<100))throw Error('no visible overlay '+diff);
const full=image('off');
s.labOrder=0;
for(let i=0;i<60;i++)sky.update(view,1);
const reduced=image('off');
if(delta(full,reduced)||!sky.reduction())throw Error('lossy catalogue '+delta(full,reduced));
const markers=sky.scene.children.find(m=>m.isPoints&&m.geometry.attributes.info).geometry;
const {start,count}=markers.drawRange,total=count+sky.reduction();
const times=[[],[]];
for(let j=0;j<12;j++){
    const optimized=(j^(j>>1))&1;
    markers.setDrawRange(optimized?start:0,optimized?count:total);
    const t=performance.now();
    for(let i=0;i<4;i++)sky.render(renderer);
    gl.finish();
    if(j>=4)times[optimized].push((performance.now()-t)/4);
}
console.log('sky lab pixels',diff.join(','),'markers',total,count,'render ms',JSON.stringify(times));
window.done=true;
})().catch(e=>{console.error(e.message,e.stack);window.fail=true})
"""

# Matched home view. Measure the final 8-bit image including the tone curve.
EXPOSURE = SKY_SETUP + r"""
const space={anchor:0,band:0,delta:[0,0,1.3e7]}, frame=C.faceSun(space);
const results=[],pan=[];
for(const d of [0,5,300,0,-.84,-1.15,-1.227,-1.31]){
    // Same position at 5.5 solar radii for the last four frames.
    const distance=d<0?5.5*C.bodies[1].radius:d*C.au;
    const v={space:d===0?space:{anchor:1,band:0,delta:frame[2].map(x=>x*distance)},
        frame,yaw:d<0?d:-.073,pitch:d<0?0:-.177};
    sky.update(v,3);sky.render(renderer);sky.update(v,3);sky.render(renderer);pass.drawSpace(renderer,sky.texture,sky.camera);
    const pixels=new Uint8Array(w*h*4);
    gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
    if(gl.getError()!==gl.NO_ERROR)throw Error('GL');
    function peak(cx,cy,r){
        let l=0;
        for(let row=cy-r;row<=cy+r;row++)for(let col=cx-r;col<=cx+r;col++){
            const j=((h-1-row)*w+col)*4;
            l=Math.max(l,.2126*pixels[j]+.7152*pixels[j+1]+.0722*pixels[j+2]);
        }
        return Math.round(l);
    }
    const row=[peak(689,243,7),peak(679,152,42),peak(521,247,20),peak(710,243,2)];
    if(d<0)pan.push(row[1]);else results.push(row);
    console.log("solar exposure",d,...row);
}
const [a,b,c,back]=results;
if(a[0]<230||a[1]>40||a[2]>20||a[3]<=b[3]||b[1]>=c[1]||c[1]<60||
   a.some((x,i)=>Math.abs(x-back[i])>2))throw Error("solar or deep field exposure");
if(!(pan[0]>5&&pan[0]<pan[1]&&pan[1]<pan[2]&&pan[2]<pan[3]&&pan[3]>80))
    throw Error("solar limb and faint light recovery "+pan);
window.done=true;
})().catch(e=>{console.error(e.message,e.stack);window.fail=true})
"""


# Exercise the real key listener and the production display loop in the
# same WebEngine context. A hidden Qt page cannot rely on browser RAF.
FLIGHT_BASE = r"""
(async()=>{
const deep=false;
const uhd=false;
if(deep||uhd)await (await import('./RelationCloudSurvey.js')).loadSurvey();
const cosmos=uhd?await import('./RelationCloudCosmos.js'):null;
const {openAquarius}=await import('./RelationCloudAquarius.js');
const {sceneNavigation}=await import('./RelationCloudSceneCamera.js');
const {camera:c}=await(await openAquarius()).resolve('@strand',items=>items[0]);
await import('./RelationCloudDisplayWorker.js');
const button=document.createElement('button');
document.body.appendChild(button);
button.focus();
const send=data=>self.onmessage({data});
let started=false;
const nav=sceneNavigation(button,()=>null,()=>{if(started)send({view:nav.view});});
nav.set({...c,island:true});
"""

CLOUD_EDGE = FLIGHT_BASE + r"""
// The shallow left horizon in frames 288–292 of the coastal fly-through.
// Freeze the simulation clock, keep the production scene and projection.
self.cancelAnimationFrame=clearTimeout;
self.requestAnimationFrame=fn=>setTimeout(()=>fn(performance.now()),12);
const canvas=new OffscreenCanvas(960,540);
const gl=canvas.getContext("webgl2",{alpha:false,antialias:false,preserveDrawingBuffer:true});
const {planetFrame}=await import('./RelationCloudPlanet.js');
const epoch=performance.timeOrigin+performance.now();
started=false;
nav.visit("moln");const side={...nav.view};
nav.visit("molnkant");const back={...nav.view};
const ease=t=>t*t*(3-2*t);
let i=288;
function pose(){
    const t=i/479,u=ease(Math.min(1,t*1.52)),v=ease(Math.max(0,(t-.68)/.32));
    const x=back.x*u+380*v+135*t,z=back.z*u-730*v+54*t;
    const frame=planetFrame(x,z);
    const y=side.y+(back.y-side.y)*u+282*v;
    const yaw=-1.08+.566*u+.12*v;
    const pitch=.055+.094*u+.064*v;
    const light={sky:[.4,.62,.9],horizon:[.7,.8,.9],key:[1,.92,.79],energy:1,twilight:ease(Math.min(1,1.44*t)),night:0};
    return {view:{...side,x,y,z,yaw,pitch,frame},light,freezeTime:epoch+1000*i/24};
}
const pixels=new Uint8Array(4*960*540);
self.postMessage=data=>{
    if(!data.frames||window.done)return;
    gl.readPixels(0,0,960,540,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
    if(gl.getError()!==gl.NO_ERROR)throw Error('cloud readback');
    // Compare vertical and horizontal second differences, and require
    // real contrast in this patch so an empty sky cannot pass the test.
    let rows=0,cols=0,lo=255,hi=0;
    for(let y=205;y<333;y++)for(let x=4;x<160;x++){
        const k=4*((539-y)*960+x)+1,g=pixels[k];
        rows+=Math.abs(pixels[k-3840]-2*g+pixels[k+3840]);
        cols+=Math.abs(pixels[k-4]-2*g+pixels[k+4]);
        lo=Math.min(lo,g);hi=Math.max(hi,g);
    }
    const vertical=rows/(128*156),horizontal=cols/(128*156);
    console.log('cloud edge',i,vertical,horizontal,hi-lo);
    if(hi-lo<48||vertical>4||vertical-horizontal>1.8)throw Error('coastal edge aliasing');
    if(++i>292)window.done=true;
    else send(pose());
};
send({canvas,state:{island:true,fire:false,frozen:true,epoch,seconds:4.7,program:c.program,coast:c.ground,weather:'klart',...pose()}});
})().catch(e=>{console.error(e.message,e.stack);window.fail=true})
"""

FLIGHT = FLIGHT_BASE + r"""
const atlasRoute=false;
const route=atlasRoute?['andromeda','LGGS J003806.42+401342.0','modellgalax 842835001','modellstjärna 842835000000000000002']:
    deep?['3c 279 / värd','abell2744 / g45','cartwheel','cartwheel / s10']:['strand','sol','orion'];
let segment=uhd?'orion a':deep?route[0]:'varg',warm=deep?3:2,samples=0;
if(!nav.visit(segment))throw Error('missing start');
if(uhd)nav.view.space.ultra=true;
const key=(key,down=true)=>button.dispatchEvent(new KeyboardEvent(down?'keydown':'keyup',{key,shiftKey:true}));
const withRider=false;
function mount(){
    if(!withRider||nav.view.actor)return;
    nav.input('key',1,0,'g');nav.input('key',0,0,'g');
}
const change=k=>{
    for(const old of ['ArrowUp','ArrowRight',' '])key(old,false);
    key('Shift');
    key(k);
};
self.cancelAnimationFrame=clearTimeout;
self.requestAnimationFrame=fn=>setTimeout(()=>fn(performance.now()),12);
if(deep)mount();
started=true;
let moving=false,settled=0,departure,departedAt,cloud;
self.postMessage=data=>{
    if(!data.frames||window.done)return;
    if(uhd){
        if(data.frames-settled<21)return; // Include a completed refinement at both destinations.
        const expected=samples===3?'1280x720':'3840x2160';
        if(data.size.join('x')!==expected)throw Error('display size '+data.size+' expected '+expected);
        // The cruise control ramps up over 3.5 s. A one-second report
        // can still be within the same floating-point coordinate.
        if(samples===2&&performance.now()-departedAt<3600)return;
        console.log('flight cloud',segment,expected,Math.round(data.fps),data.gpuMs);
        settled=data.frames;
        if(samples++===0){
            segment='pelarna';
            if(!nav.visit(segment)||!nav.view.space.ultra)throw Error('lost 4K between destinations');
        }else if(samples===2){
            segment='pelarna-flight';
            cloud=cosmos.current(nav.view.space);
            departure=cosmos.relative(cloud,nav.view.space);
            departedAt=performance.now();
            key('shift');
            key('ArrowUp');
        }else if(samples===3){
            key('ArrowUp',false);
            key('shift',false);
            const arrival=cosmos.relative(cloud,nav.view.space);
            const travel=Math.hypot(...arrival.map((x,i)=>x-departure[i]))/cloud.radius;
            if(!(travel>.001))throw Error('stationary UHD flight '+travel);
            console.log('flight cloud movement radii',travel);
            nav.stop();segment='pelarna';nav.view.space.ultra=false;
        }else{window.done=true;return;}
        send({view:nav.view});
        return;
    }
    if(segment==='varg'||segment==='torget'){
        if(data.motion){
            if(!(data.motion instanceof Float64Array)||data.motion.length!==180)throw Error('motion shape');
            if(data.motion[(segment==='varg'?0:13)*12+5])moving=true;
        }
        // A walker can rest for three seconds at the end of a lane.
        if(++samples<3||(!moving&&samples<7))return;
        if(!moving)throw Error('no measured actors in '+segment);
        moving=false;samples=0;
        if(segment==='varg'){
            segment='torget';
            if(!nav.visit(segment))throw Error('missing market');
        }else{
            segment='strand';
            nav.input('reset');nav.view.pitch=.47;nav.view.yaw=-.514;
            send({view:nav.view});
        }
        return;
    }
    if(warm>0){
        if(!--warm)change(segment==='strand'?' ':'ArrowUp');
        return;
    }
    if(segment==='strand'&&!nav.view.space)return;
    // The first outbound report straddles both coordinate systems.
    if(segment==='strand'&&!samples){
        mount();
        console.log('crossing',data.fps,data.gpuMs,data.p95);
        samples++;
        return;
    }
    if(!nav.view.space||!Number.isFinite(data.gpuMs)||!Number.isFinite(data.p95))
        throw Error('flight '+segment+' pose '+!!nav.view.space+' GPU '+data.gpuMs+' p95 '+data.p95);
    if(withRider&&(!nav.view.actor?.flight||!nav.view.actor?.merlin))
        throw Error('missing mounted player on '+segment);
    console.log('flight',segment,Math.round(data.fps),data.gpuMs.toFixed(3),data.p95.toFixed(3));
    if(data.gpuMs>5)throw Error('space GPU median exceeds 5 ms');
    const n=++samples-(segment==='strand'?1:0);
    if(n===1)change(' ');
    if(n===2)change('ArrowRight');
    if(n===3){
        if(segment==='strand'){key('f');key('f',false);}
        change('ArrowUp');
    }
    if(n===4){
        nav.stop();
        if(segment===route.at(-1)){window.done=true;return;}
        segment=route[route.indexOf(segment)+1];
        samples=0;warm=2;
        if(!nav.visit(segment))throw Error('unknown flight target');
        mount();
    }
};
const epoch=performance.timeOrigin+performance.now();
send({canvas:new OffscreenCanvas(1280,720),state:{island:true,fire:false,frozen:false,
    epoch,freezeTime:epoch,seconds:4.7,program:c.program,coast:c.ground,view:nav.view,light:null,weather:'klart'}});
})().catch(e=>{console.error(e.message,e.stack);window.fail=true})
"""


# Load the actual document and its content policy. An empty setHtml page
# let navigation open the binary directly while the shipped page could not.
APPROACH = r"""
(async()=>{
const {loadSurvey}=await import('./RelationCloudSurvey.js');
const C=await import('./RelationCloudCosmos.js');
const {instruments}=await import('./RelationCloudAdventure.js');
const {sceneNavigation}=await import('./RelationCloudSceneCamera.js');
const {openAquarius}=await import('./RelationCloudAquarius.js');
const {spaceView}=await import('./RelationCloudSpaceView.js');
const T=await import('./../../knowledge-cell/vendor/three.module.js');
const check=(condition,why)=>{if(!condition)throw Error(why);};
const survey=await loadSurvey();
check(survey?.n>400000,'page navigation missing the atlas');
check(survey.profile.buffer===survey.f.buffer,'page copied the atlas');
const {camera}=await(await openAquarius()).resolve('@strand',items=>items[0]);
const sky=spaceView({value:null},()=>{},{width:1280,height:720,type:T.HalfFloatType});
let now=performance.now(),frame,packet;
const button=document.createElement('button');
const nav=sceneNavigation(button,()=>null,()=>{});
const hud=instruments(m=>packet=JSON.parse(m),()=>nav.view,()=>camera,{});
nav.set(camera);
const held=new Set();
const key=(name,v=1)=>{
    if(v)held.add(name);else held.delete(name);
    button.dispatchEvent(new KeyboardEvent(v?'keydown':'keyup',{
        key:name,shiftKey:held.has('shift'),altKey:held.has('alt')
    }));
};
const tick=()=>{now+=60;const f=frame;frame=null;f?.(now);};
const oldRAF=requestAnimationFrame,oldCancel=cancelAnimationFrame;
try{
    // Replay a slow screen at 60 ms/frame, including a stop with the
    // mouse still and a second run with Shift released while W stays down.
    Object.defineProperty(performance,'now',{value:()=>now,configurable:true});
    self.requestAnimationFrame=f=>{frame=f;return 1;};
    self.cancelAnimationFrame=()=>{frame=null;};
    for(const [place,x,y] of [['m87 galax',-43,17],['nätet',100,0],['andromeda',18,12],['dr1 3000000',-43,17]]){
        check(nav.visit(place),place);
        key('g');key('g',0);
        const s=nav.view.space;
        nav.input('steer',1);nav.input('look',x,y);tick();
        const point=s.preview;
        hud.paint(true);
        check(point&&packet.sight&&packet.area===point.name&&Number.isFinite(packet.aimX),'no preview '+place);
        if(place==='m87 galax')check(point.name.startsWith('NGC4486 / S'),'background took M87');
        key('w');key('shift');tick();
        check(s.guide?.index===point.index,'preview mismatch '+place);
        if(place==='nätet')nav.input('steer',0);
        let resumed=false;
        for(let i=0;i<420&&!s.skimming;i++){
            tick();
            if(!resumed&&s.boostProgress===1){
                const target=s.guide;
                key('shift',0);tick();
                check(s.boostProgress===1&&s.guide?.index===target.index,'lost cruise');
                key('alt');tick();
                check(s.fine&&s.guide?.index===target.index,'lost target braking');
                key('alt',0);tick();
                check(!s.fine&&s.boostProgress===1,'lost boost releasing Alt');
                resumed=true;
            }
        }
        const star=C.current(s);
        check(resumed&&s.skimming&&star.type===1,'no photosphere '+place);
        if(point.type===1)check(star.index===point.index,'switched stars');
        else check(star.root?.index===point.index,'switched galaxies');
        sky.update(structuredClone(nav.view),1);
        check(sky.scene.children.some(m=>m.visible&&m.userData.id===star.index&&
            m.material.uniforms.kind.value===1),'no stellar disc');
        key('shift',0);key('w',0);tick();
        const before=Math.hypot(...s.delta);
        key('s');for(let i=0;i<20;i++)tick();
        check(!s.skimming&&Math.hypot(...s.delta)>before,'stuck on surface');
        key('s',0);nav.stop();
        console.log('approach',place,point.name,star.name);
    }
}finally{
    self.requestAnimationFrame=oldRAF;self.cancelAnimationFrame=oldCancel;
    delete performance.now;
}
window.done=true;
})().catch(e=>{console.error(e.message,e.stack);window.fail=true})
"""


NEBULA = SKY_SETUP.replace("w=1280,h=720", "w=640,h=360") + r"""
const orion=await import('./RelationCloudNebula.js');
const prepared=await orion.warmOrion();
if(prepared!==orion.orionVolume()||prepared.levels.length!==3||
   !prepared.levels.every(l=>l.grid.length===4*l.size.reduce((a,b)=>a*b)&&l.stats.warmest>15))
    throw Error('Orion density transfer');
const volumes=new Map(), bind=renderer.setRenderTarget.bind(renderer);
renderer.setRenderTarget=(target,z,...args)=>{
    if(target?.isWebGL3DRenderTarget){
        if(!volumes.has(target))volumes.set(target,new Set());
        volumes.get(target).add(z);
    }
    return bind(target,z,...args);
};
function picture(name,yaw=0,radii=null,tick=0){
    const v=C.approach(name);
    if(!v)throw Error('missing destination '+name);
    v.yaw=yaw;
    C.setOrbitTick(v.space,tick);
    if(radii!==null){
        const [x,y,z]=v.frame;
        const radius=C.current(v.space).radius;
        v.space.delta=z.map((a,i)=>radius*radii*(a*Math.cos(yaw)-x[i]*Math.sin(yaw)));
    }
    for(let i=0;i<4;i++){sky.update(v,3);sky.render(renderer);}
    pass.drawSpace(renderer,sky.texture,sky.camera);
    const pixels=new Uint8Array(4*w*h);
    gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
    if(gl.getError()!==gl.NO_ERROR)throw Error('GL '+name);
    return pixels;
}
function delta(a,b){
    let total=0;
    for(let i=0;i<a.length;i+=4)total+=Math.abs(a[i]-b[i])+Math.abs(a[i+1]-b[i+1])+Math.abs(a[i+2]-b[i+2]);
    return total/(w*h*3);
}
function mean(image,cx,cy,r){
    let sum=0;
    for(let y=cy-r;y<cy+r;y++)for(let x=cx-r;x<cx+r;x++){
        const i=(y*w+x)*4;
        sum+=image[i]+image[i+1]+image[i+2];
    }
    return sum/(12*r*r);
}
const front=picture('orion a'),side=picture('orion a',Math.PI/2,2.45),inside=picture('orion a',0,.83);
const parallax=delta(front,side),immersed=delta(front,inside);
if(!(parallax>3&&immersed>6&&mean(side,220,180,48)>15&&mean(side,420,180,48)>15))
    throw Error('missing side volume '+parallax+' '+immersed);
const sideVisit=delta(side,picture('orionsida')),back=picture('orionbak');
if(sideVisit>1||delta(back,front)<3||delta(back,picture('orion a',Math.PI,2.45))>1)
    throw Error('Orion shortcuts changed the cloud or missed its centre');
const region=sky.scene.children.filter(m=>m.visible&&m.userData.id===C.current(C.approach('orion a').space).index);
if(region.length!==1||region[0].material.uniforms.gas==null)
    throw Error('OMC-2 must have exactly one gas projection');
const wise=picture('WISE G317.059-00.937');
if(mean(wise,320,180,40)<20||delta(wise,front)<4)throw Error('empty WISE volume');
const model=picture('modellhop 1');
if(mean(model,320,180,40)<8||delta(model,wise)<3)throw Error('empty model cluster');
const spiral=picture('modellgalax 5396465267',0,2.45);
if(mean(spiral,320,180,24)<12||delta(spiral,picture('modellgalax 5396465267',1.22,2.45))<1)
    throw Error('missing galaxy radiance or side view');
const restored=delta(front,picture('orion a'));
if(restored>1)throw Error('position-dependent cloud '+restored);
const depths=[...volumes.values()].map(s=>s.size).sort((a,b)=>a-b);
if(depths.join(',')!=='96,160')throw Error('unbounded or incomplete cloud cache '+depths);
const disk=picture('stoftskiva'),evolved=picture('stoftskiva',0,null,500*60);
if(delta(disk,evolved)<.001||delta(disk,picture('stoftskiva'))>.1)throw Error('orbit did not rewind');
const black=picture('sgr'),white=picture('vitt hål');
if(mean(black,320,180,5)>30||mean(white,320,180,5)<150||delta(black,picture('sgr'))>.1)
    throw Error('horizon or experimental view leaked');
console.log('nebula parallax',parallax,immersed,restored,'slices',...depths);
window.done=true;
})().catch(e=>{console.error(e.message,e.stack);window.fail=true})
"""


SURFACES = SKY_SETUP.replace("w=1280,h=720", "w=480,h=270") + r"""
const {plasmaData}=await import('./RelationCloudPlasma.js');
const fluid=await plasmaData();
if(fluid.depth<3||!fluid.samples.every(row=>Number.isFinite(row.heat)))throw Error('plasma worker');
const {scaleLabel}=await import('./RelationCloudScale.js');
const {clockStep}=await import('./RelationCloudMicro.js');
async function picture(name,t,days=null,water=null,width=null,offset=null){
    const v=C.approach(name);
    if(!v)throw Error('missing destination '+name);
    v.yaw=0;
    if(water)v.space.water=water;
    if(width){
        scaleLabel(v.space,width);
        if(!v.space.span)throw Error('missing scale '+width);
    }
    if(offset)clockStep(v.space,offset);
    if(days!==null)C.setOrbitTick(v.space,days*60,v);
    for(let i=0;i<4;i++){
        sky.update(v,t); sky.render(renderer);
        if(i===1)await new Promise(r=>setTimeout(r,140));
    }
    pass.drawSpace(renderer,sky.texture,sky.camera);
    const pixels=new Uint8Array(4*w*h);
    gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
    if(gl.getError()!==gl.NO_ERROR)throw Error('readback '+name);
    let lo=255,hi=0;
    for(let i=0;i<pixels.length;i+=4){lo=Math.min(lo,pixels[i]);hi=Math.max(hi,pixels[i]);}
    if(hi-lo<12)throw Error('flat frame '+name+' '+lo+' '+hi);
    return pixels;
}
function difference(a,b){
    let delta=0;
    for(let i=0;i<a.length;i++)if(i%4!==3)delta+=Math.abs(a[i]-b[i]);
    return delta/(w*h*3);
}
const start=await picture('solfläck',1);
const sun=difference(start,await picture('solfläck',200));
const rewind=difference(start,await picture('solfläck',1));
const jet=difference(await picture('hh30',1,0),await picture('hh30',1,400));
const sea=difference(await picture('yta jorden',2),await picture('yta jorden',8));
const cold=await picture('yta jorden',2,null,[4,35]);
const thermal=difference(cold,await picture('yta jorden',2,null,[30,35]));
const salt=difference(cold,await picture('yta jorden',2,null,[4,0]));
if(!(thermal>0&&salt>0))throw Error('sea state not reaching pixels '+thermal+' '+salt);
const day=difference(await picture('jorden london',1,0),await picture('jorden london',1,.5));
const coarse=await picture('yta månen',1,null,null,'1 m');
const magnified=difference(coarse,await picture('yta månen',1,null,null,'1 mm'));
const same=difference(coarse,await picture('yta månen',1,null,null,'1 m'));
const molecular=difference(await picture('yta jorden',1,null,null,'1 nm'),await picture('yta jorden',2,null,null,'1 nm'));
const event=difference(await picture('solstorm',2),await picture('solstorm',8));
await picture('yta jorden',1,null,null,'1 µm');
const quantum=(mode,offset='0 ys')=>picture('sol',0,null,null,mode,offset);
const prepared=await quantum('superposition');
const switched=await quantum('superposition','+200 as');
const loop=await quantum('sträng');
const moving=await quantum('sträng','+23 ys');
if(difference(prepared,switched)<4||difference(loop,moving)<.5)throw Error('Missing microscopic motion');
for(const sample of ['2p','atom','kärna syre','kvarkar','planck'])await quantum(sample);
if(difference(prepared,await quantum('superposition'))>.005)throw Error('Microscopic replay failed');
console.log('surface motion',sun,rewind,jet,sea,day,thermal,salt,magnified,same,molecular,event);
if(!(magnified>1&&same<.5&&molecular>.001&&event>.01))throw Error('scale or outflow '+[magnified,same,molecular,event]);
if(!(sun>1&&rewind<.2&&jet>.01&&sea>.2&&day>3))throw Error('motion or replay');
for(const name of ['stockholm','yta månen','yta jupiter','meteor','yta mars','sgr'])await picture(name,6);
window.done=true;
})().catch(e=>{console.error(e.message,e.stack);window.fail=true})
"""


COSMIC_WEB = SKY_SETUP.replace("w=1280,h=720", "w=512,h=288") + r"""
const {setEpoch,year,today}=await import('./RelationCloudCosmology.js');
const v=C.approach('nätet hela');
v.yaw=0;
v.space.physics={};
function pic(web,t=today(),band=0){
    v.space.physics.web=web;
    v.space.band=band;
    if(!setEpoch(v.space,t))throw Error('failed epoch');
    for(let i=0;i<3;i++){sky.update(v,0); sky.render(renderer);}
    pass.drawSpace(renderer,sky.texture,sky.camera);
    const pixels=new Uint8Array(4*w*h);
    gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
    if(gl.getError()!==gl.NO_ERROR)throw Error('readback web');
    let lo=255,hi=0,total=0;
    for(let i=0;i<pixels.length;i+=4){lo=Math.min(lo,pixels[i]);hi=Math.max(hi,pixels[i]);total+=pixels[i];}
    console.log('cosmic screen',web,band,t,lo,hi,total/(w*h));
    return pixels;
}
const delta=(x,y)=>x.reduce((s,v,i)=>s+Math.abs(v-y[i]),0)/(w*h*3);
const now=pic(0);
for(const mode of [1,2,3,4])if(delta(now,pic(mode))<.5)throw Error('missing field '+mode);
const lens=pic(0,today(),7);
const start=pic(0,0),last=pic(0,375000*year),plasma=pic(0,.1);
const forming=pic(0,2e9*year);
if([last,plasma,lens,now].some(x=>delta(start,x)<1)||delta(now,forming)<1)throw Error('missing evolution');
if(delta(now,pic(0))!==0)throw Error('replay');
console.log('cosmic rewind done');
window.done=true;
})().catch(e=>{console.error(e.message,e.stack);window.fail=true})
"""


LAB_SETUP = r"""
(async()=>{
const {createContextWorkbench}=await import('./RelationCloudContextWorkbench.js');
const G=await import('./RelationCloudGeometry.js'),S=await import('./RelationCloudLanguageScene.js'),M=await import('./RelationCloudMath.js');
const scene=S.captureScene(G.createGeometry(M.createModel({clouds:9,pointsPerCloud:128,layout:'central',distribution:'volume'}),{normalize:true}),.5);
const pose=G.observeGeometry(scene.geometry,scene.time).pose;
const {createLabStudio}=await import('./RelationCloudLabStudio.js');
const viewPractice={checked:true};
const studio=createLabStudio({head:()=>({scene}),enabled:()=>viewPractice,
    fileSize:()=>0,active:()=>true});
const app=createContextWorkbench({ready:()=>true,hud:()=>{},snapshot:async()=>({pose}),corpus:()=>'',learn:()=>{},environment:()=>null,
    labCommand:studio.command,labStop:studio.stop,labObserve:studio.observe});
const el=id=>document.getElementById('geom-context-'+id);
const wait=async(test,id)=>{
 for(let i=0;i<220;i++){
  if(test())return;
  await new Promise(r=>setTimeout(r,56))
 }
 throw Error('timeout '+id+' '+el('status').textContent.slice(0,125)+' '+el('output').textContent.slice(0,70))
};
app.start();
await wait(()=>el('status').textContent.includes('9/9'),'boot');
async function ask(command,test){
  el('prompt').value='@'+command;el('resolve').click();
  await wait(()=>!el('resolve').disabled&&test.test(el('output').textContent),command);

}
"""

LAB_HYPERSPACE = LAB_SETUP + r"""
await ask('softspace 48*19',/912/);
await ask('hyperspace vatten 293 101 0',/flytande vatten/);
await ask('hyperspace desi 0,6',/160 nm/);
await ask('softspace gaia 4',/250 pc/);
await ask('softspace par smhi',/SMHI · stationstimmar/);
await ask('hyperspace par atom 301',/IAEA · nuklider/);
await ask('hyperspace par desi 9000000',/DESI · länkade objekt/);
await ask('softspace par dr1 200000000000',/fördelning på himlen/);
await ask('hyperspace par meteor 3',/Modellmeteor/);
await ask('hyperspace fråga 10000000000000000000',/Språk/);
await ask('softspace överlapp 256',/256 provomgångar/);
await ask('hyperspace prov',/Numeriskt prov/);
await ask('hyperspace rsi',/godkända ändringar/);
await ask('softspace universum',/modell i provområden/);
await ask('zoom 3',/Rymdvy · 3×/);
await ask('hyperspace fel',/orange/);
await ask('softspace gaia',/observationer/);
await ask('hyperspace normal',/Gaia-lager av/);
await ask('hyperspace ångra',/återläst/);
await ask('hyperspace kör',/Hyperspace ·/);
await ask('softspace stopp',/Stoppar/);
await ask('hyperspace av',/Hyperspace · vyträning av/);
await ask('softspace på',/vyträning på/);
await ask('zoom karta 1 AU',/3D-karta/);
const image=el('image');
await wait(()=>image.dataset.atlas?.startsWith('1 AU '),'chart metres');
image.dispatchEvent(new WheelEvent('wheel',{deltaY:-120,bubbles:true,cancelable:true}));
await wait(()=>!image.dataset.atlas?.startsWith('1 AU '),'wheel');
await ask('zoom karta nätet',/3D-karta · nätet/);
await wait(()=>image.dataset.atlas?.includes('md ljusår'),'cosmic zoom');
await ask('softspace zoom 4',/Rymdvy · 4×/);
if(image.querySelector('#navigation-chart'))throw Error('map over optical zoom');
await ask('zoom karta nätet',/3D-karta · nätet/);
await ask('hyperspace gaia',/observationer/);
if(image.querySelector('#navigation-chart'))throw Error('map over gaia');
await ask('zoom karta 1 AU',/3D-karta/);
await ask('zoom karta av',/Tillbaka från zoom/);
if(image.querySelector('#navigation-chart'))throw Error('map after close');
await ask('zoom karta nätet',/3D-karta · nätet/);
image.dispatchEvent(new KeyboardEvent('keydown',{key:'m'}));
if(image.querySelector('#navigation-chart'))throw Error('chart did not close');
console.log('hyperspace local lab and zoom verified');
app.pause();app.close();window.done=true;
})().catch(e=>{console.error(e.message,e.stack);window.fail=true})
"""

LAB_HISTORY = LAB_SETUP + r"""
await ask('vatten vänern',/Vänern · sjö/);
await ask('historik 2025-01-01',/2025-01-01/);
await ask('prognos nivå',/träningspar/);
await ask('tid +7 dagar',/2025-01-08/);
await ask('flöde',/Prognos · nivå/);
await ask('temperatur 0 K',/0 K \(−273/);
await ask('början',/startgräns/);
await ask('epok +1 s',/1 s ·/);
await ask('epok z 1089',/1089|1.089/);
await ask('kurva universum',/DESI DR2 · avstånd/);
await ask('epok nu',/2025-01-08/);
await ask('flöde',/0 K \(−273/);
await ask('solkärna',/SF-III GS98/);
await ask('kurva solljud',/BiSON-13/);
await ask('stjärnliv sol',/MIST 1 M/);
await ask('stjärntid 5 Gyr',/5 miljarder år/);
await ask('epok 1 s',/före modellstjärnans/);
await ask('epok nu',/2025-01-08/);
await ask('stjärnliv av',/Stjärnspårning av/);
await ask('atom syre-16',/O-16 · 8 protoner/);
await ask('skala kärna',/Gaussisk profil/);
await ask('skala superposition',/NIST-frekvens/);
await ask('tid +200 as',/200000000 ys/);
await ask('tid -200 as',/Mikrotid 0 ys/);
await ask('skala kvarkar',/CT18LO/);
await ask('kvarkar 0,1 10',/F₂ ≈ 0,408/);
await ask('kurva kvarkar',/Läs fördelning/);
await ask('skala av',/Tillbaka till flygvyn/);
await ask('jon Fe 12',/361 ± 0,7/);
await ask('jonisering H sol 0,99',/Medelladdning/);
await ask('sönderfall kol-14 5700 år',/49,999/);
await ask('vatten östersjön',/· hav/);
await ask('djupkurva densitet',/Densitet mot djup/);
if(!el('output').querySelector('.geom-series canvas'))throw Error('Missing vertical profile');
await ask('karta östersjön',/Ritar |terräng och djup/);
const canvas=el('output').querySelector('.geom-map canvas');
const label=el('output').querySelector('.geom-map strong');
await wait(()=>label?.textContent.includes('terräng och djup'),'paint');
const pixels=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data;
if(!pixels.some((v,i)=>i%4===0&&v>50))throw Error('Missing terrain');
const select=el('output').querySelector('.geom-map select');
select.value='salt';select.dispatchEvent(new Event('change'));
await wait(()=>label.textContent.includes('WOA23'),'atlas');
const salts=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data;
if(pixels.reduce((n,x,i)=>n+(Math.abs(x-salts[i])>15),0)<canvas.width*canvas.height*.2)
    throw Error('Climate layer did not change');
const readout=el('output').querySelector('.geom-map p').textContent;
if(!readout.includes('WOA23'))throw Error('Missing water readout');
const date=el('output').querySelector('.map-date input');
if(date?.value!=='2025-01-08')throw Error('Map and restored calendar do not agree');
date.value='2024-06-01';date.dispatchEvent(new Event('change'));
await wait(()=>label.textContent.includes('2024-06-01'),'map clock');
for(const [mode,layer] of [['vind','Vind'],['luft','Lufttemperatur'],['regn','Nederbörd'],
    ['moln','Molntäcke'],['havsis','Havsis']]){
    select.value=mode;select.dispatchEvent(new Event('change'));
    await wait(()=>label.textContent.includes(layer),'map '+layer);
    if(!el('output').querySelector('.geom-map p').textContent.includes('NCEP/NCAR'))throw Error('No reanalysis');
}
el('output').querySelector('.map-date button').click();
await wait(()=>label.textContent.includes('2024-05-31'),'map rewind');
canvas.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}));
await wait(()=>!el('resolve').disabled&&!el('output').querySelector('.geom-map'),'visit');
await ask('flöde',/57\.0000°, 20\.0000°/);
await ask('tid',/2024-05-31/);
await ask('profil vänern → göteborg',/WGS 84/);
const range=el('output').querySelector('.geom-series input');
if(!range||+range.max<64)throw Error('Missing section');
range.value=0;range.dispatchEvent(new Event('input'));
el('output').querySelector('.geom-series button').click();
await wait(()=>!el('resolve').disabled&&!el('output').querySelector('.geom-series'),'transect');
await ask('flöde',/Vänern · sjö/);
console.log('lab calendar and epoch restored');
app.close();window.done=true;
})().catch(e=>{console.error(e.message,e.stack);window.fail=true})
"""


PHOTO_WORKER = r"""
(async()=>{
const {openAquarius}=await import('./RelationCloudAquarius.js');
const {islandHeight,sceneNavigation}=await import('./RelationCloudSceneCamera.js');
const {camera}=await(await openAquarius()).resolve('@strand',items=>items[0]);
const nav=sceneNavigation(document.createElement('button'),()=>null,()=>{});
nav.set(camera);
const g=camera.ground,sea=g[17],bed=(x,z)=>islandHeight(g,x,z)-sea;
const end=()=>{window.done=true;};

const cases=[
  [-.65,4.35,.42,.49,-.13],[-.65,4.35,.42,.49,-.13,{zoom:2}],
  [-4,-3.9,22,.55,0,{zoom:3.2}],[-4,-3.9,22,.55,0,{zoom:3.2,shift:12}],
  [-.65,4.35,.42,.49,-.13]
];
const circ=([x,z,d,p,a,photo])=>({...nav.view,frame:null,photo,x:x-d*Math.sin(a)*Math.cos(p),
  y:sea+bed(x,z)+d*Math.sin(p),z:z+d*Math.cos(p)*Math.cos(a),pitch:-p,yaw:a,moved:true});
const canvas=document.createElement("canvas");canvas.width=1280;canvas.height=720;

const ctx=canvas.getContext("2d",{willReadFrequently:true});
const worker=new Worker(new URL('./RelationCloudDisplayWorker.js',location.href),{type:"module"});
const c=document.createElement('canvas');c.width=1280;c.height=720;document.body.appendChild(c);
const surface=c.transferControlToOffscreen();
const state={frozen:true,seconds:0,program:camera.program,coast:g,epoch:0,freezeTime:0,island:true,view:circ(cases[0])};
// Repeat the pier scene at two monochromatic wavelengths, without
// a light, under a thermal lamp and then back at the original spectrum.
cases.push(...Array(5).fill(cases[3]));
const trial=["nm:455","nm:625","K:0","K:2800",undefined];
let pier;
let i=0,coast=0,ready=0,original,previous;
const require=(ok,label)=>{if(!ok)throw Error('photo '+i+' '+label)};
worker.onerror=e=>{console.error(e.message,e.filename,e.lineno);window.fail=true;};
worker.onmessage=({data})=>{
 try{
   if(data.coastReady)coast++;
   if(data.ready)ready++;
   if(!data.still)return;
   require(coast===1&&ready===1,'startup');
   const {width:W,height:H}=canvas;
   ctx.drawImage(data.still,0,0,W,H);data.still.close();
   const p=ctx.getImageData(0,0,W,H).data;
   // Mean absolute second spatial difference. Local sand contrast varies,
   // so check several windows across the sand, avoiding the shell itself.
   function detail(x,y,b=.1){
     let t=0,k=0;
     for(let a=Math.floor((y-b/2)*H);a<(y+b/2)*H;a++)
     for(let j=Math.floor((x-b/2)*W);j<(x+b/2)*W;j++){
       const off=(a*W+j)*4+1;
       t+=Math.abs(2*p[off]-p[off-4]-p[off+4]);k++;
     }
     return +(t/k).toFixed(2);
   }
   function difference(other){
     let sum=0;
     for(let j=0;j<p.length;j++)sum+=Math.abs(p[j]-other[j]);
     return sum/(3*W*H);
   }
   const across=[.1,.3,.49,.7,.9].map(x=>detail(x,.5));
   const along=[.1,.4,.5,.6,.9].map(y=>detail(.49,y));
   console.log('photo band',i,across.join('/'),along.join('/'));
   if(i<=1){
     require(across[2]>3&&Math.min(...across)>.27*across[2],'focus interrupted horizontally');
     require(Math.max(along[0],along[4])<.74*along[2],'near and far defocus');
     require(Math.min(along[1],along[3])>.21*along[2],'narrow spot');
   }
   if(i===0)original=p;
   if(i===1||i===3)require(difference(previous)>3,'zoom or shift ignored');
   if(i===3)require(Math.max(along[0],along[4])<.72*along[2],'pier depth');
   if(i===4)require(difference(original)<1,'paused replay');
   if(i===3)pier=p;
   if(i>=5){
       const [r,g,b]=[0,1,2].map(channel=>{
           let sum=0;for(let j=channel;j<p.length;j+=4)sum+=p[j];return sum/(W*H);
       });
       if(i===5)require(b>10&&b>2*r&&b>3*g,'455 nm');
       if(i===6)require(r>10&&r>3*g&&r>3*b,'625 nm');
       if(i===7)require(r+g+b<1,'lamp off');
       if(i===8)require(r>g&&g>b&&r>10,'warm lamp');
       if(i===9)require(difference(pier)<1,'restored solar input');
   }
   previous=p;
   if(++i===cases.length){worker.terminate();console.log('photo band replay passed');end();}
   else worker.postMessage({view:{...circ(cases[i]),illumination:trial[i-5]}});
 }catch(e){worker.terminate();window.fail=true;console.error(e.message,e.stack);}
};
worker.postMessage({canvas:surface,state},[surface]);
})().catch(e=>{console.error(e.message,e.stack);window.fail=true})
"""


OPTICAL_CHART = r"""
(async()=>{
const T=await import('./../../knowledge-cell/vendor/three.module.js');
const {lightPass}=await import('./RelationCloudLightPass.js');
const w=640,h=360,canvas=new OffscreenCanvas(w,h);
const renderer=new T.WebGLRenderer({canvas,antialias:false});renderer.outputColorSpace=T.LinearSRGBColorSpace;
const gl=renderer.getContext();
renderer.debug.onShaderError=(gl,p,v,f)=>{throw Error(gl.getShaderInfoLog(v)+' '+gl.getShaderInfoLog(f))};
const lens=new T.PerspectiveCamera(2*Math.atan(.55)*180/Math.PI,w/h,.025,90),scene=new T.Scene();
scene.userData.optics={air:0};
const pass=lightPass(w,h,0,T.HalfFloatType);
const check=(condition,why)=>{if(!condition)throw Error(why);};
// A centimetre at the beach must survive GPU projection. The old
// expression adding the radius then subtracting the chart origin snapped
// the palm, thatch and parasol vertices to half-metre levels on ANGLE.
{
    const {curvature}=await import('./RelationCloudPlanetView.js');
    const {radius}=await import('./RelationCloudPlanet.js');
    const chart=new T.Scene(),target=new T.WebGLRenderTarget(32,1);
    const geo=new T.BufferGeometry(),heights=[];
    for(let i=0;i<32;i++)heights.push(i,1+i*.01,0);
    geo.setAttribute('position',new T.Float32BufferAttribute(heights,3));
    const offset=new T.Vector3(),origin=new T.Vector3(0,radius,0);
    const dots=new T.Points(geo,new T.ShaderMaterial({
        uniforms:{coastOffset:{value:offset},chartOrigin:{value:origin}},
        vertexShader:curvature+`
            varying float level;
            void main(){
                vec3 bent=bendPoint(vec3(0.,position.y,0.),0.);
                level=(bent.y-1.)*2.;
                gl_PointSize=1.;
                gl_Position=vec4((position.x+.5)/16.-1.,0.,0.,1.);
            }`,
        fragmentShader:`varying float level;
            void main(){gl_FragColor=vec4(level,0.,0.,1.);}`
    }));
    dots.frustumCulled=false;chart.add(dots);
    const rgba=new Uint8Array(128);
    for(const dy of [0,.125]){
        offset.y=dy;origin.y=radius-dy;
        renderer.setRenderTarget(target);renderer.render(chart,lens);
        renderer.readRenderTargetPixels(target,0,0,32,1,rgba);
        for(let i=0;i<32;i++){
            check(Math.abs(rgba[4*i]/510-i*.01-dy)<.002,'coastal height precision '+i);
        }
    }
    renderer.setRenderTarget(null);
    target.dispose();geo.dispose();dots.material.dispose();
    console.log('coastal centimetres',64);
}

// Exact synthetic chart. Inverse depth affine in ray slope describes a
// plane. Project the same fine stripes at every distance, isolating the lens.
const object=new T.Vector3(),card=new T.Mesh(new T.PlaneGeometry(2,2),new T.ShaderMaterial({
  uniforms:{object:{value:object}},vertexShader:`
    varying vec2 q;
    void main(){q=position.xy/vec2(projectionMatrix[0][0],projectionMatrix[1][1]);gl_Position=vec4(position.xy,0.,1.);}`,
  fragmentShader:`
    varying vec2 q;
    uniform vec3 object;
    void main(){
       float d=max(.012,object.z+dot(q,object.xy));
       gl_FragDepth=(1.-.025*d)/(1.-.025/90.);
       float bar=mix(.05,.46,step(.5,fract(gl_FragCoord.x/4.)));
       gl_FragColor=vec4(vec3(bar),1.);
    }`
}));
card.frustumCulled=false;scene.add(card);
let meter;
const set=renderer.setRenderTarget.bind(renderer);
renderer.setRenderTarget=t=>{set(t);if(t?.width===1&&t.height===1)meter=t;};
function photo(plane,settings={}){
    lens.zoom=settings.zoom??1;lens.updateProjectionMatrix();
    scene.userData.optics.settings=settings;
    object.set(...plane);pass.draw(renderer,scene,lens,null);
    const raw=new Uint16Array(4),p=new Uint8Array(4*w*h);
    gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,p);
    renderer.readRenderTargetPixels(meter,0,0,1,1,raw);
    const [dx,dy,D,f]=Array.from(raw,T.DataUtils.fromHalfFloat);
    check(gl.getError()===gl.NO_ERROR,'lens WebGL');
    function contrast(x,y){
        let t=0;
        for(let i=0;i<32;i++)for(let j=y-5;j<y+5;j++){
            const start=4*(j*w+x-64+4*i);
            t+=Math.abs(p[start+8]-p[start]);
        }
        return t/320;
    }
    const a=contrast(80,180),b=contrast(320,180),c=contrast(560,180);
    const front=contrast(320,35),back=contrast(320,325),mid=contrast(320,120);
    const row={a,b,c,mid,front,back,dx,dy,D,f};
    console.log("optical chart",Object.values(row).map(x=>x.toFixed(4)).join(' '));
    return row;
}
const sand=photo([-.31,-3.7,2.4]),straight=photo([-.31,-3.7,2.4],{tilt:0});
const closed=photo([-.31,-3.7,2.4],{stop:16});
const tilted=photo([0,0,2.4],{tilt:-4}),parallel=photo([0,0,2.4],{tilt:0});
const near=photo([0,0,3.8],{tilt:0,focus:1/2.4});
const far=photo([0,0,1],{tilt:0,focus:1/2.4});
const city=photo([0,-.08,.055],{zoom:3}),wide=photo([0,-.08,.055]);
check(sand.b>80&&Math.min(sand.a,sand.c)>.96*sand.b,'focus fell off laterally');
check(sand.front<.71*sand.b&&sand.back<.71*sand.b&&sand.mid>sand.front,'need a smooth depth band');
check(sand.mid>straight.mid+5&&sand.dx<0&&sand.dy<0,'no automatic tilt');
check(closed.front>1.45*sand.front&&closed.back>1.45*sand.back,'iris inactive');
check(tilted.front<.5*parallel.front&&tilted.b>.96*parallel.b,'tilt does not rotate object plane');
check(Math.abs(tilted.dy*tilted.f-Math.sin(4*Math.PI/180))<.001,'Scheimpflug angle');
check(Math.abs(1/parallel.f-(.55*16/9/.018+2.4))<.1,'thin lens conjugates');
check(Math.abs(far.b-near.b)<4&&near.b<.7*parallel.b,'unequal defocus in dioptres');
check(city.dy>0&&city.f>2.95*wide.f&&city.front<.72*wide.front,'missing reverse tilt on zoom');
console.log('tilt and shift chart passed');
window.done=true;
})().catch(e=>{console.error(e.message,e.stack);window.fail=true})
"""


def run_probe(flight=False, exposure=False, approach=False, uhd=False, nebula=False, cloud_edge=False, surfaces=False, web=False, lab=False, optical=False, photo=False):
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtWidgets import QApplication
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings

    app = QApplication([])
    root = ROOT / "qml/components/engine"

    class Page(QWebEnginePage):
        def javaScriptConsoleMessage(self, level, message, line, source):
            print(message[:480], flush=True)
            if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
                app.exit(1)

    page = Page()
    if photo or lab=="hyperspace":
        # Worker rAF requires a composited surface even in an off-screen test.
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtCore import Qt
        frame = QWebEngineView()
        frame.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        frame.resize(1280, 720)
        frame.setPage(page)
        frame.show()
    page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)

    def check(code):
        if code:
            app.exit(0 if code == "done" else 2)
        else:
            QTimer.singleShot(60, poll)

    def poll():
        page.runJavaScript("window.fail?'bad':window.done?'done':''", check)

    def start(ok):
        if not ok:
            app.exit(3)
            return
        script = NEBULA if nebula else APPROACH if approach else FLIGHT if flight else EXPOSURE if exposure else PROBE
        if photo:
            script = PHOTO_WORKER
        if optical:
            script = OPTICAL_CHART
        if lab:
            script = {"hyperspace": LAB_HYPERSPACE, "sky": SKY_LAB}.get(lab, LAB_HISTORY)
        if web:
            script = COSMIC_WEB
        if surfaces:
            script = SURFACES
        if cloud_edge:
            script = CLOUD_EDGE
        if uhd:
            script = script.replace("const uhd=false;", "const uhd=true;")
        if flight and os.environ.get("GG_TEST_AQUARIUS_DEEP") == "1":
            script = script.replace("const deep=false;", "const deep=true;")
            if os.environ.get("GG_TEST_AQUARIUS_ATLAS") == "1":
                script = script.replace("const atlasRoute=false;", "const atlasRoute=true;")
        if flight and os.environ.get("GG_TEST_AQUARIUS_RIDER") == "1":
            script = script.replace("const withRider=false;", "const withRider=true;")
        page.runJavaScript(script.replace("import('./", "import('" + root.as_uri() + "/"))
        poll()

    page.loadFinished.connect(start)
    page.setVisible(True)
    url = QUrl.fromLocalFile(str(root / "RelationCloud.html"))
    if approach or lab or photo:
        page.load(url)
    else:
        page.setHtml("<!doctype html><title>Diffuse GI</title>", url)
    QTimer.singleShot(120000 if flight or photo or lab else 45000, lambda: app.exit(4))
    return app.exec()


@unittest.skipUnless(os.environ.get("GG_TEST_AQUARIUS_HD") == "1", "requires Qt WebEngine and WebGL2 HDR")
class DiffuseGPUTest(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("GG_TEST_AQUARIUS_FLIGHT") == "1", "requires pinned Aquarius")
    def test_planet_cloud_edge(self):
        self.check_gpu("--cloud-edge", "cloud edge 292")

    def test_planet_conditioned_web_rewind(self):
        self.check_gpu("--web", "cosmic rewind done")

    @unittest.skipUnless(os.environ.get("GG_TEST_AQUARIUS_FLIGHT") == "1", "requires pinned Aquarius")
    def test_planet_calendar_and_epoch_in_game_document(self):
        self.check_gpu("--lab", "lab calendar and epoch restored")

    @unittest.skipUnless(os.environ.get("GG_TEST_AQUARIUS_FLIGHT") == "1", "requires pinned Aquarius")
    def test_planet_hyperspace_in_game_document(self):
        self.check_gpu("--hyperspace", "hyperspace local lab and zoom verified")

    def test_planet_hyperspace_sky_pixels(self):
        self.check_gpu("--sky", "sky lab pixels")

    def test_planet_surface_motion(self):
        self.check_gpu("--surfaces", "surface motion")

    def test_nebula_volume_and_plasma(self):
        self.check_gpu("--nebula", "nebula parallax")

    @unittest.skipUnless(os.environ.get("GG_TEST_AQUARIUS_FLIGHT") == "1", "requires pinned Aquarius and hardware GPU")
    def test_planet_native_cloud_resolution(self):
        self.check_gpu("--uhd", "flight cloud pelarna 1280x720")

    @unittest.skipUnless(os.environ.get("GG_TEST_AQUARIUS_FLIGHT") == "1", "requires pinned Aquarius")
    def test_planet_approach_in_game_document(self):
        self.check_gpu("--approach", "approach andromeda")

    @unittest.skipUnless(os.environ.get("GG_TEST_AQUARIUS_FLIGHT") == "1", "requires pinned Aquarius")
    def test_planet_tilt_shift_on_beach(self):
        self.check_gpu("--photo", "photo band replay passed")

    def test_planet_tilt_shift_optical_chart(self):
        self.check_gpu("--optical", "tilt and shift chart passed")

    def test_solar_exposure(self):
        self.check_gpu("--exposure", "solar exposure 300")

    def test_colour_transfer_and_sun_visibility(self):
        self.check_gpu("--probe", "sun-only linear")

    @unittest.skipUnless(os.environ.get("GG_TEST_AQUARIUS_FLIGHT") == "1", "requires pinned Aquarius and hardware GPU timers")
    def test_planet_flight_budget(self):
        deep = os.environ.get("GG_TEST_AQUARIUS_DEEP") == "1"
        marker = "flight cartwheel / s10" if deep else "flight orion"
        if deep and os.environ.get("GG_TEST_AQUARIUS_ATLAS") == "1":
            marker = "flight modellstjärna 842835000000000000002"
        self.check_gpu("--flight", marker)

    def check_gpu(self, mode, marker):
        from backend.test_artifact_budget import ArtifactBudget

        with tempfile.TemporaryDirectory(prefix="gg-diffuse-") as scratch, ArtifactBudget(Path(scratch)) as storage:
            env = dict(os.environ, TEMP=scratch, TMP=scratch, TMPDIR=scratch)
            env["QTWEBENGINE_CHROMIUM_FLAGS"] = env.get("QTWEBENGINE_CHROMIUM_FLAGS", "") + " --disable-gpu-shader-disk-cache"
            flight = mode in ("--flight", "--uhd", "--cloud-edge", "--surfaces", "--web", "--lab", "--photo", "--hyperspace", "--sky")
            if flight:
                env["QTWEBENGINE_CHROMIUM_FLAGS"] += (
                    " --disable-background-timer-throttling --disable-renderer-backgrounding"
                    " --disable-backgrounding-occluded-windows"
                )
            result = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", __file__, mode],
                cwd=ROOT, timeout=135 if flight else 60, env=env, encoding="utf-8", errors="replace", capture_output=True,
            )
            storage.check_budget()
            self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-1800:])
            self.assertIn(marker, result.stdout)
            for line in result.stdout.splitlines():
                if mode in ("--probe", "--exposure") or line.startswith(("flight ", "crossing ", "approach ", "nebula ", "cloud edge ", "surface motion ", "cosmic rewind ", "lab calendar ", "photo band ", "sky lab ")):
                    print(line)


if __name__ == "__main__":
    if sys.argv[1:] == ["--hyperspace"]:
        sys.exit(run_probe(lab="hyperspace"))
    if sys.argv[1:] == ["--sky"]:
        sys.exit(run_probe(lab="sky"))
    if sys.argv[1:] in (["--probe"], ["--flight"], ["--exposure"], ["--approach"], ["--uhd"], ["--nebula"], ["--cloud-edge"], ["--surfaces"], ["--web"], ["--lab"], ["--optical"], ["--photo"]):
        sys.exit(run_probe(sys.argv[1] in ("--flight", "--uhd", "--cloud-edge", "--surfaces"), sys.argv[1] == "--exposure",
                           sys.argv[1] == "--approach", uhd=sys.argv[1] == "--uhd", nebula=sys.argv[1] == "--nebula",
                           cloud_edge=sys.argv[1] == "--cloud-edge", surfaces=sys.argv[1] == "--surfaces",
                           web=sys.argv[1] == "--web", lab=sys.argv[1] == "--lab", optical=sys.argv[1] == "--optical",
                           photo=sys.argv[1] == "--photo"))
    unittest.main()
