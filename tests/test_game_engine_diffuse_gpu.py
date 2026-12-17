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
window.done=true;
})().catch(e=>{console.error(e.message,e.stack);window.fail=true})
"""


# Exercise the real key listener and the production display loop in the
# same WebEngine context. A hidden Qt page cannot rely on browser RAF.
FLIGHT = r"""
(async()=>{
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
if(!nav.visit('varg'))throw Error('missing wolf');
started=true;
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
let segment='varg',warm=2,samples=0;
let moving=false;
self.postMessage=data=>{
    if(!data.frames||window.done)return;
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
        throw Error('missing space pose or GPU timestamps');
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
        if(segment==='orion'){window.done=true;return;}
        segment=segment==='strand'?'sol':'orion';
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


def run_probe(flight=False):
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
        script = FLIGHT if flight else PROBE
        if flight and os.environ.get("GG_TEST_AQUARIUS_RIDER") == "1":
            script = script.replace("const withRider=false;", "const withRider=true;")
        page.runJavaScript(script.replace("import('./", "import('" + root.as_uri() + "/"))
        poll()

    page.loadFinished.connect(start)
    page.setVisible(True)
    page.setHtml("<!doctype html><title>Diffuse GI</title>", QUrl.fromLocalFile(str(root / "RelationCloud.html")))
    QTimer.singleShot(120000 if flight else 45000, lambda: app.exit(4))
    return app.exec()


@unittest.skipUnless(os.environ.get("GG_TEST_AQUARIUS_HD") == "1", "requires Qt WebEngine and WebGL2 HDR")
class DiffuseGPUTest(unittest.TestCase):
    def test_colour_transfer_and_sun_visibility(self):
        self.check_gpu("--probe", "sun-only linear")

    @unittest.skipUnless(os.environ.get("GG_TEST_AQUARIUS_FLIGHT") == "1", "requires pinned Aquarius and hardware GPU timers")
    def test_planet_flight_budget(self):
        self.check_gpu("--flight", "flight orion")

    def check_gpu(self, mode, marker):
        from backend.test_artifact_budget import ArtifactBudget

        with tempfile.TemporaryDirectory(prefix="gg-diffuse-") as scratch, ArtifactBudget(Path(scratch)) as storage:
            env = dict(os.environ, TEMP=scratch, TMP=scratch, TMPDIR=scratch)
            env["QTWEBENGINE_CHROMIUM_FLAGS"] = env.get("QTWEBENGINE_CHROMIUM_FLAGS", "") + " --disable-gpu-shader-disk-cache"
            if mode == "--flight":
                env["QTWEBENGINE_CHROMIUM_FLAGS"] += (
                    " --disable-background-timer-throttling --disable-renderer-backgrounding"
                    " --disable-backgrounding-occluded-windows"
                )
            result = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", __file__, mode],
                cwd=ROOT, timeout=135 if mode == '--flight' else 60, env=env, encoding="utf-8", errors="replace", capture_output=True,
            )
            storage.check_budget()
            self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-1800:])
            self.assertIn(marker, result.stdout)
            for line in result.stdout.splitlines():
                if mode == "--probe" or line.startswith(("flight ", "crossing ")):
                    print(line)


if __name__ == "__main__":
    if sys.argv[1:] in (["--probe"], ["--flight"]):
        sys.exit(run_probe(sys.argv[1] == "--flight"))
    unittest.main()
