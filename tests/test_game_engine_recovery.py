"""Logiklabb file recovery. Set GG_VERIFY_RECOVERY=1 for the full GG source pass."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT = Path(__file__).resolve().parents[1]
ENGINE = PROJECT / 'qml/components/engine'
NODE = shutil.which('node')

IMPORTS = r"""
import assert from 'node:assert/strict';
import {layout,createRecovery,CHUNK} from './qml/components/engine/RelationCloudRecovery.js';
import {unpackAtlas} from './qml/components/engine/RelationCloudAtlasModel.js';
import {manifest,packedProfile,packProfile,unpackProfile,fold,tritsAt,readTritAddress,predictSlot} from './qml/components/engine/RelationCloudRecoveryModel.js';
import {isRecoveryCommand} from './qml/components/engine/RelationCloudRecoveryPanel.js';
const record=Uint8Array.from(atob(packedProfile),c=>c.charCodeAt(0));
const code=unpackProfile(record);
"""


@unittest.skipUnless(NODE, 'Node required for the packaged JavaScript')
class RecoveryTests(unittest.TestCase):
    def run_js(self, test):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as budget:
            env = dict(os.environ, TEMP=str(budget.path), TMP=str(budget.path))
            proc = subprocess.run([NODE, '--input-type=module', '-'], input=IMPORTS + test,
                                  cwd=PROJECT, env=env, encoding='utf-8', timeout=30, capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stderr[-1400:])
            budget.check_budget()

    def test_weights_without_source_and_every_single_trit_change(self):
        self.run_js(r"""
assert.equal(record.length,512);
assert.deepEqual(tritsAt(readTritAddress(record)),record);
assert.deepEqual(packProfile(code,unpackAtlas(record).field),record);
for(const weights of [new Uint8Array(512),new Uint8Array(512).fill(255),
        Uint8Array.from({length:512},(_,i)=>i),Uint8Array.from({length:512},(_,i)=>i?128:0)]){
    assert.deepEqual(unpackProfile(packProfile(weights)),weights);
}
assert.throws(()=>packProfile(Uint8Array.from({length:512},(_,i)=>i%2*128)),/ryms inte/);
assert.throws(()=>unpackProfile(record.slice(1)),/längd/);
for(let i=0;i<2048;i++){
    const shift=(i&3)*2,j=i>>2,initial=(record[j]>>shift)&3;
    for(let v=0;v<=3;v++)if(v!==initial){
        const damaged=record.slice();
        damaged[j]=(record[j]&~(3<<shift))|(v<<shift);
        assert.throws(()=>unpackProfile(damaged));
    }
}
""")

    def test_model_stars_without_catalogue_and_after_loading(self):
        self.run_js(r"""
import * as C from './qml/components/engine/RelationCloudCosmos.js';
import {survey,installSurvey} from './qml/components/engine/RelationCloudSurvey.js';
import {readSky} from './qml/components/engine/RelationCloudAtlasModel.js';
import {createPopulation} from './qml/components/engine/RelationCloudModelStars.js';
import {readFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
assert.equal(survey,null);
const sky=readSky(unpackAtlas(record).field);
const population=createPopulation(sky);
for(const i of [0,31,32,sky.count-1]){
    const root=population.root(i,C.ly,C.world);
    assert.equal(population.nearest(root.xyz,1),i);
}
const first=C.approach('modellstjärna 1');
const ids=[1n,9007199254740992n,9007199254740993n,10n**24n];
const paths=new Set();
for(const id of ids){
    const name='modellstjärna '+id;
    const view=C.approach(name),o=view.space.deep;
    assert.equal(o.name,name);
    assert.match(o.info,/512-byteprofilen/);
    assert.equal(o.path.length,5);
    paths.add(JSON.stringify(o.path));
    const fields=C.localFields(view.space);
    assert.equal(fields.at(-1).field.point(o.slot).index,o.index);
    assert.equal(C.pickLight(view,0,0).index,o.index);
    assert.ok(C.localPhysics(view.space).gravity.every(Number.isFinite));
    assert.ok(!C.localFields({...view.space,model:false}).some(v=>v.field.model));
}
assert.equal(paths.size,ids.length);
assert.deepEqual(C.lookup('modellstjärna 1'),first.space.deep);
assert.ok(!C.lookup('modellstjärna '+(10n**24n+1n)));
assert.equal(survey,null);
const data=gunzipSync(readFileSync('./qml/components/engine/RelationCloudSurvey.bin'));
installSurvey(data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength),true);
assert.equal(sky.count,survey.nuclei.length);
const withSurvey=C.lookup('modellstjärna 1');
assert.equal(withSurvey.root.modelOrdinal,undefined);
assert.notDeepEqual(withSurvey.p,first.space.deep.p);
// The old view must retain its own frame even after a catalogue is mounted.
const original=C.localFields(first.space).find(entry=>entry.o.index===first.space.deep.fieldIndex);
assert.deepEqual(original.field.point(0).path,first.space.deep.path);
assert.equal(C.pickLight(first,0,0).index,first.space.deep.index);
""")

    def test_repeated_prediction_slots_do_not_preserve_file_order(self):
        self.run_js(r"""
