"""Exercise the embedded chat with a controlled worker or the optional real Qwen assets."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]
QUESTIONS = [
    ["Vad är Sveriges huvudstad? Svara med bara namnet.","stockholm"],
    ["Skriv bara resultatet av 37 + 25.","62"],
    ["Vilken planet kallas den röda planeten? Ett ord.","mars"],
    ["Översätt ordet 'window' till svenska. Ett ord.","fönster"],
    ["Svara med endast nästa heltal i följden 4, 8, 12, 16.","20"],
    ["Vad är motsatsen till norr? Svara med ett ord.","söder|syd"],
    ["Skriv ordet katt i plural. Bara ordet.","katter"],
    ["Lina står före Bo i kön. Vem står först? Svara med endast namnet.","lina"]
]


class LogiklabbChatTests(unittest.TestCase):
    def run_page(self, mode):
        from backend.test_artifact_budget import ArtifactBudget
        with tempfile.TemporaryDirectory() as tmp, ArtifactBudget(Path(tmp)) as budget:
            root = str(budget.path)
            env = dict(os.environ, TEMP=root, TMP=root, QT_QPA_PLATFORM="offscreen", QML_DISABLE_DISK_CACHE="1",
                       QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu-compositing --use-angle=swiftshader "
                       "--enable-unsafe-swiftshader --enable-webgl --ignore-gpu-blocklist "
                       "--disable-background-networking --disable-gpu-shader-disk-cache")
            with subprocess.Popen([sys.executable, "-B", "-X", "utf8", __file__, mode], cwd=PROJECT,
                                  env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                  encoding="utf-8", errors="replace") as process:
                try:
                    for _ in range(100):
                        try:
                            output, errors = process.communicate(timeout=5)
                            break
                        except subprocess.TimeoutExpired:
                            budget.check_budget()
                    else:
                        self.fail("Logiklabb page timed out")
                finally:
                    if process.poll() is None:
                        process.kill()
            budget.check_budget()
        self.assertFalse(budget.path.exists())
        self.assertEqual(process.returncode, 0, (output + errors)[-900:])
        self.assertIn("CHAT PASS", output)
        if mode in ('real','teacher'):
            print(output.strip())

    @unittest.skipUnless(os.environ.get("GG_TEST_LOGIKLABB_DISTILL") == "1", "requires optional local Qwen3 assets")
    def test_repeat_dialogue_teacher_in_logiklabb(self):
        self.run_page("teacher")

    def test_isolation_and_lifecycle(self):
        self.run_page("controls")

    @unittest.skipUnless(os.environ.get("GG_TEST_LOGIKLABB_QWEN") == "1", "requires optional local Qwen3 assets")
    def test_real_swedish_questions(self):
        self.run_page("real")


TEACHER_SCRIPT = r"""
(async () => {
    const worker=new Worker(new URL('./RelationCloudQwenWorker.js',location.href),{type:'module'});
    try {
        const {dialogueProbes}=await import(new URL('./RelationCloudDistillation.js',location.href));
        const rows=dialogueProbes();
        let same=0,correct=0;
        for(const row of rows){
            const reply=await new Promise((ok,no)=>{
                worker.onerror=()=>no(Error('worker'));
                worker.onmessage=({data})=>data.type==='lesson'?ok(data.answer):no(Error('lesson'));
                worker.postMessage({type:'lesson',prompt:row.prompt});
            });
            const answer=String(reply).trim().match(/^([1-7])[.!]?$/)?.[1];
            if(answer===row.expected)correct++;
            if(answer===row.received)same++;
        }
        const ok=rows.length===50&&same===rows.length;
        console.log('CHAT '+(ok?'PASS':'FAIL')+' · '+same+'/'+rows.length+' repeated · '+correct+' correct');
    }catch{ console.log('CHAT FAIL · teacher'); }
    finally{ worker.terminate(); }
})();
"""

SCRIPT = r"""
(async () => {
    const assert = (ok, name) => { if (!ok) throw Error(name); };
    const el = key => document.getElementById('qwen-' + key);
    const wait = async f => {
        for(let i=0; i<1800; ++i) {
            if(f()) return;
            await new Promise(resolve => setTimeout(resolve,100));
        }
        throw Error('timeout');
    };
    try {
        await wait(() => window.ggRelationCloud);
        assert(window.ggRelationCloud.status().ready, 'cloud failed to load');
        const panel = el('panel'), input = el('prompt'), log = el('log');
        assert(!panel.open && el('stop').disabled && panel.offsetWidth > 100, 'panel unavailable');
        const send = prompt => {
            input.value = prompt;
            input.dispatchEvent(new Event('input'));
            input.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}));
            assert(input.readOnly && !el('stop').disabled, 'submit');
        };
        const questions = TEST_CASES;
        if (questions) {
            panel.open = true;
            let hits = 0;
            for (const [question, expected] of questions) {
                send(question);
                await wait(() => !input.readOnly);
                assert(!el('stop').disabled && !input.value && log.childElementCount === 1,'inference');
                const text = log.lastElementChild.lastElementChild.textContent;
                const actual = text.toLowerCase().trim().replace(/^[\s"'*]+|[\s"'*.!?]+$/g,'');
                hits += Number(expected.split('|').includes(actual));
                el('clear').click();
            }
            el('stop').click();
            assert(hits > 0, 'no exact matches');
            console.log('CHAT PASS ' + hits + '/' + questions.length);
            return;
        }
        let created = 0, running;
        const Original = window.Worker;
        window.Worker = class {
            constructor(url, options) {
                if (!url.href.endsWith('/RelationCloudQwenWorker.js')) return new Original(url, options);
                assert(url.protocol === 'file:' && options.type === 'module', 'unexpected worker');
                running = this;
                ++created;
            }
            postMessage(data) { this.request = structuredClone(data); }
            emit(type, text) { this.onmessage({data:{type,text,prior:0}}); }
            terminate() { this.stopped = true; }
        };
        panel.open = true;
        await new Promise(r=>setTimeout(r,25));
        assert(created === 0, 'eager start');
        await wait(()=>window.ggRelationCloud.geometricStatus().modelFocus?.student);
        assert(document.getElementById('geom-student-sources').textContent.includes('33/50'),'teacher attribution');
        for (const [q,expected] of [['hej','Hej!'],['Tack så mycket','Varsågod!'],['Vad är 37 plus 25?','62']]) {
            input.value = q;
            input.dispatchEvent(new Event('input'));
            el('send').click();
            assert(!input.readOnly && input.value === '' && created===0,'direct answer should finish in the same event');
            assert(log.lastElementChild.lastElementChild.textContent===expected,'wrong direct answer');
            assert(el('status').textContent.includes('Snabbsvar') && el('time').textContent.includes('ms'),'source and time');
        }
        el('clear').click();
        assert(log.hidden && el('time').textContent==='—','clear fast answers');
        for (let n=0; n<5; ++n) {
            send('Test ' + n);
            assert(running.request.history.length === Math.min(n,3), 'history length');
            running.emit('generating');
            running.emit('text','<b>test</b>');
            running.emit('done');
        }
        assert(!log.querySelector('b') && log.childElementCount === 4 && created === 1, 'unsafe output or leak');
        el('clear').click();
        send('New');
        assert(!running.request.history.length, 'history not cleared');
        const first = running;
        el('stop').click();
        first.emit('text','late');
        assert(first.stopped && log.hidden && input.value === 'New','late callback');
        send('Retry');
        running.onmessage({data:{type:'error',stage:'load'}});
        assert(running.stopped && !input.readOnly && el('status').textContent.includes('filerna'), 'missing assets');
        send('Collapse');
        panel.open=false;
        await wait(()=>running.stopped);
        panel.open=true;
        send('Leave');
        window.ggRelationCloud.setActive(false);
        assert(running.stopped && el('stop').disabled && !input.readOnly, 'inactive');
        console.log('CHAT PASS');
    } catch (e) { console.log('CHAT FAIL ' + e.message); }
})()
"""


def run(mode):
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtWidgets import QApplication
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
    from PySide6.QtWebEngineWidgets import QWebEngineView
    app = QApplication([])
    profile = QWebEngineProfile()
    profile.setHttpCacheType(QWebEngineProfile.NoCache)

    class Page(QWebEnginePage):
        def javaScriptConsoleMessage(self, level, text, line, source):
            if text.startswith("CHAT "):
                print(text, flush=True)
                app.exit(0 if text.startswith("CHAT PASS") else 1)

    page = Page(profile)
    page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
    page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, False)
    page.settings().setAttribute(QWebEngineSettings.WebGLEnabled, True)
    view = QWebEngineView()
    view.setPage(page)
    view.resize(1280, 790)
    view.show()
    script = TEACHER_SCRIPT if mode == 'teacher' else SCRIPT.replace("TEST_CASES", json.dumps(QUESTIONS if mode == "real" else None))
    page.loadFinished.connect(lambda ok: page.runJavaScript(script) if ok else app.exit(3))
    page.load(QUrl.fromLocalFile(str(PROJECT / "qml/components/engine/RelationCloud.html")))
    QTimer.singleShot(480000 if mode in ("real","teacher") else 30000, lambda: app.exit(2))
    code = app.exec()
    view.close()
    view.deleteLater()
    page.deleteLater()
    app.processEvents()
    return code


if __name__ == "__main__":
    if sys.argv[-1] in ("real", "controls", "teacher"):
        sys.exit(run(sys.argv[-1]))
    unittest.main()
