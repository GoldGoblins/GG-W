pragma ComponentBehavior: Bound


import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs as RuntimeDialogs

Item {
    id: root
    objectName: "settingsActivityModule"

    property string engineTarget:"UNKNOWN"
    readonly property var runtimeHost: root.Window.window && typeof root.Window.window.surfaceHost!=="undefined" ? root.Window.window.surfaceHost : null
    property string runtimeSelectionNotice: ""
    function selectRuntime(mode) {
        if (!runtimeHost || !runtimeHost.selectSettingsRuntimeObservation) return
        var chosen={guest_mode:mode,guest_id:mode==="READ" ? guestChoice.currentValue : null,
                    notice_path:noticePath.text.trim() || null}
        try {
            var receipt=JSON.parse(runtimeHost.selectSettingsRuntimeObservation(JSON.stringify(chosen),root.engineTarget))
            runtimeSelectionNotice=receipt.state==="QUEUED" ? "Läsning köad · befintlig seriell statuskontroll." : "Valet kunde inte bindas. Lista/välj igen."
        } catch(e) { runtimeSelectionNotice="Valet kunde inte läsas." }
    }
    property string modelUsageJson: "{}"
    readonly property var modelObservation: {
        try { var v=JSON.parse(modelUsageJson||"{}");return v.observation&&v.observation.schema==="gg.model-observation.v1"&&v.observation.action_authority==="NONE" ? v.observation : ({}) } catch(e){return ({})}
    }
    function modelText() {
        var o=modelObservation,q=o.quota||{}
        function time(v){return typeof v==="number" ? new Date(v*1000).toLocaleString() : "okänd"}
        return "LOKALT MODELLUNDERLAG · "+root.engineTarget+"\n"
            +"Källa: "+(o.source||"ej observerad")+". Modell: ej observerad.\n"
            +"Kvot använd: "+(typeof q.used_percent==="number" ? q.used_percent+" %" : "okänd")+". Kvotens mättid: "+time(o.quota_observed_at)+".\n"
            +"Kvar: "+(typeof q.remaining_percent==="number" ? q.remaining_percent+" %" : "okänt")+". Tidsfönster: "+(q.window_minutes||"okänt")+" minuter. Kvotpool: "+(q.pool||"okänd")+".\n"
            +"Kvot återställs: "+time(q.reset_at)+". Abonnemang slutar: "+time(q.expires_at)+".\n"
            +"Verifierad kontoåtkomst: okänd (ej kontrollerad). Denna vy ger ingen behörighet.\n"
            +"Senaste lyckade läsning: "+time(o.last_success_at)+". Senaste försök: "+time(o.last_attempt_at)+".\n"
            +(o.state==="UNAVAILABLE" ? "Källan oåtkomlig: "+(o.error||"SOURCE_UNAVAILABLE")+(o.retained ? ". Äldre värden behålls." : ". Ingen tidigare framgång.") : o.state==="EMPTY" ? "Källan lästes: tomt resultat." : o.state==="READY" ? "Källan lästes. Lokal filändring: "+time(o.source_changed_at)+"." : "Ingen observation.")
            +"\nKvotens ålder: "+(typeof o.quota_observed_at==="number" ? Math.max(0,Math.floor(Date.now()/1000-o.quota_observed_at))+" s" : "okänd")+". Äldre än 300 s markeras gammalt.\n\n"
    }
    property string permissionStatusJson: "{}"
    signal permissionStatusRequested()
    readonly property var permissionStatus: {
        try {
            var value=JSON.parse(permissionStatusJson || "{}")
            return value && value.schema==="gg.settings-permission-status.v1" && value.action_authority==="NONE" ? value : ({})
        } catch (error) { return ({}) }
    }
    function statusLabel(value) {
        var labels={GPT_TUI:"GPTUI",GROK_TUI:"Grok",FLOW_TUI:"FLOW",LOCAL_QWEN:"Lokal Qwen",GROK_WORKER:"Grok-arbetare",
            RUNNING:"igång",STOPPED:"stoppad",NOT_OBSERVED:"ej observerad",UNKNOWN:"okänd",
            ELIGIBLE:"grundkontroll passerad",UNAVAILABLE:"kan inte kontrolleras",NO_RUNTIME_BINDING:"ingen publicerad bindning",
            HOST_NOT_ALLOWED:"målet ingår inte",RECORD_UNAVAILABLE:"ingen giltig bindning",ACTION_BLOCKED:"åtgärden spärrad",
            RESTART_BLOCKED:"spärrad efter omstart",HOST_CLOSED:"anslutningen stängd",
            APPROVED:"godkänd",PENDING:"väntar",CONSUMED:"förbrukad",REVOKED:"återkallad",REJECTED:"avvisad",
            READ_ONLY:"endast läsning",NONE:"ingen",PASS:"klar",BLOCK:"blockerad",ERROR:"fel",COMPLETED:"klar",
            REJECTED_AFTER_ADMISSION:"avvisad efter startkontroll",REJECTED_BEFORE_ADMISSION:"avvisad före start",
            READ:"Läs",SEARCH:"Sök",GIT:"Git",TEST:"Test",RUN:"Kör",FIND:"Sök objekt",SNAPSHOT:"Observera",
            CLICK:"Klicka",TYPE:"Skriv",KEY:"Tangent",MOVE:"Flytta pekare",HOVER:"Peka",
            "safe-tools":"lokalt verktyg",desktop:"skrivbord",
            BUDGET_EXPIRED:"tidsbudgeten är slut",APPROVAL_ROUTE_UNAVAILABLE:"godkännandevägen saknas",
            APPROVAL_ROUTE_PENDING:"väntar på godkännande",APPROVAL_ROUTE_CAPTURE_FAILED:"godkännandet kunde inte förberedas",CLOSED:"stängd"}
        return labels[value]||"okänd"
    }

    function nativeActionText() {
        var value=permissionStatus,current=value.current_action||{},launch=(value.engine||{}).launch_guidance||{}
        var flow=(value.engine||{}).flow_dispatch||{}
        var labels={ASSESSED:"bedömd före körning",APPROVED_SCOPE:"godkännande sparat",DISPATCHED:"vid körstart",COMPLETED:"avslutad körning",DENIED:"avvisad",
            ELIGIBLE:"tillåten läsåtgärd",APPROVED:"uppgiften godkänd",STARTED:"startad",FAILED:"start misslyckades",READ:"READ",READ_LOCAL_SOURCE:"läs lokal källa",
            ASSESSED_READ_ONLY:"endast läsning",READ_ONLY_AT_ADMISSION:"endast läsning vid start",NONE:"ingen",UNKNOWN:"okänd",NOT_EVALUATED:"ej bedömd",
            TASK_SCOPED_AT_APPROVAL:"endast uppgiftens uttryckliga ändringar vid godkännandet",TASK_SCOPED:"endast aktuell uppgift",
            READ_REFINEMENT:"inbyggd läskontroll",REPLAY_BLOCKED:"tidigare körning spärrar återanvändning",TARGET_CHANGED:"målet har ändrats",SCOPE_CHANGED:"godkännandet matchar inte",
            NATIVE_ASSESSMENT_DENIED:"inbyggd kontroll avvisade åtgärden",APPROVAL_PERSISTED:"godkännandet sparades",NATIVE_DISPATCH_RECORDED:"inbyggd start registrerad",
            START_FAILED:"verktyget kunde inte starta",NATIVE_COMPLETION_RECORDED:"inbyggt slutresultat registrerat",NATIVE_COMPLETION_FAILED:"inbyggt slutresultat visar fel",REJECTED:"avvisat av användaren",NATIVE_OPERATION_BLOCKED:"inbyggd åtgärd blockerad"}
        function label(v){return labels[v]||"okänd"}
        var text=""
        if (current.phase) text+="\nAKTUELL UPPGIFT · SENASTE INBYGGDA BEDÖMNING\n"
            +"Fas: "+label(current.phase)+". Resultat: "+label(current.decision)+".\n"
            +"Åtgärd: "+label(current.operation)+". Verktygsprofil: "+label(current.profile)+".\n"
            +"Läsning: "+label(current.read_access)+". Ändringar: "+label(current.change_access)+".\n"
            +"Godkännandets omfattning: "+label(current.scope)+". Orsak: "+label(current.reason)+".\n"
            +"Avser den registrerade fasen; rättigheten är inte omprövad av vyn.\n"
        if (launch.status==="SUPPLIED_AT_SESSION_LAUNCH") text+="\nInstruktioner skickade vid denna sessions start: "+launch.profiles.join(", ")+". Profil i senaste svaret okänd.\n"
        if (flow.provenance==="NATIVE_DISPATCH_REQUEST") text+="\nObserverad FLOW-begäran vid körstart: "+flow.provider+" / "+(flow.requested_model==="UNKNOWN" ? "okänd" : flow.requested_model)+" / "+flow.role+". Begärd modell; faktiskt modellval okänt.\n"
        return text
    }
    function statusText() {
        var value=permissionStatus,engine=value.engine||{},guidance=engine.guidance||{}
        var binding=value.native_binding||{},history=value.historical||{}
        var profiles=guidance.profiles instanceof Array ? guidance.profiles.join(", ") : ""
        var runtime=value.runtime_environment||{}
        var sourceAges=(runtime.sources||[]).map(function(s){return "Källäge "+s.name+": "+s.state+" · ålder "+(typeof s.observed_at==="number" ? Math.max(0,Math.floor(Date.now()/1000-s.observed_at))+" s" : "okänd/ej läst")}).join("\n")
        var runtimeText=runtime.schema==="gg.runtime-environment.v1" && runtime.action_authority==="NONE"
            ? (runtime.summary_lines||[]).join("\n")+"\n"+sourceAges+"\nStatusprovets ålder: "+(typeof runtime.observed_at==="number" ? Math.max(0,Math.floor(Date.now()/1000-runtime.observed_at))+" s" : "okänd")+". Uppdatera för ny läsning.\n\n" : "Körmiljö: ej läst. Välj Uppdatera status.\n\n"
        return runtimeText+root.modelText()+"MOTOR, MODELL OCH GPT-PROFIL\n"
            +"Vald motor: "+statusLabel(engine.selected)+". Observerad transport: "+statusLabel(engine.transport)+" ("+statusLabel(engine.process)+").\n"
            +"Observerad modell / leverantör: okänd. Aktiv GPT-profil: okänd.\n"
            +"Senast skapad instruktionsprofil: "+(profiles||"okänd")+". Användning i senaste svaret okänd.\n\n"
            +"VERKTYG OCH UPPGIFTSGODKÄNNANDE\n"
            +"Uppgiftens native kontroll: "+statusLabel(binding.binding_status)+". Sparat tillstånd: "+statusLabel(binding.lifecycle)+".\n"
            +"Den aktuella åtgärdens rätt är okänd. Denna vy ger ingen behörighet.\n"
            +"Senast registrerade verktygskörning: "+statusLabel(history.adapter)+" / "+statusLabel(history.operation)+" / "+statusLabel(history.status)+".\n"
            +"Då: "+statusLabel(history.effect_class)+". Varaktig ändringsrätt: "+statusLabel(history.persistent_write_authority)+". Historiken är inte omprövad.\n"
            +(value.flow_last_native_status && value.flow_last_native_status!=="UNKNOWN" ? "FLOW: "+statusLabel(value.flow_last_native_status)+".\n" : "")
            +root.nativeActionText()
            +"\n"+(value.observed_at ? "Ögonblicksbild, kontrollerad "+new Date(value.observed_at*1000).toLocaleTimeString()+". Uppdatera vid ändrat läge." : "Ingen aktuell ögonblicksbild. Välj Uppdatera status.")
    }
    readonly property bool narrow: width < 440

    implicitHeight: Math.max(106, activityCopy.implicitHeight + runtimeControls.implicitHeight + 48)

    GgFrame { property string uiColorScope: "ui.widget.SettingsActivityModule.GgFrame.1";
        anchors.fill: parent
        leftLegend: "ACTIVITY"
        rightLegend: "TRUTHFUL"
        backgroundColor: RuntimeTheme.GGTheme.panel
        borderColor: RuntimeTheme.GGTheme.edge
    }

    GGText { colorKey: "ui.SettingsActivityModule.1";
        id: activityCopy
        anchors.fill: parent
        anchors.leftMargin: 14
        anchors.rightMargin: 14
        anchors.topMargin: 22
        anchors.bottomMargin: runtimeControls.implicitHeight + 24
        objectName: "settingsPermissionCopy"
        text: root.statusText()
        textFormat: Text.PlainText
        color: RuntimeTheme.GGTheme.text
        wrapMode: Text.Wrap
        font.pixelSize: 12
    }
    Column {
        id:runtimeControls
        x:14;width:parent.width-28;anchors.bottom:parent.bottom;anchors.bottomMargin:12;spacing:6
        Grid {
            columns:root.narrow ? 1 : 2;width:parent.width;spacing:6
            GgButton {width:parent.columns===1 ? parent.width : (parent.width-6)/2
                objectName:"settingsRuntimeGuestList";text:"Lista körande lokala gäster";enabled:!!root.runtimeHost
                onClicked:root.selectRuntime("LIST")}
            ComboBox {id:guestChoice;objectName:"settingsRuntimeGuestChoice";width:parent.columns===1 ? parent.width : (parent.width-6)/2
                model:(root.permissionStatus.runtime_guest_catalog||{}).choices||[];textRole:"label";valueRole:"id"
                displayText:currentIndex<0 ? "Välj redan körande lokal gäst" : currentText}
            GgButton {width:parent.columns===1 ? parent.width : (parent.width-6)/2
                objectName:"settingsRuntimeGuestRead";text:"Läs vald gäst";enabled:!!root.runtimeHost && guestChoice.currentIndex>=0
                onClicked:root.selectRuntime("READ")}
            GgButton {width:parent.columns===1 ? parent.width : (parent.width-6)/2
                objectName:"settingsRuntimeNoticeChoose";text:"Välj bevarat leverantörsunderlag";enabled:!!root.runtimeHost
                onClicked:noticePicker.open()}
            GgButton {width:parent.columns===1 ? parent.width : (parent.width-6)/2
                objectName:"settingsRuntimeClear";text:"Rensa källval";enabled:!!root.runtimeHost
                onClicked:{noticePath.text="";guestChoice.currentIndex=-1;root.selectRuntime("NONE")}}
        }
        GgField {id:noticePath;objectName:"settingsRuntimeNoticePath";width:parent.width
            readOnly:true
            placeholderText:"Lokalt SourceReport med källbunden miljöbedömning (.json)"}
        GGText {text:root.runtimeSelectionNotice;textFormat:Text.PlainText;width:parent.width;wrapMode:Text.WordWrap;font.pixelSize:11;color:RuntimeTheme.GGTheme.dim}
        GgButton {
        objectName: "settingsPermissionRefresh"
        text:"Uppdatera status"
        onClicked:root.permissionStatusRequested()
        }
    }
    RuntimeDialogs.FileDialog {
        id:noticePicker
        objectName:"settingsRuntimeNoticePicker"
        title:"Välj lokalt bevarat källbundet leverantörsunderlag"
        nameFilters:["Källunderlag (*.json)"]
        options:RuntimeDialogs.FileDialog.DontUseNativeDialog
        onAccepted: {
            if (!selectedFile.toString()) {root.runtimeSelectionNotice="Ingen källfil vald.";return}
            noticePath.text=selectedFile.toString()
            root.selectRuntime((root.permissionStatus.runtime_selection||{}).guest_mode==="READ" ? "READ" : "NONE")
        }
    }

}
