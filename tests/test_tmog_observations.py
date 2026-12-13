"""Frozen metric records, independent physical counters, and actual Qt inspection."""
from contextlib import ExitStack,contextmanager
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
MEASUREMENTS={}

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'backend/tmog_contract.py').is_file())
STAGE=Path(__file__).resolve().parents[1]
if not (STAGE/'backend/tmog_observation.py').is_file():STAGE=ROOT
sys.path.insert(0,str(ROOT))
import backend
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module);return module
observed=load('backend.tmog_observation',STAGE/'backend/tmog_observation.py')
metrics=load('backend.windows_telemetry',STAGE/'backend/windows_telemetry.py');backend.windows_telemetry=metrics
sampler_module=load('own036_sampler',STAGE/'backend/tmog_sampler.py')

def payload(stamp=10.,**extra):
 return dict(schema=metrics.SCHEMA,observation_source='own-control',sample_clock='monotonic_seconds',sampled_at={'cpu':stamp,'memory':stamp,'io':stamp,'gpu':stamp,'frequency':stamp},cpu_busy=0.,gpu_busy=25.,mem_pct=40.,mhz=3000.,disk_read_bps=1024.,disk_write_bps=0.,net_rx_bps=0.,net_tx_bps=2048.,**extra)

class FrozenObservationTests(unittest.TestCase):
 def test_core_graphs_transform_only_their_own_records_and_keep_raw_gaps(self):
  node=shutil.which('node')
  if not node:self.skipTest('Installed Node required for actual QML function check')
  source=STAGE/'qml/components/TmogSurface.qml'
  script=r'''
const fs=require('node:fs'),assert=require('node:assert/strict'),source=fs.readFileSync(process.argv[1],'utf8'),
 start=source.indexOf('    function coreHistory('),end=source.indexOf('    function arr(',start);
assert.ok(start>=0&&end>start);
const compile=new Function('root',source.slice(start,end)+';return coreHistory;');
let reads=0,transforms=0;const histories={};
for(let core=0;core<32;core++)histories['core_'+core]=Array.from({length:120},(_,i)=>({
 id:'source:core_'+core+':'+i,sampled_at:i/10,state:i%5===0?'STALE':'READY',value:i%7?core:0}));
const before=JSON.stringify(histories),empty=[0],root={emptyHist:empty,liveCoreHists:[[11,22]],
 observationRows(key){reads++;const rows=histories[key]||[];
  return {length:rows.length,map(callback){return rows.map(row=>{transforms++;return callback(row);});}};}};
const own=compile(root);
for(let core=0;core<32;core++)assert.deepEqual(own(core,core),histories['core_'+core].map(row=>row.state==='READY'?row.value:null));
assert.equal(reads,32,'one lookup per actual core, not all cores per delegate');
assert.equal(transforms,32*120,'record projection must grow linearly in core count');
assert.equal(JSON.stringify(histories),before,'display transforms cannot rewrite raw observations');
assert.equal(own(99,0),root.liveCoreHists[0]);assert.equal(own(99,1),empty);
const begin=source.indexOf('objectName:"tmogCoreHistory_"'),finish=source.indexOf('yMax: 100',begin),binding=source.slice(begin,finish);
assert.ok(begin>=0&&finish>begin);assert.match(binding,/values:\s*root\.coreHistory\(modelData\.id, index\)/);
assert.equal(binding.includes('root.arr("core_hist")'),false,'production delegates must use the single-core projection');
'''
  result=subprocess.run([node,'-e',script,str(source)],cwd=ROOT,capture_output=True,text=True,timeout=10,check=False)
  self.assertEqual(result.returncode,0,result.stderr[-5000:])
 def test_core_records_preserve_raw_identity_time_zero_and_gaps(self):
  history=observed.ObservationHistory();value=payload(cores=[0.,55.])
  first=history.add(value,now=10.)
  self.assertEqual((first['core_0']['value'],first['core_0']['unit'],first['core_0']['sampled_at']),(0.,'%',10.))
  self.assertEqual(first['core_1']['metric'],'core_1')
  for _ in range(100):self.assertEqual(history.add(value,now=10.2),first)
  self.assertEqual(len(history.snapshot()['core_0']),1)
  failed=history.add(dict(value,sample_errors={'cpu':'OSError'}),now=10.3)
  self.assertEqual(failed['core_0']['state'],'ERROR');self.assertEqual(failed['core_0']['sampled_at'],10.)
  missing=history.add(dict(value,cores=[],cpu_pending=True),now=10.4)
  self.assertEqual((missing['core_0']['value'],missing['core_0']['state']),(None,'PENDING'))
  stale=history.add(value,now=11.1);self.assertEqual(stale['core_1']['state'],'STALE')
  report=observed.report({'schema':'gg.tmog-chart-selection.v1','observations':[first['core_1']]})
  self.assertEqual(report['observations'],[first['core_1']])
 def test_zero_pending_unknown_error_and_stale_are_distinct(self):
  ready=observed.observations(payload(),now=10.)['cpu_busy'];self.assertEqual((ready['value'],ready['state'],ready['unit']),(0.,'READY','%'))
  self.assertEqual(observed.observations(payload(cpu_pending=True),now=10.)['cpu_busy']['state'],'PENDING')
  self.assertEqual(observed.observations(payload(io_pending=True),now=10.)['disk_io_kib_s']['state'],'PENDING')
  missing=payload();missing['cpu_busy']=None
  self.assertEqual(observed.observations(missing,now=10.)['cpu_busy']['state'],'UNKNOWN')
  self.assertEqual(observed.observations(payload(sample_errors={'cpu':'OSError'}),now=10.)['cpu_busy']['state'],'ERROR')
  self.assertEqual(observed.observations(payload(),now=11.001)['cpu_busy']['state'],'STALE')
  invalid=payload();invalid['cpu_busy']=True
  self.assertIsNone(observed.observations(invalid,now=10.)['cpu_busy']['value'])
 def test_history_deduplicates_held_samples_is_bounded_and_resets_clock(self):
  history=observed.ObservationHistory();first=history.add(payload(),now=10.)
  second=history.add(payload(),now=10.2)
  self.assertEqual(first,second);self.assertEqual(len(history.snapshot()['cpu_busy']),1)
  frozen=history.snapshot()
  for i in range(130):history.add(payload(stamp=11.+i),now=11.+i)
  self.assertEqual(len(history.snapshot()['cpu_busy']),120)
  self.assertEqual(frozen['cpu_busy'][0],first['cpu_busy'])
  history.add(payload(stamp=2.),now=2.)
  self.assertEqual(len(history.snapshot()['cpu_busy']),1)
 def test_prepared_report_cli_is_exact_and_demo_is_not_hardware(self):
  history=observed.ObservationHistory();value=payload(demo=True)
  value['observations']=history.add(value,now=10.)
  value['reading_history']=history.snapshot()
  result=subprocess.run([sys.executable,'-X','utf8','-B',str(STAGE/'backend/tmog_observation.py'),'-'],input=json.dumps(value),capture_output=True,text=True,encoding='utf-8',timeout=6)
  self.assertEqual(result.returncode,0,result.stderr)
  report=json.loads(result.stdout)
  self.assertEqual(report['observations'],list(value['observations'].values()))
  self.assertEqual(report['reading_history'],value['reading_history'])
  self.assertTrue(all(r['origin']=='DEMO' for r in report['observations']))
  self.assertEqual(report['observations'][0]['sampled_at'],10.)
  self.assertEqual(value['observations']['disk_io_kib_s']['value'],1.)
 def test_report_rejects_unknown_unit_nonfinite_time_and_forged_ready_shape(self):
  value=payload();record=observed.observations(value,now=10.)['cpu_busy']
  for field,bad in [('unit','ms'),('sampled_at',float('inf')),('origin','TRUSTED_PROOF')]:
   broken=dict(record);broken[field]=bad
   with self.assertRaises(ValueError):observed.report({'schema':'gg.tmog-chart-selection.v1','observations':[broken]})

