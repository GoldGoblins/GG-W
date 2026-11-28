import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "." as RuntimeTheme

// The same floating Ledger frame as Wallet/Settings. No modal overlay.
Item {
    id: root
    objectName: "localTestnetPaymentPopup"
    property var surfaceHost: null
    property var snapshot: ({available:false, accounts:[], phase:""})
    property bool submitted: false
    property bool requesting: false
    property bool resolving: false
    property real nowSeconds: Date.now()/1000
    property string lastRecipientQuery: ""
    property real lastRecipientQueryAt: 0
    property int intendedAccountIndex: -1
    property string intendedAccountSender: ""
    property int intendedProducerSlot: -1
    property var accountOptions: []
    property var producerOptions: []
    property string preparingRaw: ""
    readonly property int preparingSlot: {
        try {
            var value=JSON.parse(preparingRaw).producer_slot
            return value===0||value===1?value:-1
        } catch (_) { return -1 }
    }
    readonly property var recipientCheck:snapshot.recipient_check||({})
    readonly property bool recipientChecked:validAccount(account) && /^0x[0-9a-f]{64}$/.test(recipient.text)
        && recipientCheck.address===recipient.text
        && recipientCheck.index===account.index
        && ((recipientCheck.state==="EXISTS"&&recipientCheck.exists===true)
            ||(recipientCheck.state==="ABSENT"&&recipientCheck.exists===false))
        && typeof recipientCheck.verified_at==="number" && isFinite(recipientCheck.verified_at)
        && typeof recipientCheck.expires_at==="number" && isFinite(recipientCheck.expires_at)
        && recipientCheck.expires_at>nowSeconds && recipientCheck.expires_at>recipientCheck.verified_at
        && recipientCheck.verified_at>=nowSeconds-15 && recipientCheck.verified_at<=nowSeconds+1
        && snapshot.available===true && snapshot.historical!==true
    readonly property bool recipientExists:recipientChecked && recipientCheck.state==="EXISTS" && recipientCheck.exists===true
    property color frameBorder: RuntimeTheme.GGTheme.dim
    property int frameRadius: 4
    readonly property string phase: String(snapshot.phase || "")
    readonly property var accounts: Array.isArray(snapshot.accounts) ? snapshot.accounts.slice(0,4) : []
    readonly property var account: {
        var rows=accounts, found=({}), matches=0
        for(var i=0;i<rows.length;i++)if(rows[i].index===intendedAccountIndex&&rows[i].sender===intendedAccountSender){found=rows[i];matches++}
        return matches===1?found:({})
    }
    readonly property bool hasDraft: !!snapshot.draft
    readonly property bool reviewing: phase === "REVIEW"
    readonly property bool preparing: phase === "REVIEW_PREPARING"
    readonly property bool busy: requesting || resolving || ["REVIEW_PREPARING", "DISPATCH_PENDING", "DISPATCHED", "WAITING_RECEIPT", "RESOLUTION_RUNNING"].indexOf(phase) >= 0
    readonly property bool successful: phase === "APPLIED" && snapshot.requires_resolution !== true && !!snapshot.receipt
        && snapshot.receipt.receipt_outcome === "APPLIED"
        && typeof snapshot.receipt.certificate_height === "number"
        && isFinite(snapshot.receipt.certificate_height)
        && Math.floor(snapshot.receipt.certificate_height) === snapshot.receipt.certificate_height
        && snapshot.receipt.certificate_height > 0
    readonly property bool canReset: snapshot.can_new === true && (successful || phase === "REJECTED" || phase === "PRE_SIGN_FAILED")
    readonly property bool formValid: !hasDraft && !submitted && !requesting && !resolving && phase === ""
        && snapshot.requires_resolution !== true
        // Skicka opens an unsigned review. A known unavailable payer enters
        // the bounded PREPARING phase; reservation and confirmation stay fresh.
        && snapshot.available === true && snapshot.historical !== true && typeof account.available === "boolean"
        && typeof account.index === "number" && Math.floor(account.index) === account.index && account.index >= 0 && account.index < 4
        && /^0x[0-9a-f]{64}$/.test(String(account.sender || ""))
        && /^0x[0-9a-f]{64}$/.test(recipient.text) && recipient.text !== String(account.sender || "") && recipientExists
        && /^[1-9][0-9]{0,6}$/.test(amount.text) && Number(amount.text) <= 1000000
        && producerChoice.currentIndex >= 0 && [0,1].indexOf(producerChoice.currentValue) >= 0
    visible: false
    focus: visible
    z: 9999
    width: Math.min(560, Math.max(280, parent ? parent.width - 32 : 560))
    height: Math.min(form.implicitHeight + 60, parent ? Math.max(200,parent.height - 32) : 620)
    x: parent ? Math.max(0, (parent.width - width) / 2) : 0
    y: parent ? Math.max(0, (parent.height - height) / 2) : 0

    function open() { visible = true; forceActiveFocus(); refresh() }
    function close() { if (reviewing||preparing) cancelReview(); preparingRaw=""; visible = false }
    Keys.onEscapePressed: close()
    function validAccount(row){
        return row&&typeof row.index==="number"&&Math.floor(row.index)===row.index&&row.index>=0&&row.index<4
            &&typeof row.sender==="string"&&/^0x[0-9a-f]{64}$/.test(row.sender)
    }
    function selectAccountIntent(index){
        var row=accountOptions[index], matches=0
        if(!validAccount(row))return
        for(var i=0;i<accounts.length;i++)if(accounts[i].index===row.index&&accounts[i].sender===row.sender)matches++
        if(matches!==1)return
        if(row.index!==intendedAccountIndex||row.sender!==intendedAccountSender)intendedProducerSlot=-1
        intendedAccountIndex=row.index;intendedAccountSender=row.sender
        accountChoice.currentIndex=index
        reconcileProducers()
    }
    function reconcileProducers(){
        var slots=Array.isArray(account.producer_slots)?account.producer_slots.slice():[]
        if(JSON.stringify(producerOptions)!==JSON.stringify(slots))producerOptions=slots
        if(intendedProducerSlot<0&&slots.length&&(slots[0]===0||slots[0]===1))intendedProducerSlot=slots[0]
        var selected=preparing?preparingSlot:intendedProducerSlot
        producerChoice.currentIndex=slots.indexOf(selected)
    }
    function selectProducerIntent(index){
        var slot=producerOptions[index]
        if(slot!==0&&slot!==1)return
        intendedProducerSlot=slot;producerChoice.currentIndex=index
    }
    function checkRecipient(){
        if(!visible||hasDraft||preparing||recipientChecked||!surfaceHost||!surfaceHost.localTestnetRecipientCheck
                ||snapshot.available!==true||snapshot.historical===true||snapshot.recipient_query_pending===true
                ||!/^0x[0-9a-f]{64}$/.test(recipient.text)||!validAccount(account))return
        var query=String(account.index)+":"+recipient.text
        var attemptedAt=Date.now()/1000
        if(attemptedAt-lastRecipientQueryAt<1)return
        lastRecipientQuery=query;lastRecipientQueryAt=attemptedAt
        try{applyStatus(JSON.parse(surfaceHost.localTestnetRecipientCheck(JSON.stringify({index:account.index,recipient:recipient.text}))))}catch(_){}
    }

    function applyStatus(value) {
        if (!value || typeof value !== "object" || Array.isArray(value)) {
            snapshot = {available:false, accounts:[], phase:"UNRESOLVED"}
            return
        }
        if(JSON.stringify(snapshot)===JSON.stringify(value))return
        var wasPreparing = preparing
        snapshot = value
        if(wasPreparing&&!preparing){preparingRaw="";if(!hasDraft&&phase==="")submitted=false}
        var rows = accounts, chosen = -1, matches = 0
        var options=[]
        for(var o=0;o<rows.length;o++)options.push({index:rows[o].index,sender:rows[o].sender,label:rows[o].label,available:rows[o].available})
        if(JSON.stringify(accountOptions)!==JSON.stringify(options))accountOptions=options
        if(hasDraft){
            var draftRows=[]
            for(var d=0;d<rows.length;d++)if(validAccount(rows[d])&&rows[d].sender===snapshot.draft.sender)draftRows.push(d)
            if(draftRows.length===1)selectAccountIntent(draftRows[0])
        }else if(intendedAccountIndex<0&&intendedAccountSender===""&&rows.length)selectAccountIntent(0)
        for (var i = 0; i < rows.length; i++) {
            if(rows[i].index===intendedAccountIndex&&rows[i].sender===intendedAccountSender
                    &&(!hasDraft||rows[i].sender===snapshot.draft.sender)){chosen=i;matches++}
        }
        accountChoice.currentIndex = matches===1?chosen:-1
        reconcileProducers()
        if (hasDraft) {
            recipient.text = String(snapshot.draft.recipient || "")
            amount.text = String(snapshot.draft.amount_atomic || "")
        }
    }
    function refresh() {
        if (!surfaceHost || !surfaceHost.localTestnetPaymentStatus) {
            snapshot = {available:false, accounts:[]}
            return
        }
        try { applyStatus(JSON.parse(surfaceHost.localTestnetPaymentStatus())) }
        catch (_) { snapshot = {available:false, accounts:[]} }
    }
    function requestPayment() {
        if (!visible || !formValid || !surfaceHost || !surfaceHost.localTestnetPaymentReview) return
        var values = {index:account.index, producer_slot:account.producer_slots[producerChoice.currentIndex],
            recipient:recipient.text, amount_atomic:amount.text}
        preparingRaw = JSON.stringify(values)
        submitted = true
        requesting = true
        try { applyStatus(JSON.parse(surfaceHost.localTestnetPaymentReview(preparingRaw))) }
        catch (_) { snapshot = {available:false, accounts:[], phase:"UNRESOLVED", requires_resolution:true, error:"GG_LOCAL_TESTNET_PAYMENT_UNAVAILABLE_OR_CHANGED"} }
        finally { requesting = false; if(!preparing)preparingRaw="";if(!visible&&preparing)cancelReview(); if (!hasDraft && phase === "" && snapshot.requires_resolution !== true) submitted = false }
    }
    function continueReview(){
        if(!visible||!preparing||!preparingRaw||requesting||!surfaceHost||!surfaceHost.localTestnetPaymentReview)return
        requesting=true
        try{applyStatus(JSON.parse(surfaceHost.localTestnetPaymentReview(preparingRaw)))}
        catch(_){snapshot={available:false,accounts:[],phase:"UNRESOLVED",requires_resolution:true,error:"GG_LOCAL_TESTNET_PAYMENT_UNAVAILABLE_OR_CHANGED"};preparingRaw=""}
        finally{requesting=false;if(!preparing)preparingRaw="";if(!visible&&preparing)cancelReview();if(!hasDraft&&phase===""&&snapshot.requires_resolution!==true)submitted=false}
    }
    function confirmPayment() {
        if (!visible || !reviewing || snapshot.can_confirm !== true || requesting || resolving
                || !surfaceHost || !surfaceHost.localTestnetPaymentConfirm) return
        requesting = true
        try { applyStatus(JSON.parse(surfaceHost.localTestnetPaymentConfirm(String(snapshot.review_key || "")))) }
        catch (_) { snapshot = {available:false, accounts:[], phase:"UNRESOLVED", requires_resolution:true} }
        finally { requesting = false }
    }
    function cancelReview() {
        if ((!reviewing&&!preparing) || (requesting&&!preparing) || resolving || !surfaceHost || !surfaceHost.localTestnetPaymentCancelReview) return
        try {
            applyStatus(JSON.parse(surfaceHost.localTestnetPaymentCancelReview(String(snapshot.review_key || ""))))
            if (!hasDraft && phase === "") {submitted = false;preparingRaw=""}
        } catch (_) { refresh() }
    }
    function resetPayment() {
        if (!visible || requesting || resolving || !canReset) return
        if (surfaceHost && surfaceHost.localTestnetPaymentReset) {
            try {
                applyStatus(JSON.parse(surfaceHost.localTestnetPaymentReset()))
                if (!hasDraft && phase === "" && snapshot.requires_resolution !== true) {
                    submitted = false
                    recipient.text = ""
                    amount.text = "1"
                }
            } catch (_) { snapshot = {available:false, accounts:[], phase:"UNRESOLVED"} }
        }
    }
    function resolvePayment() {
        if (!visible || requesting || resolving || snapshot.can_resolve !== true
                || snapshot.available !== true || snapshot.historical === true
                || !surfaceHost || !surfaceHost.localTestnetPaymentCheckReceipt) return
        resolving = true
        try { applyStatus(JSON.parse(surfaceHost.localTestnetPaymentCheckReceipt())) }
        catch (_) { snapshot = {available:false, accounts:[], phase:"UNRESOLVED", requires_resolution:true} }
        finally { resolving = false }
    }
    onVisibleChanged: {if(visible){refresh();if(preparing&&!preparingRaw)cancelReview()}else{if(preparing)cancelReview();preparingRaw=""}}
    Timer { interval:500; running:root.visible; repeat:true; onTriggered:{root.nowSeconds=Date.now()/1000;root.refresh();if(root.preparing)root.continueReview();else root.checkRecipient()} }
    Connections {
        target:root.surfaceHost
        ignoreUnknownSignals:true
        function onLocalTestnetUpdated(_) { if (root.visible) root.refresh() }
    }
    Rectangle { anchors.fill:parent; anchors.margins:1; color:RuntimeTheme.GGTheme.panel; radius:Math.max(0,root.frameRadius-1) }
    LedgerBorder {
        anchors.fill:parent; color:root.frameBorder; radius:root.frameRadius
        topGaps:[{start:paymentTitle.x,end:paymentTitle.x+paymentTitle.width},
                 {start:paymentControls.x-3,end:paymentControls.x+paymentControls.width+3}]
    }
    MouseArea { anchors.fill:parent; acceptedButtons:Qt.LeftButton; onClicked:{} }
    GGText {
        id:paymentTitle; x:12; y:-8; height:18
        text:"BETALNING · DAGoblin TESTNET"; color:RuntimeTheme.GGTheme.bright
        font.family:"monospace"; font.pixelSize:12; font.bold:true
    }
    Row {
        id:paymentControls; anchors.right:parent.right; anchors.rightMargin:9; y:-12; spacing:3
        GGText {
            text:"⋮⋮"; width:26; height:26; color:RuntimeTheme.GGTheme.muted
            font.family:"monospace"; font.pixelSize:13
            horizontalAlignment:Text.AlignHCenter; verticalAlignment:Text.AlignVCenter
            MouseArea {
                anchors.fill:parent; drag.target:root; drag.smoothed:false
                drag.minimumX:0; drag.minimumY:12
                drag.maximumX:root.parent ? Math.max(0,root.parent.width-root.width) : 4096
                drag.maximumY:root.parent ? Math.max(12,root.parent.height-48) : 4096
                cursorShape:pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
            }
        }
        CryptoButton { objectName:"testPaymentClose"; text:"×"; width:26; height:26; padding:0; flat:true; Accessible.name:"Stäng betalning"; onClicked:root.close() }
    }
    component PaymentLabel: Label {
        color:RuntimeTheme.GGTheme.text; font.family:"monospace"; font.pixelSize:12
        textFormat:Text.PlainText
    }
    ScrollView {
        id: paymentScroll
        objectName: "testPaymentScroll"
        anchors.fill:parent; anchors.margins:18; anchors.topMargin:28
        clip: true
        contentWidth: availableWidth
        contentHeight: form.implicitHeight
        implicitHeight: form.implicitHeight
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        ColumnLayout {
        id: form
        objectName: "testPaymentForm"
        width: paymentScroll.availableWidth
        spacing: 9
        PaymentLabel { text:root.reviewing ? "Granska mottagare och belopp. Godkänn för att skicka." : "Endast testtillgångar."; Layout.fillWidth:true; wrapMode:Text.WordWrap }
        PaymentLabel { text:"Från" }
        ComboBox {
            id:accountChoice; objectName:"testPaymentAccount"; Layout.fillWidth:true
            model:root.accountOptions; textRole:"label"; visible:!root.hasDraft; enabled:!root.submitted && root.snapshot.requires_resolution !== true
            onActivated:function(index){root.selectAccountIntent(index)}
            delegate:ItemDelegate { required property var modelData; width:accountChoice.width; text:String(modelData.label); enabled:modelData.available === true }
        }
        PaymentLabel {
            objectName:"testPaymentSender"; Layout.fillWidth:true
            wrapMode:Text.WrapAnywhere; text:root.hasDraft ? root.snapshot.draft.sender : String(root.account.sender || "")
        }
        ComboBox {
            id:producerChoice; objectName:"testPaymentProducer"; Layout.fillWidth:true
            model:root.producerOptions; visible:!root.hasDraft && count > 1; enabled:!root.submitted && root.snapshot.requires_resolution !== true
            delegate:ItemDelegate { required property var modelData; width:producerChoice.width; text:"Egen producent " + (Number(modelData) + 1) }
            displayText:root.preparing&&root.preparingSlot>=0 ? "Egen producent " + (root.preparingSlot+1)
                :currentIndex >= 0 ? "Egen producent " + (Number(model[currentIndex]) + 1) : "Ingen tillgänglig egen producent"
            onActivated:function(index){root.selectProducerIntent(index)}
        }
        PaymentLabel { text:"Till · hela 0x-adressen" }
        CryptoField { id:recipient; objectName:"testPaymentRecipient"; Layout.fillWidth:true; maximumLength:66; visible:!root.hasDraft; enabled:!root.submitted && root.snapshot.requires_resolution !== true; placeholderText:"0x…" }
        PaymentLabel { objectName:"testPaymentRecipientStatus";visible:!root.hasDraft&&recipient.text.length>0
            Layout.fillWidth:true;wrapMode:Text.WordWrap
            color:root.recipientExists?RuntimeTheme.GGTheme.positive:RuntimeTheme.GGTheme.negative
            text:!/^0x[0-9a-f]{64}$/.test(recipient.text)?"Ogiltig walletadress. Betalningen är spärrad."
                :root.recipientExists?"Kontot finns · verifierat nätverksbevis."
                :root.recipientChecked&&root.recipientCheck.state==="ABSENT"?"Kontot saknas på nätverket. Betalningen är spärrad."
                :"Mottagaren är inte verifierad. Betalningen är spärrad." }
        PaymentLabel { visible:root.hasDraft; text:root.hasDraft ? String(root.snapshot.draft.recipient) : ""; Layout.fillWidth:true; wrapMode:Text.WrapAnywhere }
        PaymentLabel { text:"Belopp · atomära testenheter (1–1 000 000)" }
        CryptoField { id:amount; objectName:"testPaymentAmount"; Layout.fillWidth:true; maximumLength:7; text:"1"; visible:!root.hasDraft; enabled:!root.submitted && root.snapshot.requires_resolution !== true; inputMethodHints:Qt.ImhDigitsOnly }
        PaymentLabel {
            objectName:"testPaymentReview"; Layout.fillWidth:true; wrapMode:Text.WrapAnywhere
            visible:root.hasDraft
            text:root.hasDraft ? root.snapshot.draft.amount_atomic + " atomära testenheter"
                + (root.snapshot.draft.max_fee_atomic !== undefined
                    ? "\nNätverksavgift · högst " + String(root.snapshot.draft.max_fee_atomic) + " atomer"
                    : "\nNätverksavgiften kunde inte verifieras") : ""
            color:RuntimeTheme.GGTheme.bright; font.bold:true
        }
        PaymentLabel {
            objectName:"testPaymentStatus"; Layout.fillWidth:true; wrapMode:Text.WordWrap
            color:root.successful ? RuntimeTheme.GGTheme.positive : RuntimeTheme.GGTheme.muted
            text:root.successful
                ? (root.snapshot.historical ? "Tidigare " : "") + "APPLIED · certifikat " + String(root.snapshot.receipt.certificate_height)
                : root.preparing ? "Inväntar aktuellt testnät för granskning. Ingen betalning är signerad."
                : root.phase === "PRE_SIGN_FAILED" ? "Försöket stoppades före signering. Välj Ny betalning för att börja om."
                : root.reviewing ? (root.snapshot.can_confirm === true ? "Ingen betalning skickas förrän du trycker Godkänn." : "Utkastet är inte längre aktuellt. Avbryt och börja om.")
                : root.phase === "WAITING_RESOLUTION_APPROVAL" ? "En separat kvittokontroll inväntar chattgodkännande."
                : root.phase === "RESOLUTION_RUNNING" ? "Kvittot kontrolleras. Inget nytt betalningsförsök görs."
                : root.snapshot.requires_resolution === true ? "Kontrollera uppdragets kvitto. Ingen ny betalning skickas."
                : root.snapshot.phase === "WAITING_APPROVAL" ? "En separat betalningsbegäran inväntar chattgodkännande."
                : (root.hasDraft || root.submitted || root.phase === "APPLIED" || root.phase === "PENDING" || root.phase === "ATTEMPTED") && root.phase !== "REJECTED" ? "Skickar · inväntar verifierat kvitto."
                : root.snapshot.error ? "Betalningen kan inte startas. Kontrollera det aktuella egna testnätet."
                : root.snapshot.available !== true ? "Inget aktuellt eget TESTNET-konto är tillgängligt."
                : "Belopp och mottagare visas igen innan betalningen godkänns."
        }
        BusyIndicator { objectName:"testPaymentBusy"; running:root.busy; visible:running; Layout.preferredWidth:28; Layout.preferredHeight:28 }
        RowLayout {
            CryptoButton { objectName:"testPaymentSubmit"; text:"Skicka"; visible:!root.hasDraft && !root.submitted && root.phase === "" && root.snapshot.requires_resolution !== true; enabled:root.formValid; onClicked:root.requestPayment() }
            CryptoButton { objectName:"testPaymentConfirm"; text:"Godkänn"; primary:true; visible:root.reviewing; enabled:root.snapshot.can_confirm === true && !root.busy; onClicked:root.confirmPayment() }
            CryptoButton { objectName:"testPaymentCancel"; text:"Avbryt"; visible:root.reviewing||root.preparing; enabled:root.preparing||!root.busy; onClicked:root.cancelReview() }
            CryptoButton { objectName:"testPaymentResolve"; text:"Kontrollera kvitto"; visible:!root.reviewing && (root.snapshot.requires_resolution === true || root.snapshot.can_resolve === true); enabled:root.snapshot.can_resolve === true && root.snapshot.available === true && root.snapshot.historical !== true && !root.requesting && !root.resolving; onClicked:root.resolvePayment() }
            CryptoButton { objectName:"testPaymentNew"; text:"Ny betalning"; visible:root.canReset; onClicked:root.resetPayment() }
        }
        }
    }
}
