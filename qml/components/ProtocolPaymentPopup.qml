import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "." as RuntimeTheme

// Presentation only. The common CLI core owns reviews, signing and receipts.
Item {
    id:root
    objectName:"protocolPaymentPopup"
    visible:false;focus:visible;z:10000
    property var surfaceHost:null
    property var payload:({})
    property var review:null
    property var transaction:null
    property var historyRows:[]
    property var historyCursor:null
    property var blockingOriginal:null
    property bool pendingOriginalRequired:false
    property string historyProfile:""
    property string pendingAction:""
    property bool requesting:false
    property bool confirmRequested:false
    property bool cancelOnPrepare:false
    property bool historyOpen:false
    property bool queueFormOpen:false
    property int queueProducerSlot:0
    property string message:""
    property string sourceGenesis:""
    property string sourceAddress:""
    property string sourceProfile:""
    property bool historyOnly:false
    property real consumedRevision:-1
    property string consumedFingerprint:""
    readonly property var nodeState:payload.snapshot||({})
    readonly property var accounts:walletChoices()
    readonly property var linkedWallet:(nodeState.protocol_network||({})).local_validator_wallet||({})
    readonly property var walletReplay:linkedWallet.original_replay||({})
    readonly property var paymentReplay:walletReplay.payments||({})
    readonly property var selectedWallet:accounts[walletChoice.currentIndex]||({})
    readonly property var operation:payload.ui_operation||({})
    readonly property bool busy:requesting||operation.state==="running"
    readonly property bool ready:!historyOnly&&nodeState.node_ready===true
        && (nodeState.connection_state==="CONNECTED"||(nodeState.lan||({})).connection_state==="CONNECTED")
    readonly property bool receiptSourceReady:nodeState.node_ready===true||
        (!!transaction&&!!transaction.transaction_id&&selectedWallet.profile===transaction.profile)
    readonly property string phase:transaction?String(transaction.state||""):review?"REVIEW":""
    readonly property bool pendingReceipt:["SENDING","RELAY_ACCEPTED","OUTCOME_PENDING"].indexOf(phase)>=0
    readonly property var receipt:transaction&&transaction.receipt?transaction.receipt:({})
    readonly property string receiptOutcome:String(receipt.receipt_outcome||receipt.outcome||"")
    readonly property bool verifiedReceipt:typeof receipt.certificate_height==="number"
        && isFinite(receipt.certificate_height)&&receipt.certificate_height>0
        && Math.floor(receipt.certificate_height)===receipt.certificate_height&&receiptOutcome.length>0
    readonly property bool successful:phase==="APPLIED"&&verifiedReceipt&&receiptOutcome==="APPLIED"
    readonly property bool rejected:phase==="REJECTED"&&verifiedReceipt&&receiptOutcome!=="APPLIED"
    readonly property bool cancelled:phase==="CANCELLED"&&verifiedReceipt&&receiptOutcome==="NONCE_CANCELLED"
        && receipt.receipt_scope==="nonce-cancellation"&&transaction.payments_executed_asserted===false
    readonly property bool cancellationReview:!!review&&review.state==="PAYMENT_NONCE_CANCELLATION_REVIEW"
    readonly property bool cancellationAvailable:ready&&!busy&&!review&&!!transaction&&!verifiedReceipt
        && ["UNRESOLVED","SIGNED_UNSENT","SIGNED_QUEUED","OUTCOME_PENDING","RELAY_ACCEPTED"].indexOf(phase)>=0
        && (transaction.cancellation_submission===undefined||transaction.cancellation_submission==="UNSENT")
        && ["VALIDATOR","REPLICA"].indexOf(String((nodeState.protocol_network||({})).node_role||""))>=0
        && transaction.profile===selectedWallet.profile&&String(transaction.nonce)===String(selectedWallet.nonce)
    readonly property bool formValid:ready&&!busy&&!review&&!transaction&&!confirmRequested
        && String(selectedWallet.profile||"").length>0&&/^0x[0-9a-f]{64}$/.test(recipient.text)
        && /^[1-9][0-9]*$/.test(amount.text)
    readonly property bool batchAvailable:ready&&!busy&&!review&&!transaction&&!confirmRequested
        && String(selectedWallet.profile||"").length>0
        && ["VALIDATOR","REPLICA"].indexOf(String((nodeState.protocol_network||({})).node_role||""))>=0
    width:Math.min(580,parent?Math.max(280,parent.width-32):580)
    height:Math.min(form.implicitHeight+62,parent?Math.max(220,parent.height-32):700)
    x:parent?Math.max(0,(parent.width-width)/2):0
    y:parent?Math.max(12,(parent.height-height)/2):12

    function walletAddress(row){
        var value=String(row.display_address||row.address||"")
        return value&&value.indexOf("0x")!==0?"0x"+value:value
    }
    function walletChoices(){
        var rows=Array.isArray(nodeState.own_financial_accounts)?nodeState.own_financial_accounts:[]
        if(sourceGenesis){
            rows=nodeState.genesis_hash===sourceGenesis
                ?rows.filter(function(row){return root.walletAddress(row)===root.sourceAddress}):[]
            if(!rows.length&&historyOnly&&sourceProfile)
                rows=[{profile:sourceProfile,address:sourceAddress,label:sourceProfile}]
        }
        return rows.map(function(row,index){return copyRow(row,{display_name:String(row.label||"Wallet "+String(index+1))})})
    }
    function copyRow(first,second){
        var value={},key
        if(first)for(key in first)value[key]=first[key]
        if(second)for(key in second)value[key]=second[key]
        return value
    }
    function open(){visible=true;forceActiveFocus();refresh()}
    function openAccount(genesis,address,profile,readHistory){
        if(visible || busy || review || pendingReceipt)return
        sourceGenesis=genesis;sourceAddress=address
        sourceProfile=profile||"";historyOnly=readHistory===true
        transaction=null;confirmRequested=false;message="";historyRows=[];historyCursor=null;historyOpen=false
        blockingOriginal=null;pendingOriginalRequired=false
        recipient.text="";amount.text="1"
        open()
        if(historyOnly)Qt.callLater(function(){if(root.visible&&root.historyOnly)root.loadBlockingOriginal()})
    }
    function close(){
        if(review&&!confirmRequested&&!busy)discardReview()
        else if(pendingAction==="prepare"||pendingAction==="nonce_cancel_review")cancelOnPrepare=true
        visible=false
    }
    function refresh(){
        if(surfaceHost&&surfaceHost.networkPaymentStatus)apply(surfaceHost.networkPaymentStatus())
    }
    function request(action,args){
        if(busy||!surfaceHost||!surfaceHost.networkPaymentRequest)return false
        if(sourceGenesis&&(action==="history"||action==="status")){
            args.genesis_hash=sourceGenesis
            args.address=sourceAddress
        }
        message="";pendingAction=action;requesting=true
        if(action==="history")historyProfile=String(args.profile||"")
        try{
            var raw=surfaceHost.networkPaymentRequest(action,JSON.stringify(args))
            var value=JSON.parse(raw)
            if(value.request_accepted===false){pendingAction="";message="Upptaget. Försök igen när den pågående åtgärden är klar."}
            apply(raw)
            return value.request_accepted!==false
        }catch(_){
            pendingAction="";message="Åtgärden kunde inte genomföras. Kontrollera anslutningen och betalningshistoriken."
            return null
        }finally{requesting=false}
    }
    function apply(raw){
        var previous=String(selectedWallet.profile||"")
        var value
        try{value=JSON.parse(raw);if(!value||typeof value!=="object"||Array.isArray(value))return}catch(_){return}
        var revision=value.result_revision
        if(typeof revision==="number"&&revision>0&&revision<consumedRevision)return
        payload=value
        for(var i=0;i<accounts.length;i++)if(accounts[i].profile===previous){walletChoice.currentIndex=i;break}
        if(String(value.last_action||"").indexOf("wallet_")===0&&pendingAction==="")return
        if(operation.state==="running")return
        if(operation.state==="error"){
            var command="protocol.payment_"+(pendingAction==="cancel"?"cancel_review":pendingAction)
            if(pendingAction&&operation.name===command)finishError(String(operation.error||""))
            return
        }
        var result=value.result
        if(!result||typeof result!=="object"||Array.isArray(result))return
        var action=String(value.last_action||"")
        if(action.indexOf("nonce_cancel_")===0&&action!==pendingAction)return
        var fingerprint=action+":"+JSON.stringify(result)
        if(typeof revision==="number"){
            if(revision<=consumedRevision)return
            consumedRevision=revision
        }else if(fingerprint===consumedFingerprint)return
        consumedFingerprint=fingerprint
        if(result.error){
            finishError(String(result.error));return
        }
        if(sourceGenesis&&action!==pendingAction)return
        if((action==="prepare"&&result.state==="REVIEW"||
                action==="nonce_cancel_review"&&result.state==="PAYMENT_NONCE_CANCELLATION_REVIEW")&&result.review_id){
            if(action==="nonce_cancel_review"&&!samePayment(result)){
                finishError("GG_PROTOCOL_PARTICIPATION_ORIGINAL_CHANGED");return
            }
            if(action==="prepare"&&result.queued_original===true&&!samePayment(result)){
                finishError("GG_PAYMENT_QUEUED_HEAD_CHANGED");return
            }
            review=result
            if(action==="prepare")transaction=null
            confirmRequested=false
            if(cancelOnPrepare){
                cancelOnPrepare=false
                var reviewId=result.review_id
                Qt.callLater(function(){if(root.review&&root.review.review_id===reviewId&&!root.confirmRequested)root.discardReview()})
            }
        }else if(action==="confirm"){
            if(result.transaction_id||result.state==="BATCH_RESULT"){transaction=copyRow(review,result);review=null}
            else{review=null;message="Bekräftelsen gav inget verifierat utfall här. Kontrollera betalningshistoriken innan du gör något mer."}
        }else if(action==="nonce_cancel_confirm"){
            review=null
            if(samePayment(result)&&result.state==="PAYMENT_NONCE_CANCELLATION_RESULT")
                transaction=copyRow(transaction,{state:"UNRESOLVED",signed_original_unsubmitted:false,
                    cancellation_submission:result.cancellation_submission||"UNKNOWN"})
            else{finishError("GG_PROTOCOL_PARTICIPATION_ORIGINAL_CHANGED");return}
            if(result.submission_state==="MEMPOOL_ACCEPTED")message="Makuleringen har lämnats in. Kontrollera kvittot för utfallet."
            else if(result.cancellation_submission==="UNSENT")message="Makuleringen är signerad och osänd. Granska den igen när noden är redo."
            else message="Makuleringens utfall är okänt. Kontrollera kvittot."
        }else if(action==="cancel"||action==="nonce_cancel_cancel"){
            review=null;confirmRequested=false
        }else if(action==="status"&&transaction&&result.transaction_id===transaction.transaction_id){
            transaction=copyRow(transaction,copyRow({receipt_search:"",receipt_search_source:"",observation_error:""},result))
        }else if(action==="history"){
            historyRows=Array.isArray(result.payments)?result.payments:[]
            historyCursor=result.next_before_batch===undefined?null:result.next_before_batch
            historyOpen=true
            blockingOriginal=result.blocking_original||null
            if(result.blocking_original===null){
                pendingOriginalRequired=false
                message="Det finns inget väntande original vid senast verifierad kontononce."
            }
        }
        if(action===pendingAction)pendingAction=""
    }
    function samePayment(row){
        return !!transaction&&transaction.profile===row.profile&&transaction.transaction_id===row.transaction_id
            &&String(transaction.nonce)===String(row.nonce)
    }
    function finishError(code){
        reportError(code)
        if(pendingAction==="prepare"||pendingAction==="nonce_cancel_review")cancelOnPrepare=false
        if(pendingAction==="nonce_cancel_confirm"&&transaction)
            transaction=copyRow(transaction,{cancellation_submission:"UNKNOWN"})
        if(pendingAction==="confirm"||pendingAction==="nonce_cancel_confirm"){review=null;confirmRequested=true}
        pendingAction=""
    }
    function prepare(){
        if(formValid){
            pendingOriginalRequired=false
            request("prepare",{profile:selectedWallet.profile,recipient:recipient.text,amount_atomic:amount.text})
        }
    }
    function confirm(){
        if(!review||busy||confirmRequested||sourceGenesis&&(!selectedWallet.profile||walletAddress({address:review.sender})!==sourceAddress))return
        if(cancellationReview&&(!samePayment(review)||selectedWallet.profile!==review.profile))return
        confirmRequested=true
        if(request(cancellationReview?"nonce_cancel_confirm":"confirm",{review_id:review.review_id})===false){
            // A rejected local queue admits no confirmation. A fresh explicit
            // click may be made; an accepted/uncertain confirmation is never repeated.
            confirmRequested=false
        }
    }
    function discardReview(){
        if(review&&!busy&&!confirmRequested)
            request(cancellationReview?"nonce_cancel_cancel":"cancel",{review_id:review.review_id})
    }
    function reviewCancellation(){
        if(cancellationAvailable)
            request("nonce_cancel_review",{profile:transaction.profile,transaction_id:transaction.transaction_id,nonce:transaction.nonce})
    }
    function checkReceipt(searchHistory){
        if(transaction&&transaction.transaction_id&&!busy&&receiptSourceReady)
            request("status",{profile:transaction.profile,transaction_id:transaction.transaction_id,search_history:searchHistory===true})
    }
    function loadHistory(nextPage){
        if(!selectedWallet.profile||busy)return
        var args={profile:selectedWallet.profile,limit:10}
        if(nextPage&&historyCursor!==null)args.before_batch=historyCursor
        request("history",args)
    }
    function loadBlockingOriginal(){
        if(selectedWallet.profile&&!busy)request("history",{profile:selectedWallet.profile,pending_only:true})
    }
    function showHistoryPayment(row){
        if(!row.transaction_id||busy)return
        transaction=copyRow({profile:historyProfile},row);review=null;confirmRequested=true
        if(!row.signed_original_unsubmitted&&row.state!=="SIGNED_QUEUED")checkReceipt(true)
    }
    function newPayment(){
        if(busy||!successful&&!rejected&&!cancelled)return
        transaction=null;review=null;confirmRequested=false;message="";recipient.text="";amount.text="1"
    }
    function newReviewForm(){
        if(busy||pendingReceipt)return
        // A new form creates a new core review. It never repeats the previous
        // confirmation; protected pending-original checks remain in the core.
        review=null;transaction=null;confirmRequested=false;message="";recipient.text="";amount.text="1"
    }
    function createWallet(){
        if(busy||review)return
        close();walletPopup.open()
    }
    function reportError(code){
        message=errorText(code)
        if(pendingAction==="prepare")pendingOriginalRequired=code==="GG_ACCOUNT_PENDING_ORIGINAL_REQUIRED"
    }
    function errorText(code){
        if(code==="GG_PAYMENT_RECEIVER_PRODUCER_REVIEW_REQUIRED")return "Mottagarnodens producentkö behöver åtgärdas. Ingen betalning har signerats. Välj en annan betrodd anslutning."
        if(code==="GG_PAYMENT_LOCAL_PRODUCER_BUSY"){
            if(phase==="SIGNED_QUEUED"||review&&review.queued_original===true)
                return "Producenten har arbete reserverat. Det signerade originalet ligger kvar i kön."
            return "Producentkön är upptagen. Ingen betalning har signerats. Vänta tills kön är klar."
        }
        if(code==="GG_PROTOCOL_PRODUCER_NOT_REGISTERED")return "Registrera nodens första producentplats för att skicka en betalningsfil."
        if(code==="GG_PROTOCOL_STOP_MINING_BEFORE_EXACT_SUBMISSION")return "Stoppa pågående mining för att skicka den granskade betalningsfilen."
        if(code==="GG_ACCOUNT_PAYMENT_INTENT"||code==="GG_ACCOUNT_PAYMENT_COUNT"||code==="GG_PROTOCOL_PUBLIC_FILE")return "Välj en betalningsfil i JSON-format med mottagaradresser och atomära belopp."
        if(code==="GG_PAYMENT_NETWORK_UNVERIFIED")return "Aktuella nätverksbevis saknas. Kontrollera anslutningen och tidigare kvitton."
        if(code==="GG_PROTOCOL_RECIPIENT_ABSENT")return "Mottagarkontot saknas på nätverket. Betalningen är spärrad."
        if(code==="GG_PROTOCOL_RECIPIENT_UNVERIFIABLE")return "Mottagaren kan inte verifieras just nu. Betalningen är spärrad."
        if(code==="GG_ACCOUNT_PENDING_ORIGINAL_REQUIRED")return "Ett tidigare signerat original väntar på utfall."
        if(code==="GG_PAYMENT_QUEUED_HEAD_CHANGED")return "Betalningen är inte längre först bland producentens osända original. Uppdatera betalningshistoriken."
        if(code==="GG_PAYMENT_QUEUED_PRODUCER_REQUIRED")return "Den här noden äger inte producenten som betalningskön är bunden till."
        if(code==="GG_PROTOCOL_PARTICIPATION_CANCELLATION_ALREADY_ATTEMPTED")return "Makuleringen har ett registrerat sändningsförsök. Kontrollera kvittot för utfallet."
        if(code==="GG_PROTOCOL_PARTICIPATION_ORIGINAL_CHANGED"||code==="GG_PROTOCOL_PARTICIPATION_ACCOUNT_CHANGED")return "Det väntande originalet har ändrats. Uppdatera betalningshistoriken."
        if(code==="GG_ACCOUNT_UNFUNDED"||code==="GG_ACCOUNT_INSUFFICIENT_FUNDS"||code==="GG_ACCOUNT_REVIEW_FUNDS")return "Det verifierade saldot räcker inte till beloppen och nätverksavgifterna."
        if(code==="GG_PAYMENT_BATCH_EXCEEDS_RESOURCE_BUDGET")return "Betalningsfilen ryms inte i nodens aktuella sändningsbudget. Välj en mindre omgång. Ingen betalning har signerats."
        if(code==="GG_PAYMENT_SIGNED_BATCH_EXCEEDS_RESOURCE_BUDGET")return "Det signerade originalet ligger kvar. Omgången kräver en större sändningsbudget."
        if(code==="GG_PAYMENT_EXISTING_ATTEMPT_READ_ONLY")return "Omgången kan bara kontrolleras via kvitton. Sändningstillståndet är redan förbrukat eller har ändrats."
        if(code==="GG_PROTOCOL_CREATOR_DRAIN_ALREADY_ASSIGNED")return "Producenten har redan en aktiv kö eller ett block som inväntar kvitto."
        if(code==="GG_PAYMENT_PRODUCER_OR_RELAY_REQUIRED")return "Noden saknar en betalningsväg. Välj Light eller konfigurera en egen producent."
        if(code==="GG_PROTOCOL_PAYMENT_REVIEW_REQUIRED")return "Betalningsgranskningen gäller inte längre. Öppna en ny granskning."
        return "Åtgärden kunde inte genomföras. Kontrollera anslutningen och betalningshistoriken."
    }
    function stateText(){
        if(phase==="BATCH_RESULT"){
            if(transaction.sign_only===true&&transaction.submission_state==="SIGNED_UNSENT")
                return "Betalningarna är signerade och sparade i walleten. De kan väljas för mining."
            if(transaction.queue_for_mining===true&&transaction.submission_state==="DURABLE_SIGNED_CORE_WINDOW")
                return "Betalningarna är köade för mining. Följ utfallet under Betalningar / kvitton."
            if(transaction.submission_state==="MEMPOOL_ACCEPTED"||transaction.submission_state==="BROADCAST_PREVIOUSLY_SEEN")
                return "Betalningsfilen är inlämnad. Kontrollera varje kvitto under Betalningar / kvitton."
            if(transaction.submission_state==="WORK_EXCEEDS_RESOURCE_BUDGET")return "Den signerade omgången ligger kvar i journalen. Den ryms inte i nodens aktuella sändningsbudget."
            if(transaction.submission_state==="SIGNED_UNSENT")return "Betalningarna är signerade och ligger kvar i journalen för återhämtning."
            if(["TRANSFER_STARTED","TRANSFER_RUNNING","ADMISSION_WORK_PENDING","TRANSFERRING_SIGNED_ORIGINALS"].indexOf(transaction.submission_state)>=0)
                return "Överföringen pågår. Följ omgången under Betalningar / kvitton."
            if(transaction.submission_state==="MEMPOOL_REJECTED")return "Noden avvisade omgången vid inlämningen. Kontrollera betalningshistoriken."
            return "Betalningarna har signerats. Kontrollera sändning och kvitton under Betalningar / kvitton."
        }
        if(successful)return "Utförd · verifierat betalningskvitto."
        if(rejected)return "Avvisad · verifierat betalningskvitto."
        if(cancelled)return "Avbruten · verifierad nonce-annullering. Betalningen utfördes inte."
        if(phase==="SIGNED_UNSENT")return "Signerad · ingen sändning registrerad i den skyddade journalen."
        if(transaction&&transaction.receipt_search==="PARTIAL")return "Inget kvitto i den kontrollerade delen. Du kan söka vidare i äldre block."
        if(transaction&&transaction.receipt_search==="NOT_FOUND")return transaction.receipt_search_source==="RETAINED"
            ?"Inget kvitto i den sparade historiken till certifikat "+transaction.receipt_search_height+". Utfallet är fortfarande okänt."
            :"Inget verifierat kvitto hittades. Betalningens utfall är fortfarande okänt."
        if(phase==="SIGNED_QUEUED")return "Signerad · väntar i producentens kö."
        if(phase==="UNRESOLVED")return "Utfallet är inte verifierat. Kontrollera kvittot; skicka inte samma betalning igen."
        if(pendingReceipt)return "Inväntar verifierat betalningskvitto…"
        return "Utfallet är ännu inte verifierat."
    }
    Keys.onEscapePressed:close()
    Timer{interval:750;repeat:true;running:root.visible;onTriggered:root.refresh()}
    Timer{interval:1500;repeat:true;running:root.visible&&!root.historyOnly&&root.pendingReceipt&&root.nodeState.node_ready===true&&!root.busy&&!root.review
        &&!root.transaction.receipt_search;onTriggered:root.checkReceipt()}
    Connections{target:root.surfaceHost;ignoreUnknownSignals:true;function onNetworkPaymentUpdated(raw){root.apply(raw)}}
    FileDialog{id:batchFile;title:"Välj betalningsfil";fileMode:FileDialog.OpenFile;nameFilters:["JSON (*.json)"]
        onAccepted:{
            if(!root.visible||!root.batchAvailable)return
            if(root.queueFormOpen)queuePath.text=String(selectedFile)
            else root.request("prepare",{profile:root.selectedWallet.profile,payments_path:String(selectedFile)})
        }}
    ProtocolWalletPopup{id:walletPopup;parent:root.parent;surfaceHost:root.surfaceHost}
    Rectangle{anchors.fill:parent;anchors.margins:1;color:RuntimeTheme.GGTheme.panel;radius:3}
    LedgerBorder{anchors.fill:parent;color:RuntimeTheme.GGTheme.dim;radius:4;topGaps:[
        {start:title.x,end:title.x+title.width},{start:controls.x-3,end:controls.x+controls.width+3}]}
    MouseArea{anchors.fill:parent;acceptedButtons:Qt.LeftButton;onClicked:{}}
    GGText{id:title;x:12;y:-8;height:18;text:"BETALNING · GG TESTNET";font.family:"monospace";font.pixelSize:12;font.bold:true;color:RuntimeTheme.GGTheme.bright}
    Row{id:controls;anchors.right:parent.right;anchors.rightMargin:9;y:-12;spacing:3
        GGText{text:"⋮⋮";width:26;height:26;color:RuntimeTheme.GGTheme.muted;font.family:"monospace";horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
            MouseArea{anchors.fill:parent;drag.target:root;drag.smoothed:false;drag.minimumX:0;drag.minimumY:12;drag.maximumX:root.parent?Math.max(0,root.parent.width-root.width):4096;drag.maximumY:root.parent?Math.max(12,root.parent.height-48):4096;cursorShape:pressed?Qt.ClosedHandCursor:Qt.OpenHandCursor}}
        CryptoButton{objectName:"protocolPaymentClose";text:"×";width:26;height:26;padding:0;flat:true;onClicked:root.close()}
    }
    component Info:Label{font.family:"monospace";font.pixelSize:12;color:RuntimeTheme.GGTheme.text;textFormat:Text.PlainText;wrapMode:Text.WordWrap;Layout.fillWidth:true}
    ScrollView{id:scroll;anchors.fill:parent;anchors.margins:18;anchors.topMargin:28;clip:true;contentWidth:availableWidth;contentHeight:form.implicitHeight;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
        ColumnLayout{id:form;width:scroll.availableWidth;spacing:10
            Info{text:"Endast testtillgångar.";color:RuntimeTheme.GGTheme.muted}
            Info{visible:!root.ready;text:root.historyOnly?"Kvitton kan kontrolleras i sparad certifierad historik.":"Anslut noden och invänta verifierade nätverksbevis för att skicka.";color:RuntimeTheme.GGTheme.warning}
            Info{visible:root.accounts.length===0;text:root.linkedWallet.state==="VERIFYING"?
                (Number.isInteger(root.paymentReplay.percent)?"Verifierar betalningar · "+root.paymentReplay.percent+" % · "+root.paymentReplay.done+"/"+root.paymentReplay.total+" · bunt "+root.paymentReplay.batch+"/"+root.walletReplay.total:
                 Number.isInteger(root.walletReplay.percent)?"Verifierar wallet · "+root.walletReplay.percent+" % · "+root.walletReplay.done+"/"+root.walletReplay.total+" buntar":"Verifierar walletens lokala journal"):
                root.linkedWallet.state==="VERIFIED"?"Väntar på certifierat kontobevis.":
                root.linkedWallet.state==="UNAVAILABLE"?"Den länkade walleten kunde inte verifieras.":"Ingen egen wallet är tillgänglig i den här sessionen."}
            CryptoButton{objectName:"protocolPaymentCreateWallet";text:"Skapa wallet";visible:!root.sourceGenesis;enabled:root.ready&&!root.busy&&!root.review;onClicked:root.createWallet()}
            ColumnLayout{visible:!root.historyOnly&&!root.review&&!root.transaction&&!root.confirmRequested;Layout.fillWidth:true;spacing:8
                Info{text:"Från"}
                ComboBox{id:walletChoice;objectName:"protocolPaymentWallet";Layout.fillWidth:true;model:root.accounts;textRole:"display_name";enabled:!root.busy
                    onActivated:{root.historyRows=[];root.historyCursor=null;root.blockingOriginal=null;root.pendingOriginalRequired=false;root.message=""}}
                Info{text:root.walletAddress(root.selectedWallet);wrapMode:Text.WrapAnywhere;color:RuntimeTheme.GGTheme.muted}
                Info{text:"Till · hela 0x-adressen"}
                CryptoField{id:recipient;objectName:"protocolPaymentRecipient";Layout.fillWidth:true;maximumLength:66;placeholderText:"0x…";enabled:!root.busy}
                Info{text:"Belopp · atomära enheter"}
                CryptoField{id:amount;objectName:"protocolPaymentAmount";Layout.fillWidth:true;maximumLength:20;text:"1";inputMethodHints:Qt.ImhDigitsOnly;enabled:!root.busy}
                Info{text:"Mottagaren och den högsta nätverksavgiften verifieras innan du får godkänna betalningen.";color:RuntimeTheme.GGTheme.muted}
                CryptoButton{objectName:"protocolPaymentPrepare";text:"Skicka";primary:true;enabled:root.formValid;onClicked:root.prepare()}
                Flow{visible:root.batchAvailable;Layout.fillWidth:true;spacing:8
                    CryptoButton{objectName:"protocolPaymentBatchFile";text:"Granska betalningsfil…";onClicked:{root.queueFormOpen=false;batchFile.open()}}
                    CryptoButton{objectName:"protocolPaymentQueueFile";text:root.queueFormOpen?"Dölj betalningskö":"Köa betalningsfil…";onClicked:root.queueFormOpen=!root.queueFormOpen}
                }
                ColumnLayout{visible:root.batchAvailable&&root.queueFormOpen;Layout.fillWidth:true;spacing:8
                    CryptoField{id:queuePath;objectName:"protocolPaymentQueuePath";Layout.fillWidth:true;maximumLength:512;placeholderText:"Sökväg till betalningsfil (.json)"}
                    RowLayout{
                        CryptoButton{text:"Välj fil…";onClicked:batchFile.open()}
                        CryptoButton{objectName:"protocolPaymentQueueSlot1";text:"Producent 1";primary:root.queueProducerSlot===0;onClicked:root.queueProducerSlot=0}
                        CryptoButton{objectName:"protocolPaymentQueueSlot2";text:"Producent 2";primary:root.queueProducerSlot===1;onClicked:root.queueProducerSlot=1}
                        CryptoButton{objectName:"protocolPaymentQueueReview";text:"Granska betalningskö";enabled:queuePath.text.trim()!==""
                            onClicked:root.request("prepare",{profile:root.selectedWallet.profile,payments_path:queuePath.text.trim(),queue_for_mining:true,producer_slot:root.queueProducerSlot})}
                    }
                    CryptoButton{objectName:"protocolPaymentSignOnlyReview";text:"Granska för enbart signering";enabled:queuePath.text.trim()!==""
                        onClicked:root.request("prepare",{profile:root.selectedWallet.profile,payments_path:queuePath.text.trim(),sign_only:true})}
                }
            }
            ColumnLayout{visible:!!root.review;Layout.fillWidth:true;spacing:8
                Info{
                    text:root.cancellationReview ? "Granska makulering"
                        : root.review && root.review.queued_original ? "Granska väntande betalning"
                        : root.review && root.review.signed_original ? "Granska signerad omgång"
                        : root.review && root.review.batch_review ? "Granska betalningsfilen" : "Granska betalningen"
                    font.bold:true
                }
                Info{text:"Från"}
                Info{text:root.review?String(root.review.sender||""):"";wrapMode:Text.WrapAnywhere}
                Info{visible:!!root.review&&!root.review.batch_review&&!root.cancellationReview;text:"Till"}
                Info{visible:!!root.review&&!root.review.batch_review&&!root.cancellationReview;text:root.review?String(root.review.recipient||""):"";wrapMode:Text.WrapAnywhere}
                Info{visible:!!root.review&&root.review.batch_review===true;text:visible?String(root.review.payment_count)+" betalningar · "+String(root.review.recipient_count)+" mottagare":""}
                Repeater{model:root.review&&root.review.batch_review?root.review.recipients:[]
                    delegate:Info{required property var modelData;text:String(modelData.address)+" · "+String(modelData.amount_atomic)+" atomer";wrapMode:Text.WrapAnywhere}}
                Info{visible:!!root.review&&root.review.batch_review===true&&root.review.recipient_count>root.review.recipients.length
                    text:visible?"De första "+String(root.review.recipients.length)+" mottagarna visas här. Granska hela den valda filen före godkännande.":"";color:RuntimeTheme.GGTheme.muted}
                Info{visible:!!root.review&&!root.cancellationReview;text:root.review?String(root.review.amount_atomic||"")+" atomer":""}
                Info{visible:root.cancellationReview;text:visible?"Väntande betalning · nonce "+root.review.nonce:""}
                Info{visible:root.cancellationReview;text:visible?"TX-hash · "+root.review.transaction_id:"";wrapMode:Text.WrapAnywhere}
                Info{visible:!!root.review&&root.review.queued_original===true;text:visible?"TX-hash · "+root.review.transaction_id:"";wrapMode:Text.WrapAnywhere}
                Info{visible:root.cancellationReview;text:"Kedjan avgör vilken åtgärd som förbrukar noncen. Följ utfallet via kvittot.";color:RuntimeTheme.GGTheme.muted}
                Info{text:root.review?"Nätverksavgift · högst "+String(root.review.max_fee_atomic||"0")+" atomer":"";color:RuntimeTheme.GGTheme.muted}
                Info{visible:!!root.review&&root.review.sign_only===true;text:visible?"Betalningarna sparas i walleten. Välj dem vid miningstart.":"";color:RuntimeTheme.GGTheme.muted}
                Info{visible:!!root.review&&root.review.queue_for_mining===true;text:visible?"Producent "+String(root.review.producer_slot+1)+" fyller block från kön när mining körs.":"";color:RuntimeTheme.GGTheme.muted}
                RowLayout{
                    // Confirmation checks fresh certificates in the shared CLI core.
                    CryptoButton{objectName:"protocolPaymentConfirm";text:root.cancellationReview?"Godkänn makulering":root.review&&root.review.signed_original?"Skicka originalet":root.review&&root.review.sign_only?"Signera och spara":root.review&&root.review.queue_for_mining?"Köa betalningar":"Godkänn";primary:true;enabled:!!root.review&&!root.busy&&!root.confirmRequested&&(!root.sourceGenesis||!!root.selectedWallet.profile);onClicked:root.confirm()}
                    CryptoButton{objectName:"protocolPaymentCancelReview";text:"Avbryt";enabled:!root.busy&&!root.confirmRequested;onClicked:root.discardReview()}
                }
            }
            ColumnLayout{visible:!!root.transaction&&!root.cancellationReview;Layout.fillWidth:true;spacing:8
                Info{text:root.transaction?String(root.transaction.amount_atomic||"")+" atomer":"";font.bold:true}
                Info{visible:!!root.transaction&&!!root.transaction.sender;text:visible?"Från "+root.transaction.sender:"";wrapMode:Text.WrapAnywhere}
                Info{text:root.transaction?root.transaction.batch_review?String(root.transaction.payment_count)+" betalningar":"Till "+String(root.transaction.recipient||""):"";wrapMode:Text.WrapAnywhere}
                Info{visible:!!root.transaction&&!!root.transaction.transaction_id;text:visible?"TX-hash · "+root.transaction.transaction_id:"";wrapMode:Text.WrapAnywhere;color:RuntimeTheme.GGTheme.muted}
                Info{objectName:"protocolPaymentOutcome";text:root.stateText();color:root.successful?RuntimeTheme.GGTheme.positive:root.rejected?RuntimeTheme.GGTheme.negative:RuntimeTheme.GGTheme.muted}
                Info{visible:root.phase==="BATCH_RESULT"&&!!root.transaction.submission_reason
                    text:visible?String(root.transaction.submission_reason):"";color:RuntimeTheme.GGTheme.muted}
                Info{visible:!!root.transaction&&!!root.transaction.observation_error
                    text:visible?String(root.transaction.observation_error):"";color:RuntimeTheme.GGTheme.muted}
                Info{visible:root.verifiedReceipt;text:"Certifierad höjd · "+String(root.receipt.certificate_height||"");color:RuntimeTheme.GGTheme.muted}
                Info{visible:root.verifiedReceipt&&root.receipt.source==="RETAINED";text:"Verifierat från sparad historik";color:RuntimeTheme.GGTheme.muted}
                RowLayout{visible:!!root.transaction&&!root.transaction.batch_review
                    CryptoButton{objectName:"protocolPaymentCheckReceipt";text:root.transaction&&root.transaction.receipt_search==="PARTIAL"?"Sök äldre kvitton":"Kontrollera kvitto";enabled:root.receiptSourceReady&&!root.busy;onClicked:root.checkReceipt(true)}
                    CryptoButton{objectName:"protocolPaymentNew";text:"Ny betalning";visible:!root.historyOnly;enabled:!root.busy&&(root.successful||root.rejected||root.cancelled);onClicked:root.newPayment()}
                }
                CryptoButton{objectName:"protocolPaymentReviewNonceCancellation";text:"Granska makulering"
                    visible:root.cancellationAvailable;onClicked:root.reviewCancellation()}
                CryptoButton{objectName:"protocolPaymentReviewSignedBatch";text:"Granska signerad omgång"
                    visible:!root.historyOnly&&root.phase==="SIGNED_UNSENT"&&root.transaction.signed_original_unsubmitted===true
                        &&root.transaction.cancellation_submission===undefined
                    enabled:visible&&root.ready&&!root.busy&&root.transaction.profile===root.selectedWallet.profile
                    onClicked:root.request("prepare",{profile:root.transaction.profile,batch_number:String(root.transaction.batch)})}
                CryptoButton{objectName:"protocolPaymentReviewQueued";text:"Granska väntande betalning"
                    visible:!root.historyOnly&&root.phase==="SIGNED_QUEUED"&&!root.review
                    enabled:visible&&root.ready&&!root.busy&&root.transaction.profile===root.selectedWallet.profile
                    onClicked:root.request("prepare",{profile:root.transaction.profile,queued_transaction_id:root.transaction.transaction_id})}
            }
            BusyIndicator{running:root.busy||root.pendingReceipt;visible:running;Layout.preferredWidth:28;Layout.preferredHeight:28}
            Info{visible:root.message.length>0;text:root.message;color:RuntimeTheme.GGTheme.warning}
            CryptoButton{objectName:"protocolPaymentNewReview";visible:root.confirmRequested&&!root.review&&!root.pendingReceipt&&!root.successful&&!root.rejected&&!root.cancelled
                text:"Öppna nytt formulär";enabled:!root.busy;onClicked:root.newReviewForm()}
            CryptoButton{objectName:"protocolPaymentBlockingOriginal";visible:root.pendingOriginalRequired
                text:"Visa väntande original";enabled:!!root.selectedWallet.profile&&!root.busy&&!root.review;onClicked:root.loadBlockingOriginal()}
            CryptoButton{objectName:"protocolPaymentHistory";text:root.historyOpen?"Uppdatera betalningar / kvitton":"Betalningar / kvitton";enabled:root.accounts.length>0&&!root.busy&&!root.review;onClicked:root.loadHistory(false)}
            ColumnLayout{visible:root.historyOpen;Layout.fillWidth:true;spacing:8
                Info{visible:!!root.blockingOriginal;text:!visible?"":(root.blockingOriginal.kind==="OPERATION"?"Väntande signerad operation":
                    root.blockingOriginal.kind==="CANCELLATION"?"Väntande signerad makulering":"Väntande signerad betalning")
                    +" · nonce "+root.blockingOriginal.nonce+" · vid certifikat "+root.blockingOriginal.certificate_height;wrapMode:Text.Wrap}
                Info{visible:root.historyRows.length===0&&!root.blockingOriginal;text:"Inga betalningsoriginal finns på den här sidan.";color:RuntimeTheme.GGTheme.muted}
                Repeater{model:root.historyRows
                    delegate:CryptoButton{required property var modelData;required property int index
                        objectName:"protocolPaymentHistoryRow";Layout.fillWidth:true;enabled:!root.busy&&!root.review
                        text:String(index+1)+" · "+String(modelData.amount_atomic||"?")+" atomer · "+
                            (modelData.signed_original_unsubmitted?"Signerad, osänd":modelData.state==="SIGNED_QUEUED"?"I producentens kö":"Kontrollera kvitto")
                        onClicked:root.showHistoryPayment(modelData)}
                }
                CryptoButton{objectName:"protocolPaymentHistoryNext";visible:root.historyCursor!==null;text:"Nästa sida";enabled:!root.busy&&!root.review;onClicked:root.loadHistory(true)}
            }
        }
    }
}