class PhysicalDiskTests(unittest.TestCase):
 def setUp(self):
  self.stack=ExitStack();self.addCleanup(self.stack.close)
  self.stack.enter_context(patch.object(metrics,'_probe_cache',{}))
  self.counter=self.stack.enter_context(patch.object(metrics.psutil,'disk_io_counters'))
 def counters(self,a,b):return {'PhysicalDrive0':SimpleNamespace(read_bytes=a,write_bytes=0),'PhysicalDrive1':SimpleNamespace(read_bytes=0,write_bytes=b)}
 def test_two_disks_are_independent_zero_is_real_and_metadata_is_honest(self):
  first=metrics._read_disks(0.,counters=self.counters(1000,2000));self.assertTrue(all(r['state']=='PENDING' and r['read_bps'] is None for r in first['rows']))
  second=metrics._read_disks(.1,counters=self.counters(1100,2200));a,b=second['rows']
  self.assertEqual((a['read_bps'],a['write_bps'],b['read_bps'],b['write_bps']),(1000.,0.,0.,2000.))
  self.assertEqual(a['sampled_at'],b['sampled_at']);self.assertEqual(a['unit'],'B/s')
  self.assertIsNone(a['raid_group']);self.assertEqual(a['raid_status'],'UNKNOWN');self.assertEqual(a['process_attribution'],'UNAVAILABLE')
  idle=metrics._read_disks(.2,counters=self.counters(1100,2200))
  self.assertTrue(all(r['state']=='READY' and r['read_bps']==0 and r['write_bps']==0 for r in idle['rows']))
  self.counter.assert_not_called()
 def test_counter_reset_removal_and_failed_query_preserve_truth(self):
  metrics._read_disks(0.,counters=self.counters(1000,2000));metrics._read_disks(.1,counters=self.counters(1100,2200))
  reset=metrics._read_disks(.2,counters={'PhysicalDrive0':SimpleNamespace(read_bytes=10,write_bytes=0)})
  self.assertEqual(len(reset['rows']),1);self.assertEqual(reset['rows'][0]['state'],'PENDING')
  self.assertIsNone(reset['rows'][0]['sampled_at'])
  self.counter.side_effect=OSError('private driver details')
  failed=metrics._read_disks(.3)
  self.assertEqual(failed['error'],'OSError');self.assertEqual(failed['sampled_at'],.2)
  self.assertNotIn('private',json.dumps(failed))
 def test_shared_rate_probe_does_not_read_disks_twice(self):
  with patch.multiple(metrics,_probe_cache={},_previous_io=None,_io_rates=(0.,0.,0.,0.)),patch.object(metrics.psutil,'net_io_counters',return_value=SimpleNamespace(bytes_recv=0,bytes_sent=0)):
   self.counter.return_value=self.counters(1000,2000)
   metrics._read_io(0.);metrics._read_disks(0.)
   self.counter.assert_called_once_with(perdisk=True)
   self.assertTrue(metrics._probe('io')['pending'])
   self.counter.return_value=self.counters(1100,2200)
   metrics._read_io(.1);metrics._read_disks(.1)
   self.assertEqual(self.counter.call_count,2);self.assertFalse(metrics._probe('io')['pending'])
   self.assertEqual(metrics._io_rates[2:],(1000.,2000.))
 def test_explicit_live_snapshot_cannot_be_replaced_by_cached_older_observation(self):
  first=payload();first.update(cores=[0.],energy_source='UNKNOWN',mhz_max=4200.)
  newer=payload(stamp=10.1);newer.update(cores=[75.],cpu_busy=75.,energy_source='UNKNOWN',mhz_max=4200.)
  with patch.multiple(metrics,_cached_snapshot=None,_samples={},_history_stamps={},_history_clock=None),patch.object(metrics.time,'monotonic',return_value=10.1),patch.object(metrics,'_identity',return_value={}),patch.object(metrics.psutil,'virtual_memory',return_value=SimpleNamespace(available=1024)),patch.object(metrics.psutil,'swap_memory',return_value=SimpleNamespace(used=0,total=0)),patch.object(metrics.psutil,'pids',return_value=[]),patch.object(metrics.psutil,'cpu_count',return_value=1),patch.object(metrics.psutil,'boot_time',return_value=0):
   old=metrics.snapshot('PERFORMANCE',live=first)
   current=metrics.snapshot('PERFORMANCE',live=newer)
   self.assertEqual(current['cpu_busy'],75.)
   self.assertEqual(current['sampled_at']['cpu'],10.1)
   self.assertEqual(old['cpu_busy'],0.)

class ActualQtTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  os.environ.setdefault('QT_QPA_PLATFORM','offscreen');os.environ.setdefault('QT_QUICK_BACKEND','software');os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
  from PySide6.QtGui import QGuiApplication
  cls.app=QGuiApplication.instance() or QGuiApplication([]);cls.app.setQuitOnLastWindowClosed(False)
 @contextmanager
 def public_surface(self,value):
  from PySide6.QtCore import QCoreApplication,QEvent,QObject,QUrl,Slot
  from PySide6.QtQml import QQmlComponent,QQmlEngine
  from PySide6.QtQuick import QQuickWindow
  class Host(QObject):
   def __init__(self):super().__init__();self.raw=json.dumps(value);self.copied=None;self.pulses=0
   @Slot(result=str)
   def tmogPulse(self):self.pulses+=1;return self.raw
   @Slot(str,result=str)
   def tmogSnapshot(self,page):return self.raw
   @Slot(str)
   def tmogCopy(self,text):self.copied=text
  app=self.app;engine=QQmlEngine();window=QQuickWindow();window.resize(1200,900);window.show();host=Host();warnings=[]
  engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows))
  def body(name):return (STAGE/'qml/components'/name).read_text(encoding='utf-8').split('Item {',1)[1]
  prefix,main=(STAGE/'qml/components/TmogSurface.qml').read_text(encoding='utf-8').split('Item {',1)
  imports=(ROOT/'qml/components').as_uri();prefix=prefix.replace('import "." as RuntimeTheme','import "'+imports+'" as RuntimeTheme')+'\nimport "'+imports+'"\n'
  graph=body('TmogHistoryGraph.qml').replace('TmogSpark {','OwnSpark {')
  wrapper=prefix+'Item { component OwnSpark: Item {'+body('TmogSpark.qml')+'\ncomponent OwnGraph: Item {'+graph+'\ncomponent OwnSurface: Item {'+main.replace('TmogHistoryGraph {','OwnGraph {').replace('TmogSpark {','OwnSpark {')+'\nOwnSurface {objectName:"ownPublicSurface";anchors.fill:parent}\n}'
  component=QQmlComponent(engine);component.setData(wrapper.encode('utf-8'),QUrl.fromLocalFile(str(STAGE/'qml/components/public036.qml')))
  while component.isLoading():app.processEvents()
  self.assertTrue(component.isReady(),[e.toString() for e in component.errors()]);owner=component.createWithInitialProperties({'width':1200,'height':900});self.assertIsNotNone(owner)
  owner.setParent(window);owner.setParentItem(window.contentItem());pane=owner.findChild(QObject,'ownPublicSurface');pane.setProperty('surfaceHost',host);pane.refresh();pane.tick();app.processEvents()
  def items(item):
   yield item
   for child in item.childItems():yield from items(child)
  def find(name):return owner.findChild(QObject,name) or next((item for item in items(window.contentItem()) if item.objectName()==name),None)
  def publish(p):host.raw=json.dumps(p);pane.tick()
  try:yield SimpleNamespace(window=window,owner=owner,pane=pane,host=host,find=find,items=lambda:list(items(window.contentItem())),publish=publish,app=app)
  finally:
   window.close();owner.deleteLater();component.deleteLater();window.deleteLater();engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents()
   self.assertFalse(warnings,warnings)
 def click(self,f,item,x=None):
  from PySide6.QtCore import QPointF,Qt
  from PySide6.QtTest import QTest
  self.assertIsNotNone(item)
  point=item.mapToScene(QPointF(item.width()/2 if x is None else x,item.height()/2))
  QTest.mouseClick(f.window,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point.toPoint());f.app.processEvents()
 def variant(self,value):return value.toVariant() if hasattr(value,'toVariant') else value
 def test_public_flight_unequal_cadence_midpoint_matches_each_drawn_series(self):
  import math
  history=observed.ObservationHistory()
  def sample(step):
   now=step*.05;value=payload(stamp=round(int((step+1e-6)/2)*.1,3));value['cpu_busy']=float(step%90)
   value['sampled_at']['memory']=round(int((step+1e-6)/5)*.25,3);value['mem_pct']=float((step//5)%80)
   value['observations']=history.add(value,now=now);return value
  with self.public_surface(sample(0)) as f:
   f.pane.setProperty('page','FLIGHT');f.pane.setProperty('selectedPid',17)
   for lower,upper in ((1,200),(200,596)):
    for step in range(lower,upper):f.publish(sample(step))
    for width,height in ((1200,900),(650,800)):
     popup=f.find('tmogObservationPopup')
     if popup:popup.setProperty('visible',False)
     f.window.resize(width,height);f.owner.setWidth(width);f.owner.setHeight(height);f.app.processEvents()
     graph=f.find('tmogFlightHistory');self.assertIsNotNone(graph)
     rows=[self.variant(graph.property(key)) for key in ('observations','overlayObservations')]
     expected=[series[max(0,min(len(series)-1,round(len(series)-math.exp(.5*math.log(len(series))))))] for series in rows]
     self.click(f,graph,graph.width()*.5)
     selected=self.variant(f.pane.property('selectedObservation'))
     self.assertEqual(selected['observations'],expected)
     self.assertNotEqual(expected[0]['sampled_at'],expected[1]['sampled_at'])
     self.assertEqual(f.pane.property('selectedPid'),17)
     self.assertEqual(json.loads(f.find('tmogObservationJSON').property('text'))['observations'],expected)
   MEASUREMENTS['actual_flight_midpoint_series_lengths']=[len(series) for series in rows]
   MEASUREMENTS['actual_flight_midpoint_times']=[row['sampled_at'] for row in expected]
 def test_public_summary_navigation_and_core_consumers_preserve_gaps(self):
  from PySide6.QtTest import QTest,QSignalSpy
  history=observed.ObservationHistory();initial=payload(cores=[0.,55.]);initial['observations']=history.add(initial,now=10.)
  with self.public_surface(initial) as f:
   f.pane.setProperty('page','PERFORMANCE');f.app.processEvents()
   core=f.find('tmogCoreHistory_0');self.assertIsNotNone(core)
   self.assertEqual(self.variant(core.property('values')),[0.])
   record=self.variant(core.property('observations'))[0]
   self.assertEqual((record['metric'],record['unit'],record['sampled_at'],record['value']),('core_0','%',10.,0.))
   for _ in range(100):f.pane.tick()
   self.assertEqual(len(self.variant(core.property('observations'))),1)
   self.click(f,core,core.width()-2)
   self.assertEqual(self.variant(f.pane.property('selectedObservation'))['observations'],[record])
   f.find('tmogObservationPopup').setProperty('visible',False)
   variants=[dict(initial,cpu_pending=True),dict(initial,cpu_busy=None,cores=[]),dict(initial,sample_errors={'cpu':'OSError'}),dict(initial)]
   for index,value in enumerate(variants):
    value['observations']=history.add(value,now=10.2+index*.4);f.publish(value)
   f.app.processEvents()
   self.assertEqual(self.variant(core.property('values')),[0.,None,None,None,None])
   records=self.variant(core.property('observations'))
   self.assertEqual([row['state'] for row in records],['READY','PENDING','UNKNOWN','ERROR','STALE'])
   self.assertTrue(all(row['unit']=='%' and row['sampled_at']==10. for row in records))
   counts={}
   for page in ('SUMMARY','PERFORMANCE','FLIGHT'):
    f.pane.setProperty('page',page);f.app.processEvents()
    sparks=[item for item in f.items() if item.property('gapAware') is not None]
    self.assertTrue(sparks);self.assertTrue(all(item.property('gapAware') for item in sparks))
    cpu=[item for item in sparks if item.property('seriesColorKey')=='ui.chart.tmog.cpu']
    if page in ('SUMMARY','PERFORMANCE'):self.assertTrue(cpu)
    for item in cpu:self.assertEqual(self.variant(item.property('values')),[0.,None,None,None,None])
    counts[page]=len(sparks)
   MEASUREMENTS['public_gap_consumer_counts']=counts
   MEASUREMENTS['core_held_ticks_without_new_record']=100
   # Render the ordinary SUMMARY CPU consumer: a real flat0 curve first,
   # then the four nonREADY states at that same visible middle region.
   raster_history=observed.ObservationHistory()
   def render_value(stamp,now=None,**extra):
    p=payload(stamp=stamp,cores=[0.,55.]);p['observation_source']='own-public-raster';p.update(extra)
    p['observations']=raster_history.add(p,now=stamp if now is None else now);f.publish(p)
   for stamp in (20.,20.1,20.2):render_value(stamp)
   f.pane.setProperty('page','SUMMARY');f.app.processEvents()
   summary=next(item for item in f.items() if item.property('gapAware') is not None and item.property('seriesColorKey')=='ui.chart.tmog.cpu')
   def colored_middle():
    QTest.qWait(80);grab=summary.grabToImage();deadline=__import__('time').monotonic()+2
    while grab.image().isNull() and __import__('time').monotonic()<deadline:QTest.qWait(5)
    image=grab.image();self.assertFalse(image.isNull());color=summary.property('seriesStroke')
    return sum(1 for x in range(max(0,image.width()//2-2),min(image.width(),image.width()//2+3)) for y in range(image.height()) if max(abs(image.pixelColor(x,y).red()-color.red()),abs(image.pixelColor(x,y).green()-color.green()),abs(image.pixelColor(x,y).blue()-color.blue()))<32)
   ready_pixels=colored_middle();self.assertGreater(ready_pixels,0)
   render_value(20.2,now=20.3,cpu_pending=True)
   render_value(20.2,now=20.4,cpu_busy=None,cores=[])
   render_value(20.2,now=20.5,sample_errors={'cpu':'OSError'})
   render_value(20.2,now=21.5)
   gap_pixels=colored_middle();self.assertEqual(gap_pixels,0)
   MEASUREMENTS['public_summary_middle_curve_pixels']={'READY_zero':ready_pixels,'nonREADY_gap':gap_pixels}
 def test_supported_demo_menu_preserves_live_state_and_copy_cli(self):
  history=observed.ObservationHistory();value=payload(cores=[0.,55.]);value['observations']=history.add(value,now=10.)
  with self.public_surface(value) as f:
   f.pane.setProperty('page','FLIGHT');f.pane.setProperty('selectedPid',17);f.pane.setProperty('rangeStart',.2);f.pane.setProperty('rangeEnd',.8);f.app.processEvents()
   saved=self.variant(f.pane.property('liveReadingHistory'));hardware=f.host.raw
   self.click(f,f.find('tmogPresentationMenuButton'));self.click(f,f.find('tmogDemoAction'))
   self.assertTrue(f.pane.property('demoPresentation'));self.assertIn('DEMO',f.find('tmogPresentationOrigin').property('text'))
   calls=f.host.pulses
   for _ in range(100):f.pane.tick()
   self.assertEqual(f.host.pulses,calls);self.assertEqual(f.host.raw,hardware)
   graph=f.find('tmogFlightHistory');self.click(f,graph,graph.width()*.5)
   selected=json.loads(f.find('tmogObservationJSON').property('text'));self.assertEqual(len(selected['observations']),2)
   self.assertTrue(all(row['origin']=='DEMO' and row['clock']=='demo_seconds' for row in selected['observations']))
   self.click(f,f.find('tmogObservationCopy'));self.assertEqual(json.loads(f.host.copied),selected)
   cli=subprocess.run([sys.executable,'-X','utf8','-B',str(STAGE/'backend/tmog_observation.py'),'-'],input=f.host.copied,capture_output=True,text=True,encoding='utf-8',timeout=6)
   self.assertEqual(cli.returncode,0,cli.stderr);self.assertEqual(json.loads(cli.stdout)['observations'],selected['observations'])
   f.find('tmogObservationPopup').setProperty('visible',False)
   self.click(f,f.find('tmogPresentationMenuButton'));self.click(f,f.find('tmogLiveAction'))
   self.assertFalse(f.pane.property('demoPresentation'));self.assertEqual(self.variant(f.pane.property('liveReadingHistory')),saved)
   self.assertEqual(f.pane.property('selectedPid'),17);self.assertAlmostEqual(f.pane.property('rangeStart'),.2);self.assertAlmostEqual(f.pane.property('rangeEnd'),.8)
   self.assertEqual(f.host.raw,hardware);self.assertGreater(f.host.pulses,calls)
   MEASUREMENTS['supported_DEMO_route']='refresh menu -> DEMO -> graph -> readonlyJSON -> copy -> CLI -> LIVE; node/range/live history preserved'
 def test_actual_gap_does_not_render_a_false_zero_curve(self):
  from PySide6.QtCore import QCoreApplication,QEvent,QObject,QUrl
  from PySide6.QtQml import QQmlComponent,QQmlEngine
  from PySide6.QtQuick import QQuickWindow
  from PySide6.QtTest import QTest
  app=self.app;engine=QQmlEngine();window=QQuickWindow();window.resize(600,220);window.show()
  source=(STAGE/'qml/components/TmogSpark.qml').read_text(encoding='utf-8');prefix,body=source.split('Item {',1)
  prefix=prefix.replace('import "." as RuntimeTheme','import "'+(ROOT/'qml/components').as_uri()+'" as RuntimeTheme')
  wrapper=prefix+'Item { component OwnSpark: Item {'+body+'\nOwnSpark {objectName:"ownGapPlot";anchors.fill:parent;stroke:"#00ff00";fill:"#000000";grid:"#222222";seriesColorKey:"own.tmog036plot";gapAware:true;yMax:100;values:[20,0,80]}\n}'
  component=QQmlComponent(engine);component.setData(wrapper.encode('utf-8'),QUrl.fromLocalFile(str(STAGE/'qml/components/ownGap.qml')))
  self.assertTrue(component.isReady(),[e.toString() for e in component.errors()])
  owner=component.createWithInitialProperties({'width':600,'height':220});owner.setParent(window);owner.setParentItem(window.contentItem());app.processEvents();QTest.qWait(120)
  plot=owner.findChild(QObject,'ownGapPlot')
  def greens(image):
   # Inspect the area around the middle sample. Grid/black pixels are not data.
   return sum(1 for x in range(218,225) for y in range(image.height()) if image.pixelColor(x,y).green()>80 and image.pixelColor(x,y).green()>image.pixelColor(x,y).red()+40 and image.pixelColor(x,y).green()>image.pixelColor(x,y).blue()+40)
  baseline=greens(window.grabWindow());self.assertGreater(baseline,0)
  plot.setProperty('values',[20,None,80]);app.processEvents();QTest.qWait(120)
  self.assertEqual(greens(window.grabWindow()),0)
  window.close();owner.deleteLater();component.deleteLater();window.deleteLater();engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents()
 def test_same_plotted_record_opens_without_changing_node_or_range(self):
  os.environ.setdefault('QT_QPA_PLATFORM','offscreen');os.environ.setdefault('QT_QUICK_BACKEND','software');os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
  from PySide6.QtCore import QCoreApplication,QEvent,QPointF,QUrl,Qt
  from PySide6.QtGui import QGuiApplication
  from PySide6.QtQml import QQmlComponent,QQmlEngine
  from PySide6.QtQuick import QQuickWindow
  from PySide6.QtTest import QTest
  app=QGuiApplication.instance() or QGuiApplication([]);app.setQuitOnLastWindowClosed(False)
  engine=QQmlEngine();window=QQuickWindow();window.resize(1200,900);window.show();warnings=[]
  engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows))
  def body(name):return (STAGE/'qml/components'/name).read_text(encoding='utf-8').split('Item {',1)[1]
  surface=(STAGE/'qml/components/TmogSurface.qml').read_text(encoding='utf-8');prefix,main=surface.split('Item {',1)
  imports=(ROOT/'qml/components').as_uri()
  prefix=prefix.replace('import "." as RuntimeTheme','import "'+imports+'" as RuntimeTheme')+'\nimport "'+imports+'"\n'
  graph=body('TmogHistoryGraph.qml').replace('TmogSpark {','OwnSpark {')
  wrapper=prefix+'Item { component OwnSpark: Item {'+body('TmogSpark.qml')+'\ncomponent OwnGraph: Item {'+graph+'\ncomponent OwnSurface: Item {'+main.replace('TmogHistoryGraph {','OwnGraph {').replace('TmogSpark {','OwnSpark {')+'\nOwnSurface {objectName:"ownSurface";anchors.fill:parent}\n}'
  component=QQmlComponent(engine);component.setData(wrapper.encode('utf-8'),QUrl.fromLocalFile(str(STAGE/'qml/components/own036.qml')))
  deadline=__import__('time').monotonic()+10
  while component.isLoading() and __import__('time').monotonic()<deadline:app.processEvents()
  self.assertTrue(component.isReady(),[e.toString() for e in component.errors()])
  owner=component.createWithInitialProperties({'width':1200,'height':900});self.assertIsNotNone(owner)
  owner.setParent(window);owner.setParentItem(window.contentItem());pane=owner.findChild(__import__('PySide6.QtCore',fromlist=['QObject']).QObject,'ownSurface')
  from PySide6.QtQml import QQmlExpression
  def apply(value):
   expression=QQmlExpression(engine.rootContext(),pane,'applyPulse(JSON.parse('+json.dumps(json.dumps(value))+'),0.016)')
   expression.evaluate();self.assertFalse(expression.hasError(),expression.error().toString())
  value=payload();value['observations']=observed.observations(value,now=10.)
  value.update(disks=[{'id':'OwnDrive0','label':'OwnDrive0','provider':'OWN_FIXTURE','state':'READY','read_bps':1024.,'write_bps':0.,'sampled_at':10.,'unit':'B/s'}],disk_observation={'sampled_at':10.,'attempted_at':10.,'error':None})
  pane.setProperty('page','PERFORMANCE');pane.setProperty('selectedPid',17);pane.setProperty('rangeActive',True);pane.setProperty('rangeStart',.2);pane.setProperty('rangeEnd',.8)
  apply(value);app.processEvents()
  from PySide6.QtTest import QSignalSpy
  index=pane.metaObject().indexOfSignal('liveReadingHistoryChanged()');self.assertGreaterEqual(index,0)
  spy=QSignalSpy(pane,pane.metaObject().method(index))
  for _ in range(100):apply(value)
  self.assertEqual(spy.count(),0)
  MEASUREMENTS.update(gui_unchanged_pulse_ticks=100,gui_history_change_signals=spy.count())
  graph_item=owner.findChild(__import__('PySide6.QtCore',fromlist=['QObject']).QObject,'tmogPerformanceHistory')
  self.assertIsNotNone(graph_item);self.assertGreater(graph_item.width(),50)
  point=graph_item.mapToScene(QPointF(graph_item.width()-3,graph_item.height()/2))
  QTest.mouseClick(window,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point.toPoint());app.processEvents()
  selected=pane.property('selectedObservation');selected=selected.toVariant() if hasattr(selected,'toVariant') else selected
  self.assertEqual(selected['observations'][0],value['observations']['cpu_busy'])
  self.assertEqual(pane.property('selectedPid'),17);self.assertAlmostEqual(pane.property('rangeStart'),.2);self.assertAlmostEqual(pane.property('rangeEnd'),.8)
  popup=owner.findChild(__import__('PySide6.QtCore',fromlist=['QObject']).QObject,'tmogObservationPopup');self.assertTrue(popup.property('visible'));self.assertFalse(popup.property('modal'));self.assertFalse(popup.property('dim'))
  # A newer sample cannot silently rewrite the opened frozen measurement.
  newer=payload(stamp=10.1);newer['cpu_busy']=75.;newer['observations']=observed.observations(newer,now=10.1)
  apply(newer);app.processEvents()
  after=pane.property('selectedObservation');after=after.toVariant() if hasattr(after,'toVariant') else after
  self.assertEqual(after,selected)
  # The public JSON field is the exact frozen graph selection. The CLI reads
  # this field's exported bytes, without starting another sampler.
  field=owner.findChild(__import__('PySide6.QtCore',fromlist=['QObject']).QObject,'tmogObservationJSON')
  exported=field.property('text');self.assertEqual(json.loads(exported),selected)
  cli=subprocess.run([sys.executable,'-X','utf8','-B',str(STAGE/'backend/tmog_observation.py'),'-'],input=exported,capture_output=True,text=True,encoding='utf-8',timeout=6)
  self.assertEqual(cli.returncode,0,cli.stderr);self.assertEqual(json.loads(cli.stdout)['observations'],selected['observations'])
  from PySide6.QtCore import QObject,Slot
  class CopySink(QObject):
   def __init__(self):super().__init__();self.copied=None
   @Slot(str)
   def tmogCopy(self,text):self.copied=text
  sink=CopySink();pane.setProperty('surfaceHost',sink)
  copy=owner.findChild(QObject,'tmogObservationCopy');self.assertIsNotNone(copy)
  button_point=copy.mapToScene(QPointF(copy.width()/2,copy.height()/2))
  QTest.mouseClick(window,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,button_point.toPoint());app.processEvents()
  self.assertEqual(json.loads(sink.copied),selected)
  # First IO baselines are pending, not measured zero; the staged real JS
  # helper and curve both see the same explicitly prepared observation.
  pending=payload(stamp=10.2,io_pending=True);pending['observations']=observed.observations(pending,now=10.2)
  apply(pending);app.processEvents()
  self.assertEqual(pane.metricText('disk_read_bps',0,' B/s'),'--')
  disk_values=pane.arr('disk_hist');disk_values=disk_values.toVariant() if hasattr(disk_values,'toVariant') else disk_values
  self.assertIsNone(disk_values[-1])
  paused=payload(stamp=10.3);paused['observations']=observed.observations(paused,now=10.3);paused['published_wall_ms']=__import__('time').time()*1000-2500
  apply(paused);app.processEvents()
  self.assertEqual(pane.metricText('cpu_busy',0,'%'),'--')
  def visual(item,name):
   if item.objectName()==name:return item
   for child in item.childItems():
    result=visual(child,name)
    if result is not None:return result
   return None
  # Exercise the existing FLIGHT CPU+memory graph through its public bindings
  # and mouse path in both layouts, without injecting graph observations.
  flight=payload(stamp=10.35);flight['cpu_busy']=66.;flight['mem_pct']=58.
  flight['observations']=observed.observations(flight,now=10.35)
  apply(flight);pane.setProperty('page','FLIGHT');app.processEvents()
  for width,height in ((1200,900),(650,800)):
   popup.setProperty('visible',False)
   window.resize(width,height);owner.setWidth(width);owner.setHeight(height);app.processEvents()
   flight_graph=visual(window.contentItem(),'tmogFlightHistory');self.assertIsNotNone(flight_graph)
   self.assertGreater(flight_graph.width(),50);self.assertGreater(flight_graph.height(),50)
   primary=flight_graph.property('observations');primary=primary.toVariant() if hasattr(primary,'toVariant') else primary
   overlay=flight_graph.property('overlayObservations');overlay=overlay.toVariant() if hasattr(overlay,'toVariant') else overlay
   self.assertEqual(primary[-1],flight['observations']['cpu_busy'])
   self.assertEqual(overlay[-1],flight['observations']['mem_pct'])
   point=flight_graph.mapToScene(QPointF(flight_graph.width()-2,flight_graph.height()/2))
   QTest.mouseClick(window,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point.toPoint());app.processEvents()
   chosen=pane.property('selectedObservation');chosen=chosen.toVariant() if hasattr(chosen,'toVariant') else chosen
   self.assertEqual(chosen['observations'],[flight['observations']['cpu_busy'],flight['observations']['mem_pct']])
   self.assertTrue(popup.property('visible'));self.assertGreater(field.width(),50)
   self.assertEqual(json.loads(field.property('text')),chosen)
   self.assertTrue(field.property('readOnly'));self.assertFalse(window.grabWindow().isNull())
   self.assertEqual(pane.property('selectedPid'),17);self.assertAlmostEqual(pane.property('rangeStart'),.2);self.assertAlmostEqual(pane.property('rangeEnd'),.8)
  MEASUREMENTS['actual_flight_multiseries_widths']=[1200,650]
  popup.setProperty('visible',False)
  demo=payload(stamp=10.36,demo=True);demo['observations']=observed.observations(demo,now=10.36)
  apply(demo);app.processEvents()
  point=flight_graph.mapToScene(QPointF(flight_graph.width()-2,flight_graph.height()/2))
  QTest.mouseClick(window,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point.toPoint());app.processEvents()
  demo_selection=json.loads(field.property('text'))
  self.assertEqual(demo_selection['observations'],[demo['observations']['cpu_busy'],demo['observations']['mem_pct']])
  self.assertTrue(all(row['origin']=='DEMO' for row in demo_selection['observations']))
  button_point=copy.mapToScene(QPointF(copy.width()/2,copy.height()/2))
  QTest.mouseClick(window,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,button_point.toPoint());app.processEvents()
  self.assertEqual(json.loads(sink.copied),demo_selection)
  cli=subprocess.run([sys.executable,'-X','utf8','-B',str(STAGE/'backend/tmog_observation.py'),'-'],input=sink.copied,capture_output=True,text=True,encoding='utf-8',timeout=6)
  self.assertEqual(cli.returncode,0,cli.stderr);self.assertEqual(json.loads(cli.stdout)['observations'],demo_selection['observations'])
  MEASUREMENTS['actual_Qt_demo_copy_CLI_origin']='DEMO'
  from shiboken6 import getCppPointer
  popup.setProperty('visible',False)
  pane.setProperty('page','DISK');app.processEvents()
  disk=visual(window.contentItem(),'tmogDisk_OwnDrive0');self.assertIsNotNone(disk)
  identity=getCppPointer(disk)[0]
  changed=payload(stamp=10.4);changed['observations']=observed.observations(changed,now=10.4)
  changed.update(disks=[dict(value['disks'][0],read_bps=2048.,sampled_at=10.4)],disk_observation={'sampled_at':10.4,'attempted_at':10.4,'error':None})
  apply(changed);app.processEvents()
  self.assertEqual(getCppPointer(visual(window.contentItem(),'tmogDisk_OwnDrive0'))[0],identity)
  self.assertIn('2.0 KB/s',disk.property('text'))
  MEASUREMENTS['disk_delegate_preserved_during_value_update']=True
  pane.setVisible(False);app.processEvents();self.assertFalse(popup.property('visible'))
  self.assertFalse(window.grabWindow().isNull());self.assertFalse(warnings,warnings)
  window.close();owner.deleteLater();component.deleteLater();window.deleteLater();engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents()

class SamplerPublicationTests(unittest.TestCase):
 def test_full_history_is_not_serialized_into_meter_or_worker_request(self):
  import threading,time
  sampler=sampler_module.TmogSampler(isolate=False)
  for i in range(120):
   live=payload(stamp=float(i),demo=True,cores=[float((i+j)%100) for j in range(32)]);live['observations']=sampler._observations.add(live,now=float(i))
  with patch.object(metrics,'_probe_cache',{}):
   counters={f'PhysicalDrive{i}':SimpleNamespace(read_bytes=1000,write_bytes=1000) for i in range(16)}
   metrics._read_disks(118.9,counters=counters)
   counters={key:SimpleNamespace(read_bytes=1100,write_bytes=1200) for key in counters}
   disks=metrics._read_disks(119.,counters=counters)
   live['disks']=disks['rows'];live['disk_observation']={key:disks.get(key) for key in ('sampled_at','attempted_at','error','reported','included','truncated')}
  sampler._live=live;sampler._page='PERFORMANCE';sampler._page_requested=time.monotonic()
  requests=[]
  def collect(op,**arguments):
   requests.append(arguments['live'])
   return dict(arguments['live'])
  sampler._collect=collect
  worker=threading.Thread(target=sampler._inventory,daemon=True);sampler._page_thread=worker
  try:
   worker.start();deadline=time.monotonic()+1
   while 'PERFORMANCE' not in sampler._pages and time.monotonic()<deadline:time.sleep(.005)
   result=json.loads(sampler._pages['PERFORMANCE'])
   self.assertNotIn('reading_history',requests[0]);self.assertNotIn('observations',requests[0])
   self.assertLess(len(json.dumps(requests[0]).encode()),65536)
   self.assertGreater(len(json.dumps(result['reading_history']).encode()),65536)
   self.assertEqual(len(result['reading_history']['cpu_busy']),120)
   self.assertEqual(len(result['reading_history']),44)
   self.assertEqual(len(result['reading_history']['core_31']),120)
   self.assertEqual(result['observations']['cpu_busy'],result['reading_history']['cpu_busy'][-1])
   self.assertNotIn('reading_history',sampler._live)
   self.assertLess(len(json.dumps(sampler._live).encode()),65536)
   cli=subprocess.run([sys.executable,'-X','utf8','-B',str(STAGE/'backend/tmog_observation.py'),'-'],input=json.dumps(result),capture_output=True,text=True,encoding='utf-8',timeout=6)
   self.assertEqual(cli.returncode,0,cli.stderr);self.assertEqual(json.loads(cli.stdout)['reading_history'],result['reading_history'])
   MEASUREMENTS.update(worker_request_bytes=len(json.dumps(requests[0]).encode()),meter_payload_bytes=len(json.dumps(sampler._live).encode()),history_bytes=len(json.dumps(result['reading_history']).encode()),history_metric_count=len(result['reading_history']),history_points_per_metric=len(result['reading_history']['cpu_busy']),disk_rows_in_capacity_fixture=16,cores_in_capacity_fixture=32)
  finally:
   sampler.close();worker.join(timeout=2);self.assertFalse(worker.is_alive())
 def test_public_getters_share_frozen_history_during_error_and_do_not_queue(self):
  import threading,time
  release=threading.Event();calls=[]
  def collect():
   calls.append(time.monotonic())
   if len(calls)==2:raise OSError('private probe message')
   if len(calls)>=3:release.wait(1)
   return payload(stamp=time.monotonic())
  def inventory(page,live):return dict(live,page=page)
  with patch.object(sampler_module.tmog_contract,'pulse',side_effect=collect),patch.object(sampler_module.tmog_contract,'snapshot',side_effect=inventory):
   sampler=sampler_module.TmogSampler(isolate=False)
   try:
    sampler.start();deadline=time.monotonic()+1
    while time.monotonic()<deadline:
     current=json.loads(sampler.pulse())
     if current.get('error'):break
     time.sleep(.005)
    self.assertEqual(current['error'],'OSError');self.assertNotIn('private',json.dumps(current))
    self.assertEqual(current['observations']['cpu_busy']['state'],'ERROR')
    self.assertIn('published_wall_ms',current)
    deadline=time.monotonic()+1
    while time.monotonic()<deadline:
     page=json.loads(sampler.snapshot('PERFORMANCE'))
     if not page.get('pending'):break
     time.sleep(.005)
    rows=page['reading_history']['cpu_busy']
    self.assertEqual((rows[0]['state'],rows[0]['value']),('READY',0.))
    self.assertEqual(rows[-1]['state'],'ERROR')
    self.assertEqual(page['observations']['cpu_busy'],rows[-1])
    for _ in range(100):sampler.pulse();sampler.snapshot('PERFORMANCE')
    self.assertLessEqual(len(calls),3)
   finally:
    sampler.close();release.set()
    for worker in (sampler._meter_thread,sampler._page_thread):
     if worker is not None:worker.join(timeout=2);self.assertFalse(worker.is_alive())

if __name__=='__main__':
 program=unittest.main(verbosity=2,exit=False)
 print(json.dumps(MEASUREMENTS))
 raise SystemExit(0 if program.result.wasSuccessful() else 1)