import {readFileSync} from 'node:fs';
const name='RelationCloudSurvey.js',group=manifest.find(row=>row[0]===name)[2];
const original=readFileSync('./qml/components/engine/'+name);
const changed=Uint8Array.from(original);
const counts=bytes=>{
    const table=new Uint32Array(65536);
    for(let i=0;i<bytes.length;i++)table[predictSlot(group,i)*256+bytes[i]]++;
    return table;
};
let independent=0;
for(let base=8;base+16<=changed.length;base+=16){
    for(let i=base;i<base+8;i++){
        if(changed[i]===changed[i+8])continue;
        assert.equal(predictSlot(group,i),predictSlot(group,i+8));
        [changed[i],changed[i+8]]=[changed[i+8],changed[i]];
        independent++;
    }
}
assert.ok(independent>3246);
assert.ok(!original.equals(changed));
assert.deepEqual(counts(original),counts(changed));
""")

    def test_portable_layout_and_reversible_addresses(self):
        self.run_js(r"""
const original=layout(),last=3n**2048n-1n;
assert.equal(code.length,512);
assert.equal(original.files.length,525);
assert.equal(new Set(manifest.map(r=>r[0])).size,525);
assert.equal(original.total,11381729984);
assert.ok(isRecoveryCommand('@återställ')&&isRecoveryCommand('@aterstall'));
assert.ok(!isRecoveryCommand('@strand'));
for(const index of [original,layout((name,n)=>n+1)]){
    for(const {id,name,size,group} of index.files){
        assert.match(name,/^(guest\/)?[\w.-]+$/);
        assert.ok(!name.includes('..')&&group>=0&&group<16);
        for(const offset of [0,size-1]){
            const key=index.address(id,offset);
            assert.deepEqual(index.locate(key),{id,offset});
        }
        assert.throws(()=>index.address(id,size));
    }
    assert.equal(index.address(0,0),0n);
    assert.equal(index.address(524,index.files[524].size-1),last);
    assert.throws(()=>index.locate(1n));
    assert.throws(()=>index.locate(last+1n));
}
assert.equal(readTritAddress(tritsAt(last)),last);
assert.throws(()=>readTritAddress(new Uint8Array(512).fill(255)));
assert.throws(()=>layout(()=>0));
""")

    def test_predictions_directly_against_original_bytes_and_tails(self):
        self.run_js(r"""
for(let group=0;group<16;group++)for(const start of [0,512,1023*512,CHUNK]){
    for(const n of [1,7,8,511,512,513,1539]){
        const bytes=Uint8Array.from({length:n},(_,i)=>i*31+group);
        const residual=new Uint8Array(n),out=new Uint8Array(n);
        fold(bytes,residual,code,group,start,false);
        fold(residual,out,code,group,start,true);
        assert.deepEqual(out,bytes);
        const predicted=new Uint8Array(n);
        fold(new Uint8Array(n),predicted,code,group,start,true);
        let matches=0;
        for(let i=0;i<n;i++){
            assert.equal(predicted[i],code[predictSlot(group,start+i)]);
            matches+=Number(predicted[i]===bytes[i]);
        }
        assert.equal(residual.filter(x=>x===0).length,matches);
    }
}
""")

    def test_chunk_boundary_source_errors_and_disconnected_model(self):
        self.run_js(r"""
