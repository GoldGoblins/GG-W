import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    objectName: "researchProsePane"
    property var surfaceHost: null
    property string inputText: ""
    property string profile: "CONCISE_SV"
    property var analysis: ({})
    property var edits: ({})
    property int selectedParagraph: 0
    property string ticket: ""
    property var pending: ({})
    property string notice: "Välj en stilprofil. Tio ja/nej-frågor ger konkreta ordliste- och längdträffar per stycke."
    property string reportText: ""
    readonly property bool busy: ticket.length > 0
    readonly property bool stale: !!analysis.revision && (inputText !== analysis.original || profile !== analysis.profile)
    readonly property var paragraphs: analysis.paragraphs || []
    readonly property var paragraph: paragraphs[selectedParagraph] || ({})
    readonly property var selectedEdit: edits[paragraph.id] || ({proposal: paragraph.proposal || "", comment: "", decision: "DRAFT"})

    function bridge(op, payload) {
        if (!surfaceHost || !surfaceHost.researchCommand) return {status:"ERROR",reason:"RESEARCH_UNAVAILABLE"}
        try { return JSON.parse(surfaceHost.researchCommand(JSON.stringify({op:op,payload:payload}))) }
        catch(error) { return {status:"ERROR",reason:"RESEARCH_RESPONSE_INVALID"} }
    }
    function submit(operation, args) {
        if (busy) return false
        var result=bridge("workbench_submit",{operation:operation,arguments:args})
        if (result.status!=="QUEUED") {notice=String(result.reason || result.status);return false}
        pending={operation:operation,text:inputText,profile:profile}
        ticket=result.ticket;notice="Granskar lokalt…";return true
    }
    function analyze() { return submit("prose_analyze",{text:inputText,profile:profile}) }
    function edit(field, value) {
        if (!paragraph.id || stale || busy) return
        var all=Object.assign({},edits),row=Object.assign({},selectedEdit)
        row[field]=value;all[paragraph.id]=row;edits=all;reportText=""
    }
    function portableReview() {
        if (!analysis.revision || stale || busy) return false
        var changes=Object.keys(edits).map(function(id){return Object.assign({id:id},edits[id])})
        return submit("prose_review",{text:analysis.original,profile:analysis.profile,expected_revision:analysis.revision,edits:changes})
    }
    function poll() {
        var result=bridge("workbench_result",{ticket:ticket})
        if (result.status==="RUNNING") return
        ticket=""
        if (pending.text!==inputText || pending.profile!==profile) {notice="Indata ändrades. Den tidigare granskningen behålls; granska de nya uppgifterna igen.";return}
        var value=result.result || result
        if (pending.operation==="prose_review" && value.status==="PROSE_REVIEW_READY") {
            reportText=JSON.stringify(value,null,2);notice="Granskningsdata klar att kopiera. ACCEPTED är ditt deklarerade redaktionsval; originalet är oförändrat.";reportDialog.open();return
        }
        if (value.status==="PROSE_READY" || value.status==="PROSE_EMPTY") {
            if (value.revision!==analysis.revision) {edits=({});selectedParagraph=0;reportText=""}
            analysis=value;notice=String(value.scope);return
        }
        notice="Granskningen behålls. "+String(value.reason || value.status || "Okänt svar")
    }
    function mark(question) {
        var span=(question.marks || [])[0]
        if (!span) return
        original.forceActiveFocus()
        // Backend offsets are Unicode codepoints; Qt positions use UTF-16.
        function utf16Position(count) {
            var value=String(root.paragraph.original),i=0,points=0
            while (i<value.length && points<count) {
                var unit=value.charCodeAt(i++)
                if (unit>=0xd800 && unit<=0xdbff && i<value.length
                        && value.charCodeAt(i)>=0xdc00 && value.charCodeAt(i)<=0xdfff) ++i
                ++points
            }
            return i
        }
        original.select(utf16Position(span.start-paragraph.start),utf16Position(span.end-paragraph.start))
    }
    Timer {interval:80;repeat:true;running:root.busy;onTriggered:root.poll()}
    ScrollView {
        id: viewport
        objectName: "proseViewport"
        anchors.fill: parent
        clip: true
        rightPadding: verticalBar.width + 2
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        ScrollBar.vertical: GgScrollBar {
            id: verticalBar
            objectName: "proseVerticalScrollBar"
            parent: viewport
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            anchors.right: parent.right
            z: 2
            hoverEnabled: true
            keepVisible: true
        }
    ColumnLayout {
        width: viewport.availableWidth
        height: Math.max(implicitHeight, viewport.availableHeight)
        spacing: 7
        GGText {Layout.fillWidth:true;text:"Textgranskning · redaktionella regler";textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.bright;font.pixelSize:16}
        GGText {Layout.fillWidth:true;text:"Original och förslag hålls isär. En regelträff är ett diskussionsunderlag; ingen sanning, språkmodell eller automatisk textändring.";textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;font.pixelSize:11}
        ScrollView {Layout.fillWidth:true;Layout.preferredHeight:110;contentWidth:availableWidth;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
            TextArea {objectName:"proseInput";enabled:!root.busy;text:root.inputText;onTextChanged:root.inputText=text;textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;selectByMouse:true;placeholderText:"Text att granska";color:RuntimeTheme.GGTheme.text;background:Rectangle {color:RuntimeTheme.GGTheme.canvas;border.color:RuntimeTheme.GGTheme.edge}}
        }
        RowLayout {
            Layout.fillWidth:true
            ComboBox {objectName:"proseProfile";enabled:!root.busy;Layout.fillWidth:true;textRole:"title";model:[{id:"CONCISE_SV",title:"Kort sakprosa"},{id:"TECHNICAL_SV",title:"Teknisk förklaring"}];currentIndex:root.profile==="TECHNICAL_SV"?1:0;onActivated:root.profile=model[currentIndex].id
                delegate:ItemDelegate {required property var modelData;width:ListView.view.width;contentItem:GGText {text:modelData.title;textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.text}}
            }
            ResearchAction {objectName:"proseAnalyze";text:root.busy?"Granskar…":"Granska";enabled:!root.busy;onClicked:root.analyze()}
            ResearchAction {objectName:"prosePortable";text:"Granskningsdata";enabled:!!root.analysis.revision&&!root.busy&&!root.stale;onClicked:root.portableReview()}
        }
        GGText {objectName:"proseNotice";Layout.fillWidth:true;text:(root.stale?"ÄNDRAD INDATA · tidigare original och förslag bevaras. ":"")+root.notice;textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.accent;font.pixelSize:11}
        ComboBox {objectName:"proseParagraph";Layout.fillWidth:true;enabled:!root.busy;model:root.paragraphs.map(function(p){return "Stycke "+p.index+" · "+p.matched_questions+"/10 regelträffar"});currentIndex:root.selectedParagraph;onActivated:root.selectedParagraph=currentIndex
            delegate:ItemDelegate {required property string modelData;width:ListView.view.width;contentItem:GGText {text:modelData;textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.text}}
        }
        RowLayout {
            Layout.fillWidth:true;Layout.fillHeight:true;Layout.minimumHeight:200;Layout.preferredHeight:240
            ColumnLayout {Layout.fillWidth:true;Layout.fillHeight:true;Layout.minimumWidth:0;Layout.preferredWidth:1
                GGText {Layout.fillWidth:true;wrapMode:Text.WordWrap;text:"ORIGINAL · exakt stycke";textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.muted;font.pixelSize:11}
                ScrollView {objectName:"proseOriginalViewport";Layout.fillWidth:true;Layout.fillHeight:true;Layout.minimumWidth:0;Layout.minimumHeight:180;contentWidth:availableWidth;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
                    TextArea {id:original;objectName:"proseOriginal";readOnly:true;selectByMouse:true;text:root.paragraph.original || "";textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text;background:Rectangle {color:RuntimeTheme.GGTheme.canvas;border.color:RuntimeTheme.GGTheme.edge}}
                }
            }
            ColumnLayout {Layout.fillWidth:true;Layout.fillHeight:true;Layout.minimumWidth:0;Layout.preferredWidth:1
                GGText {Layout.fillWidth:true;wrapMode:Text.WordWrap;text:"FÖRSLAG · redigerbart utkast";textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.muted;font.pixelSize:11}
                ScrollView {objectName:"proseProposalViewport";Layout.fillWidth:true;Layout.fillHeight:true;Layout.minimumWidth:0;Layout.minimumHeight:180;contentWidth:availableWidth;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
                    TextArea {objectName:"proseProposal";enabled:!!root.paragraph.id&&!root.stale&&!root.busy;selectByMouse:true;text:root.selectedEdit.proposal;textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;onTextChanged:if(activeFocus)root.edit("proposal",text);color:RuntimeTheme.GGTheme.text;background:Rectangle {color:RuntimeTheme.GGTheme.canvas;border.color:RuntimeTheme.GGTheme.edge}}
                }
            }
        }
        RowLayout {Layout.fillWidth:true
            GgField {objectName:"proseComment";Layout.fillWidth:true;enabled:!!root.paragraph.id&&!root.stale&&!root.busy;placeholderText:"Din motivering";text:root.selectedEdit.comment;onTextEdited:root.edit("comment",text)}
            ResearchAction {objectName:"proseAccept";text:"Acceptera";enabled:!!root.paragraph.id&&!root.stale&&!root.busy;onClicked:root.edit("decision","ACCEPTED")}
            ResearchAction {objectName:"proseReject";text:"Avvisa";enabled:!!root.paragraph.id&&!root.stale&&!root.busy;onClicked:root.edit("decision","REJECTED")}
        }
        GGText {Layout.fillWidth:true;text:"Deklarerat val: "+String(root.selectedEdit.decision);textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.muted;font.pixelSize:10}
        ListView {objectName:"proseQuestions";Layout.fillWidth:true;Layout.preferredHeight:180;clip:true;model:root.paragraph.questions || [];ScrollBar.vertical:GgScrollBar {}
            delegate:ItemDelegate {required property var modelData;objectName:"proseQuestion_"+modelData.id;width:ListView.view.width;height:questionText.implicitHeight+12;onClicked:root.mark(modelData)
                contentItem:GGText {id:questionText;text:modelData.answer+" · "+modelData.question+" ("+modelData.count+")"+(modelData.answer==="YES"?"\n"+modelData.advice:"");textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:modelData.answer==="YES"?RuntimeTheme.GGTheme.accent:RuntimeTheme.GGTheme.muted;font.pixelSize:11}
            }
        }
    }
    }
    Dialog {id:reportDialog;objectName:"proseReportDialog";parent:root;anchors.centerIn:parent;width:Math.max(240,root.width-20);height:Math.max(200,root.height-20);modal:true;title:"Original och granskning · JSON att kopiera";standardButtons:Dialog.Close
        ScrollView {anchors.fill:parent;TextArea {objectName:"proseReport";text:root.reportText;textFormat:TextEdit.PlainText;readOnly:true;selectByMouse:true;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text;background:Rectangle {color:RuntimeTheme.GGTheme.canvas}}}
    }
}
