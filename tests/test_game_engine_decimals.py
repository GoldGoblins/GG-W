"""Decimal register, arithmetic parity and interaction in the real Logiklabb view."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]

CORE = r"""
import fs from 'node:fs';
import {strict as assert} from 'node:assert';
import {decimalAddress,decimalWindow,cycleAddress,locateDecimal,decimalProof,END,TARGET,
    PAGE,unpackPage} from './qml/components/engine/RelationCloudDecimals.js';
import {digitStream} from './qml/components/engine/RelationCloudDecimalStream.js';
import {calculateWindow,compareArithmetic} from './qml/components/engine/RelationCloudDecimalCompute.js';

const path=layer=>'qml/components/engine/RelationCloud'+layer+'.bin';
function read(layer,a,b){
    assert.ok(b-a<=PAGE);
    const fd=fs.openSync(path(layer),'r');
    try{
        const buf=Buffer.alloc(b-a);
        assert.equal(fs.readSync(fd,buf,0,buf.length,a),buf.length);
        return new Blob([buf]);
    }finally{fs.closeSync(fd);}
}
assert.ok(['DecimalPi','DecimalE'].reduce((n,k)=>n+fs.statSync(path(k)).size,0)<32*1024*1024);
assert.equal(decimalAddress('3^2048'),END);
assert.equal(decimalAddress('57 septiljoner'),57n*10n**42n);
assert.throws(()=>decimalAddress('0'));
assert.throws(()=>decimalAddress('-1'));
for(const n of [1n,977n,978n,8193n,12288n,20481n,TARGET,END,END+12288n]){
    const {turn,phase,position}=cycleAddress(n);
    assert.equal(turn*12288n+phase,n);
    assert.equal(position,n);
    const {page,slot}=locateDecimal(n);
    assert.equal(page*977n+BigInt(slot),n);
}
assert.equal(locateDecimal(TARGET).slot,840);
assert.equal(locateDecimal(END).slot,772);
for(const [key,n,initial] of [['pi',52561623,'14159265358979323846'],['e',10000000,'71828182845904523536']]){
    const peek=arg=>decimalWindow(key,String(arg),read);
    const head=await peek(1);
    assert.ok(head.digits.startsWith(initial));
    assert.equal(head.count,BigInt(n));
    const proof=decimalProof(key);
    assert.equal(proof.capacity,END.toString());
    assert.equal(proof.digits.length,977);
    const layer=key==='pi'?'DecimalPi':'DecimalE';
    const bytes=new Uint8Array(await read(layer,16,16+PAGE).arrayBuffer());
    assert.equal(unpackPage(bytes,key,0,977),proof.digits);
    bytes[33]^=1;
    assert.throws(()=>unpackPage(bytes,key,0,977),/Kontrollfel/);
    const cross=await peek(950);
    assert.equal(cross.digits,calculateWindow(key,950).digits);
    assert.equal((await peek(n)).digits,(await peek('sista')).digits.at(-1));
    assert.equal((await peek(n+1)).digits,null);
    assert.equal((await peek(END)).digits,null);
    assert.throws(()=>calculateWindow(key,TARGET),RangeError);
    const serial=digitStream(key),initialState=serial.state();
    const batch=serial.move(96);
    assert.equal(batch.digits,head.digits);
    serial.move(-96);
    assert.deepEqual(serial.state(),initialState);
    assert.equal(serial.move(96).digits,batch.digits);
    const trial=compareArithmetic(key,2000);
    assert.equal(trial.digits,(await peek(trial.start)).digits);
    assert.ok(trial.adds>0);
    if(key==='pi')assert.ok(trial.subs>0);
}
const pi=async start=>(await decimalWindow('pi',String(start),read)).digits;
assert.equal((await pi(8193))[0],'1');
assert.equal((await pi(20481))[0],'2');
assert.equal((await pi(57000000)),'9');
assert.equal((await pi(56999904)),null);
assert.equal((await pi(57000001)),null);
console.log('Decimal arithmetic PASS');
"""

VIEW = r"""
(async()=>{
    const wait=async f=>{
        for(let i=0;i<500;i++){
            if(f())return;
            await new Promise(resolve=>setTimeout(resolve,35));
        }
        throw Error("Timeout "+String(f));
    };
    const check=(v,name)=>{if(!v)throw Error(name);};
    const el=name=>document.getElementById('geom-context-'+name);
    const out=el('decimals'),pick=()=>out.querySelector('.decimal-pick');
    const button=name=>[...out.querySelectorAll('button')].find(x=>x.textContent===name);
    await wait(()=>window.ggRelationCloud?.status().ready);
    await wait(()=>!el('prompt').disabled);
    const send=async value=>{
        const old=out.firstChild;
        el('prompt').value=value;
        el('prompt').dispatchEvent(new Event('input'));
        el('resolve').click();
        await wait(()=>out.firstChild&&out.firstChild!==old&&!out.hidden);
    };
    await send('@pi');
    check(pick().textContent.includes('π · decimal 1 · 1'),'first pi');
    const canvas=out.querySelector('canvas');
    const key=k=>canvas.dispatchEvent(new KeyboardEvent('keydown',{key:'Arrow'+k}));
    key('Down');key('Right');
    check(pick().textContent.includes('e · decimal 2 · 1'),'select second e');
    button('Förstora').click();
    check(out.querySelector('.decimal-wide')&&canvas.getBoundingClientRect().width>0,'large view');
    button('Minska').click();
    button('Beräkna 96 siffror i vald ring').click();
    await wait(()=>out.textContent.includes('SUB ·')&&out.textContent.includes('återläst från XYZ'));
    check(out.textContent.includes('7182818284590452'),'worker e');
    const action=async title=>{
        const old=out.firstChild;
        button(title).click();
        await wait(()=>out.firstChild&&out.firstChild!==old);
    };
    button('Jämför vid decimal 100 000').click();
    await wait(()=>out.textContent.includes('96 av 96 lika'));
    await send('@pi 8193');
    const original=pick().textContent;
    check(original.replace(/\s/g,'').includes('8193·1'),'first turn');
    await action('Varv ›');
    check(pick().textContent.replace(/\s/g,'').includes('20481·2'),'second turn');
    await action('‹ Varv');
    check(pick().textContent===original,'return to first turn');
    await send('@pi 57000000');
    check(pick().textContent.replace(/\s/g,'').includes('57000000·9'),'run at 57M');
    await send('@pi 57 septiljoner');
    check(pick().textContent.includes('ej beräknad')&&pick().textContent.includes('Plats 840'),'symbolic digit');
    await send('@pi 3^2048');
    check(out.textContent.includes(String(3n**2048n)),'full position');
    await action('Varv ›');
    await action('‹ Varv');
    check(out.textContent.includes(String(3n**2048n)),'round trip to 978 digits');
    button('96 ›').click();
    await wait(()=>out.textContent.includes('96 decimaler klara'));
    check(out.textContent.includes('14159265358979'),'forward');
    button('‹ 96').click();
    await wait(()=>out.textContent.includes('0 decimaler klara'));
    await send('@e sista');
    check(out.textContent.includes('298561396705376'),'last e');
    button('×').click();
    check(out.hidden&&out.childElementCount===0,'close');
    console.log("TEST PASS");
})().catch(e=>console.log("TEST FAIL "+e.message+" "+e.stack));
"""


class DecimalAtlasTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js required")
    def test_arithmetic(self):
        self.check_process(["node", "--input-type=module", "-e", CORE])

    def test_scene_commands_and_reversal(self):
        self.check_process([sys.executable, "-X", "utf8", "-B", __file__, "page"])

    def check_process(self, command):
        from backend.test_artifact_budget import ArtifactBudget
        with tempfile.TemporaryDirectory() as tmp, ArtifactBudget(Path(tmp)) as budget:
            root = str(budget.path)
            env = dict(os.environ, TEMP=root, TMP=root, TMPDIR=root,
                       QT_QPA_PLATFORM="offscreen", QML_DISABLE_DISK_CACHE="1",
                       QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu-compositing --use-angle=swiftshader "
                       "--enable-unsafe-swiftshader --enable-webgl --ignore-gpu-blocklist "
                       "--disable-background-networking --disable-gpu-shader-disk-cache")
            run = subprocess.run(command, cwd=PROJECT, env=env, encoding="utf-8", errors="replace",
                                 capture_output=True, timeout=65)
            budget.check_budget()
            self.assertEqual(run.returncode, 0, (run.stdout + run.stderr)[-1200:])
            self.assertIn("PASS", run.stdout)


def run_page():
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtWidgets import QApplication
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
    from PySide6.QtWebEngineWidgets import QWebEngineView

    app = QApplication([])
    profile = QWebEngineProfile()
    profile.setHttpCacheType(QWebEngineProfile.NoCache)

    class Page(QWebEnginePage):
        def javaScriptConsoleMessage(self, level, text, line, source):
            if text.startswith("TEST "):
                print(text[:400], flush=True)
                app.exit(0 if text.startswith("TEST PASS") else 1)

    page = Page(profile)
    page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
    page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, False)
    page.settings().setAttribute(QWebEngineSettings.WebGLEnabled, True)
    view = QWebEngineView()
    view.setPage(page)
    view.resize(1280, 790)
    view.show()
    page.loadFinished.connect(lambda ok: page.runJavaScript(VIEW) if ok else app.exit(3))
    page.load(QUrl.fromLocalFile(str(PROJECT / "qml/components/engine/RelationCloud.html")))
    QTimer.singleShot(45000, lambda: app.exit(2))
    code = app.exec()
    view.close()
    view.deleteLater()
    page.deleteLater()
    app.processEvents()
    return code


if __name__ == "__main__":
    if sys.argv[-1] == "page":
        sys.exit(run_page())
    unittest.main()
