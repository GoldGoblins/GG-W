import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs

Item {
    id: root
    objectName: "researchExperimentSurface"
    property var surfaceHost: null
    property var experiment: ({})
    property var saved: []
    property string ticket: ""
    property string operation: ""
    property string notice: "Lokala utkast · inga modeller eller externa effekter"
    property string selectedRowId: ""
    property string sourceText: ""
    readonly property bool busy: ticket.length > 0
    readonly property var rows: experiment.assessment ? experiment.assessment.rows : []
    function bridge(op,payload) {
        if (!surfaceHost || !surfaceHost.researchCommand) return {status:"ERROR"}
        try { return JSON.parse(surfaceHost.researchCommand(JSON.stringify({op:op,payload:payload}))) }
        catch(error) { return {status:"ERROR",reason:"Invalid bridge result"} }
    }
    function submit(name,payload) {
        if (busy) return false
        var result=bridge("workbench_submit",{operation:"experiment_"+name,arguments:payload || ({})})
        if(result.status!=="QUEUED"){notice=String(result.reason || result.status);return false}
        operation=name;ticket=result.ticket;return true
    }
    function poll() {
        var response=bridge("workbench_result",{ticket:ticket})
        if(response.status==="RUNNING")return
        ticket=""
        var result=response.result || response
        notice=String(result.reason || result.status)
        if(result.experiment){experiment=result.experiment;experimentId.text=experiment.experiment_id;chart.requestPaint()}
        if(result.experiments)saved=result.experiments
        if(result.status==="EXPERIMENT_SOURCE_OPEN" || result.status==="EXPERIMENT_SOURCE_UNAVAILABLE" || result.status==="OBSERVATION_FRAGMENT") {
            sourceText=JSON.stringify(result,null,2);sourcePopup.open()
        }
        if(result.status==="EXPERIMENT_EXPORTED")notice="Sparad lokal "+String(result.format)+": "+String(result.path)+" · extern effekt ej utförd"
    }
    function fromJson(name,key) {
        try { var payload=({});payload[key]=JSON.parse(input.text);return submit(name,payload) }
        catch(error){notice="Ogiltig JSON";return false}
    }
    function appendAttempts() {
        try{return submit("append",{experiment_id:experiment.experiment_id,expected_revision:experiment.revision,attempts:JSON.parse(input.text),workflow_state:interrupted.checked ? "INTERRUPTED":"RESEARCH_DRAFT"})}
        catch(error){notice="Ogiltig försöks-JSON";return false}
    }
    function openSource(reference) { return submit("source",{experiment_id:experiment.experiment_id,revision:experiment.revision,reference:reference}) }
    function openArtifact(reference) {
        if(busy)return false
        var result=bridge("workbench_submit",{operation:"observation",arguments:reference})
        if(result.status!=="QUEUED"){notice=String(result.reason || result.status);return false}
        operation="artifact";ticket=result.ticket;return true
    }
    Timer { interval:100;repeat:true;running:root.busy;onTriggered:root.poll() }
    Component.onCompleted: if(root.surfaceHost)root.submit("list_experiments",{})
    FileDialog {
        id: exportDialog
        title: "Spara lokal granskningsleverans"
        fileMode: FileDialog.SaveFile
        nameFilters: ["Portabel HTML (*.html)","Utskrifts-PDF (*.pdf)"]
        onAccepted: root.submit("export",{experiment_id:root.experiment.experiment_id,revision:root.experiment.revision,path:String(selectedFile),format:String(selectedFile).toLowerCase().endsWith(".pdf") ? "PDF":"HTML"})
    }
    Popup {
        id: sourcePopup
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(850,root.width-20);height: Math.min(600,root.height-20)
        modal:true;closePolicy:Popup.CloseOnEscape | Popup.CloseOnPressOutside
        background:Rectangle {color:RuntimeTheme.GGTheme.panel}
        ScrollView {anchors.fill:parent;TextArea {objectName:"experimentSourceText";readOnly:true;text:root.sourceText;textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text}}
    }
    ColumnLayout {
        anchors.fill:parent;spacing:6
        Label {Layout.fillWidth:true;text:root.notice;textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.accent}
        RowLayout {
            GgField {id:experimentId;objectName:"experimentId";Layout.fillWidth:true;enabled:!root.busy;placeholderText:"Sparat experiment-ID"}
            ResearchAction {text:"Lista";enabled:!root.busy;onClicked:root.submit("list_experiments",{})}
            ResearchAction {objectName:"experimentOpen";text:"Öppna";enabled:!root.busy && !!experimentId.text;onClicked:root.submit("open_experiment",{experiment_id:experimentId.text})}
            ComboBox {model:root.saved;textRole:"title";Layout.maximumWidth:220;enabled:!root.busy;onActivated:experimentId.text=root.saved[currentIndex].experiment_id}
        }
        Label {Layout.fillWidth:true;text:"JSON är data. Skapa med frysta månader/population/urvalsfrö/varianter/försöksfrön; lägg sedan till råförsök. Förlorade perioder och misslyckanden tas med. Se knowledge/research-experiments.md.";textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.text}
        ScrollView {
            Layout.fillWidth:true;Layout.preferredHeight:110
            TextArea {id:input;objectName:"experimentInput";enabled:!root.busy;textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;placeholderText:"Experimentobjekt eller lista med försök";color:RuntimeTheme.GGTheme.text}
        }
        RowLayout {
            ResearchAction {objectName:"experimentCreate";text:"Spara research";enabled:!root.busy;onClicked:root.fromJson("create","spec")}
            ResearchAction {objectName:"experimentAppend";text:"Spara alla försök";enabled:!root.busy && !!root.experiment.experiment_id;onClicked:root.appendAttempts()}
            CheckBox {id:interrupted;text:"Avbrutet utkast";enabled:!root.busy}
            ResearchAction {text:"Äldre revision";enabled:!root.busy && Number(root.experiment.revision)>1;onClicked:root.submit("open_experiment",{experiment_id:root.experiment.experiment_id,revision:root.experiment.revision-1})}
        }
        RowLayout {
            GgField {id:asOf;Layout.fillWidth:true;placeholderText:"Bedömningens ISO-tid med tidszon";text:new Date().toISOString();enabled:!root.busy}
            GgField {id:objection;Layout.fillWidth:true;placeholderText:"Öppen invändning";text:"Underlaget är inte oberoende bekräftat";enabled:!root.busy}
            ResearchAction {objectName:"experimentAssess";text:"Spara bedömning";enabled:!root.busy && !!root.experiment.experiment_id;onClicked:root.submit("assess",{experiment_id:root.experiment.experiment_id,expected_revision:root.experiment.revision,as_of:asOf.text,open_objection:objection.text})}
            ResearchAction {objectName:"experimentDraft";text:"Spara rapport";enabled:!root.busy && !!root.experiment.assessment;onClicked:root.submit("draft",{experiment_id:root.experiment.experiment_id,expected_revision:root.experiment.revision})}
            ResearchAction {objectName:"experimentExport";text:"Exportera…";enabled:!root.busy && !!root.experiment.report;onClicked:exportDialog.open()}
        }
        Label {
            Layout.fillWidth:true;textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.text
            text:root.experiment.experiment_id ? String(root.experiment.title)+" · revision "+root.experiment.revision+" · "+root.experiment.workflow_state+"\nMånader: "+JSON.stringify(root.experiment.months)+" · urval "+root.experiment.sampling+" / "+root.experiment.sample_seed+" · försöksfrön "+JSON.stringify(root.experiment.attempt_seeds)+"\nSteg: "+root.experiment.steps+" · filter "+root.experiment.filter+" · metod "+JSON.stringify(root.experiment.method)+" · nämnare "+String(root.experiment.denominator)+"\nBedömning: "+JSON.stringify(root.experiment.assessment ? {periods:root.experiment.assessment.periods,mean:root.experiment.assessment.mean_loss,median:root.experiment.assessment.median_known_loss,gaps:root.experiment.assessment.gaps,variants:root.experiment.assessment.variant_summaries}:null)+"\nIntäkt okänd · extern effekt ej utförd" : ""
        }
        RowLayout {
            Layout.fillWidth:true
            Repeater {model:root.experiment.artifacts || [];delegate:ResearchAction {required property var modelData;text:String(modelData.stage)+" r"+String(modelData.revision);enabled:!root.busy;onClicked:root.openArtifact(modelData.reference)}}
        }
        ScrollView {
            Layout.fillWidth:true;Layout.preferredHeight:100
            Canvas {
                id:chart;objectName:"experimentChart";width:700;height:Math.max(80,root.rows.length*24)
                property var rowIds:root.rows.map(function(r){return r.row_id})
                onRowIdsChanged:requestPaint()
                onPaint:{var ctx=getContext("2d");ctx.clearRect(0,0,width,height);ctx.font="11px sans-serif";var max=1;root.rows.forEach(function(r){if(r.loss!==null)max=Math.max(max,Math.abs(r.loss))});root.rows.forEach(function(r,i){ctx.fillStyle=RuntimeTheme.GGTheme.text;ctx.fillText(r.row_id,2,i*24+16);ctx.fillStyle=r.loss>0?"#a94141":"#3b8463";if(r.loss!==null)ctx.fillRect(r.loss<0?350-Math.abs(r.loss)/max*220:350,i*24+3,Math.max(1,Math.abs(r.loss)/max*220),16);ctx.fillStyle=RuntimeTheme.GGTheme.text;ctx.fillText(r.loss===null?"UNKNOWN":String(r.loss),590,i*24+16)})}
                MouseArea {anchors.fill:parent;onClicked:function(mouse){var row=root.rows[Math.floor(mouse.y/24)];if(row)root.selectedRowId=row.row_id}}
            }
        }
        ListView {
            objectName:"experimentRows";Layout.fillWidth:true;Layout.fillHeight:true;clip:true;spacing:4;model:root.rows
            delegate:Column {
                required property var modelData
                width:ListView.view.width;spacing:3
                Label {width:parent.width;textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:modelData.row_id===root.selectedRowId?RuntimeTheme.GGTheme.accent:RuntimeTheme.GGTheme.text;text:modelData.row_id+" · "+modelData.case_id+" · "+modelData.month+" · "+modelData.variant+" / "+modelData.seed+" · "+modelData.state+" · raw "+String(modelData.raw_value)+" / baseline "+String(modelData.baseline_raw)+" / loss "+String(modelData.loss)+"\n"+modelData.assessment_text+" · "+JSON.stringify(modelData.explanation)+"\nKomponenter: "+JSON.stringify(modelData.components)}
                Repeater {model:modelData.sources;delegate:ResearchAction {required property var modelData;text:"Öppna exakt sparat källutdrag";enabled:!root.busy;onClicked:root.openSource(modelData.reference)}}
            }
        }
    }
}
