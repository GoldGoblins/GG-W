import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id:root;objectName:"claimHistoryDialog";property var controller:null
    property var history:controller?controller.claimHistory || {}:({})
    property var selectedRefs:({})
    property string draftKey:""
    property string sourceFilter:""
    property string loadedClaim:""
    property string loadedHead:""
    parent:Overlay.overlay;anchors.centerIn:parent;modal:false;dim:false;title:"Påståendets historik och efterkontroll"
    width:Math.max(300,Math.min(1100,parent?parent.width-24:1000));height:Math.max(300,Math.min(850,parent?parent.height-24:760))
    standardButtons:Dialog.Close
    function newKey(){return Date.now().toString(36)+"-"+Math.random().toString(36).slice(2)}
    function setChoice(control,key){var i=control.model.findIndex(function(v){return v.key===key});control.currentIndex=i>=0?i:0}
    function resetDraft(){
        draftKey=newKey();selectedRefs=({});note.text="";correction.text="";action.text="";official.text="";causalClaim.text=""
        var a=history.current_assessment || {}
        setChoice(recordKind,a.record_kind);setChoice(claimType,a.claim_type);setChoice(certainty,a.certainty)
        setChoice(presentation,a.presentation);setChoice(finding,a.finding_state)
        setChoice(observationKind,"UNKNOWN")
        setChoice(kind,history.head?"CLASSIFICATION":"FIRST_OBSERVATION")
        authority.text=a.authority || "";popularity.text=a.popularity || ""
        ;[sourceTime,detected,interpreted,approved,completed,confirmed,verified,eventAt,publishedAt,fetchedAt].forEach(function(f){f.text=""})
    }
    function label(value) {
        var labels={FIRST_OBSERVATION:"Första observation",INTERPRETATION:"Tolkning",CLASSIFICATION:"Klassificering",CORRECTION:"Rättelse",CONFIRMATION:"Senare bekräftelse",VERIFICATION:"Efterföljande verifiering",ACTION_PROPOSED:"Föreslagen åtgärd",FOLLOWUP:"Uppföljande kontroll",
            UNKNOWN:"Okänd",OPINION:"Åsikt",ANECDOTE:"Anekdot",REPORTED_SPEECH:"Rapporterat tal",INTERPRETATION:"Möjlig tolkning",VERIFIED_INFORMATION:"Uppgift bedömd verifierad",UNVERIFIED:"Obekräftad",UNCERTAIN:"Osäker",REPORTED:"Rapporterad",CONFIRMED:"Bekräftad enligt bedömning",REFUTED:"Dementerad",CLAIM:"Påstående",FINDING:"Granskningsfynd",OPEN:"Öppet",MISSING_EVIDENCE:"Underlag saknas",FOLLOWUP_REQUIRED:"Efterkontroll krävs",RECHECKED:"Efterkontrollerat",FALSE_ALARM:"Falskt larm",REJECTED:"Avvisad slutsats",SOURCE_DOCUMENT:"Källdokument",ARTISTIC_VISUALIZATION:"Konstnärlig visualisering",SUPPORTS:"Stöd",CONTRADICTS:"Motsäger",UNRELATED:"Orelaterat",CONTEXT:"Bakgrund",OFFICIAL_STATUS:"Officiell status – egen primärkälla"}
        labels.CAUSAL_ASSESSMENT="Pröva orsakssamband med eget belägg"
        labels.CAUSAL_SUPPORT="Särskilt orsaksbelägg – exakt primärcitat"
        labels.DEMONSTRATION="Demonstration"
        labels.INCIDENT_REPORT="Incidentrapport"
        return labels[value] || value
    }
    function assessmentText(a) {return label(a.record_kind)+" · "+label(a.claim_type)+" · "+label(a.certainty)+" · "+label(a.presentation)+" · "+label(a.finding_state)
        +(a.authority?"\nUppgiven auktoritet: "+a.authority:"")+(a.popularity?"\nUppgiven popularitet: "+a.popularity:"")+(a.official_status?"\nOfficiell status enligt egen källa: "+a.official_status:"")}
    function eventText(e) {
        var times=e.times || {},lines=[label(e.kind)+" · mottagen "+e.received_at,e.note]
        ;["source_created","detected","interpreted","approved","completed","confirmed","verified"].forEach(function(k){lines.push(k+": "+(times[k] || "okänd"))})
        lines.push(assessmentText(e.assessment || {}))
        if(e.assessment.statement)lines.push("Rättad lydelse: "+e.assessment.statement)
        if(e.assessment.proposed_action)lines.push("Föreslagen åtgärd: "+e.assessment.proposed_action)
        lines.push("Observationstyp: "+label(e.assessment.observation_kind || "UNKNOWN"))
        lines.push("Händelsetid: "+(times.event_at || "okänd"),"Publicerad: "+(times.published_at || "okänd"),
            "Hämtad: "+(times.fetched_at || "okänd"),"De tre källtiderna är deklarerade; journalföringstid är separat.")
        if(e.assessment.causal_claim)lines.push("Prövat orsakspåstående: "+e.assessment.causal_claim+" · separat källbunden bedömning, ingen automatisk verifiering.")
        if(e.missing_evidence)lines.push("Underlag saknas – observation/notering bevarad, ingen verifiering.")
        ;(e.replays || []).forEach(function(r){lines.push("Återspelad: "+r.recorded_replay_at+" · samma ursprungshändelse")})
        return lines.join("\n")
    }
    function submitDraft(){
        var refs=[];Object.keys(selectedRefs).forEach(function(k){if(selectedRefs[k])refs.push({citation_id:k,role:selectedRefs[k]})})
        var a={record_kind:recordKind.currentValue,claim_type:claimType.currentValue,certainty:certainty.currentValue,
            presentation:presentation.currentValue,finding_state:finding.currentValue,authority:authority.text,popularity:popularity.text}
        if(correction.text.trim())a.statement=correction.text
        if(action.text.trim())a.proposed_action=action.text
        if(official.text.trim())a.official_status=official.text
        if(observationKind.currentValue!=="UNKNOWN")a.observation_kind=observationKind.currentValue
        if(causalClaim.text.trim())a.causal_claim=causalClaim.text
        var current=history.current_assessment || {}
        // These two describe this new occurrence. They are never an inherited
        // assessment delta, even when their text/type matches the last event.
        Object.keys(a).forEach(function(k){if(k!=="observation_kind" && k!=="causal_claim" && a[k]===current[k])delete a[k]})
        var times={source_created:sourceTime.text,detected:detected.text,interpreted:interpreted.text,approved:approved.text,completed:completed.text,confirmed:confirmed.text,verified:verified.text,
            event_at:eventAt.text,published_at:publishedAt.text,fetched_at:fetchedAt.text}
        return controller.recordHistory({claim_id:history.claim.id,event_key:draftKey,kind:kind.currentValue,note:note.text,expected_head:history.head || "",times:times,assessment:a,evidence:refs})
    }
    onRejected:if(controller)controller.closeClaimHistory()
    Connections {target:controller
        function onClaimHistoryChanged(){
            if(root.history.claim && controller.visible && controller.section==="Påståenden") {
                if(root.loadedClaim!==root.history.claim.id || root.loadedHead!==root.history.head)root.resetDraft()
                root.loadedClaim=root.history.claim.id;root.loadedHead=root.history.head
                root.sourceFilter=root.history.selected_source || ""
                sourceChoice.currentIndex=root.sourceFilter?(root.history.sources || []).indexOf(root.sourceFilter)+1:0
                root.open()
            } else root.close()
        }
        function onTaskFilterChanged(){root.close();controller.closeClaimHistory()}
        function onSectionChanged(){if(controller.section!=="Påståenden"){root.close();controller.closeClaimHistory()}}
        function onVisibleChanged(){if(!controller.visible){root.close();controller.closeClaimHistory()}}
    }
    contentItem:ScrollView {clip:true;ColumnLayout {width:parent.width;spacing:9
        GGText {objectName:"claimHistoryOriginal";Layout.fillWidth:true;textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.bright;text:"Ursprungligt påstående: "+(root.history.claim?root.history.claim.statement:"")+"\nFörst sparat: "+(root.history.claim?root.history.claim.created_at:"")}
        GGText {objectName:"claimHistoryCurrent";Layout.fillWidth:true;textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.text;text:root.assessmentText(root.history.current_assessment || {})+((root.history.current_assessment || {}).statement?"\nAktuell rättad lydelse: "+root.history.current_assessment.statement:"")}
        GGText {objectName:"claimHistoryCausality";Layout.fillWidth:true;textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;text:"Orsaksprövning: "+((root.history.causality || {}).state || "NOT_ASSESSED")+" · tidsföljd ensam är inget orsaksbelägg."}
        GGText {Layout.fillWidth:true;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;text:"Typ, säkerhet, auktoritet och popularitet är deklarerade bedömningar. Källtitel eller ett exakt citat höjer ingen sanningsstatus. Rättelser, avvisanden och falsklarm raderar ingen observation. Tider anges med tidszon; tom tid är okänd."}
        ComboBox {id:sourceChoice;objectName:"claimHistorySource";Layout.fillWidth:true;model:["Alla källor"].concat(root.history.sources || []);onActivated:{root.sourceFilter=currentIndex?model[currentIndex]:"";controller.openClaimHistory(root.history.claim,root.sourceFilter,0)}}
        Repeater {model:root.history.events || [];delegate:ColumnLayout {
            required property var modelData;required property int index;Layout.fillWidth:true
            GGText {objectName:"claimHistoryEvent"+index;Layout.fillWidth:true;textFormat:Text.PlainText;wrapMode:Text.WrapAnywhere;color:RuntimeTheme.GGTheme.text;text:root.eventText(modelData)}
            Repeater {model:modelData.references || [];delegate:ColumnLayout {
                required property var modelData;Layout.fillWidth:true
                GGText {Layout.fillWidth:true;textFormat:Text.PlainText;wrapMode:Text.WrapAnywhere;color:RuntimeTheme.GGTheme.muted;text:root.label(modelData.role)+" · "+modelData.state+"\n"+modelData.title+"\n"+modelData.binding.source+"\nUnderlaget sparat: "+modelData.source_recorded_at+"\nSparat citat: "+modelData.binding.quote}
                ResearchAction {text:"Öppna exakt belägg";enabled:controller && !controller.busy && !!modelData.retrieval;onClicked:{var r=modelData.retrieval;controller.closeClaimHistory();controller.section="Original";controller.request("observation",{session:r.session,observation_id:r.observation_id,expected_version:r.expected_version,offset:r.offset,length:r.length})}}
            }}
            ResearchAction {objectName:"claimHistoryReplay"+index;text:"Journalför återspelning";enabled:controller && !controller.busy;onClicked:controller.replayHistory(modelData.id,root.newKey())}
        }}
        RowLayout {Layout.fillWidth:true
            ResearchAction {text:"Föregående";enabled:controller && !controller.busy && root.history.offset>0;onClicked:controller.openClaimHistory(root.history.claim,root.sourceFilter,Math.max(0,root.history.offset-8))}
            GGText {text:(root.history.offset || 0)+" / "+(root.history.total || 0)+" händelser";color:RuntimeTheme.GGTheme.muted}
            ResearchAction {text:"Nästa";enabled:controller && !controller.busy && !!root.history.truncated;onClicked:controller.openClaimHistory(root.history.claim,root.sourceFilter,root.history.offset+8)}
        }
        GGText {text:"Lägg till bedömning i samma historik";color:RuntimeTheme.GGTheme.bright}
        RowLayout {Layout.fillWidth:true
            ComboBox {id:kind;objectName:"claimHistoryKind";Layout.fillWidth:true;textRole:"label";valueRole:"key";model:["FIRST_OBSERVATION","INTERPRETATION","CLASSIFICATION","CORRECTION","CONFIRMATION","VERIFICATION","ACTION_PROPOSED","FOLLOWUP","CAUSAL_ASSESSMENT"].map(function(k){return {key:k,label:root.label(k)}})}
            ComboBox {id:recordKind;textRole:"label";valueRole:"key";model:["CLAIM","FINDING"].map(function(k){return {key:k,label:root.label(k)}})}
        }
        RowLayout {Layout.fillWidth:true
            ComboBox {id:claimType;objectName:"claimHistoryType";Layout.fillWidth:true;textRole:"label";valueRole:"key";model:["UNKNOWN","OPINION","ANECDOTE","REPORTED_SPEECH","INTERPRETATION","VERIFIED_INFORMATION"].map(function(k){return {key:k,label:root.label(k)}})}
            ComboBox {id:certainty;Layout.fillWidth:true;textRole:"label";valueRole:"key";model:["UNKNOWN","UNVERIFIED","UNCERTAIN","REPORTED","CONFIRMED","REFUTED"].map(function(k){return {key:k,label:root.label(k)}})}
        }
        RowLayout {Layout.fillWidth:true
            ComboBox {id:presentation;Layout.fillWidth:true;textRole:"label";valueRole:"key";model:["UNKNOWN","SOURCE_DOCUMENT","ARTISTIC_VISUALIZATION"].map(function(k){return {key:k,label:root.label(k)}})}
            ComboBox {id:finding;Layout.fillWidth:true;textRole:"label";valueRole:"key";model:["OPEN","MISSING_EVIDENCE","FOLLOWUP_REQUIRED","RECHECKED","FALSE_ALARM","REJECTED"].map(function(k){return {key:k,label:root.label(k)}})}
        }
        GgField {id:note;objectName:"claimHistoryNote";Layout.fillWidth:true;placeholderText:"Vad observerades eller ändrades, och varför?"}
        GgField {id:correction;objectName:"claimHistoryCorrection";Layout.fillWidth:true;placeholderText:"Ny rättad lydelse – originalet bevaras"}
        GgField {id:action;Layout.fillWidth:true;placeholderText:"Föreslagen åtgärd – utförs inte automatiskt"}
        RowLayout {Layout.fillWidth:true
            GgField {id:authority;Layout.fillWidth:true;placeholderText:"Uppgiven auktoritet, utan statuslyft"}
            GgField {id:popularity;Layout.fillWidth:true;placeholderText:"Uppgiven popularitet, utan statuslyft"}
        }
        GgField {id:official;Layout.fillWidth:true;placeholderText:"Officiell forskningsstatus – välj dess egen primärkälla nedan"}
        ComboBox {id:observationKind;objectName:"claimHistoryObservationKind";Layout.fillWidth:true;textRole:"label";valueRole:"key";model:["UNKNOWN","DEMONSTRATION","INCIDENT_REPORT"].map(function(k){return {key:k,label:root.label(k)}})}
        GgField {id:causalClaim;objectName:"claimHistoryCausalClaim";Layout.fillWidth:true;placeholderText:"Orsakspåstående – välj särskilt steg och ett nytt exakt primärcitat"}
        GgField {id:eventAt;objectName:"claimHistoryEventAt";Layout.fillWidth:true;placeholderText:"Händelsetid (uppgiven), t.ex.2026-01-01T10:00:00Z"}
        RowLayout {Layout.fillWidth:true
            GgField {id:publishedAt;objectName:"claimHistoryPublishedAt";Layout.fillWidth:true;placeholderText:"Publicerad (uppgiven) – tid med tidszon"}
            GgField {id:fetchedAt;objectName:"claimHistoryFetchedAt";Layout.fillWidth:true;placeholderText:"Hämtad av GG (uppgiven) – tid med tidszon"}
        }
        GgField {id:sourceTime;Layout.fillWidth:true;placeholderText:"Källans händelsetid, t.ex.2026-01-01T10:00:00Z; annars tom"}
        RowLayout {Layout.fillWidth:true
            GgField {id:detected;Layout.fillWidth:true;placeholderText:"Detekterad – tid med tidszon"}
            GgField {id:interpreted;Layout.fillWidth:true;placeholderText:"Tolkad – tid med tidszon"}
        }
        RowLayout {Layout.fillWidth:true
            GgField {id:approved;Layout.fillWidth:true;placeholderText:"Godkänd – tid med tidszon"}
            GgField {id:completed;Layout.fillWidth:true;placeholderText:"Slutförd – tid med tidszon"}
        }
        RowLayout {Layout.fillWidth:true
            GgField {id:confirmed;Layout.fillWidth:true;placeholderText:"Bekräftad – tid med tidszon"}
            GgField {id:verified;Layout.fillWidth:true;placeholderText:"Verifierad – tid med tidszon"}
        }
        GGText {Layout.fillWidth:true;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;text:"Välj högst fyra exakta citat. Ett motsägande eller orelaterat klipp sparas med den rollen. Officiell status kräver en egen primärkälla. Utan källa visas luckan."}
        Repeater {model:root.history.available_citations || [];delegate:RowLayout {
            required property var modelData;Layout.fillWidth:true
            CheckBox {id:checkedRef;objectName:"claimHistoryRef_"+modelData.id;checked:!!root.selectedRefs[modelData.id];onToggled:{var next=Object.assign({},root.selectedRefs);next[modelData.id]=checked?refRole.currentValue:"";root.selectedRefs=next}}
            GGText {Layout.fillWidth:true;textFormat:Text.PlainText;wrapMode:Text.WrapAnywhere;color:RuntimeTheme.GGTheme.text;text:modelData.title+" · "+modelData.source_part+"\n"+modelData.quote}
            ComboBox {id:refRole;objectName:"claimHistoryRole_"+modelData.id;textRole:"label";valueRole:"key";model:["SUPPORTS","CONTRADICTS","UNRELATED","CONTEXT","OFFICIAL_STATUS","CAUSAL_SUPPORT"].map(function(k){return {key:k,label:root.label(k)}});onActivated:{if(checkedRef.checked){var next=Object.assign({},root.selectedRefs);next[modelData.id]=currentValue;root.selectedRefs=next}}}
        }}
        RowLayout {Layout.fillWidth:true
            ResearchAction {objectName:"claimHistorySave";text:"Spara ny historikhändelse";enabled:controller && !controller.busy && !!note.text.trim();onClicked:root.submitDraft()}
            ResearchAction {text:"Nytt utkast";enabled:controller && !controller.busy;onClicked:root.resetDraft()}
        }
    }}
    background:Rectangle {color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:7}
}
