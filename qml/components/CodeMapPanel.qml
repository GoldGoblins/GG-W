import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "." as RuntimeTheme

Rectangle {
 id:root;objectName:"codeMapPanel"
 property var surfaceHost:null
 property bool bufferDirty:false
 property bool busy:false
 property string requestId:""
 property var state:null
 property var context:({evidence:[]})
 property var focused:null
 property var tour:null
 property string notice:"Python AST · välj ett lokalt projekt. Ingen målkod körs."
 property string documentation:""
 property real paintedMs:0
 property int graphPaints:0
 signal sourceOpened(var document,var reference)
 color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:4
 function send(op,extra){
  if(root.busy || !root.surfaceHost || !root.surfaceHost.codeNavigation)return false
  if((op==="open" || op==="tour") && root.bufferDirty){root.notice="Spara det öppna dokumentet innan du navigerar.";return false}
  root.requestId=String(Date.now())+":"+op
  var request={op:op,path:project.text,scope:scope.text,query:query.text,budget:budget.value,request_id:root.requestId,focus:root.focused?root.focused.node_id:""}
  Object.keys(extra || {}).forEach(function(key){request[key]=extra[key]})
  root.busy=root.surfaceHost.codeNavigation(JSON.stringify(request));return root.busy
 }
 function accept(raw){
  var value
  try{value=JSON.parse(raw)}catch(e){return}
  if(value.request_id!==root.requestId)return
  if(value.status==="CODE_NAV_FIRST_USABLE"){root.context=value;root.notice="Första användbara områdesträffen visas. Hela analysen pågår.";return}
  root.busy=false
  if(value.state){root.state=value.state;root.context=value.context;canvas.requestPaint();if((root.state.impact.documentation_results || []).some(function(row){return row.status!=="CURRENT"}))root.documentation="INAKTUELL DOKUMENTATION ELLER BEROENDE · kontrollera exakt version igen.\n"+root.documentation}
  if(value.status==="CODE_NAV_QUERY")root.context=value
  if(value.status==="CODE_NAV_SOURCE")root.sourceOpened(value.document,value.reference)
  if(value.status==="CODE_NAV_TOUR"){root.tour=value.tour;root.focused=value.step.reference;root.notice=JSON.stringify(value.step);canvas.requestPaint()}
  else if(value.status==="CODE_NAV_DOCUMENTATION")root.documentation=value.package+" "+value.version+" · "+value.document.file+"\n"+value.document.text
  else if(value.status==="CODE_NAV_COMPARISON")root.documentation=JSON.stringify(value,null,2)
  else root.notice=value.reason || value.status
 }
 Connections {target:root.surfaceHost;ignoreUnknownSignals:true;function onCodeNavigationReady(raw){root.accept(raw)}}
 ColumnLayout {
  anchors.fill:parent;anchors.margins:8;spacing:5
  GGText {Layout.fillWidth:true;text:"KODKARTA · KÄLLDEKLARERAD STRUKTUR";color:RuntimeTheme.GGTheme.bright;font.pixelSize:11;wrapMode:Text.WordWrap}
  GgField {id:project;objectName:"codeMapProject";Layout.fillWidth:true;placeholderText:"Lokal projektmapp";selectByMouse:true;color:RuntimeTheme.GGTheme.text}
  GgField {id:scope;objectName:"codeMapScope";Layout.fillWidth:true;placeholderText:"Prioriterad relativ katalog, valfritt";color:RuntimeTheme.GGTheme.text}
  RowLayout {Layout.fillWidth:true
   GgField {id:query;objectName:"codeMapQuery";Layout.fillWidth:true;placeholderText:"Symbol eller fil";color:RuntimeTheme.GGTheme.text}
   SpinBox {id:budget;objectName:"codeMapBudget";from:512;to:32000;stepSize:512;value:12000;editable:true}
  }
  Flow {Layout.fillWidth:true;spacing:4
   GgButton {objectName:"codeMapUpdate";text:root.busy?"Analyserar…":"Uppdatera";enabled:!root.busy;onClicked:root.send("update",{})}
   GgButton {objectName:"codeMapSearch";text:"Sök";enabled:!root.busy && !!root.state;onClicked:root.send("query",{pattern:pattern.currentIndex===1?"ASYNC_WITHOUT_TRY":""})}
   GgButton {objectName:"codeMapTour";text:"Kodtur";enabled:!!root.focused && !root.busy && !root.bufferDirty;onClicked:root.send("tour",{start:root.focused.node_id})}
   GgButton {objectName:"codeMapTourPrevious";text:"‹";enabled:!!root.tour && !root.busy && !root.bufferDirty;onClicked:root.send("tour",{move:-1})}
   GgButton {objectName:"codeMapTourNext";text:"›";enabled:!!root.tour && !root.busy && !root.bufferDirty;onClicked:root.send("tour",{move:1})}
   GgButton {objectName:"codeMapCompare";text:"Jämför söksätt";enabled:!!root.focused && !root.busy;onClicked:root.send("compare",{target_id:root.focused.node_id})}
  }
  ComboBox {id:pattern;objectName:"codeMapPattern";Layout.fillWidth:true;model:["Symbol / sökväg","AST: async-funktion utan try-block"]}
  GGText {objectName:"codeMapTimings";Layout.fillWidth:true;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;font.pixelSize:10
   text:root.state?"Inventering / parsning / beroenden: "+root.state.timings.inventory_ms+" / "+root.state.timings.parsing_ms+" / "+root.state.timings.dependency_ms+" ms\nFörsta träff / komplett: "+root.state.timings.first_usable_ms+" / "+root.state.timings.complete_ms+" ms · återanvända "+root.state.map.reused_files.length+" filer · ritning "+root.paintedMs+" ms":""}
  Canvas {id:canvas;objectName:"codeMapGraph";Layout.fillWidth:true;Layout.preferredHeight:100
   property var nodes:root.state?(root.state.nodes || []).slice(0,40):[]
   function point(index){return {x:12+(index%8)*(width-24)/7,y:12+Math.floor(index/8)*18}}
   onPaint:{var started=Date.now(),ctx=getContext("2d");ctx.clearRect(0,0,width,height);var positions={};ctx.strokeStyle=RuntimeTheme.GGTheme.dim
    for(var i=0;i<nodes.length;i++)positions[nodes[i].id]=point(i)
    var edges=root.state?root.state.links || []:[]
    for(i=0;i<edges.length;i++){var a=positions[edges[i].source_id],b=positions[edges[i].target_id];if(a && b){ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke()}}
    ctx.fillStyle=RuntimeTheme.GGTheme.accent;for(i=0;i<nodes.length;i++){var p=point(i);ctx.beginPath();ctx.arc(p.x,p.y,3,0,Math.PI*2);ctx.fill()};root.paintedMs=Date.now()-started;root.graphPaints+=1}
   MouseArea {anchors.fill:parent;onClicked:function(mouse){for(var i=0;i<canvas.nodes.length;i++){var p=canvas.point(i);if(Math.abs(mouse.x-p.x)<8 && Math.abs(mouse.y-p.y)<8){var n=canvas.nodes[i];root.focused={project:root.state.path,map_revision:root.state.revision,node_id:n.id,file:n.file,revision:n.revision,line:n.line,end_line:n.end_line};root.send("open",{reference:root.focused});break}}}}
  }
  GGText {objectName:"codeMapImpact";Layout.fillWidth:true;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;font.pixelSize:10;text:root.state?"Påverkade filer: "+root.state.impact.affected_files.join(", ")+"\nTidigare utdrag inaktuella: "+root.state.impact.previous_results.length+" · borttagna noder "+root.state.impact.graph_effect.removed_node_ids.length+" · fokus "+root.state.focus_state:""}
  ListView {objectName:"codeMapEvidence";Layout.fillWidth:true;Layout.fillHeight:true;clip:true;spacing:6;model:root.context.evidence || []
   ScrollBar.vertical:GgScrollBar {}
   delegate:Column {required property var modelData;required property int index;width:ListView.view.width;spacing:3
    GgButton {objectName:"codeMapOpen"+index;width:parent.width;text:modelData.name+" · "+modelData.reference.file+":"+modelData.reference.line;enabled:!root.busy && !root.bufferDirty;onClicked:{root.focused=modelData.reference;root.send("open",{reference:modelData.reference})}}
    GGText {width:parent.width;text:modelData.reference.revision+" · "+modelData.syntax_match+" · "+modelData.excerpt_provenance+"\n"+modelData.excerpt;textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.text;font.pixelSize:10}
   }
  }
  RowLayout {Layout.fillWidth:true
   GgField {id:library;objectName:"codeMapLibrary";Layout.fillWidth:true;placeholderText:"Biblioteksmodul";color:RuntimeTheme.GGTheme.text}
   GgButton {objectName:"codeMapDocumentation";text:"Lokal dokumentation";enabled:!root.busy;onClicked:root.send("docs",{module:library.text})}
  }
  ScrollView {Layout.fillWidth:true;Layout.preferredHeight:root.documentation?100:0;visible:root.documentation.length>0
   TextArea {text:root.documentation;readOnly:true;selectByMouse:true;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text;textFormat:TextEdit.PlainText}}
  GGText {objectName:"codeMapNotice";Layout.fillWidth:true;text:root.notice;color:RuntimeTheme.GGTheme.accent;wrapMode:Text.WordWrap;font.pixelSize:10}
  GGText {Layout.fillWidth:true;text:"AST-anrop och testnamn visar källreferenser. Dynamiska anrop, faktisk testkörning och runtime-beroenden är okända. Planeringssammanfattningen är separat från originalutdragen.";color:RuntimeTheme.GGTheme.muted;wrapMode:Text.WordWrap;font.pixelSize:9}
 }
}
