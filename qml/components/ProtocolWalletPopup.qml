import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "." as RuntimeTheme

// Wallet registration is owned by the same CLI core. This Item presents it.
Item {
    id:root
    objectName:"protocolWalletPopup"
    visible:false;focus:visible;z:10001
    property var surfaceHost:null
    property var payload:({})
    property var review:null
    property var registration:null
    property string pendingAction:""
    property bool requesting:false
    property bool confirmRequested:false
    property bool continueRequested:false
    property bool cancelOnPrepare:false
    property bool reviewIsRenewal:false
    property var renewalContext:null
    property var renewalPrevious:null
    property string message:""
    property bool inactivePolicy:false
    property real consumedRevision:-1
    property string consumedFingerprint:""
    property var savedWallets:[]
    readonly property var nodeState:payload.snapshot||({})
    readonly property var accounts:walletChoices()
    readonly property var selectedWallet:accounts[walletChoice.currentIndex]||({})
    readonly property var selectedSavedWallet:savedWallets[savedChoice.currentIndex]||({})
    readonly property string savedWalletSource:String(nodeState.genesis_hash||"")+":"+
        String((nodeState.protocol_network||({})).connection_generation||0)
    readonly property var operation:payload.ui_operation||({})
    readonly property bool busy:requesting||operation.state==="running"
    readonly property bool ready:nodeState.node_ready===true
        && (nodeState.connection_state==="CONNECTED"||(nodeState.lan||({})).connection_state==="CONNECTED")
    readonly property bool reviewValid:!!review&&review.state==="REVIEW"&&!!review.review_id&&!!review.profile
        && /^0x[0-9a-f]{64}$/.test(String(review.address||""))
        && review.token_fee_atomic==="0"&&review.work_is_one_off===true&&review.mining_started===false
        && ready&&!!review.genesis_hash&&review.genesis_hash===nodeState.genesis_hash
        && (!reviewIsRenewal||!!renewalContext&&review.profile===renewalContext.profile
            && review.address===renewalContext.address&&review.genesis_hash===renewalContext.genesis_hash)
    readonly property string phase:registration?String(registration.state||""):review?"REVIEW":""
    readonly property bool registrationCurrent:ready&&!!registration&&!!registration.genesis_hash
        && registration.genesis_hash===nodeState.genesis_hash
    readonly property bool registered:registrationCurrent
        && ["REGISTERED","REGISTERED_EXISTING"].indexOf(phase)>=0
        && registration.account_verified===true&&registration.exists===true
        && typeof registration.certificate_height==="number"&&isFinite(registration.certificate_height)
        && registration.certificate_height>0&&Math.floor(registration.certificate_height)===registration.certificate_height
    readonly property bool pendingRegistration:phase==="REGISTERING"
    readonly property bool canContinue:phase==="WORK_PENDING"&&registrationCurrent&&!busy&&!continueRequested
    width:Math.min(560,parent?Math.max(280,parent.width-32):560)
    height:Math.min(form.implicitHeight+62,parent?Math.max(220,parent.height-32):680)
    x:parent?Math.max(0,(parent.width-width)/2):0
    y:parent?Math.max(12,(parent.height-height)/2):12

    onSavedWalletSourceChanged:savedWallets=[]

    function open(){visible=true;forceActiveFocus();refresh()}
    function close(){
        if(review&&!confirmRequested&&!busy)request("wallet_cancel",{review_id:review.review_id})
        else if(pendingAction==="wallet_prepare"||pendingAction==="wallet_renew_prepare")cancelOnPrepare=true
        visible=false
    }
    function refresh(){if(surfaceHost&&surfaceHost.networkPaymentStatus)apply(surfaceHost.networkPaymentStatus())}
    function copyRow(first,second){
        var value={},key
        if(first)for(key in first)value[key]=first[key]
        if(second)for(key in second)value[key]=second[key]
        return value
    }
    function walletChoices(){
        var rows=Array.isArray(nodeState.own_financial_accounts)?nodeState.own_financial_accounts:[]
        return rows.map(function(row,index){return copyRow(row,{display_name:String(row.label||"Wallet "+String(index+1))})})
    }
    function walletAddress(row){
        var value=String(row.display_address||row.address||"")
        return value&&value.indexOf("0x")!==0?"0x"+value:value
    }
    function isInactive(code){
        return ["GG_WALLET_REGISTRATION_INACTIVE","GG_PROTOCOL_WALLET_REGISTRATION_INACTIVE",
            "GG_PROTOCOL_WALLET_POLICY_INACTIVE"].indexOf(code)>=0
    }
    function errorText(code){
        if(isInactive(code))return "Nätverket har ännu inte aktiverat walletregistrering. Ingen ny wallet skapades."
        if(code==="GG_WALLET_REGISTRATION_EXISTING_OR_PENDING")return "Walleten finns redan eller har en väntande registrering. Kontrollera status."
        if(code==="GG_WALLET_REGISTRATION_ANCHOR_EXPIRED")return "Registreringsutmaningen har gått ut. Ny uttrycklig granskning krävs; inget skickas igen automatiskt."
        if(code==="GG_WALLET_REGISTRATION_RENEW_WAIT_ANCHOR")return "Väntar på ett nytt certifierat arbetsankare. Kontrollera registreringsstatus senare."
        if(code==="GG_WALLET_REGISTRATION_CONTEXT"||code==="GG_PROTOCOL_WALLET_REVIEW_REQUIRED")return "Granskningen gäller inte den aktuella anslutningen. Registreringen är inte bekräftad."
        if(code==="GG_PAYMENT_NETWORK_UNVERIFIED")return "Nätverket är inte verifierat i den aktuella anslutningen. Anslut och invänta nätverksbevis först."
        if(code==="GG_ACCOUNT_SAVED_SOURCE_CHANGED")return "Walleten eller anslutningen har ändrats. Visa sparade wallets igen."
        return "Åtgärden kunde inte genomföras. Registreringen är inte verifierad; kontrollera status innan du gör något mer."
    }
    function request(action,args){
        if(busy||!surfaceHost||!surfaceHost.networkPaymentRequest)return false
        pendingAction=action;message="";inactivePolicy=false;requesting=true
        try{
            var raw=surfaceHost.networkPaymentRequest(action,JSON.stringify(args))
            var value=JSON.parse(raw)
            if(value.request_accepted===false){pendingAction="";message="Upptaget. Vänta tills den pågående åtgärden är klar."}
            apply(raw)
            return value.request_accepted!==false
        }catch(_){
            pendingAction="";message="Svaret kunde inte läsas. Kontrollera registreringsstatus; bekräfta inte samma begäran igen."
            return null
        }finally{requesting=false}
    }
    function apply(raw){
        var previous=String(selectedWallet.profile||""),value
        try{value=JSON.parse(raw);if(!value||typeof value!=="object"||Array.isArray(value))return}catch(_){return}
        payload=value
        for(var i=0;i<accounts.length;i++)if(accounts[i].profile===previous){walletChoice.currentIndex=i;break}
        var action=String(value.last_action||"")
        if(operation.state==="running")return
        // The payment window shares this host channel. Its results never change
        // a wallet review or registration view.
        if(action.indexOf("wallet_")!==0&&pendingAction.indexOf("wallet_")!==0)return
        if(operation.state==="error"){
            var code=String(operation.error||"")
            inactivePolicy=isInactive(code);message=errorText(code)
            if(pendingAction==="wallet_confirm"){review=null;confirmRequested=true}
            pendingAction="";return
        }
        var result=value.result
        if(!result||typeof result!=="object"||Array.isArray(result))return
        var fingerprint=action+":"+JSON.stringify(result)
        if(typeof value.result_revision==="number"){
            if(value.result_revision===consumedRevision)return
            consumedRevision=value.result_revision
        }else if(fingerprint===consumedFingerprint)return
        consumedFingerprint=fingerprint
        if(result.error){
            inactivePolicy=isInactive(String(result.error));message=errorText(String(result.error))
            if(pendingAction==="wallet_confirm"){review=null;confirmRequested=true}
            pendingAction="";return
        }
        if((action==="wallet_prepare"||action==="wallet_renew_prepare")&&result.state==="REVIEW"&&result.review_id){
            if(action==="wallet_renew_prepare"&&(!renewalContext||result.profile!==renewalContext.profile
                    ||result.address!==renewalContext.address||result.genesis_hash!==renewalContext.genesis_hash)){
                message="Förnyelsegranskningen matchar inte samma wallet och nätverk. Registreringen är spärrad."
                pendingAction="";return
            }
            reviewIsRenewal=action==="wallet_renew_prepare"
            if(!reviewIsRenewal){renewalContext=null;renewalPrevious=null}
            review=result;registration=null;confirmRequested=false;continueRequested=false
            if(cancelOnPrepare){
                cancelOnPrepare=false
                Qt.callLater(function(){if(root.review&&!root.confirmRequested)root.request("wallet_cancel",{review_id:root.review.review_id})})
            }
        }else if(action==="wallet_confirm"){
            if(result.profile){registration=copyRow(review,result);review=null}
            else{review=null;message="Bekräftelsens utfall är inte verifierat. Kontrollera walletregistreringens status."}
        }else if(action==="wallet_cancel"){
            var previous=reviewIsRenewal?renewalPrevious:null
            review=null;registration=previous;confirmRequested=!!previous;continueRequested=false
            reviewIsRenewal=false;renewalContext=null;renewalPrevious=null
        }else if(action==="wallet_saved"){
            if(result.genesis_hash===nodeState.genesis_hash&&Array.isArray(result.profiles)){
                savedWallets=result.profiles.map(function(row){
                    return copyRow(row,{display_name:String(row.label)+" · "+String(row.address).slice(0,12)+"…"})
                })
                if(!savedWallets.length)message="Inga stängda sparade wallets för den här kedjan hittades."
            }
        }else if(action==="wallet_status"||action==="wallet_continue"||action==="wallet_open_saved"){
            if(result.profile){
                registration=copyRow(registration&&registration.profile===result.profile?registration:null,result)
                review=null;confirmRequested=true
                continueRequested=false
                if(action==="wallet_open_saved")savedWallets=[]
            }
        }
        if(action===pendingAction)pendingAction=""
    }
    function prepare(){
        if(!ready||busy||review||registration||confirmRequested||walletLabel.text.trim().length===0)return
        request("wallet_prepare",{label:walletLabel.text.trim()})
    }
    function confirm(){
        if(!reviewValid||busy||confirmRequested)return
        var pending=review
        confirmRequested=true
        registration=copyRow(review,{state:"UNRESOLVED"})
        var accepted=request("wallet_confirm",{review_id:pending.review_id})
        if(accepted===false){registration=null;confirmRequested=false}
        else if(accepted===null){review=null}
    }
    function checkStatus(profile){
        if(!ready||busy||!profile)return
        request("wallet_status",{profile:profile})
    }
    function continueWork(){
        if(!canContinue)return
        continueRequested=true
        var accepted=request("wallet_continue",{profile:registration.profile})
        if(accepted===false)continueRequested=false
    }
    function renew(){
        if(phase!=="EXPIRED"||!registrationCurrent||busy||review||!registration.profile)return
        renewalPrevious=copyRow(registration,null)
        renewalContext={profile:registration.profile,address:registration.address,genesis_hash:registration.genesis_hash}
        var accepted=request("wallet_renew_prepare",{profile:registration.profile})
        if(accepted===false){renewalPrevious=null;renewalContext=null}
    }
    function newWallet(){
        if(!registered||busy)return
        review=null;registration=null;confirmRequested=false;continueRequested=false
        reviewIsRenewal=false;renewalContext=null;renewalPrevious=null
        walletLabel.text="";message="";inactivePolicy=false
    }
    function statusText(){
        if(registered)return "Registrerad · verifierat konto i det aktuella nätverket."
        if(!registrationCurrent)return "Registreringen är inte verifierad mot den aktuella anslutningen. Anslut till rätt nätverk och kontrollera igen."
        if(phase==="WORK_PENDING")return "Det lokala engångsarbetet är inte färdigt. Det fortsätter bara när du väljer Fortsätt."
        if(phase==="EXPIRED")return "Utmaningen har gått ut. Ny uttrycklig granskning krävs; inget original återställs eller skickas igen automatiskt."
        if(phase==="UNRESOLVED")return "Registreringens utfall är inte verifierat. Kontrollera status; bekräfta inte samma begäran igen."
        return "Inväntar nätverkets verifiering av registreringen…"
    }
    Keys.onEscapePressed:close()
    Timer{interval:750;repeat:true;running:root.visible;onTriggered:root.refresh()}
    Timer{interval:1500;repeat:true;running:root.visible&&root.pendingRegistration&&root.registrationCurrent&&!root.busy
        onTriggered:root.checkStatus(root.registration.profile)}
    Connections{target:root.surfaceHost;ignoreUnknownSignals:true;function onNetworkPaymentUpdated(raw){root.apply(raw)}}
    Rectangle{anchors.fill:parent;anchors.margins:1;color:RuntimeTheme.GGTheme.panel;radius:3}
    LedgerBorder{anchors.fill:parent;color:RuntimeTheme.GGTheme.dim;radius:4;topGaps:[
        {start:title.x,end:title.x+title.width},{start:controls.x-3,end:controls.x+controls.width+3}]}
    MouseArea{anchors.fill:parent;acceptedButtons:Qt.LeftButton;onClicked:{}}
    GGText{id:title;x:12;y:-8;height:18;text:"WALLET · GG TESTNET";font.family:"monospace";font.pixelSize:12;font.bold:true;color:RuntimeTheme.GGTheme.bright}
    Row{id:controls;anchors.right:parent.right;anchors.rightMargin:9;y:-12;spacing:3
        GGText{text:"⋮⋮";width:26;height:26;color:RuntimeTheme.GGTheme.muted;font.family:"monospace";horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
            MouseArea{anchors.fill:parent;drag.target:root;drag.smoothed:false;drag.minimumX:0;drag.minimumY:12;drag.maximumX:root.parent?Math.max(0,root.parent.width-root.width):4096;drag.maximumY:root.parent?Math.max(12,root.parent.height-48):4096;cursorShape:pressed?Qt.ClosedHandCursor:Qt.OpenHandCursor}}
        CryptoButton{objectName:"protocolWalletClose";text:"×";width:26;height:26;padding:0;flat:true;onClicked:root.close()}
    }
    component Info:Label{font.family:"monospace";font.pixelSize:12;color:RuntimeTheme.GGTheme.text;textFormat:Text.PlainText;wrapMode:Text.WordWrap;Layout.fillWidth:true}
    ScrollView{id:scroll;anchors.fill:parent;anchors.margins:18;anchors.topMargin:28;clip:true;contentWidth:availableWidth;contentHeight:form.implicitHeight;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
        ColumnLayout{id:form;width:scroll.availableWidth;spacing:10
            Info{text:"Registrera en wallet genom den anslutna noden.";color:RuntimeTheme.GGTheme.muted}
            Info{visible:!root.ready;text:"Anslut och invänta verifierade nätverksbevis först.";color:RuntimeTheme.GGTheme.warning}
            ColumnLayout{visible:!root.review&&!root.registration&&!root.confirmRequested;Layout.fillWidth:true;spacing:8
                Info{text:"Namn"}
                CryptoField{id:walletLabel;objectName:"protocolWalletLabel";Layout.fillWidth:true;maximumLength:64;placeholderText:"Min wallet";enabled:!root.busy}
                Info{text:"Nätverkets aktiva regler kontrolleras innan en ny nyckel skapas på den här enheten.";color:RuntimeTheme.GGTheme.muted}
                CryptoButton{objectName:"protocolWalletPrepare";text:"Skapa wallet";primary:true;enabled:root.ready&&!root.busy&&walletLabel.text.trim().length>0;onClicked:root.prepare()}
            }
            ColumnLayout{visible:!!root.review&&!root.confirmRequested;Layout.fillWidth:true;spacing:8
                Info{text:root.reviewIsRenewal?"Granska förnyelsen för samma wallet":"Granska den nya walleten";font.bold:true}
                Info{objectName:"protocolWalletReviewAddress";text:root.review?String(root.review.address||""):"";wrapMode:Text.WrapAnywhere}
                Info{text:"0 tokenavgift · lokalt engångsarbete · ingen fortsatt mining.";color:RuntimeTheme.GGTheme.muted}
                Info{text:"Walleten är inte registrerad förrän nätverket har verifierat registreringen.";color:RuntimeTheme.GGTheme.muted}
                Info{visible:!root.reviewValid;text:"Granskningen är inte giltig för den aktuella anslutningen. Registreringen är spärrad.";color:RuntimeTheme.GGTheme.warning}
                RowLayout{
                    CryptoButton{objectName:"protocolWalletConfirm";text:"Godkänn";primary:true;enabled:root.reviewValid&&!root.busy&&!root.confirmRequested;onClicked:root.confirm()}
                    CryptoButton{objectName:"protocolWalletCancel";text:"Avbryt";enabled:!root.busy&&!root.confirmRequested;onClicked:root.request("wallet_cancel",{review_id:root.review.review_id})}
                }
            }
            ColumnLayout{visible:!!root.registration;Layout.fillWidth:true;spacing:8
                Info{objectName:"protocolWalletAddress";text:root.registration?String(root.registration.address||""):"";wrapMode:Text.WrapAnywhere}
                Info{objectName:"protocolWalletOutcome";text:root.statusText();color:root.registered?RuntimeTheme.GGTheme.positive:RuntimeTheme.GGTheme.muted}
                Info{visible:root.registered;text:"Certifierad höjd · "+String(root.registration?root.registration.certificate_height||"":"");color:RuntimeTheme.GGTheme.muted}
                RowLayout{
                    CryptoButton{objectName:"protocolWalletCheckStatus";text:"Kontrollera status";enabled:root.ready&&!root.busy;onClicked:root.checkStatus(root.registration.profile)}
                    CryptoButton{objectName:"protocolWalletContinue";visible:root.phase==="WORK_PENDING";text:"Fortsätt engångsarbetet";enabled:root.canContinue;onClicked:root.continueWork()}
                    CryptoButton{objectName:"protocolWalletRenew";visible:root.phase==="EXPIRED";text:"Granska förnyelse";enabled:root.registrationCurrent&&!root.busy&&!root.review;onClicked:root.renew()}
                }
                CryptoButton{objectName:"protocolWalletNew";text:"Skapa ytterligare wallet";visible:root.registered;enabled:!root.busy;onClicked:root.newWallet()}
            }
            BusyIndicator{running:root.busy||root.pendingRegistration&&root.registrationCurrent;visible:running;Layout.preferredWidth:28;Layout.preferredHeight:28}
            Info{visible:root.message.length>0;text:root.message;color:RuntimeTheme.GGTheme.warning}
            Info{visible:root.accounts.length>0;text:"Walletregistrering / status";font.bold:true}
            ComboBox{id:walletChoice;objectName:"protocolWalletExisting";Layout.fillWidth:true;visible:root.accounts.length>0;model:root.accounts;textRole:"display_name";enabled:!root.busy&&!root.review}
            Info{visible:root.accounts.length>0;text:root.walletAddress(root.selectedWallet);wrapMode:Text.WrapAnywhere;color:RuntimeTheme.GGTheme.muted}
            CryptoButton{objectName:"protocolWalletExistingStatus";visible:root.accounts.length>0;text:"Kontrollera vald wallet";enabled:root.ready&&!root.busy&&!root.review;onClicked:root.checkStatus(root.selectedWallet.profile)}
            CryptoButton{objectName:"protocolWalletSavedList";text:"Visa sparade wallets";visible:!root.review
                enabled:root.ready&&!root.busy&&!root.pendingRegistration;onClicked:root.request("wallet_saved",{})}
            ComboBox{id:savedChoice;objectName:"protocolWalletSavedChoice";Layout.fillWidth:true;visible:root.savedWallets.length>0&&!root.review
                model:root.savedWallets;textRole:"display_name";enabled:!root.busy}
            CryptoButton{objectName:"protocolWalletOpenSaved";text:"Öppna vald wallet";visible:savedChoice.visible
                enabled:root.ready&&!root.busy&&!root.pendingRegistration&&!!root.selectedSavedWallet.profile
                onClicked:root.request("wallet_open_saved",{profile:root.selectedSavedWallet.profile,address:root.selectedSavedWallet.address,
                    genesis_hash:root.nodeState.genesis_hash})}
        }
    }
}