const index=layout(name=>name===manifest[0][0]?CHUNK+7:512);
const read=async(file,a,b)=>{
    assert.ok(b-a<=CHUNK);
    const v=Uint8Array.from({length:b-a},(_,i)=>code[predictSlot(file.group,a+i)]);
    if(file.id===0&&b===file.size)v[v.length-1]^=1;
    return v;
};
const r=createRecovery(index,read);
try{
    const first=await r.preview(0,0),tail=await r.preview(0,CHUNK+6);
    assert.equal(first.restored[0],first.predicted);
    assert.equal(tail.restored.length,7);
    assert.equal(tail.restored[6],tail.predicted^1);
    const stats=await r.verify();
    assert.equal(stats.good,525);
    assert.equal(stats.checked,index.total);
    assert.equal(stats.correct,index.total-1);
    assert.equal(stats.matched,524);
}finally{r.close();}
const short=createRecovery(index,async()=>new Uint8Array(1));
await assert.rejects(short.verify(),/Ofullständig/);
short.close();
const detached=createRecovery(index,null);
assert.equal((await detached.preview(0,0)).restored,undefined);
await assert.rejects(detached.verify(),/Anslut/);
detached.close();
""")


@unittest.skipUnless(os.environ.get('GG_VERIFY_RECOVERY') == '1', 'opt-in offline WebEngine scan')
class DesktopRecoveryTests(unittest.TestCase):
    def test_desktop_panel_and_all_files(self):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as budget:
            env = dict(os.environ, TEMP=str(budget.path), TMP=str(budget.path),
                       QT_QPA_PLATFORM='offscreen', QML_DISABLE_DISK_CACHE='1',
                       QTWEBENGINE_CHROMIUM_FLAGS='--use-angle=swiftshader --enable-unsafe-swiftshader '
                       '--enable-webgl --ignore-gpu-blocklist --disable-gpu-compositing '
                       '--disable-background-timer-throttling --disable-background-networking '
                       '--disable-gpu-shader-disk-cache')
            env.pop('QT_QUICK_BACKEND', None)
            with subprocess.Popen([sys.executable, '-B', '-m', 'tests.test_game_engine_recovery', '--web'],
                                  cwd=PROJECT, env=env) as proc:
                try:
                    while proc.poll() is None:
                        try:
                            proc.wait(timeout=4)
                        except subprocess.TimeoutExpired:
                            budget.check_budget()
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
                self.assertEqual(proc.returncode, 0)
                budget.check_budget()


def web_check():
    import shiboken6
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QUrl, QTimer
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
    from PySide6.QtWebEngineWidgets import QWebEngineView

    app = QApplication(['GG local recovery check'])
    profile = QWebEngineProfile()
    profile.setHttpCacheType(QWebEngineProfile.NoCache)

    class Page(QWebEnginePage):
        def javaScriptConsoleMessage(self, level, msg, line, source):
            if msg.startswith(('RECOVERY OK ', 'RECOVERY ERROR ')):
                print(msg[:450], flush=True)
                app.exit(0 if msg.startswith('RECOVERY OK ') else 1)

    page = Page(profile)
    page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
    page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, False)
    page.settings().setAttribute(QWebEngineSettings.WebGLEnabled, True)
    view = QWebEngineView()
    view.setPage(page)
    view.resize(1440, 920)
    view.show()
    script = r"""
(async()=>{
    const el=name=>document.getElementById('restore-'+name);
    const check=(ok,message)=>{if(!ok)throw Error(message);};
    async function wait(f){
        while(!f())await new Promise(r=>setTimeout(r,150));
        check(el('state').dataset.error!=='true',el('state').textContent);
    }
    try{
        await wait(()=>window.ggRelationCloud?.status().ready);
        const input=document.getElementById('geom-context-prompt');
        input.value='@återställ';
        input.dispatchEvent(new Event('input',{bubbles:true}));
        input.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true,cancelable:true}));
        const idle=()=>wait(()=>el('stop').disabled);
        await idle();
        check(el('all').offsetWidth>0&&!el('all').disabled&&el('file').length===525,'Panel');
        el('read').click();await idle();
        const first=el('point').textContent;
        check(first.includes('Återställt'),'First byte');
        el('file').selectedIndex=524;el('file').dispatchEvent(new Event('change'));
        el('offset').value=el('offset').max;
        el('read').click();await idle();
        check(BigInt(el('key').value)===3n**2048n-1n,'Last address');
        el('key').value='0';el('go').click();await idle();
        check(el('point').textContent===first,'Return to first byte');
        el('none').click();await idle();
        el('read').click();await idle();
        check(el('all').disabled&&el('point').textContent.includes('Ingen källjämförelse'),'Detached');
        el('bundled').click();await idle();
        el('all').click();el('stop').click();
        check(el('state').textContent.startsWith('Avbrutet'),'Cancel');
        el('bundled').click();await idle();
        el('all').click();await idle();
        check(el('progress').value===el('progress').max&&el('count').textContent.includes('525 / 525'),'Partial');
        console.log('RECOVERY OK '+['source','state','count','model'].map(name=>el(name).textContent).join(' · '));
    }catch(error){console.log('RECOVERY ERROR '+error.message);}
})();
"""
    page.loadFinished.connect(lambda ok: page.runJavaScript(script) if ok else app.exit(2))
    page.load(QUrl.fromLocalFile(str(ENGINE / 'RelationCloud.html')))
    QTimer.singleShot(600000, lambda: app.exit(3))
    result = app.exec()
    shiboken6.delete(view)
    shiboken6.delete(page)
    shiboken6.delete(profile)
    return result


if __name__ == '__main__':
    if sys.argv[1:] == ['--web']:
        sys.exit(web_check())
    unittest.main()
