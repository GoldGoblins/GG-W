"""Separate pilot/map events and actual scaled geometry in isolated Qt processes."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]


class PilotViewTests(unittest.TestCase):
    def isolated(self, case):
        from backend.test_artifact_budget import ArtifactBudget
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as budget:
            root = str(budget.path)
            env = dict(os.environ, TEMP=root, TMP=root, QT_QPA_PLATFORM="offscreen",
                       QML_DISABLE_DISK_CACHE="1",
                       QTWEBENGINE_CHROMIUM_FLAGS="--use-angle=swiftshader --enable-unsafe-swiftshader "
                       "--enable-webgl --ignore-gpu-blocklist --disable-background-networking "
                       "--disable-gpu-shader-disk-cache")
            if case == "controls":
                env["QT_QUICK_BACKEND"] = "software"
            else:
                env.pop("QT_QUICK_BACKEND", None)
            run = subprocess.run([sys.executable, "-B", "-X", "utf8", __file__, case, root],
                                 cwd=PROJECT, env=env, text=True, encoding="utf-8",
                                 capture_output=True, timeout=115)
            budget.check_budget()
        self.assertFalse(budget.path.exists())
        self.assertEqual(run.returncode, 0, (run.stdout + run.stderr)[-2300:])

    def test_scale_and_map_input(self):
        self.isolated("controls")

    def test_scale_webgl(self):
        self.isolated("render")


def controls():
    from PySide6.QtGui import QGuiApplication,QWheelEvent
    from PySide6.QtCore import QUrl,QPointF,QPoint,Qt
    from PySide6.QtQml import QQmlEngine,QQmlComponent
    from PySide6.QtQuick import QQuickWindow,QQuickItem
    from PySide6.QtTest import QTest
    sys.path.insert(0, str(PROJECT))
    from backend.game_engine_mining_qt import MiningControl
    from PySide6.QtCore import QEventLoop,QTimer
    def wait_worker():
        loop=QEventLoop()
        QTimer.singleShot(100,loop.quit)
        loop.exec()
    app=QGuiApplication([]); eng=QQmlEngine()
    comp=QQmlComponent(eng,QUrl.fromLocalFile(str(Path('qml/components/engine/RelationCloudHud.qml').resolve())))
    assert comp.isReady(),comp.errorString()
    window=QQuickWindow();window.resize(1280,720)
    hud=comp.create();hud.setParentItem(window.contentItem());hud.setSize(window.size())
    events=[]
    hud.pilot.connect(lambda kind,x,y,key:events.append((kind,round(x,3),key)))
    hud.receive(json.dumps(dict(walking=True)))
    hud.receive(json.dumps({'instrument':dict(homeScale=.6,scale=.35,range='map',suggested=0)}))
    window.show();QTest.qWait(120)
    def obj(name):
        child=hud.findChild(QQuickItem,name)
        assert child and child.isVisible(),name
        return child
    def where(name):
        it=obj(name)
        return it.mapToScene(QPointF(it.width()/2,it.height()/2))
    def wheel(pt,expected):
        events.clear()
        e=QWheelEvent(pt,pt,QPoint(),QPoint(0,120),Qt.NoButton,Qt.NoModifier,Qt.ScrollUpdate,False)
        app.sendEvent(window,e)
        QTest.qWait(30)
        assert e.isAccepted() and len(events)==1 and events[-1][-1]==expected,(expected,events)
    wheel(where('pilotChart'),'zoom')
    wheel(where('pilotScale'),'world:zoom')
    hud.receive(json.dumps({'instrument':{'world':{'active':True,'suggested':6,'scale':.225,'range':'1 mm'}}}))
    QTest.qWait(50)
    wheel(where('pilotChart'),'zoom')
    assert abs(obj('pilotScale').property('value')-.225)<.001
    wheel(QPointF(690,340),'world:zoom')
    QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,QPoint(690,340))
    assert events[-1][-1]=='world:pick',events
    QTest.mouseClick(window,Qt.RightButton,Qt.NoModifier,QPoint(690,340))
    assert events[-1][-1]=='world:scoop',events
    QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,where('pilotScale').toPoint())
    assert events[-1][-1]=='world:scale',events
    def hidden(name):
        it=hud.findChild(QQuickItem,name)
        assert it and not it.isVisible(),name
    hidden('skyMode_both')
    hidden('skyCounts')
    obj('pilotProbe')
    def sky(mode,**extra):
        world=dict(active=True,scale=.99,skyMode=mode,canUndo=True,canRedo=True,**extra)
        hud.receive(json.dumps({'instrument':{'world':world}}))
        QTest.qWait(35)
        assert hud.property('starFieldActive')
        hidden('pilotProbe')
        for key in ('both','curve','universe','grid'):
            assert obj('skyMode_'+key).property('picked')==(key==mode)
    sky('both',field='0',loadedPoints=4096)
    def check_count(caption,reading):
        row=obj('currentSkyCount')
        assert row.property('caption')==caption
        assert ''.join(row.property('reading').split())==reading
    check_count('Urval · inlästa','4096')
    events.clear()
    QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,where('toggleSkyCounts').toPoint())
    hidden('currentSkyCount')
    QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,where('toggleSkyCounts').toPoint())
    check_count('Urval · inlästa','4096')
    assert not events,events
    sky('curve',field='0',loadedPoints=4096,orbit=[.5,.5,.16,0,0,.28],miningView=1)
    control=obj('hyperspaceMining').findChild(MiningControl)
    session=control.session
    assert not session.state['active']
    obj('miningLanes')
    for mode in ('miningShared','miningSolo'):
        QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,where(mode).toPoint())
        assert not obj('miningRun').isEnabled() and not session.state['active']
    QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,where('miningLocal').toPoint())
    for lanes in (100000,1000000,5000000000000,10000):
        QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,where('miningCapacity').toPoint())
        assert obj('hyperspaceMining').property('fleet')==lanes
        assert not session.state['active']
    QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,where('miningRun').toPoint())
    for _ in range(200):
        wait_worker()
        if session.state['total']>0 or not session.state['active']:break
    assert session.state['total']>=10000 and not session.state['live'],session.state['status']
    assert session.state['restored'] and session.state['pbitRows']>0
    sky('universe')
    hidden('skyMining')
    wait_worker()
    session.thread.join(3)
    assert not session.state['active']
    sky('both',field='0',loadedPoints=4096)
    assert not hud.findChild(QQuickItem,'hyperspaceMining')
    # The open panel must leave all grid cells and both sliders accessible.
    counts=obj('skyCounts')
    for w,h in [(480,270),(1280,720)]:
        window.resize(w,h);hud.setSize(window.size());QTest.qWait(30)
        edge=counts.mapToScene(QPointF(counts.width(),counts.height()))
        assert edge.x()<.17*w and edge.y()<obj('pilotScale').mapToScene(QPointF()).y(),edge
    for mode in ('curve','universe','grid','both'):
        QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,where('skyMode_'+mode).toPoint())
        assert events[-1][-1]=='world:'+mode,events
        if mode=='universe':
            sky(mode)
            check_count('Kurvlager','Dolt')
            hidden('nextStarField')
            hidden('curveCoordinates')
            obj('undoStars')
        elif mode=='grid':
            sky(mode,field='1',loadedPoints=384)
            check_count('Fält · inlästa','384')
            sky(mode,field='1',loadedPoints=4016,grid=dict(count=4016))
            check_count('Egna rutor','4016')
        else:
            sky(mode,field='0',loadedPoints=4096)
    QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,where('nextStarField').toPoint())
    assert events[-1][-1]=='world:field' and events[-1][1]==1,events
    for key,step in [('undoStars',-1),('redoStars',1)]:
        QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,where(key).toPoint())
        assert events[-1][-1]=='world:history' and events[-1][1]==step,events
    pair='x = '+'8'*78+'\ny = '+'7'*78
    sky('curve',field='0',coordinates=pair,loadedPoints=4096)
    check_count('Urval · inlästa','4096')
    coordinates=obj('curveCoordinates')
    assert coordinates.property('text')==pair
    assert coordinates.property('contentWidth')<=coordinates.width()
    assert coordinates.property('contentHeight')<=coordinates.height()
    hidden('copyPointAddress')
    address='@kurvpunkt '+'8'*78+' '+'7'*78
    sky('grid',field='0',coordinates=pair,pointAddress=address)
    obj('copyPointAddress')
    assert hud.findChild(QQuickItem,'pointAddressText').property('text')==address
    sky('universe')
    hidden('copyPointAddress')
    hud.setProperty('panel','m');QTest.qWait(35)
    hidden('skyMode_curve')
    hidden('skyCounts')
    wheel(where('pilotChart'),'zoom')
    QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,where('applyChartWorld').toPoint())
    assert any(e[-1]=='world:focus' for e in events),events
    window.hide();hud.setParentItem(None);hud.deleteLater();window.deleteLater();app.processEvents()


script = r"""const root=ENGINE;
const get=name=>import(root+'RelationCloud'+name+'.js');
(async()=>{
  const T=await import(root+'../../knowledge-cell/vendor/three.module.js');
  const {worldScale}=await get('WorldScale'),{horizon}=await get('Cosmos');
  const canvas=new OffscreenCanvas(480,270);
  const r=new T.WebGLRenderer({canvas,antialias:false,preserveDrawingBuffer:true});
  r.debug.onShaderError=(gl,p,vs,fs)=>{throw Error('shader '+gl.getProgramInfoLog(p)+gl.getShaderInfoLog(vs)+gl.getShaderInfoLog(fs));};
  const gl=r.getContext();
  const view={visitId:1,frame:[[1,0,0],[0,1,0],[0,0,1]],x:0,y:1,z:0,pitch:-.5,yaw:0};
  const state={view,epoch:performance.timeOrigin,frozen:true,cursor:0,coast:Array(48).fill(.25)};
  const {instrumentsFrame}=await get('StarChart'),{sceneAt}=await get('ChartSpace');
  const {cartography,chartCamera}=await get('ChartRelief');
  const map=cartography(canvas,()=>{},r);
  const original=JSON.stringify(view);
  for(const full of [false,true,false]){
      const sc=sceneAt(view,state.coast);
      const f=instrumentsFrame(sc,{full,W:480,H:270,style:1,w:54,pitch:.69,yaw:.59,pan:[0,0,0],zero:0});
      const cam=chartCamera(f,new T.PerspectiveCamera(),new T.OrthographicCamera());
      if(Boolean(cam.isPerspectiveCamera)!==full)throw Error('wrong camera');
      const v=[.1,.12,.19],projected=f.project(v),ndc=new T.Vector3(...v).project(cam);
      if(Math.hypot(projected[0]-240*(1+ndc.x),projected[1]-135*(1-ndc.y))>.001)
          throw Error('marker and camera disagree');
      map.draw(f);
      if(!map.pick(f,.5,.5))throw Error('centre miss');
      const corners=[[.03,.03],[.97,.03],[.03,.97],[.97,.97]];
      for(const [x,y] of corners){
          if(!!map.pick(f,x,y)!==full)throw Error('terrain extent '+[full,x,y]);
      }
  }
  map.close();
  let latest;
  const pilot=worldScale(r,state,[],()=>null,d=>latest=d,()=>state.view);
  function pilotZoom(width){
      pilot.input({key:'world:metres',x:Math.log10(width)});
      const start=performance.now();
      for(let i=1;i<8;i++){
          if(pilot.draw(start+i*205)||!latest?.native||!pilot.pose)
              throw Error('pilot replaced by chart at '+width);
      }
      return pilot.pose;
  }
  const home=pilotZoom(54),close=pilotZoom(30),far=pilotZoom(220);
  if(Math.abs(home.y-view.y)>.001||!(close.y<home.y&&far.y>home.y))throw Error('camera travel');
  pilot.input({key:'world:reset'});
  if(pilot.pose||JSON.stringify(view)!==original)throw Error('zoom displaced pilot');
  const mark={index:0,up:[0,1,0],h:0,extract:{kind:'quartz',source:'Sand'}};
  let info;
  const w=worldScale(r,state,[],()=>null,d=>{info=d;});
  let now=performance.now(),previous=null;
  function draw(){
      now+=201;
      if(!w.draw(now)||!info.active)throw Error('draw failed '+JSON.stringify(info));
  }
  function inspect(title){
    const rgba=new Uint8Array(480*270*4);gl.readPixels(0,0,480,270,gl.RGBA,gl.UNSIGNED_BYTE,rgba);
    const err=gl.getError();if(err)throw Error('gl '+err);
    let coverage=0;
    for(let i=0;i<rgba.length;i+=4)if(rgba[i]+rgba[i+1]+rgba[i+2]>65)coverage++;
    postMessage({title,coverage,range:info.range,info:info.info,note:info.note.slice(0,68)});
    if(title==='pick'&&!info.note.startsWith('1 korn lyft'))throw Error('pick');
    if(title==='scoop'&&!(parseInt(info.note)>3&&info.note.includes('korn lyfta')))throw Error('scoop');
    if(title==='plant'&&!info.info.includes('växtmodell'))throw Error('plant material');
    if(title==='sand')previous=rgba;
    if(title==='pick'&&!rgba.some((v,i)=>v!==previous[i]))throw Error('unchanged sand');
    if(coverage<8)throw Error('empty '+title);
  }
  function move(x,focus=mark){
    w.input({key:'world:focus',x,mark:focus});
    for(let i=0;i<5;i++)draw();
  }
  move(-2);inspect('sand');
  w.input({key:'world:pick',x:.5,y:.5});draw();inspect('pick');
  w.input({key:'world:pick',x:.58,y:.48});draw();
  w.input({key:'world:scoop',x:.5,y:.5});draw();inspect('scoop');
  w.input({key:'world:pick',x:.48,y:.51});draw();
  for(const x of [-9,-10,-14,-17,-23.06,1.3,7.3,12,Math.log10(2.36*horizon)]){move(x);inspect('log '+x);}
  let j=0;
  while(w.needsFrame(now+201)&&j++<135)draw();
  inspect('sample');
  if(!info.note.includes('4096')||info.loadedPoints!==4096)throw Error('incomplete sample');
  const {curveSample}=await get('Curve');
  const sample=curveSample(1);sample.extend(64);
  w.input({key:'world:level',x:6,point:sample.points[0]});draw();
  if(!info.note.includes('Punkt 1')||info.coordinates!=='x = '+sample.points[0].x+'\ny = '+sample.points[0].y)
      throw Error('point selection');
  const pair=info.coordinates;
  w.input({key:'world:turn',x:.17,y:.02});draw();
  if(info.coordinates!==pair)throw Error('point moved on rotation');
  function starPixels(){
      for(let j=0;j<20&&w.needsFrame(now+201);j++)draw();
      const rgba=new Uint8Array(480*270*4);
      gl.readPixels(0,0,480,270,gl.RGBA,gl.UNSIGNED_BYTE,rgba);
      return rgba;
  }
  const turned=starPixels();
  if(info.loadedPoints!==4096)throw Error('missing count on selection');
  w.input({key:'world:field',x:1});draw();
  if(info.field!=='1'||info.coordinates)throw Error('next field');
  w.input({key:'world:history',x:-1});draw();
  if(info.field!=='0'||info.coordinates!==pair||!info.canRedo)throw Error('undo field');
  if(starPixels().some((v,i)=>v!==turned[i]))throw Error('undo did not reproduce the star image');
  w.input({key:'world:history',x:-1});draw();
  if(!starPixels().some((v,i)=>v!==turned[i]))throw Error('undo rotation');
  w.input({key:'world:history',x:1});draw();
  if(starPixels().some((v,i)=>v!==turned[i]))throw Error('redo rotation');
  w.input({key:'world:history',x:1});draw();
  if(info.field!=='1'||info.coordinates||!info.canUndo)throw Error('redo field');
  w.input({key:'world:history',x:-1});draw();
  w.input({key:'world:level',x:6,field:12345678901234567890n});draw();
  if(info.field!=='12345678901234567890'||info.canRedo)throw Error('field precision or branch');
  w.input({key:'world:level',x:6});draw();
  if(info.field!=='0'||info.coordinates)throw Error('field overview');
  // Face-on, the projected ring lies outside the central web. Check
  // both regions of the framebuffer independently of the HUD labels.
  const both=starPixels(),zoom=info.scale;
  if(info.skyMode!=='both')throw Error('initial layers');
  function verifyLayers(mode,key='world:'+mode,x=0){
      w.input({key,x});draw();
      const pixels=starPixels();
      if(info.skyMode!==mode||info.scale!==zoom)throw Error('mode or zoom '+mode);
      if((info.field==null)!==(mode==='universe'))throw Error('hidden field '+mode);
      if(mode==='universe'?info.loadedPoints!=null:info.loadedPoints!==4096)throw Error('layer count '+mode);
      let centre=0,ring=0;
      for(let y=0;y<270;y++)for(let x=0;x<480;x++){
          const i=4*(y*480+x);
          if(pixels[i]+pixels[i+1]+pixels[i+2]<70)continue;
          const radius=Math.hypot(x-239.5,y-134.5);
          if(radius<60)centre++;
          if(radius>97&&radius<110)ring++;
      }
      if((mode==='curve'?centre!==0:centre<500)||(mode==='universe'?ring!==0:ring<100))
          throw Error('layers '+mode+' '+centre+' '+ring);
      return pixels;
  }
  verifyLayers('curve');
  verifyLayers('universe');
  verifyLayers('curve','world:history',-1);
  verifyLayers('universe','world:history',1);
  if(verifyLayers('both').some((v,i)=>v!==both[i]))throw Error('changed view on restoring both');
  w.input({key:'world:level',x:6,mining:true});draw();
  const orbit=info.orbit;
  if(info.miningView!==1||info.skyMode!=='curve'||orbit?.length!==6||!orbit.every(Number.isFinite))
      throw Error('missing mining camera');
  w.input({key:'world:turn',x:.15,y:.08});draw();
  if(!info.orbit.some((v,i)=>v!==orbit[i]))throw Error('mining camera did not rotate');
  w.input({key:'world:level',x:6,point:sample.points[0]});draw();
  w.input({key:'world:universe'});draw();
  if(info.coordinates||info.field!=null)throw Error('hidden point selection');
  w.input({key:'world:curve'});draw();
  if(info.coordinates!==pair)throw Error('lost point selection');
  const firstAddress=info.pointAddress;
  if(firstAddress!=='@kurvpunkt '+sample.points[0].x+' '+sample.points[0].y)throw Error('exact address');
  w.input({key:'world:grid'});draw();const gridPixels=starPixels();
  const cells=info.grid;
  if(info.loadedPoints!==cells?.count)throw Error('grid count');
  if(!cells||cells.count!==4096||cells.step<1||info.pointAddress!==firstAddress)throw Error('grid selection');
  const centres=new Set();
  for(let i=0;i<cells.count;i++){
      const x=Math.floor(cells.left+(i%cells.columns+.5)*cells.step);
      const y=Math.floor(cells.top+(Math.floor(i/cells.columns)+.5)*cells.step);
      if(x<0||x>=480||y<0||y>=270)throw Error('grid clipped');
      centres.add(y*480+x);
      const j=((269-y)*480+x)*4;
      if(i!==0&&gridPixels[j]<80)throw Error('unlit point '+i);
  }
  if(centres.size!==cells.count)throw Error('grid overlap');
  const addresses=new Set();
  for(const i of [0,96,97,cells.count-1]){
      const x=(cells.left+(i%cells.columns+.5)*cells.step)/480;
      const y=(cells.top+(Math.floor(i/cells.columns)+.5)*cells.step)/270;
      w.input({key:'world:pick',x,y});draw();
      if(!info.note.startsWith('Punkt '+(i+1)+' ')||!info.pointAddress)throw Error('cell hit '+i);
      addresses.add(info.pointAddress);
  }
  if(addresses.size!==4)throw Error('cell aliases');
  const last=info.pointAddress;
  const lastPair=info.coordinates;
  w.input({key:'world:curve'});draw();
  if(info.grid||info.pointAddress!==last)throw Error('ring return');
  w.input({key:'world:history',x:-1});draw();
  if(info.skyMode!=='grid'||info.pointAddress!==last)throw Error('grid undo');
  w.input({key:'world:pick',x:0,y:0});draw();
  if(info.pointAddress||info.coordinates)throw Error('grid deselect');
  w.input({key:'world:curve'});draw();
  const [,px,py]=last.split(' ');
  w.input({key:'world:level',x:6,point:{x:BigInt(px),y:BigInt(py)}});draw();
  if(info.coordinates!==lastPair||info.pointAddress!==last)throw Error('address round trip');
  const leaf={...mark,extract:{kind:'leaf',source:'leaf'}};
  for(const x of [-3,-4.32,-5.06,-7.77]){move(x,leaf);inspect('leaf '+x);}
  if(info.skyMode!=null)throw Error('sky controls at leaf scale');
  w.input({key:'world:reset'});if(w.active)throw Error('reset');
  const {visit}=await get('Planet');
  const v=visit('växt gräs');
  if(!v?.shoot)throw Error('plant');
  Object.assign(state.view,v,{visitId:2});
  w.input({key:'world:metres',x:Math.log10(v.shoot.distance)});
  for(let i=0;i<80;i++){draw();if(info.info.includes('växtmodell'))break;await new Promise(r=>setTimeout(r,50));}inspect('plant');
  postMessage('PASS');
})().catch(e=>postMessage('FAIL '+String(e.stack||e)));"""


def render(scratch):
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QUrl,QTimer
    from PySide6.QtWebEngineCore import QWebEnginePage,QWebEngineProfile,QWebEngineSettings
    app=QApplication([])
    profile=QWebEngineProfile()
    profile.setHttpCacheType(QWebEngineProfile.NoCache)
    class Page(QWebEnginePage):
        def javaScriptConsoleMessage(self,l,t,line,src):
            print(t[:540],flush=True)
            if t.startswith('PASS'):app.exit(0)
            if t.startswith('FAIL'):app.exit(1)
    page=Page(profile)
    page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls,True)
    page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls,False)
    page.settings().setAttribute(QWebEngineSettings.WebGLEnabled,True)
    root=Path('qml/components/engine').resolve().as_uri()+'/'
    (scratch/'scene.js').write_text(script.replace('ENGINE',json.dumps(root)),encoding='utf-8')
    path=scratch/'view.html'
    path.write_text("""<script>let worker=new Worker('./scene.js',{type:'module'});worker.onmessage=e=>console.log(typeof e.data==='string'?e.data:JSON.stringify(e.data));worker.onerror=e=>console.error('FAIL '+e.message+' '+e.lineno);</script>""",encoding='utf-8')
    page.load(QUrl.fromLocalFile(str(path)))
    QTimer.singleShot(100000,lambda:app.exit(2))

    code=app.exec()
    page.deleteLater();app.processEvents()

    return code


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "controls":
        controls()
    elif len(sys.argv) == 3 and sys.argv[1] == "render":
        sys.exit(render(Path(sys.argv[2])))
    else:
        unittest.main()
