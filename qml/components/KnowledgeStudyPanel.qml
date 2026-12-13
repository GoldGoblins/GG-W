import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "." as RuntimeTheme

Dialog {
    id:root;objectName:"knowledgeStudyDialog";title:"Studieguide och lokal kurs"
    modal:false;dim:false;standardButtons:Dialog.Close
    width:Math.max(300,Math.min(1100,parent?parent.width-24:1100));height:Math.max(300,Math.min(820,parent?parent.height-24:820))
    property var surfaceHost:null
    property var sourceCandidate:null
    signal sourceRequested(var source)
    property var sources:[]
    property var material:null
    property var record:({})
    property var library:({items:[],learners:[]})
    property bool busy:false
    property string notice:""
    property string owner:String(Date.now())+":"+String(Math.random())
    property string requestID:""
    property string requestOp:""
    property int serial:0
    property int selectedModule:0
    property string learnerID:""
    property string markdownExport:""
    property bool pendingLearnerOpen:false
    property bool activityUnknown:false
    property bool cardRevealed:false
    function closeAll(){root.close();if(exportDialog)exportDialog.close()}
    readonly property var kinds:["GUIDE","EXPLANATION","QUIZ","EXERCISE","CARD"]
    readonly property var activeModule:root.material && root.material.modules[root.selectedModule] || null
    function dataKey(value) {
        if(value===null || typeof value!=="object")return JSON.stringify(value)
        if(Array.isArray(value))return "["+value.map(function(v){return root.dataKey(v)}).join(",")+"]"
        return "{"+Object.keys(value).sort().map(function(key){return JSON.stringify(key)+":"+root.dataKey(value[key])}).join(",")+"}"
    }
    function send(op,payload) {
        if(root.busy || !root.surfaceHost || !root.surfaceHost.knowledgeReaderAction)return false
        var id=root.owner+":"+String(++root.serial)
        if(!root.surfaceHost.knowledgeReaderAction(JSON.stringify({op:op,payload:payload || {},request_id:id}))){root.notice="Åtgärden kunde inte starta. Vänta tills pågående läsning är klar.";return false}
        root.requestID=id;root.requestOp=op;root.busy=true;return true
    }
    function refreshLibrary(){return root.send("study-library",{})}
    function addSource() {
        var source=root.sourceCandidate
        if(!source || !source.quote || source.quote.replace(/[\uD800-\uDBFF][\uDC00-\uDFFF]/g,"_").length>4000){root.notice="Öppna originaltext och markera högst 4 000 tecken som underlag.";return false}
        if(root.sources.length>=16){root.notice="Urvalet kan ha högst 16 passager.";return false}
        var rows=root.sources.slice(),same=rows.some(function(s){return s.source_id===source.source_id && s.revision===source.revision && s.page===source.page && s.quote===source.quote && s.start===source.start && s.end===source.end})
        if(!same)rows.push({source_id:source.source_id,revision:source.revision,page:source.page,quote:source.quote,start:source.start,end:source.end})
        root.sources=rows;root.notice=String(rows.length)+" valda källpassager";return true
    }
    function generate() {
        return root.send("study-draft",{sources:root.sources,title:guideTitle.text,audience:audience.text,level:level.text,
            subject:subject.text,instructions:instructions.text,template:["OVERVIEW","GUIDED_QUESTIONS","WORKED_STEPS"][structure.currentIndex]})
    }
    function fillModule() {
        var m=root.material && root.material.modules[root.selectedModule]
        if(!m)return
        moduleTitle.text=m.title;moduleText.text=m.markdown;kind.currentIndex=root.kinds.indexOf(m.kind)
        prerequisites.text=(m.requires || []).map(function(key){return String(root.material.modules.findIndex(function(row){return row.key===key})+1)}).join(",")
        question.text=m.quiz?m.quiz.question:"";choices.text=m.quiz?m.quiz.choices.join("\n"):"";explanation.text=m.quiz?m.quiz.explanation:""
        expected.value=m.quiz?m.quiz.answer+1:1
        cardFront.text=m.card?m.card.front:"";cardBack.text=m.card?m.card.back:"";cardHint.text=m.card?m.card.hint:"";root.cardRevealed=false
        var saved=(root.record.progress || {})[m.key] || {}
        learnerNote.text=saved.note || "";answerChoice.currentIndex=typeof saved.answer==="number"?saved.answer:0
    }
    function putModule() {
        if(root.busy || !root.material)return false
        var body=JSON.parse(JSON.stringify(root.material)),m=body.modules[root.selectedModule]
        if(!m)return false
        m.title=moduleTitle.text;m.markdown=moduleText.text;m.kind=root.kinds[kind.currentIndex]
        var requires=[],numbers=prerequisites.text.trim()?prerequisites.text.split(","):[]
        for(var j=0;j<numbers.length;++j){var n=Number(numbers[j].trim())-1
            if(!numbers[j].trim() || !isFinite(n) || n<0 || n>=root.selectedModule || Math.floor(n)!==n || requires.indexOf(body.modules[n].key)>=0){root.notice="Förkrav ska vara olika tidigare moments radnummer.";return false}
            requires.push(body.modules[n].key)}
        m.requires=requires
        m.quiz=m.kind==="QUIZ"?{question:question.text,choices:choices.text.split("\n"),answer:expected.value-1,explanation:explanation.text}:null
        if(m.kind==="CARD")m.card={front:cardFront.text,back:cardBack.text,hint:cardHint.text}
        else if(Object.prototype.hasOwnProperty.call(m,"card"))m.card=null
        body.title=guideTitle.text;body.audience=audience.text;body.level=level.text;body.subject=subject.text;body.instructions=instructions.text
        body.template=["OVERVIEW","GUIDED_QUESTIONS","WORKED_STEPS"][structure.currentIndex]
        root.material=body
        return true
    }
    function selectModule(index){if(root.busy || !root.putModule())return;root.selectedModule=index;root.fillModule()}
    function addModule() {
        if(root.busy || !root.material || root.material.modules.length>=32)return
        if(!root.putModule())return;var body=JSON.parse(JSON.stringify(root.material))
        body.modules.push({key:"module-"+String(Date.now())+"-"+String(++root.serial),title:"Nytt moment",kind:"GUIDE",markdown:"Redigera momentets innehåll.",sources:body.sources.map(function(_,i){return i}),requires:[],quiz:null})
        root.material=body;root.selectedModule=body.modules.length-1;root.fillModule()
    }
    function save() {
        if(!root.putModule())return false
        return root.send("study-save",{material:root.material,id:root.record.id || null,expected_revision:root.record.revision || null})
    }
    function openSaved(id,revision) {
        if(root.record.id && root.material && (!root.putModule() || root.dataKey(root.material)!==root.dataKey(root.record.material))){root.notice="Spara redigeringen före byte av kursrevision.";return false}
        return root.send("study-open",{id:id,revision:revision || null,learner:root.learnerID || null})
    }
    function selectLearner(id) {
        if(root.busy)return false
        if(root.material && root.record.id){
            if(!root.putModule() || root.dataKey(root.material)!==root.dataKey(root.record.material)){root.notice="Spara redigeringen före byte av deltagare.";return false}
            if(!root.send("study-open",{id:root.record.id,revision:root.record.revision,learner:id}))return false
            root.record=Object.assign({},root.record,{learner:id,progress:{}})
        }
        root.learnerID=id;root.activityUnknown=false;return true
    }
    function createLearner() {
        if(root.material && root.record.id && (!root.putModule() || root.dataKey(root.material)!==root.dataKey(root.record.material))){root.notice="Spara redigeringen före byte av deltagare.";return false}
        return root.send("study-learner",{label:learnerLabel.text})
    }
    function progress() {
        if(!root.putModule())return false
        if(root.dataKey(root.material)!==root.dataKey(root.record.material)){root.notice="Spara den redigerade kursrevisionen före deltagarens aktivitet.";return false}
        var m=root.material && root.material.modules[root.selectedModule]
        if(!m || !root.record.id || !root.learnerID)return false
        return root.send("study-progress",{id:root.record.id,revision:root.record.revision,learner:root.learnerID,module:m.key,
            answer:m.kind==="QUIZ"?answerChoice.currentIndex:null,complete:m.kind!=="QUIZ",note:learnerNote.text})
    }
    function activityText() {
        if(root.activityUnknown)return "Aktiviteten kunde inte läsas för vald deltagare. Öppna den sparade kursen igen."
        var m=root.material && root.material.modules[root.selectedModule],p=m && root.record.progress && root.record.progress[m.key]
        if(!p)return "Ingen sparad aktivitet för deltagaren i detta moment."
        if(m.kind==="CARD")return (p.answer==="RECALLED"?"Egen bedömning: kom ihåg.":p.answer==="AGAIN"?"Egen bedömning: öva igen.":"Kortets svar öppnat.")+"\nDetta är en egen aktivitetsuppgift, inte verifierad förståelse."
        var status=p.correct===true?"Svaret stämmer med sparat facit.":p.correct===false?"Svaret stämmer inte med sparat facit.":p.complete?"Genomfört moment (egen markering).":"Sparad aktivitet."
        return status+"\n"+String(p.feedback || "")
    }
    function cardProgress(answer) {
        if(!root.putModule() || root.dataKey(root.material)!==root.dataKey(root.record.material)){root.notice="Spara kortets redigerade revision först.";return false}
        var m=root.material.modules[root.selectedModule]
        return root.send("study-progress",{id:root.record.id,revision:root.record.revision,learner:root.learnerID,module:m.key,answer:answer,complete:answer==="RECALLED",note:learnerNote.text})
    }
    function acceptRecord(result) {
        root.record=result;root.material=result.material;root.sources=result.material.sources
        if(result.learner)root.learnerID=result.learner
        root.activityUnknown=false
        guideTitle.text=result.material.title;audience.text=result.material.audience;level.text=result.material.level
        subject.text=result.material.subject;instructions.text=result.material.instructions
        structure.currentIndex=["OVERVIEW","GUIDED_QUESTIONS","WORKED_STEPS"].indexOf(result.material.template)
        root.selectedModule=Math.max(0,result.material.modules.findIndex(function(m){return m.key===result.resume_module}));root.fillModule()
        root.notice=(result.historical?"Äldre kursrevision. ":"")+(result.source_states || []).map(function(s){return "Källsida "+s.page+": "+s.state}).join(" · ")
    }
    Connections {
        target:root.surfaceHost;ignoreUnknownSignals:true
        function onKnowledgeImportFinished(raw) {
            var result
            try{result=JSON.parse(raw)}catch(e){return}
            if(!result.study_response || result.request_id!==root.requestID)return
            root.busy=false
            if(result.status==="ERROR"){root.notice=String(result.reason);if(["study-open","study-progress","study-learner"].indexOf(root.requestOp)>=0)root.activityUnknown=true;root.library=Object.assign({},root.library);return}
            if(result.status==="STUDY_LIBRARY"){root.library=result;if(root.pendingLearnerOpen && root.record.id){root.pendingLearnerOpen=false;root.openSaved(root.record.id,root.record.revision)}return}
            if(result.status==="STUDY_DRAFT"){
                root.record=({});root.material=result.material;root.selectedModule=0;root.fillModule()
                root.notice="Lokalt mallutkast från dina valda passager. Redigera och granska före användning.";return
            }
            if(result.status==="STUDY_MATERIAL"){root.acceptRecord(result);if(root.learnerID && !result.learner)root.openSaved(result.id,result.revision);return}
            if(result.status==="STUDY_LEARNER"){root.learnerID=result.id;root.pendingLearnerOpen=!!root.record.id;root.record=Object.assign({},root.record,{learner:result.id,progress:{}});root.refreshLibrary();return}
            if(result.status==="STUDY_MARKDOWN"){root.markdownExport=result.text;exportDialog.open();return}
            if(result.status==="STUDY_SOURCE"){root.close();root.sourceRequested(result.source)}
        }
    }
    onSurfaceHostChanged:{root.requestID="";root.busy=false;root.sources=[];root.material=null;root.record=({});root.library=({items:[],learners:[]});root.learnerID="";root.pendingLearnerOpen=false;root.activityUnknown=false;root.closeAll()}
    contentItem:ColumnLayout {
        GGText {Layout.fillWidth:true;text:"Original, redigerad studieguide och deltagarnas aktivitet hålls separat. Ett rätt quizsvar jämförs med ditt sparade facit; det bevisar inte förståelse.";textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted}
        Flow {Layout.fillWidth:true;spacing:5
            GgButton {objectName:"knowledgeStudyAddSource";text:"Lägg till markerad källpassage";enabled:!root.busy;onClicked:root.addSource()}
            GgButton {text:"Rensa källurval";enabled:!root.busy;onClicked:root.sources=[]}
            GgButton {objectName:"knowledgeStudyLibrary";text:"Sparade guider och deltagare";enabled:!root.busy;onClicked:root.refreshLibrary()}
        }
        ComboBox {id:libraryChoice;objectName:"knowledgeStudyLibraryChoice";Layout.fillWidth:true;visible:root.library.items.length>0;enabled:!root.busy;model:root.library.items;textRole:"title"
            currentIndex:model.findIndex(function(r){return r.id===root.record.id})
            onActivated:{if(!root.openSaved(model[currentIndex].id,model[currentIndex].revision))currentIndex=Qt.binding(function(){return model.findIndex(function(r){return r.id===root.record.id})})}
            delegate:ItemDelegate {id:libraryEntry;required property var modelData;required property int index;width:libraryChoice.width;text:String(modelData.title);highlighted:libraryChoice.highlightedIndex===index
                contentItem:GGText {text:libraryEntry.text;textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.text;elide:Text.ElideRight}}
        }
        ComboBox {objectName:"knowledgeStudyRevisionChoice";Layout.fillWidth:true;visible:!!root.record.id;enabled:!root.busy
            model:(root.record.history || []).map(function(r,i){return {revision:r.revision,label:"Revision "+String(root.record.history.length-i)+" · "+new Date(r.created*1000).toLocaleString()}});textRole:"label"
            currentIndex:model.findIndex(function(r){return r.revision===root.record.revision})
            onActivated:{if(!root.openSaved(root.record.id,model[currentIndex].revision))currentIndex=Qt.binding(function(){return model.findIndex(function(r){return r.revision===root.record.revision})})}}
        ScrollView {id:studyViewport;objectName:"knowledgeStudyViewport";Layout.fillWidth:true;Layout.fillHeight:true;clip:true;enabled:!root.busy
            rightPadding:studyVerticalBar.width+2
            contentWidth:availableWidth
            ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
            ScrollBar.vertical:GgScrollBar {
                id:studyVerticalBar;objectName:"knowledgeStudyVerticalScrollBar"
                parent:studyViewport
                anchors.top:parent.top;anchors.bottom:parent.bottom;anchors.right:parent.right
                z:2;hoverEnabled:true;keepVisible:true
            }
            ColumnLayout {width:studyViewport.availableWidth;spacing:6
                TextField {id:guideTitle;objectName:"knowledgeStudyTitle";Layout.fillWidth:true;placeholderText:"Guidens eller kursens titel";color:RuntimeTheme.GGTheme.text}
                TextField {id:audience;objectName:"knowledgeStudyAudience";Layout.fillWidth:true;placeholderText:"Målgrupp";color:RuntimeTheme.GGTheme.text}
                TextField {id:level;objectName:"knowledgeStudyLevel";Layout.fillWidth:true;placeholderText:"Nivå";color:RuntimeTheme.GGTheme.text}
                TextField {id:subject;objectName:"knowledgeStudySubject";Layout.fillWidth:true;placeholderText:"Ämnesdel";color:RuntimeTheme.GGTheme.text}
                TextArea {id:instructions;objectName:"knowledgeStudyInstructions";Layout.fillWidth:true;Layout.preferredHeight:55;placeholderText:"Egna instruktioner för guiden";textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text}
                ComboBox {id:structure;objectName:"knowledgeStudyStructure";Layout.fillWidth:true;model:["Översikt","Frågor och belägg","Steg för steg"]}
                GgButton {objectName:"knowledgeStudyGenerate";text:"Skapa lokalt mallutkast";enabled:!root.busy && root.sources.length>0;onClicked:root.generate()}
                GGText {Layout.fillWidth:true;text:String(root.sources.length)+" källpassager valda";color:RuntimeTheme.GGTheme.muted}
                Repeater {model:root.sources;delegate:GgButton {required property var modelData;required property int index;Layout.fillWidth:true;text:"Källpassage "+(index+1)+" · sida "+modelData.page;enabled:!root.busy;onClicked:root.send("study-source",{source:modelData})}}
                Flow {Layout.fillWidth:true;visible:!!root.material;spacing:5
                    Repeater {model:root.material?root.material.modules:[];delegate:GgButton {required property var modelData;required property int index;objectName:"knowledgeStudyModule"+index;textFormat:Text.PlainText;text:(root.record.progress && root.record.progress[modelData.key] && root.record.progress[modelData.key].complete?"✓ ":"")+String(index+1)+" · "+modelData.title;onClicked:root.selectModule(index)}}
                    GgButton {objectName:"knowledgeStudyAddModule";text:"Nytt moment";onClicked:root.addModule()}
                }
                ColumnLayout {Layout.fillWidth:true;visible:!!root.material
                    TextField {id:moduleTitle;objectName:"knowledgeStudyModuleTitle";Layout.fillWidth:true;placeholderText:"Momentets titel";color:RuntimeTheme.GGTheme.text}
                    ComboBox {id:kind;objectName:"knowledgeStudyKind";Layout.fillWidth:true;model:["Guide","Förklaring","Quiz","Övning","Lärkort"]}
                    TextField {id:prerequisites;objectName:"knowledgeStudyPrerequisites";Layout.fillWidth:true;placeholderText:"Tidigare moments radnummer som förkrav, exempelvis 1,2";color:RuntimeTheme.GGTheme.text}
                    TextArea {id:moduleText;objectName:"knowledgeStudyMarkdown";Layout.fillWidth:true;Layout.preferredHeight:180;textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;selectByMouse:true;color:RuntimeTheme.GGTheme.text}
                    TextArea {id:question;objectName:"knowledgeStudyQuestion";Layout.fillWidth:true;Layout.preferredHeight:50;visible:kind.currentIndex===2;placeholderText:"Quizfråga";textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text}
                    TextArea {id:choices;objectName:"knowledgeStudyChoices";Layout.fillWidth:true;Layout.preferredHeight:70;visible:kind.currentIndex===2;placeholderText:"Två till sex svar, ett per rad";textFormat:TextEdit.PlainText;color:RuntimeTheme.GGTheme.text}
                    SpinBox {id:expected;objectName:"knowledgeStudyExpected";visible:kind.currentIndex===2;from:1;to:6;value:1;editable:true}
                    TextArea {id:explanation;objectName:"knowledgeStudyExplanation";Layout.fillWidth:true;Layout.preferredHeight:60;visible:kind.currentIndex===2;placeholderText:"Förklara ditt facit med stöd i källan";textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text}
                    TextArea {id:cardFront;objectName:"knowledgeStudyCardFront";Layout.fillWidth:true;Layout.preferredHeight:55;visible:kind.currentIndex===4;placeholderText:"Lärkortets fråga";textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text}
                    TextArea {id:cardBack;objectName:"knowledgeStudyCardBack";Layout.fillWidth:true;Layout.preferredHeight:70;visible:kind.currentIndex===4;placeholderText:"Lärkortets svar med källstöd";textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text}
                    TextArea {id:cardHint;objectName:"knowledgeStudyCardHint";Layout.fillWidth:true;Layout.preferredHeight:45;visible:kind.currentIndex===4;placeholderText:"Valfri ledtråd";textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text}
                    Flow {Layout.fillWidth:true;spacing:5
                        GgButton {objectName:"knowledgeStudySave";text:"Spara granskad revision";enabled:!root.busy;onClicked:root.save()}
                        GgButton {objectName:"knowledgeStudyExport";text:"Visa Markdown-export";enabled:!root.busy && !!root.record.id;onClicked:root.send("study-markdown",{id:root.record.id,revision:root.record.revision})}
                    }
                }
                GGText {Layout.fillWidth:true;text:"Deltagare och aktivitet";color:RuntimeTheme.GGTheme.bright}
                TextField {id:learnerLabel;objectName:"knowledgeStudyLearnerLabel";Layout.fillWidth:true;placeholderText:"Deltagarens lokala visningsnamn";color:RuntimeTheme.GGTheme.text}
                GgButton {objectName:"knowledgeStudyLearnerAdd";text:"Lägg till deltagare";enabled:!root.busy;onClicked:root.createLearner()}
                ComboBox {id:learnerChoice;objectName:"knowledgeStudyLearnerChoice";Layout.fillWidth:true;model:root.library.learners;textRole:"label";enabled:!root.busy
                    currentIndex:model.findIndex(function(r){return r.id===root.learnerID})
                    onActivated:{if(!root.selectLearner(model[currentIndex].id))currentIndex=Qt.binding(function(){return model.findIndex(function(r){return r.id===root.learnerID})})}
                    delegate:ItemDelegate {id:learnerEntry;required property var modelData;required property int index;width:learnerChoice.width;text:String(modelData.label);highlighted:learnerChoice.highlightedIndex===index
                        contentItem:GGText {text:learnerEntry.text;textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.text;elide:Text.ElideRight}}
                }
                ColumnLayout {Layout.fillWidth:true;visible:root.activeModule && root.activeModule.kind==="CARD"
                    GGText {objectName:"knowledgeStudyCardFace";Layout.fillWidth:true;text:root.activeModule && root.activeModule.card?(root.cardRevealed?root.activeModule.card.back:root.activeModule.card.front):"";textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.text}
                    GGText {Layout.fillWidth:true;text:root.activeModule && root.activeModule.card?root.activeModule.card.hint:"";textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted}
                    Flow {Layout.fillWidth:true;spacing:5
                        GgButton {objectName:"knowledgeStudyCardReveal";text:"Visa svar";enabled:!root.busy;onClicked:root.cardRevealed=true}
                        GgButton {objectName:"knowledgeStudyCardRecall";text:"Kom ihåg";enabled:!root.busy && root.cardRevealed && !!root.record.id && !!root.learnerID;onClicked:root.cardProgress("RECALLED")}
                        GgButton {objectName:"knowledgeStudyCardAgain";text:"Öva igen";enabled:!root.busy && root.cardRevealed && !!root.record.id && !!root.learnerID;onClicked:root.cardProgress("AGAIN")}
                    }
                }
                ComboBox {id:answerChoice;objectName:"knowledgeStudyAnswer";Layout.fillWidth:true;visible:root.activeModule && root.activeModule.kind==="QUIZ";model:root.activeModule && root.activeModule.quiz?root.activeModule.quiz.choices:[]
                    delegate:ItemDelegate {id:answerEntry;required property var modelData;required property int index;width:answerChoice.width;text:String(modelData);highlighted:answerChoice.highlightedIndex===index
                        contentItem:GGText {text:answerEntry.text;textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.text;elide:Text.ElideRight}}
                }
                TextArea {id:learnerNote;objectName:"knowledgeStudyLearnerNote";Layout.fillWidth:true;Layout.preferredHeight:55;placeholderText:"Egen anteckning till momentet";textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text}
                GgButton {objectName:"knowledgeStudyProgress";text:"Spara svar eller genomfört moment";visible:!root.activeModule || root.activeModule.kind!=="CARD";enabled:!root.busy && !root.activityUnknown && !!root.learnerID && !!root.record.id;onClicked:root.progress()}
                GGText {objectName:"knowledgeStudyFeedback";Layout.fillWidth:true;text:root.activityText();textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.text}
            }
        }
        GGText {objectName:"knowledgeStudyNotice";Layout.fillWidth:true;text:root.busy?"Läser eller sparar lokalt…":root.notice;textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted}
    }
    Dialog {id:exportDialog;parent:Overlay.overlay;anchors.centerIn:parent;width:Math.max(280,Math.min(900,parent?parent.width-24:900));height:Math.max(280,Math.min(700,parent?parent.height-24:700));title:"Markdown från sparad revision";standardButtons:Dialog.Close
        contentItem:ScrollView {TextArea {objectName:"knowledgeStudyExportText";text:root.markdownExport;readOnly:true;selectByMouse:true;textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text}}
        background:Rectangle {color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:5}}
    background:Rectangle {color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:5}
}
