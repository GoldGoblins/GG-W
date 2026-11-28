import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "." as RuntimeTheme

// Presentation only: every action uses the same commands as the CLI menu.
Item {
    id:root
    objectName:"protocolConnectionPopup"
    visible:false; focus:visible; z:9999
    property var surfaceHost:null
    property var payload:({})
    property bool settingsOpen:false
    property var liveResourceDraft:({})
    property var liveResourcePending:({})
    property string liveResourceMessage:""
    property bool liveResourceError:false
    property bool deviceMeasurementRejected:false
    property bool poolOperatorOpen:false
    property bool producerRegistrationOpen:false
    property bool governanceOpen:false
    property bool workOpen:false
    property var workReview:({})
    property int workRevision:-1
    property string workMessage:""
    property bool joinOpen:false
    property var joinReview:({})
    property int joinRevision:-1
    property string joinMessage:""
    property string clientCardPath:""
    property bool hostOpen:false
    property var hostReview:({})
    property var hostClients:[]
    property bool hostCanResume:false
    property int hostRevision:-1
    property string hostMessage:""
    property string hostBootstrapPath:""
    property string hostEndpointPath:""
    property string testnetMessage:""
    property var testnetSnapshot:({})
    readonly property var storageMaintenance:testnetSnapshot.storage_maintenance||({})
    readonly property var testnetOperation:testnetSnapshot.ui_operation||({})
    readonly property bool testnetBusy:testnetOperation.state==="running"
    readonly property bool testnetApprovalPending:testnetSnapshot.approval_pending===true&&testnetSnapshot.helper_alive!==true
    property int testnetStorageChoice:-1
    readonly property real lastMeasuredTestnetBytes:Number(testnetSnapshot.storage_bytes||0)
    readonly property int suggestedTestnetStorageIndex:lastMeasuredTestnetBytes>=1073741824?2:lastMeasuredTestnetBytes>=536870912?1:0
    readonly property real testnetMaxBytes:testnetStorage.currentIndex===2?2147483648:testnetStorage.currentIndex===1?1073741824:536870912
    property bool miningOpen:false
    property var miningReview:({})
    property int miningRevision:-1
    property string miningMessage:""
    property string relayMiningDocument:""
    signal advancedRequested()
    signal paymentsRequested()
    readonly property var choices:(payload.choices||({})).connections||[]
    readonly property var selected:choices[networkChoice.currentIndex]||({})
    readonly property var nodeState:payload.snapshot||({})
    readonly property var testnetControl:typeof testnetSnapshot.existing_topology==="boolean"?
        ({prepared:testnetSnapshot.existing_topology,helper_alive:testnetSnapshot.helper_alive===true,state:testnetSnapshot.state||"",
          genesis_hash:testnetSnapshot.genesis_hash||""}):
        nodeState.local_testnet_control||({})
    readonly property var network:nodeState.protocol_network||({})
    readonly property var gpuWork:network.gpu_work||({})
    readonly property bool gpuMeasured:gpuWork.basis==="OWNED_OPENCL_QUEUE_EVENTS"&&
        typeof gpuWork.queue_kernel_percent==="number"&&gpuWork.queue_kernel_percent>=0&&gpuWork.queue_kernel_percent<=100
    readonly property var deviceMeasurement:payload.device_measurement||({})
    readonly property bool measuringDevice:operation.name==="protocol.device_measure"&&busy
    readonly property var liveResources:active?(network.resources||({})).work_budget||({}):payload.device_work_budget||({})
    readonly property bool liveResourcesAvailable:!recovering&&
        typeof liveResources.epoch==="string"&&liveResources.epoch.length>0&&
        Number.isSafeInteger(liveResources.revision)&&liveResources.revision>=0&&
        !!liveResources.budget&&!!liveResources.supported
    readonly property real liveMemoryCapacityMiB:typeof liveResources.memory_capacity_mib==="number"&&
        isFinite(liveResources.memory_capacity_mib)&&liveResources.memory_capacity_mib>0?liveResources.memory_capacity_mib:0
    readonly property bool managedTestnet:network.managed_local_testnet===true
    readonly property var operation:payload.ui_operation||({})
    readonly property var reconnection:network.reconnection||({})
    readonly property bool recovering:["WAITING","RETIRING","CONNECTING","VERIFYING"].indexOf(String(reconnection.state||""))>=0
    readonly property var rememberedConnection:network.connection||({})
    readonly property string rememberedRole:String(rememberedConnection.role||network.node_role||"")
    readonly property bool canReconnect:!!rememberedConnection.connection_id&&(rememberedRole==="LIGHT"||rememberedRole==="REPLICA")&&network.node_role!=="VALIDATOR"
    readonly property bool busy:operation.state==="running"
    readonly property bool connected:!recovering&&!(busy&&operation.name==="protocol.reconnect")&&nodeState.node_ready===true&&(nodeState.connection_state||(nodeState.lan||({})).connection_state)==="CONNECTED"
    readonly property bool active:network.active===true
    readonly property bool ownFullNode:ownMiningNode&&connected
    readonly property bool ownValidator:active&&network.node_role==="VALIDATOR"
    readonly property bool ownHostNode:active&&(network.node_role==="VALIDATOR"||network.node_role==="REPLICA")
    readonly property bool ownMiningNode:!managedTestnet&&active&&(network.node_role==="VALIDATOR"||network.node_role==="REPLICA")
    readonly property bool ownPoolNode:active&&network.node_role==="LIGHT"
    readonly property bool gpuCapConfigurable:!active||ownMiningNode
    readonly property var poolWorker:network.pool_worker||({})
    readonly property var poolWallets:poolWalletChoices()
    readonly property var miningRelay:network.proof_relay||({})
    readonly property var relayMiningChoices:relayDocumentChoices()
    readonly property bool relayMiningSelected:relayMiningDocument!==""
    readonly property bool relayMiningReady:relayMiningSelected&&relayMiningChoices.some(function(row){return row.document===relayMiningDocument})
    readonly property bool workBusy:busy&&String(operation.name||"").indexOf("protocol.work_renew_")===0
    readonly property string error:String(operation.error||payload.error||((network.operator_start||({})).state==="FAILED"?(network.operator_start||({})).last_error:"")||"")
    readonly property real topInset:12
    readonly property real edgeMargin:parent?Math.min(24,parent.height/8):24
    readonly property real bottomY:parent?Math.max(edgeMargin,parent.height-height-edgeMargin):edgeMargin
    width:Math.min(560,parent?Math.max(280,parent.width-32):560)
    height:Math.min(form.implicitHeight+60+topInset,680,parent?Math.max(0,parent.height-2*edgeMargin):680)
    x:parent?Math.max(0,(parent.width-width)/2):0
    y:parent?Math.max(edgeMargin,(parent.height-height)/2):edgeMargin
    function keepInView(){
        if(y<edgeMargin||y>bottomY)y=Math.max(edgeMargin,Math.min(y,bottomY))
    }
    onBottomYChanged:Qt.callLater(keepInView)
    function open(){visible=true;forceActiveFocus();refresh()}
    function closeOperatorPanes(){
        poolOperatorPane.clearReview();producerRegistrationPane.cancel();governancePane.cancel()
        poolOperatorOpen=false;producerRegistrationOpen=false;governanceOpen=false
    }
    function close(){closeOperatorPanes();if(miningReview.review_id&&!busy)cancelMining();if(workReview.review_id&&!busy)cancelWork();if(joinReview.review_id&&!busy)cancelJoin();if(hostReview.review_id&&!busy)cancelHost();miningReview=({});workReview=({});joinReview=({});hostReview=({});miningOpen=false;workOpen=false;joinOpen=false;hostOpen=false;clearLiveResourceEdit();visible=false}
    function targetKey(){return JSON.stringify([nodeState.genesis_hash||"",network.connection_generation||0,network.source_profile||"",network.native_profile||"",network.node_role||"",active])}
    function revealReviewPanel(panel){
        if(!visible||!panel.visible||panel.height<=0||!scroll.contentItem)return
        var top=panel.mapToItem(form,0,0).y
        var bottom=top+panel.height
        var current=scroll.contentItem.contentY
        if(top>=current&&bottom<=current+scroll.availableHeight)return
        var target=top<current?top:Math.min(top,bottom-scroll.availableHeight+form.spacing)
        scroll.contentItem.contentY=Math.max(0,Math.min(target,scroll.contentHeight-scroll.availableHeight))
    }
    function apply(raw){
        var previous=String(selected.id||"")
        var oldTarget=targetKey()
        var oldLiveEpoch=liveResources.epoch
        try{var value=JSON.parse(raw);if(value&&typeof value==="object")payload=value}catch(_){}
        for(var i=0;i<choices.length;i++)if(choices[i].id===previous){networkChoice.currentIndex=i;break}
        var changedTarget=oldTarget!==targetKey()
        if(changedTarget){closeOperatorPanes();workReview=({});workMessage="";workOpen=false;joinReview=({});joinMessage="";clientCardPath="";joinOpen=false;hostReview=({});hostClients=[];hostCanResume=false;hostMessage="";hostBootstrapPath="";hostEndpointPath="";hostOpen=false;hostQueue.currentIndex=0;miningReview=({});miningOpen=false;miningMessage="";relayMiningDocument=""}
        if(changedTarget||oldLiveEpoch!==liveResources.epoch)clearLiveResourceEdit()
        else settleLiveResourceEdit()
        var revision=Number(payload.work_result_revision||0)
        if(revision!==workRevision){
            workRevision=revision
            var result=payload.work_result||({})
            if(!changedTarget&&result.state==="WORK_RENEWAL_REVIEW"&&result.review_id&&ownMiningNode&&result.original_core_unchanged===true&&result.payment_signatures_unchanged===true&&result.fee_authorizations_unchanged===true&&result.new_payment_signatures===false&&result.maximum_additional_broadcasts===1&&result.automatic_retry===false){
                workReview=result;workMessage=""
                Qt.callLater(revealReviewPanel,workReviewPanel)
            }else{workReview=({});workMessage=workResultText(result)}
        }
        var joinedRevision=Number(payload.join_result_revision||0)
        if(joinedRevision!==joinRevision){
            joinRevision=joinedRevision
            var joined=payload.join_result||({})
            if(!changedTarget&&joined.state==="JOIN_REVIEW"&&joined.review_id&&joined.label&&joined.environment==="TESTNET"&&joined.role==="LIGHT"&&typeof joined.validator_count==="number"&&joined.validator_count>0&&joined.wallet_created===false&&joined.node_started===false&&joined.host_acceptance_required===true){
                joinReview=joined;joinMessage=""
            }else{
                joinReview=({})
                if(!active&&nodeState.node_ready!==true&&joined.state==="PREPARED"&&joined.role==="LIGHT"&&joined.node_started===false&&joined.wallet_created===false&&joined.private_keys_exported===false&&joined.host_acceptance_required===true&&typeof joined.client_card_path==="string"&&joined.client_card_path){
                    joinOpen=true;clientCardPath=joined.client_card_path;joinMessage="Enheten är förberedd. Nätverkets värd måste godkänna det offentliga klientkortet. Välj sedan Anslut som Light; ingen anslutning startas automatiskt."
                }else if(joined.error)joinMessage=errorText(String(joined.error))
                else if(joined.state==="CANCELLED")joinMessage="Förberedelsen avbröts. Ingen nod startades."
            }
        }
        var pairedRevision=Number(payload.host_result_revision||0)
        if(pairedRevision!==hostRevision){
            hostRevision=pairedRevision
            var paired=payload.host_result||({})
            if(Array.isArray(paired.clients)){
                hostClients=paired.clients
                hostCanResume=paired.resume_available===true
                if(!hostIp.text.trim()&&paired.server_host)hostIp.text=String(paired.server_host)
                if(!hostPort.text.trim()&&paired.server_port)hostPort.text=String(paired.server_port)
            }else if(!changedTarget&&paired.state==="HOST_PAIR_REVIEW"&&paired.review_id&&paired.label&&(paired.role==="LIGHT"||paired.mode==="REMOVE"&&paired.role==="EXISTING")&&(paired.mode==="ADD"||paired.mode==="REMOVE")&&paired.no_consensus_authority===true){
                hostReview=paired;hostMessage=""
            }else if(paired.state==="HOST_RELAY_RESUMED"&&paired.relay_ready===true){
                hostCanResume=false;hostMessage="Reläet är öppet för de redan parade enheterna."
            }else if(paired.error){hostReview=({});hostMessage=errorText(String(paired.error))}
            else if(paired.state==="INVITATION_EXPORTED"&&paired.listener_started===false&&paired.bootstrap_path&&paired.endpoint_path){
                hostBootstrapPath=String(paired.bootstrap_path);hostEndpointPath=String(paired.endpoint_path)
                hostMessage="Ingen anslutning startades. Ge de två offentliga filerna till den nya enheten. Para därefter dess offentliga klientkort."
                if(paired.local_route_only===true)hostMessage+=" Adressen gäller bara den här datorn. En annan enhet behöver en adress som kan nås därifrån."
            }else if((paired.state==="PAIRED"||paired.state==="REMOVED"||paired.state==="PAIRING_RELAY_UNAVAILABLE")&&paired.no_consensus_authority===true){
                hostCanResume=false
                hostReview=({});hostBootstrapPath=String(paired.bootstrap_path||"");hostEndpointPath=String(paired.endpoint_path||"")
                hostMessage=paired.state==="PAIRED"&&paired.relay_ready===true?"Enheten är parad och kan ansluta som Light. Ingen konsensusbehörighet har tilldelats.":paired.state==="REMOVED"?"Enhetens parning har tagits bort.":"Ändringen är sparad, men bevisreläet är inte tillgängligt. Anslutningen är inte klar."
            }else if(paired.state==="CANCELLED"){hostReview=({});hostMessage="Granskningen avbröts."}
        }
        var minedRevision=Number(payload.mining_result_revision||0)
        if(minedRevision!==miningRevision){
            miningRevision=minedRevision
            var mined=payload.mining_result||({})
            if(!changedTarget&&(mined.state==="MINING_REVIEW"||mined.state==="POOL_WORK_REVIEW")&&mined.review_id){
                miningReview=mined;miningMessage=""
                Qt.callLater(revealReviewPanel,mined.state==="MINING_REVIEW"?miningConfirmation:poolConfirmation)
            }
            else{miningReview=({});miningMessage=mined.error?errorText(String(mined.error)):mined.state==="POOL_WORK_START_REQUESTED"?"Poolstart begärd. Faktisk arbetsstatus visas nedan.":mined.state==="MINING_START_REQUESTED"?"Miningstart begärd. Faktisk arbetsstatus visas nedan.":mined.state==="MINING_STOP_REQUESTED"||mined.state==="POOL_WORK_STOP_REQUESTED"?"Stopp begärt. Faktisk arbetsstatus visar när arbetet har avslutats.":mined.state==="CANCELLED"?"Startgranskningen avbröts.":""}
        }
    }
    function applyTestnetStatus(raw){
        try{
            var value=JSON.parse(raw)
            if(!value||typeof value!=="object")return
            testnetSnapshot=value
            var state=String(value.state||"")
            var operation=value.ui_operation||({})
            testnetMessage=operation.state==="running"?"Testnätsåtgärden utförs…":
                value.approval_pending===true&&value.helper_alive!==true?(value.requested_action==="storage_apply"?"Komprimeringen väntar på godkännande i chatten.":"Starten väntar på godkännande i chatten."):
                operation.error?errorText(String(operation.error)):
                value.last_error?errorText(String(value.last_error)):
                state==="ERROR"?"Testnätet kunde inte startas. Kontrollera statusen.":
                value.helper_alive===true&&state!=="STOPPED"?(state==="STARTING"||state==="PREPARING"?"Testnätet startar…":"Testnätet körs."):
                state==="STOPPED"?"Testnätet är stoppat.":""
        }catch(_){}
    }
    function refresh(){
        if(surfaceHost&&surfaceHost.networkConnectionStatus)apply(surfaceHost.networkConnectionStatus())
        if(surfaceHost&&surfaceHost.localTestnetStatus)applyTestnetStatus(surfaceHost.localTestnetStatus())
    }
    function testnetAction(action){
        if(!surfaceHost||!surfaceHost.localTestnetRequest)return
        try{
            var raw=action==="start"?surfaceHost.localTestnetRequest(action,JSON.stringify({seconds:900,max_bytes:testnetMaxBytes})):surfaceHost.localTestnetRequest(action)
            var result=JSON.parse(raw)
            if(result&&result.state==="ERROR"&&result.last_error){
                testnetMessage=errorText(String(result.last_error))
                return
            }
            applyTestnetStatus(raw)
        }catch(_){testnetMessage="Begäran kunde inte bekräftas. Kontrollera nätverkets status.";return}
        refresh()
    }
    function request(action,args){
        if(surfaceHost&&surfaceHost.networkConnectionRequest){
            var raw=surfaceHost.networkConnectionRequest(action,JSON.stringify(args));apply(raw)
            try{return JSON.parse(raw).request_accepted!==false}catch(_){return false}
        }
        return false
    }
    function reconnect(){
        if(!canReconnect||busy||recovering)return
        request("reconnect",{connection:rememberedConnection.connection_id,role:rememberedRole,expected_generation:network.connection_generation||0})
    }
    function reconnectionText(){
        var phase=String(reconnection.state||"")
        var labels={WAITING:"väntar",RETIRING:"stänger föregående anslutning",CONNECTING:"ansluter",VERIFYING:"verifierar nätverksbevis",RESTORED:"återställd",FAILED:"misslyckades",CANCELLED:"avbruten",IDLE:"ingen återanslutning pågår"}
        var description=phase==="RESTORED"&&!connected?"inväntar verifierade nätverksbevis":labels[phase]||"inväntar verifiering"
        return (reconnection.automatic===true?"Automatisk återanslutning":"Återanslutning")+" · försök "+String(reconnection.attempt||0)+" av "+String(reconnection.max_attempts===undefined?3:reconnection.max_attempts)+" · "+description
    }
    function reviewWork(){
        if(!ownFullNode||busy)return
        workReview=({});workMessage="Hämtar en granskning av det bevarade producentoriginalet…"
        request("work_review",{producer_slot:producerChoice.currentIndex,expected_generation:network.connection_generation||0})
    }
    function confirmWork(){
        if(!ownFullNode||busy||!workReview.review_id)return
        var identifier=workReview.review_id
        workReview=({});workMessage="Beräknar ett nytt arbetsbevis. Högst ett ytterligare sändningsförsök är godkänt…"
        request("work_confirm",{review_id:identifier,attempts:65536,compute:miningCompute.currentValue||"CPU",expected_generation:network.connection_generation||0})
    }
    function authorizeWorkQueue(){
        if(!ownFullNode||busy||!workReview.review_id||workReview.queue_recovery_available!==true)return
        var identifier=workReview.review_id
        workReview=({});workMessage="Sparar återhämtningen för samma betalningsoriginal…"
        request("work_confirm",{review_id:identifier,authorize_queue:true,expected_generation:network.connection_generation||0})
    }
    function cancelWork(){
        var identifier=workReview.review_id
        workReview=({});workMessage="Granskningen avbröts. Inget nytt sändningsförsök gjordes."
        if(identifier)request("work_cancel",{review_id:identifier,expected_generation:network.connection_generation||0})
    }
    function workResultText(value){
        if(value.error)return errorText(String(value.error))
        if(value.state==="WORK_RENEWAL_QUEUE_AUTHORIZED")return "Återhämtningen är sparad. Den används nästa gång du startar ett tidsbegränsat jobb för betalningskön."
        if(value.state==="MEMPOOL_ACCEPTED"||value.state==="BROADCAST_PREVIOUSLY_SEEN")return "Inväntar certifiering. Ett köbesked verifierar inte att betalningen är utförd."
        if(value.state==="BROADCAST_OUTCOME_UNKNOWN")return "Sändningsförsöket är registrerat. Utfallet är ännu okänt. Kontrollera betalningens kvitto."
        if(value.state==="MEMPOOL_REJECTED")return "Noden avvisade sändningsförsöket. Kontrollera utfallet; inget återförsök sker automatiskt."
        if(value.state==="WORK_ATTEMPTS_FINISHED")return "Engångsarbetet nådde sin gräns. Inget nytt sändningsförsök gjordes. Ny uttrycklig granskning krävs."
        if(value.state==="CANCELLED")return "Granskningen avbröts. Inget nytt sändningsförsök gjordes."
        return ""
    }
    function reviewJoin(){
        if(busy||active)return
        joinReview=({});clientCardPath="";joinMessage="Granskar det offentliga nätverksunderlaget…"
        request("join_review",{bootstrap_path:joinBootstrap.text.trim(),endpoint_path:joinEndpoint.text.trim(),label:joinLabel.text.trim()||"DAGoblin TESTNET",expected_generation:network.connection_generation||0})
    }
    function confirmJoin(){
        if(busy||active||!joinReview.review_id)return
        var identifier=joinReview.review_id
        joinReview=({});joinMessage="Förbereder enheten och det offentliga klientkortet…"
        request("join_confirm",{review_id:identifier,expected_generation:network.connection_generation||0})
    }
    function cancelJoin(){
        var identifier=joinReview.review_id
        joinReview=({})
        if(identifier){joinMessage="Förberedelsen avbröts. Ingen nod startades.";request("join_cancel",{review_id:identifier,expected_generation:network.connection_generation||0})}
    }
    function hostOptions(){
        var args={expected_generation:network.connection_generation||0}
        if(hostPort.text.trim())args.port=Number(hostPort.text.trim())
        if(hostIp.text.trim())args.host=hostIp.text.trim()
        if(hostBootstrap.text.trim())args.bootstrap_path=hostBootstrap.text.trim()
        return args
    }
    function loadHost(){if(ownHostNode&&!busy)request("host_list",{expected_generation:network.connection_generation||0})}
    function resumeHost(){
        if(!ownHostNode||busy||!hostCanResume||hostReview.review_id)return
        hostMessage="Öppnar det sparade reläet…"
        request("host_resume",{expected_generation:network.connection_generation||0})
    }
    function exportHost(){
        if(!ownHostNode||busy||hostReview.review_id)return
        hostMessage="Skapar två offentliga anslutningsfiler…";request("host_invite",hostOptions())
    }
    function reviewHost(){
        if(!ownHostNode||busy||!hostClientCard.text.trim())return
        var args=hostOptions();args.client_card_path=hostClientCard.text.trim()
        if(hostProofOnly.checked)args.proof_only=true
        else if(hostQueue.visible&&hostQueue.currentIndex>0)args.payment_queue_slot=hostQueue.currentIndex-1
        hostReview=({});hostMessage="Granskar den signerade offentliga klientfilen…";request("host_review",args)
    }
    function removeHost(){
        var client=hostClients[hostClientChoice.currentIndex]
        if(!ownHostNode||busy||!client||!client.id)return
        hostReview=({});hostMessage="Granskar borttagningen…"
        request("host_remove_review",{client_id:client.id,expected_generation:network.connection_generation||0})
    }
    function confirmHost(){
        if(!ownHostNode||busy||!hostReview.review_id)return
        var identifier=hostReview.review_id
        hostReview=({});hostMessage="Sparar den uttryckligen godkända ändringen…"
        request("host_confirm",{review_id:identifier,expected_generation:network.connection_generation||0})
    }
    function cancelHost(){
        var identifier=hostReview.review_id;hostReview=({})
        if(identifier){hostMessage="Granskningen avbröts.";request("host_cancel",{review_id:identifier,expected_generation:network.connection_generation||0})}
    }
    function permissionText(value){return value===true?"tillåtet":value===false?"inte tillåtet":"inte angivet i granskningen"}
    function relayDocumentChoices(){
        var rows=[{document:"",label:"Producent / wallet"}]
        if(miningRelay.active!==true||miningRelay.accounts_enabled!==true||!miningRelay.producer_key)return rows
        var assigned=(network.account_drains||[]).find(function(row){return row.producer_key===miningRelay.producer_key})
        var documents=(network.receiver_inbox||({})).documents||[]
        for(var i=0;i<documents.length;i++){
            var row=documents[i]
            if(row.producer_key!==miningRelay.producer_key||row.receiver_paused_nonce!==null||
                    (row.state!=="DURABLE_ORIGINALS"&&row.state!=="WAITING_FOR_EARLIER_NONCE")||
                    (assigned&&row.profile!==assigned.profile)||!/^[0-9a-f]{64}$/.test(row.document_hash))continue
            var address=String(row.sender||"")
            rows.push({document:row.document_hash,label:"Relä · 0x"+address.slice(0,8)+"…"+address.slice(-4)+" · nonce "+String(row.next_signing_nonce||"")})
        }
        return rows
    }
    function reviewMining(){
        if(!ownFullNode||busy||recovering||(relayMiningSelected&&!relayMiningReady))return
        miningReview=({});miningMessage="Granskar miningstarten…"
        var args={producer_slot:relayMiningSelected?miningRelay.producer_slot:miningProducer.currentIndex,compute:miningCompute.currentValue,
            duration_seconds:Number(miningDuration.text.trim()||"60"),produce_empty:!relayMiningSelected&&miningProduceEmpty.checked,
            expected_generation:network.connection_generation||0}
        if(relayMiningSelected)args.relay_document_hash=relayMiningDocument
        else{
            if(!args.produce_empty&&miningWallet.currentValue)args.account_profile=miningWallet.currentValue
            if(miningIncludeRelay.visible&&miningIncludeRelay.checked)args.include_relay=true
        }
        var startText=miningStartTime.visible?miningStartTime.text.trim():""
        if(startText){
            if(!/^([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]$/.test(startText)){
                miningMessage="Ange starttiden som TT:MM:SS."
                return
            }
            var now=Date.now(), clock=startText.split(":"), start=new Date(now)
            start.setHours(Number(clock[0]),Number(clock[1]),Number(clock[2]),0)
            if(start.getTime()<=now)start.setDate(start.getDate()+1)
            if(start.getTime()-now>600000){
                miningMessage="Välj en starttid inom de närmaste tio minuterna."
                return
            }
            args.start_at_unix_ms=start.getTime()
        }
        request("mine_review",args)
    }
    function confirmMining(){
        if(!ownFullNode||busy||recovering||!miningReview.review_id||(miningReview.relay_only===true&&!relayMiningReady))return
        var identifier=miningReview.review_id
        miningMessage="Begär miningstart…"
        var accepted=request("mine_confirm",{review_id:identifier,expected_generation:network.connection_generation||0})
        if(miningReview.review_id!==identifier)return
        if(accepted)miningReview=({})
        else miningMessage="Starten har inte bekräftats. Kontrollera arbetsstatus."
    }
    function cancelMining(){
        var identifier=miningReview.review_id;var pooling=miningReview.state==="POOL_WORK_REVIEW";miningReview=({})
        if(identifier)request(pooling?"pool_cancel":"mine_cancel",{review_id:identifier,expected_generation:network.connection_generation||0})
    }
    function stopMining(){
        if(!(ownMiningNode||ownPoolNode)||busy)return
        miningReview=({});miningMessage="Begär stopp av mining…"
        request(ownPoolNode?"pool_stop":"mine_stop",{expected_generation:network.connection_generation||0})
    }
    function poolWalletChoices(){
        var rows=nodeState.own_financial_accounts||[];var result=[]
        for(var i=0;i<rows.length;i++){
            var row=rows[i]
            if(row.profile&&row.local===true&&row.exists===true&&row.state==="BOUND"&&typeof row.certificate_height==="number"&&row.certificate_height>0&&row.verification_scope==="SDK_CERTIFIED_ACCOUNT_MEMBERSHIP_OR_ABSENCE_NOT_FULL_HISTORY_REPLAY")
                result.push({profile:row.profile,label:String(row.label||"Wallet")+" · "+String(row.display_address||row.address||"")})
        }
        return result
    }
    function reviewPool(){
        var wallet=poolWallets[poolWalletChoice.currentIndex]
        if(!ownPoolNode||!connected||recovering||busy||!wallet)return
        miningReview=({});miningMessage="Hämtar verifierade signerade poolvillkor…"
        request("pool_review",{account_profile:wallet.profile,duration_seconds:Number(miningDuration.text.trim()||"60"),expected_generation:network.connection_generation||0})
    }
    function confirmPool(){
        if(!ownPoolNode||!connected||recovering||busy||miningReview.state!=="POOL_WORK_REVIEW"||!miningReview.review_id)return
        var identifier=miningReview.review_id
        miningMessage="Begär poolstart…"
        var accepted=request("pool_confirm",{review_id:identifier,expected_generation:network.connection_generation||0})
        if(miningReview.review_id!==identifier)return
        if(accepted)miningReview=({})
        else miningMessage="Starten har inte bekräftats. Kontrollera arbetsstatus."
    }
    function miningWaitText(code){
        var labels={WAITING_FOR_SCHEDULED_START:"Inväntar den gemensamma starttiden.",
            WAIT_FOR_CERTIFIED_WORK_WINDOW:"Inväntar ett certifierat arbetsfönster.",
            WAITING_FOR_CREATOR_SELECTION:"Inväntar certifiering av befintligt producentoriginal.",
            WAITING_FOR_EXISTING_CREATOR_CORES:"Inväntar producentens redan sparade block.",
            WORK_CONTEXT_CHANGED_REVIEW_REQUIRED:"Arbetsbeviset har gått ut. Uttrycklig granskning krävs.",
            REVIEW_REQUIRED:"Producentens väntande original behöver granskas.",
            REJECTED_REQUIRES_REVIEW:"Arbetet avvisades och behöver granskas.",
            APPROVED_ACCOUNT_QUEUE_COMPLETE:"Kön har nått den godkända gränsen. Se kvitton för utfallet.",
            WAITING_FOR_PROTOCOL_OPERATION:"Betalningskön inväntar en tidigare walletoperation.",
            PAUSED_SELECTED_REJECTION:"En betalning avvisades. Kön väntar på granskning.",
            WORK_EXCEEDS_RESOURCE_BUDGET:"Resursbudgeten rymmer för närvarande inget betalningsblock."}
        return labels[code]||"Arbetet väntar på kärnans nästa steg."
    }
    function miningWaitSummary(networkState){
        var states=networkState.worker_producer_states||{}
        var rows=[]
        for(var slot=0;slot<2;slot++){
            var state=(states[String(slot)]||{}).state
            if(state)rows.push("Producent "+(slot+1)+" · "+miningWaitText(state))
        }
        if(rows.length)return rows.join("\n")
        return networkState.worker_wait?miningWaitText(networkState.worker_wait):""
    }
    function measureDevice(){
        if(busy)return
        try{deviceMeasurementRejected=!request("measure_device",{})}
        catch(_){deviceMeasurementRejected=true}
    }
    function deviceMeasurementValue(value,divisor,unit,decimals){
        return typeof value==="number"&&isFinite(value)&&value>=0?
            (value/divisor).toLocaleString(Qt.locale("sv_SE"),"f",decimals)+unit:"Ej uppmätt"
    }
    function clearLiveResourceEdit(){
        liveResourceDraft=({})
        liveResourcePending=({})
        liveResourceMessage=""
        liveResourceError=false
    }
    function resourcePercent(value){
        return typeof value==="number"&&isFinite(value)?String(value).replace(".",","):""
    }
    function liveResourcePercent(name,value){
        var entered=value.trim()
        var memory=/^([0-9]+(?:[.,][0-9]+)?)\s*MiB$/i.exec(entered)
        if(memory&&name==="ram"&&liveMemoryCapacityMiB>0)
            return Number(memory[1].replace(",","."))/liveMemoryCapacityMiB*100
        var percent=/^([0-9]{1,3}(?:[.,][0-9]+)?)\s*%?$/.exec(entered)
        return percent?Number(percent[1].replace(",",".")):NaN
    }
    function liveResourceTarget(){
        return {target:targetKey(),epoch:liveResources.epoch,revision:liveResources.revision,
            generation:network.connection_generation||0}
    }
    function canEditLiveResource(name){
        return liveResourcesAvailable&&!busy&&!liveResourcePending.name&&
            (name==="gpu"?gpuCapConfigurable:liveResources.supported[name]===true)
    }
    function editLiveResource(name,value,start){
        if(!canEditLiveResource(name))return
        var context=start||liveResourceTarget()
        if(context.target!==targetKey()||context.epoch!==liveResources.epoch)return
        liveResourceDraft={name:name,value:value,target:context.target,epoch:context.epoch,
            revision:context.revision,generation:context.generation}
        liveResourceMessage=""
        liveResourceError=false
    }
    function failLiveResourceEdit(message){
        liveResourcePending=({})
        liveResourceMessage=message
        liveResourceError=true
    }
    function submitLiveResource(name){
        if(!canEditLiveResource(name))return
        var draft=liveResourceDraft
        if(draft.name!==name)return
        var memory=/^([0-9]+(?:[.,][0-9]+)?)\s*MiB$/i.exec(draft.value.trim())
        if(name==="ram"&&memory){
            var amount=Number(memory[1].replace(",","."))
            if(!isFinite(amount)||amount<1||amount>1048576){
                failLiveResourceEdit("Ange ett giltigt belopp i MiB.")
                return
            }
            if(amount===liveResources.ram_mib){liveResourceDraft=({});return}
            requestLiveResourceEdit(draft,"ram_mib",amount,{ram_mib:amount})
            return
        }
        var percent=liveResourcePercent(name,draft.value)
        if(!isFinite(percent)||percent<1||percent>100){
            failLiveResourceEdit(name==="ram"&&liveMemoryCapacityMiB>0?
                "Ange 1–100 % eller ett belopp i MiB inom samma intervall.":"Ange en procentsats mellan 1 och 100.")
            return
        }
        if(percent===liveResources.budget[name]&&(name!=="ram"||liveResources.ram_mib==null)){
            liveResourceDraft=({})
            return
        }
        var budget={}
        budget[name]=percent
        requestLiveResourceEdit(draft,name,percent,{budget:budget})
    }
    function setLiveResourceAutomatic(){
        if(!liveResourcesAvailable||busy||liveResourcePending.name||typeof liveResources.automatic!=="boolean")return
        var automatic=!liveResources.automatic
        requestLiveResourceEdit(liveResourceTarget(),"automatic",automatic,{automatic:automatic})
    }
    function requestLiveResourceEdit(context,name,value,args){
        if(context.target!==targetKey()||context.epoch!==liveResources.epoch||context.revision!==liveResources.revision){
            failLiveResourceEdit("Nodens resursgränser har ändrats. Redigera värdet igen.")
            return
        }
        args.expected_revision=context.revision
        args.expected_epoch=context.epoch
        args.expected_generation=context.generation
        liveResourcePending={name:name,value:value,revision:context.revision}
        liveResourceMessage="Inväntar nodens bekräftelse…"
        liveResourceError=false
        try{
            if(request("live_resources",args))return
        }catch(_){}
        if(liveResourcePending.name)failLiveResourceEdit("Ändringen kunde inte begäras. Försök igen när noden är tillgänglig.")
    }
    function settleLiveResourceEdit(){
        var pending=liveResourcePending
        if(!pending.name||operation.name!=="protocol.node_resources")return
        if(operation.state==="error"){
            failLiveResourceEdit(pending.name==="automatic"?"Noden kunde inte ändra arbetsläget. Kontrollera nodens status.":
                "Noden kunde inte ändra gränsen. Kontrollera värdet och nodens status.")
        }else if(operation.state==="done"){
            var confirmed=pending.name==="automatic"?liveResources.automatic:pending.name==="ram_mib"?liveResources.ram_mib:
                (liveResources.budget||({}))[pending.name]
            if(liveResourcesAvailable&&liveResources.revision>pending.revision&&
                    confirmed===pending.value){
                liveResourcePending=({})
                if(pending.name!=="automatic")liveResourceDraft=({})
                liveResourceMessage=!active?"Budget för nästa nodstart sparad.":
                    pending.name==="automatic"?"Nodens arbetsläge är uppdaterat.":"Nodens resursgräns är uppdaterad."
                liveResourceError=false
            }else{
                failLiveResourceEdit("Noden har inte bekräftat det valda värdet. Kontrollera de visade gränserna.")
            }
        }
    }
    function errorText(code){
        if(code==="GG_LOCAL_TESTNET_STORAGE_BUDGET")return "Den valda lagringsgränsen rymmer inte testnätets nuvarande tillstånd. Välj en större budget för nästa start."
        if(code==="GG_LOCAL_TESTNET_DISK_SPACE")return "Testnätet behöver minst 10 GiB ledigt diskutrymme."
        if(code==="GG_LOCAL_TESTNET_BUDGET")return "Välj en giltig startgräns: högst 900 sekunder och 2 GiB."
        if(code==="GG_PROTOCOL_POOL_LIGHT_REQUIRED")return "Poolarbete här kräver din egen anslutna Light-klient."
        if(code==="GG_PROTOCOL_POOL_WALLET_REQUIRED")return "Välj en egen registrerad och verifierad wallet först."
        if(code==="GG_PROTOCOL_POOL_REVIEW_CHANGED")return "Walleten, poolvillkoren eller anslutningen har ändrats. Granska poolarbetet igen."
        if(code.indexOf("GG_POOL_")===0)return "Poolarbetet rapporterar ett fel. Kontrollera poolvillkoren och anslutningen; andelar är inte ett kvitto på utbetalning."
        if(code==="GG_PROTOCOL_MINING_FULL_NODE_REQUIRED")return "Miningstart kräver din egen anslutna fullnod. Light kan inte starta egen blockproduktion här."
        if(code==="GG_PROTOCOL_MINING_RECONNECTING")return "Återanslutning pågår. Invänta verifierade nätverksbevis före miningstart."
        if(code==="GG_PROTOCOL_MINING_ACCOUNT_REQUIRED")return "Välj en öppen wallet med verifierat konto på samma nätverk."
        if(code==="GG_PROTOCOL_MINING_ACCOUNT_EMPTY")return "Walleten har ingen signerad betalningskö kvar att bearbeta."
        if(code==="GG_PROTOCOL_MINING_ACCOUNT_QUEUE_TOO_SHORT")return "Walletens körklara betalningskö är kortare än den granskade. Kontrollera kön före en ny schemalagd start."
        if(code==="GG_PROTOCOL_MINING_ACCOUNT_SOURCE_CHANGED")return "Walletens signerade kö har ändrats. Granska miningstarten igen."
        if(code==="GG_PROTOCOL_MINING_ACCOUNT_CORE_SCOPE")return "Producenten har ett sparat block utanför den granskade betalningskön."
        if(code==="GG_PROTOCOL_MINING_ACCOUNT_REVIEW_REQUIRED")return "Kontoköns producent har ett tidigare sändningsförsök som behöver granskas före schemalagd start."
        if(code==="GG_PROTOCOL_MINING_RELAY_QUEUE_EMPTY")return "Det valda dokumentet är inte tillgängligt i reläkön."
        if(code==="GG_PROTOCOL_MINING_RELAY_QUEUE_TOO_SHORT")return "Relädokumentet har färre körklara betalningar kvar än vid granskningen. Kontrollera kön före en ny schemalagd start."
        if(code==="GG_PROTOCOL_INBOX_EARLIER_NONCE_REQUIRED")return "Reläkön väntar på en tidigare signerad betalning från samma wallet."
        if(code==="GG_PROTOCOL_MINING_RELAY_SLOT_MISMATCH")return "Det valda dokumentet hör till en annan producentplats."
        if(code==="GG_PROTOCOL_MINING_RELAY_REVIEW_REQUIRED")return "Reläkön väntar på besked om ett tidigare sändningsförsök."
        if(code==="GG_PROTOCOL_SHARED_CREATOR_RELAY_SCOPE")return "Välj en producentplats med ett granskat relädokument och inget kvarstående fönster från ett annat dokument."
        if(code==="GG_PROTOCOL_SHARED_CREATOR_WALLET_CONFLICT")return "Den lokala walleten och relädokumentet behöver ha olika avsändare."
        if(code==="GG_PROTOCOL_SHARED_CREATOR_RECEIPT_REVIEW")return "Köbytet stoppades. Det föregående blockets betalningar behöver kontrolleras i GGScan."
        if(code==="GG_PROTOCOL_CREATOR_DRAIN_ALREADY_ASSIGNED")return "Producenten har redan en tilldelad betalningskö."
        if(code==="GG_PROTOCOL_PRODUCER_NOT_REGISTERED")return "Vald producentplats saknar verifierad registrering. Välj en registrerad producent eller öppna Registrera egen producent."
        if(code==="GG_PROTOCOL_PRODUCER_OWNER")return "Producentregistreringen hör till en annan nod eller ägare."
        if(code==="GG_PROTOCOL_WORK_DURATION")return "Välj en ändlig miningtid mellan 1 och 3600 sekunder."
        if(code==="GG_PROTOCOL_WORK_ALREADY_RUNNING")return "Mining pågår redan. Stoppa det befintliga arbetet först."
        if(code==="GG_PROTOCOL_PRODUCER_NOT_REGISTERED")return "Producenten saknar verifierad registrering. Ingen registrering skapas av miningknappen."
        if(code.indexOf("GG_PROTOCOL_MINING_")===0)return "Noden eller anslutningen har ändrats. Granska miningstarten igen."
        if(code.indexOf("GG_PROTOCOL_RECONNECT_")===0)return "Återanslutningen kunde inte slutföras. Kontrollera Status eller anslut till det sparade nätverket igen manuellt."
        if(code==="GG_PROTOCOL_HOST_VALIDATOR_REQUIRED")return "Åtgärden kräver en aktiv validatornod som du äger. Light och repliker får ingen rösträtt genom parning."
        if(code==="GG_PROTOCOL_HOST_FULL_NODE_REQUIRED")return "Åtgärden kräver en aktiv fullnod som du äger. Light kan inte vara värd för en nodanslutning."
        if(code==="GG_PROTOCOL_HOST_PROOF_ONLY_CONFLICT")return "Reläet har redan andra godkända behörigheter. Valet Endast läsbevis skulle ändra dem för befintliga klienter."
        if(code==="GG_PROTOCOL_HOST_PAYMENT_QUEUE_CONFLICT")return "Betalningskön skulle ändra en befintlig klients behörighet, adress eller producentkö."
        if(code==="GG_PROTOCOL_HOST_PAYMENT_QUEUE_PRODUCER"||code==="GG_PROTOCOL_PRODUCER_NOT_REGISTERED")return "Välj en certifierad producent som tillhör den här noden."
        if(code==="GG_PROTOCOL_HOST_PAYMENT_QUEUE_PRODUCER_BUSY")return "Producenten har ett tidigare sändningsförsök som behöver granskas."
        if(code==="GG_PROTOCOL_RELAY_REGISTERED_PRODUCER_REQUIRED")return "Registrera först fullnodens egen producent. Därefter kan dess signerade anslutningsfil verifieras av andra enheter."
        if(code.indexOf("GG_PROTOCOL_HOST_")===0)return "Parningen eller noden har ändrats. Kontrollera den offentliga klientfilen och granska igen."
        if(code==="GG_PROTOCOL_JOIN_DISCONNECT_FIRST")return "Koppla från noden innan du lägger till nätverket eller den nya enheten."
        if(code.indexOf("GG_PROTOCOL_JOIN_")===0)return "Nätverksunderlaget eller anslutningen har ändrats. Kontrollera de betrodda offentliga filerna och granska igen."
        if(code==="GG_PROTOCOL_FULL_NODE_REQUIRED"||code==="GG_PROTOCOL_WORK_RENEWAL_OWNER")return "Åtgärden kräver producentens egen fulla nod. Light kan inte förnya en annan nods arbete."
        if(code==="GG_PROTOCOL_WORK_RENEWAL_PREVIOUS_WORK_CURRENT")return "Det senaste arbetsbeviset gäller fortfarande. Inget nytt sändningsförsök gjordes."
        if(code==="GG_PROTOCOL_WORK_RENEWAL_LEGACY_WORK_NOT_EXPIRED")return "Den certifierade kedjehöjden har ännu inte passerat det tidigare arbetsbevisets sista giltiga höjd."
        if(code==="GG_PROTOCOL_WORK_RENEWAL_ORIGINAL_REQUIRED")return "Det finns inget väntande producentoriginal på den här producentplatsen."
        if(code==="GG_PROTOCOL_WORK_RENEWAL_QUEUE_CHANGED")return "Plånbokens verifierade kö har ändrats. Granska originalet igen."
        if(code==="GG_PROTOCOL_WORK_RENEWAL_QUEUE_REQUIRED")return "Det granskade originalet kan inte kopplas till plånbokens betalningskö."
        if(code==="GG_PROTOCOL_WORK_RENEWAL_EXISTING_ATTEMPT_REQUIRED")return "Det sparade originalet väntar på sin första sändning via den vanliga producentkön."
        if(code==="GG_PROTOCOL_WORK_RENEWAL_WORK_WINDOW"||code==="GG_PROTOCOL_WORK_RENEWAL_STALE_CERTIFICATE")return "Invänta ett nytt certifierat arbetsfönster och granska igen."
        if(code==="GG_PROTOCOL_WORK_RENEWAL_RESOURCE_BUDGET")return "Originalet får inte plats inom den aktuella resursbudgeten. Inget nytt sändningsförsök gjordes."
        if(code==="GG_PROTOCOL_WORK_RENEWAL_CAPACITY")return "Gränsen för bevarade arbetsförnyelser är nådd. Inget nytt försök gjordes."
        if(code==="GG_PROTOCOL_WORK_RENEWAL_DEADLINE")return "Tidsgränsen för åtgärden nåddes. Kontrollera certifieringen före ett nytt sändningsförsök."
        if(code==="GG_PROTOCOL_WORK_RENEWAL_DUPLICATE_JOB"||code==="GG_PROTOCOL_WORK_RENEWAL_REVIEW_CONSUMED")return "Det här försöket är redan förbrukat. Kontrollera certifieringen; inget skickas igen automatiskt."
        if(code.indexOf("GG_PROTOCOL_WORK_RENEWAL_")===0)return "Granskningen eller anslutningen har ändrats. Kontrollera utfallet och granska igen; inget återförsök sker automatiskt."
        if(code==="GG_PROTOCOL_NO_SAVED_NETWORK")return "Ingen betrodd nätverkskonfiguration finns ännu."
        if(code==="GG_PROTOCOL_NO_SIGNED_LIGHT_ROUTE")return "Nätverket saknar en signerad anslutning för Light."
        if(code==="GG_PROTOCOL_STOP_OWNED_NODE_FIRST")return "Koppla från noden innan du byter roll."
        if(code==="GG_PROTOCOL_CONNECTION_CANCELLED")return "Anslutningen avbröts."
        if(code==="GG_PROTOCOL_CONNECTION_MODE_SETUP_REQUIRED")return "Den sparade nätverkskonfigurationen behöver uppdateras från sin ursprungliga nodplan."
        if(code==="GG_NODE_DEVICE_MEMORY_UNAVAILABLE")return "Det finns inte tillräckligt med ledigt minne för den inställningen."
        return "Åtgärden kunde inte genomföras. Kontrollera nätverket och inställningarna."
    }
    Keys.onEscapePressed:close()
    Timer{interval:750;repeat:true;running:root.visible;onTriggered:root.refresh()}
    Connections{
        target:root.surfaceHost;ignoreUnknownSignals:true
        function onNetworkConnectionUpdated(raw){if(root.visible)root.apply(raw)}
        function onLocalTestnetUpdated(raw){if(root.visible)root.applyTestnetStatus(raw)}
    }
    Rectangle{anchors.fill:parent;anchors.margins:1;anchors.topMargin:root.topInset+1;color:RuntimeTheme.GGTheme.panel;radius:3}
    LedgerBorder{anchors.fill:parent;anchors.topMargin:root.topInset;color:RuntimeTheme.GGTheme.dim;radius:4;topGaps:[
        {start:title.x,end:title.x+title.width},{start:controls.x-3,end:controls.x+controls.width+3}]}
    MouseArea{anchors.fill:parent;anchors.topMargin:root.topInset;acceptedButtons:Qt.LeftButton;onClicked:{}}
    GGText{id:title;x:12;y:root.topInset-8;height:18;text:"GG NÄTVERK";font.family:"monospace";font.pixelSize:12;font.bold:true;color:RuntimeTheme.GGTheme.bright}
    Row{id:controls;anchors.right:parent.right;anchors.rightMargin:9;y:root.topInset-12;spacing:3
        GGText{text:"⋮⋮";width:26;height:26;color:RuntimeTheme.GGTheme.muted;font.family:"monospace";horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
            MouseArea{anchors.fill:parent;drag.target:root;drag.smoothed:false;drag.minimumX:0;drag.minimumY:root.edgeMargin;drag.maximumX:root.parent?Math.max(0,root.parent.width-root.width):0;drag.maximumY:root.bottomY;cursorShape:pressed?Qt.ClosedHandCursor:Qt.OpenHandCursor}}
        CryptoButton{objectName:"connectionClose";text:"×";width:26;height:26;padding:0;flat:true;onClicked:root.close()}
    }
    component Info:Label{font.family:"monospace";font.pixelSize:12;color:RuntimeTheme.GGTheme.text;textFormat:Text.PlainText;wrapMode:Text.WordWrap;Layout.fillWidth:true}
    ScrollView{id:scroll;objectName:"connectionScroll";anchors.fill:parent;anchors.margins:18;anchors.topMargin:root.topInset+28;clip:true;contentWidth:availableWidth;contentHeight:form.implicitHeight;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
        ColumnLayout{id:form;width:scroll.availableWidth;spacing:10
            Info{text:root.managedTestnet?"Testnätets Node C · dela nätverket med en ny enhet.":"Välj hur den här enheten ska ansluta."}
            ComboBox{id:networkChoice;objectName:"connectionNetwork";Layout.fillWidth:true;visible:root.choices.length>1;model:root.choices;textRole:"label";enabled:!root.busy&&!root.active&&!root.recovering}
            Info{visible:root.choices.length===1;text:String(root.selected.label||"")}
            Info{visible:!root.managedTestnet&&root.choices.length===0;text:"Ingen betrodd nätverkskonfiguration finns ännu.";color:RuntimeTheme.GGTheme.muted}
            CryptoButton{objectName:"connectionJoinToggle";visible:!root.managedTestnet&&(root.choices.length===0||root.settingsOpen||root.joinOpen);text:root.joinOpen?"Dölj nytt nätverk":"Lägg till nätverk / ny enhet";enabled:!root.busy;onClicked:{root.joinOpen=!root.joinOpen;if(!root.joinOpen)root.cancelJoin()}}
            ColumnLayout{Layout.fillWidth:true;visible:root.joinOpen;spacing:7
                Info{text:"Använd två betrodda offentliga filer från nätverkets värd. Värden måste sedan godkänna denna enhet.";color:RuntimeTheme.GGTheme.muted}
                Info{text:"Offentlig bootstrap-fil"}
                CryptoField{id:joinBootstrap;objectName:"connectionJoinBootstrap";Layout.fillWidth:true;maximumLength:512;placeholderText:"Sökväg till bootstrap-filen";enabled:!root.busy;onTextEdited:root.cancelJoin()}
                Info{text:"Offentlig endpoint-fil"}
                CryptoField{id:joinEndpoint;objectName:"connectionJoinEndpoint";Layout.fillWidth:true;maximumLength:512;placeholderText:"Sökväg till endpoint-filen";enabled:!root.busy;onTextEdited:root.cancelJoin()}
                Info{text:"Nätverkets namn"}
                CryptoField{id:joinLabel;objectName:"connectionJoinLabel";Layout.fillWidth:true;maximumLength:48;text:"DAGoblin TESTNET";enabled:!root.busy;onTextEdited:root.cancelJoin()}
                Info{visible:root.active;text:"Koppla från noden före granskningen.";color:RuntimeTheme.GGTheme.muted}
                CryptoButton{objectName:"connectionJoinReview";text:"Granska nätverket";enabled:!root.busy&&!root.active&&joinBootstrap.text.trim()!==""&&joinEndpoint.text.trim()!=="";onClicked:root.reviewJoin()}
                ColumnLayout{Layout.fillWidth:true;visible:!!root.joinReview.review_id;spacing:7
                    Info{objectName:"connectionJoinSummary";text:String(root.joinReview.label||"")+" · TESTNET · Light · "+String(root.joinReview.validator_count||0)+" validerare i underlaget."}
                    Info{visible:root.joinReview.local_route_only===true;text:"Underlaget pekar på den här datorn. För en annan dator behövs en adress som kan nås därifrån.";color:RuntimeTheme.GGTheme.muted}
                    Info{text:"Godkänn att förbereda denna enhet och ett offentligt klientkort. Ingen wallet skapas och ingen nod startas. Värdens godkännande krävs före anslutning."}
                    RowLayout{
                        CryptoButton{objectName:"connectionJoinConfirm";text:"Godkänn förberedelsen";primary:true;enabled:!root.busy&&!root.active&&!!root.joinReview.review_id;onClicked:root.confirmJoin()}
                        CryptoButton{objectName:"connectionJoinCancel";text:"Avbryt";enabled:!root.busy;onClicked:root.cancelJoin()}
                    }
                }
                Info{objectName:"connectionJoinResult";visible:root.joinMessage!=="";text:root.joinMessage;color:RuntimeTheme.GGTheme.muted}
                Info{objectName:"connectionJoinCard";visible:root.clientCardPath!=="";text:"Offentligt klientkort för överföring till värden:\n"+root.clientCardPath+"\nPrivata nycklar exporteras inte.";wrapMode:Text.WrapAnywhere}
            }
            ComboBox{id:role;objectName:"connectionRole";visible:!root.managedTestnet;Layout.fillWidth:true;enabled:!root.busy&&!root.active&&!root.recovering;textRole:"label";valueRole:"role";model:[{label:"Light",role:"LIGHT"},{label:"Vanlig nod",role:"REPLICA"}]}
            Info{visible:!root.managedTestnet;text:role.currentValue==="LIGHT"?"Verifierar relevanta nätverksbevis med låg resursanvändning.":"Deltar som vanlig nod. Mining och validering väljs separat.";color:RuntimeTheme.GGTheme.muted}
            Info{visible:root.managedTestnet;text:"Testnätets befintliga nod används för parningen.";color:RuntimeTheme.GGTheme.muted}
            RowLayout{
                visible:!root.active&&!root.managedTestnet&&root.testnetControl.prepared===true&&
                    root.testnetControl.helper_alive!==true&&/^[a-f0-9]{64}$/.test(root.testnetControl.genesis_hash||"")
                ComboBox{
                    id:localValidator;objectName:"connectionLocalValidator"
                    model:["Validator A","Validator B","Validator C","Validator D"]
                    enabled:!root.busy&&!root.testnetBusy&&!root.recovering
                    Layout.fillWidth:true
                }
                CryptoButton{
                    objectName:"connectionLocalValidatorStart";text:"Starta validator"
                    enabled:localValidator.enabled&&!root.testnetApprovalPending
                    onClicked:root.request("local_validator_start",{index:localValidator.currentIndex,
                        genesis_hash:root.testnetControl.genesis_hash,expected_generation:root.network.connection_generation||0})
                }
            }
            Info{objectName:"connectionStatus";color:root.connected?RuntimeTheme.GGTheme.positive:RuntimeTheme.GGTheme.muted
                text:root.recovering?root.reconnectionText():root.busy?"Arbetar…":root.error?root.errorText(root.error):root.reconnection.state&&root.reconnection.state!=="IDLE"?root.reconnectionText():root.connected?"Ansluten · nätverksbevis verifierade":root.active?"Ansluter · inväntar verifierade nätverksbevis":"Frånkopplad"}
            BusyIndicator{objectName:"connectionSpinner";running:root.busy||root.recovering||root.active&&!root.connected;visible:running;Layout.preferredWidth:28;Layout.preferredHeight:28}
            RowLayout{
                visible:root.testnetControl.prepared===true||root.testnetControl.helper_alive===true
                ComboBox{id:testnetStorage;objectName:"connectionTestnetStorage";visible:root.testnetControl.prepared===true&&root.testnetControl.helper_alive!==true;model:["512 MiB","1 GiB","2 GiB"]
                    currentIndex:root.testnetStorageChoice>=0?root.testnetStorageChoice:root.suggestedTestnetStorageIndex
                    onActivated:function(index){root.testnetStorageChoice=index}
                    enabled:!root.active&&!root.busy&&!root.testnetBusy&&!root.testnetApprovalPending;Layout.preferredWidth:115}
                CryptoButton{objectName:"connectionTestnetStart";text:"Starta · "+testnetStorage.currentText;visible:root.testnetControl.prepared===true&&root.testnetControl.helper_alive!==true;enabled:!root.active&&!root.busy&&!root.testnetBusy&&!root.testnetApprovalPending;onClicked:root.testnetAction("start")}
                CryptoButton{objectName:"connectionTestnetStop";text:"Stoppa testnätet";visible:root.testnetControl.helper_alive===true;enabled:!root.busy;onClicked:root.testnetAction("stop")}
            }
            Info{visible:root.testnetControl.prepared===true&&root.testnetControl.helper_alive!==true;text:"Högst 15 minuter. Budgeten föreslås utifrån senast uppmätt utrymme. Godkännandet gäller den visade budgeten.";color:RuntimeTheme.GGTheme.muted}
            Info{objectName:"connectionTestnetResult";visible:root.testnetMessage!=="";text:root.testnetMessage;color:RuntimeTheme.GGTheme.muted}
            RowLayout{
                visible:root.testnetControl.prepared===true&&root.testnetControl.helper_alive!==true
                CryptoButton{objectName:"connectionStorageReview";text:"Granska lagring";enabled:!root.busy&&!root.testnetBusy&&!root.testnetApprovalPending;onClicked:root.testnetAction("storage_review")}
                CryptoButton{objectName:"connectionStorageApply";text:"Komprimera granskad logg";visible:root.storageMaintenance.plan_available===true;enabled:!root.busy&&!root.testnetBusy&&!root.testnetApprovalPending;onClicked:root.testnetAction("storage_apply")}
                CryptoButton{objectName:"connectionStorageCancel";text:"Avbryt";visible:root.testnetBusy&&String(root.testnetOperation.name||"").indexOf("local_testnet_storage_")===0;onClicked:root.testnetAction("storage_cancel")}
            }
            Info{objectName:"connectionStorageSummary";visible:root.storageMaintenance.plan_available===true;text:(Number(root.storageMaintenance.archive_eligible_bytes||0)/1048576).toFixed(1)+" MiB avslutade loggar ingår. Originalinformationen och återstartsdelen bevaras.";color:RuntimeTheme.GGTheme.muted}
            RowLayout{
                CryptoButton{objectName:"connectionConnect";visible:!root.managedTestnet;text:"Anslut";primary:true;enabled:root.choices.length>0&&!root.busy&&!root.active&&!root.recovering;onClicked:root.request("connect",{connection:root.selected.id,role:role.currentValue,expected_generation:root.network.connection_generation||0})}
                CryptoButton{objectName:"connectionReconnect";text:"Återanslut";visible:root.canReconnect;enabled:root.canReconnect&&!root.busy&&!root.recovering;onClicked:root.reconnect()}
                CryptoButton{objectName:"connectionDisconnect";visible:!root.managedTestnet;text:root.busy||root.recovering?"Avbryt":"Koppla från";enabled:root.busy||root.active||root.recovering;onClicked:root.request("disconnect",{})}
            }
            CryptoButton{objectName:"connectionPayments";visible:!root.managedTestnet;text:"Skicka / betalningar";enabled:root.connected&&!root.busy;onClicked:{root.close();root.paymentsRequested()}}
            CryptoButton{
                objectName:"connectionSettingsToggle"
                text:root.settingsOpen?"Dölj resursinställningar":"Resursinställningar"
                onClicked:{
                    root.settingsOpen=!root.settingsOpen
                    if(root.settingsOpen){
                        Qt.callLater(function(){
                            if(root.settingsOpen)
                                scroll.contentItem.contentY=Math.min(resourceSettings.y,Math.max(0,scroll.contentHeight-scroll.availableHeight))
                        })
                    }else{
                        root.closeOperatorPanes();root.miningOpen=false;root.workOpen=false;root.hostOpen=false
                        root.cancelMining();root.cancelWork();root.cancelHost()
                    }
                }
            }
            ColumnLayout{id:resourceSettings;Layout.fillWidth:true;visible:root.settingsOpen;spacing:7
                RowLayout{
                    Layout.fillWidth:true
                    CryptoButton{
                        objectName:"connectionMeasureDevice"
                        text:root.measuringDevice?"Mäter enheten…":"Mät enheten"
                        enabled:!root.busy
                        onClicked:root.measureDevice()
                    }
                    Info{text:"Mäter lokalt även när noden är avstängd.";color:RuntimeTheme.GGTheme.muted}
                }
                Info{
                    visible:root.deviceMeasurementRejected||
                        root.operation.name==="protocol.device_measure"&&root.operation.state==="error"
                    text:"Mätningen kunde inte slutföras. Försök igen."
                    color:RuntimeTheme.GGTheme.warning
                }
                ColumnLayout{
                    objectName:"connectionDeviceMeasurement"
                    Layout.fillWidth:true
                    visible:typeof root.deviceMeasurement.scope==="string"&&root.deviceMeasurement.scope.length>0
                    spacing:3
                    Info{text:"Senaste enhetsmätning";font.bold:true}
                    Info{text:"CPU · "+root.deviceMeasurementValue(root.deviceMeasurement.cpu_checks_per_second,1," Ed25519-kontroller/s",0)}
                    Info{text:"Minne · "+root.deviceMeasurementValue(root.deviceMeasurement.memory_available_bytes,1048576," MiB ledigt",0)+
                        " / "+root.deviceMeasurementValue(root.deviceMeasurement.memory_total_bytes,1048576," MiB totalt",0)}
                    Info{
                        text:"Lokal nätverkslänk · "+root.deviceMeasurementValue(root.deviceMeasurement.network_link_bytes_per_second,125000," Mbit/s",1)+
                            ". Kapacitet till andra noder är okänd."
                    }
                    Info{text:"GPU-stöd i noden · "+(root.deviceMeasurement.gpu_compute_supported===true?"Tillgängligt":
                        root.deviceMeasurement.gpu_compute_supported===false?"Saknas":"Okänt")}
                }
                ColumnLayout{Layout.fillWidth:true;spacing:5
                    Info{text:root.active?"Resurser under drift":"Budget för nästa nodstart";font.bold:true}
                    Info{
                        text:root.liveResourcesAvailable?(root.active?"Procentsatserna styr nodens lokala arbetsbudget.":
                            "Budgeten sparas på enheten och används när noden startar."):"Inväntar resursinställningar."
                        color:RuntimeTheme.GGTheme.muted
                    }
                    RowLayout{
                        Layout.fillWidth:true
                        CryptoToggle{
                            objectName:"connectionLiveResourceAutomatic"
                            text:"Automatiskt"
                            checked:root.liveResources.automatic===true
                            enabled:root.liveResourcesAvailable&&typeof root.liveResources.automatic==="boolean"&&
                                !root.busy&&!root.liveResourcePending.name
                            nextCheckState:function(){return checkState}
                            onClicked:root.setLiveResourceAutomatic()
                        }
                        Info{
                            objectName:"connectionLiveResourceActivity"
                            text:root.liveResourcesAvailable?({IDLE:"Viloläge",ACTIVE:"Arbete pågår",MANUAL:"Manuell budget"}[root.liveResources.activity]||""):""
                            color:RuntimeTheme.GGTheme.muted
                        }
                    }
                    Info{
                        visible:root.liveResourcesAvailable&&root.liveMemoryCapacityMiB>0
                        text:"Minne kan anges i % eller MiB. 100 % motsvarar "+root.resourcePercent(root.liveMemoryCapacityMiB)+" MiB för förberedelse av lokalt arbete."
                        color:RuntimeTheme.GGTheme.muted
                    }
                    Repeater{
                        model:[{name:"overall",label:"Totalt"},{name:"cpu",label:"CPU"},{name:"gpu",label:"GPU"},
                               {name:"ram",label:"Minne"},{name:"network",label:"Nätverk"}]
                        delegate:GridLayout{
                            id:resourceRow
                            required property var modelData
                            readonly property string resourceName:modelData.name
                            readonly property bool supported:(resourceName!=="gpu"||root.gpuCapConfigurable)&&
                                (root.liveResources.supported||({}))[resourceName]===true
                            readonly property bool awaitingGpuMeasurement:resourceName==="gpu"&&root.gpuCapConfigurable&&!supported
                            readonly property bool editable:root.canEditLiveResource(resourceName)
                            readonly property bool compact:width<365
                            readonly property real selected:Number((root.liveResources.budget||({}))[resourceName])
                            readonly property string effective:root.resourcePercent((root.liveResources.effective||({}))[resourceName])
                            readonly property string inputText:root.liveResourceDraft.name===resourceName?
                                root.liveResourceDraft.value:resourceName==="ram"&&typeof root.liveResources.ram_mib==="number"?
                                root.resourcePercent(root.liveResources.ram_mib)+" MiB":root.resourcePercent(selected)
                            Layout.fillWidth:true
                            columns:compact?4:5
                            columnSpacing:6
                            rowSpacing:0
                            Info{
                                text:resourceRow.modelData.label
                                Layout.row:0;Layout.column:0
                                Layout.minimumWidth:48;Layout.maximumWidth:70
                            }
                            GgSlider{
                                objectName:"connectionLiveResourceSlider_"+resourceRow.resourceName
                                property var dragTarget:null
                                Accessible.name:resourceRow.modelData.label+" · reglage"
                                Layout.row:resourceRow.compact?1:0
                                Layout.column:resourceRow.compact?0:1
                                Layout.columnSpan:resourceRow.compact?4:1
                                Layout.fillWidth:true;Layout.minimumWidth:50
                                from:1;to:100;stepSize:1;snapMode:Slider.SnapAlways
                                enabled:resourceRow.editable
                                value:{
                                    var percent=root.liveResourcePercent(resourceRow.resourceName,resourceRow.inputText)
                                    return isFinite(percent)&&percent>=from&&percent<=to?percent:
                                        isFinite(resourceRow.selected)?resourceRow.selected:from
                                }
                                onPressedChanged:{
                                    if(pressed)dragTarget=root.liveResourceTarget()
                                    else Qt.callLater(function(){if(!pressed)dragTarget=null})
                                }
                                onMoved:root.editLiveResource(resourceRow.resourceName,root.resourcePercent(value),dragTarget)
                            }
                            CryptoField{
                                objectName:"connectionLiveResource_"+resourceRow.resourceName
                                Accessible.name:resourceRow.modelData.label+(resourceRow.resourceName==="ram"?" · vald procent eller MiB":" · vald procent")
                                Layout.row:0;Layout.column:resourceRow.compact?1:2
                                Layout.preferredWidth:resourceRow.resourceName==="ram"?85:59;Layout.minimumWidth:48
                                maximumLength:28;inputMethodHints:resourceRow.resourceName==="ram"?Qt.ImhNone:Qt.ImhFormattedNumbersOnly
                                placeholderText:"—"
                                text:resourceRow.inputText
                                enabled:resourceRow.editable
                                onTextEdited:root.editLiveResource(resourceRow.resourceName,text)
                                onAccepted:root.submitLiveResource(resourceRow.resourceName)
                            }
                            Info{
                                Layout.row:0;Layout.column:resourceRow.compact?2:3
                                Layout.preferredWidth:96;Layout.minimumWidth:63
                                text:!root.liveResourcesAvailable?(resourceRow.resourceName==="gpu"?"Ej aktiv":root.active?"Inväntar nod":"Noden avstängd"):
                                    !resourceRow.supported&&!resourceRow.awaitingGpuMeasurement?(resourceRow.resourceName==="gpu"?"Mining saknar stöd":"Ej aktiv"):
                                    resourceRow.effective?resourceRow.effective+(root.active?" % effektivt":" % planerat"):"Inv. mätning"
                                color:RuntimeTheme.GGTheme.muted
                            }
                            CryptoButton{
                                objectName:"connectionApplyLiveResource_"+resourceRow.resourceName
                                Layout.row:0;Layout.column:resourceRow.compact?3:4
                                text:"Tillämpa";flat:true
                                enabled:resourceRow.editable&&root.liveResourceDraft.name===resourceRow.resourceName
                                onClicked:root.submitLiveResource(resourceRow.resourceName)
                            }
                        }
                    }
                    Info{
                        objectName:"connectionLiveResourceResult"
                        visible:root.liveResourceMessage!==""
                        text:root.liveResourceMessage
                        color:root.liveResourceError?RuntimeTheme.GGTheme.warning:
                            root.liveResourcePending.name?RuntimeTheme.GGTheme.muted:RuntimeTheme.GGTheme.positive
                    }
                }
                CryptoButton{objectName:"connectionMiningToggle";visible:root.ownMiningNode||root.ownPoolNode;text:root.miningOpen?"Dölj mining / poolarbete":"Mining / poolarbete · start / stopp";enabled:!root.busy;onClicked:{root.miningOpen=!root.miningOpen;if(!root.miningOpen)root.cancelMining()}}
                ColumnLayout{Layout.fillWidth:true;visible:root.miningOpen&&(root.ownMiningNode||root.ownPoolNode);spacing:7
                    ComboBox{id:miningRelayDocument;objectName:"connectionMiningRelayDocument"
                        visible:root.ownMiningNode&&(root.relayMiningChoices.length>1||root.relayMiningSelected)
                        Accessible.name:"Betalningskälla";Layout.fillWidth:true
                        model:root.relayMiningChoices;textRole:"label";valueRole:"document"
                        currentValue:root.relayMiningDocument;enabled:!root.busy
                        onActivated:function(index){root.relayMiningDocument=root.relayMiningChoices[index].document;root.cancelMining()}}
                    Info{visible:root.relayMiningSelected&&!root.relayMiningReady;Layout.fillWidth:true;text:"Det valda relädokumentet är inte längre tillgängligt."}
                    ComboBox{id:miningProducer;objectName:"connectionMiningProducer";visible:root.ownMiningNode&&!root.relayMiningSelected;Layout.fillWidth:true;model:["Producent 1","Producent 2"];enabled:!root.busy;onActivated:root.cancelMining()}
                    ComboBox{id:miningCompute;objectName:"connectionMiningCompute";visible:root.ownMiningNode;Layout.fillWidth:true;
                        textRole:"label";valueRole:"mode";model:[{label:"CPU",mode:"CPU"},{label:"GPU · OpenCL",mode:"GPU"},
                            {label:"CPU + GPU · OpenCL",mode:"CPU_GPU"}];enabled:!root.busy;onActivated:root.cancelMining()}
                    ComboBox{id:poolWalletChoice;objectName:"connectionPoolWallet";visible:root.ownPoolNode;Layout.fillWidth:true;model:root.poolWallets;textRole:"label";enabled:!root.busy;onActivated:root.cancelMining()}
                    Info{visible:root.ownPoolNode&&root.poolWallets.length===0;text:"Ingen egen verifierad wallet kan väljas. Kontrollera walletens registreringsstatus.";color:RuntimeTheme.GGTheme.muted}
                    RowLayout{Layout.fillWidth:true
                        CryptoField{id:miningDuration;objectName:"connectionMiningDuration";Layout.fillWidth:true;text:"60";placeholderText:"Sekunder · 1–3600";maximumLength:4;inputMethodHints:Qt.ImhDigitsOnly;enabled:!root.busy;onTextEdited:root.cancelMining()}
                        CryptoField{id:miningStartTime;objectName:"connectionMiningStartTime";Layout.fillWidth:true
                            visible:root.ownMiningNode&&(root.relayMiningSelected||!miningProduceEmpty.checked&&!!miningWallet.currentValue)
                            Accessible.name:"Gemensam starttid";placeholderText:"Gemensam start · TT:MM:SS (valfritt)"
                            maximumLength:8;enabled:!root.busy;onTextEdited:root.cancelMining()}
                    }
                    CheckBox{id:miningProduceEmpty;objectName:"connectionMiningProduceEmpty";visible:root.ownMiningNode&&!root.relayMiningSelected
                        text:"Skapa även tomma block";checked:true;enabled:!root.busy;onToggled:root.cancelMining()}
                    ComboBox{id:miningWallet;objectName:"connectionMiningWallet"
                        visible:root.ownMiningNode&&!root.relayMiningSelected&&!miningProduceEmpty.checked&&root.poolWallets.length>0
                        Accessible.name:"Wallet för redan signerade betalningar";Layout.fillWidth:true
                        model:[{profile:"",label:"Använd tilldelad kö"}].concat(root.poolWallets)
                        textRole:"label";valueRole:"profile";enabled:!root.busy;onActivated:root.cancelMining()}
                    CheckBox{id:miningIncludeRelay;objectName:"connectionMiningIncludeRelay"
                        readonly property var relay:root.network.proof_relay||({})
                        visible:root.ownMiningNode&&!root.relayMiningSelected&&!miningProduceEmpty.checked&&!!miningWallet.currentValue&&
                            relay.active===true&&relay.accounts_enabled===true&&
                            (relay.producer_slot===0||relay.producer_slot===1)&&
                            (relay.producer_slot!==miningProducer.currentIndex||relay.auto_forward===false)
                        text:"Ta med reläkön i samma körning";enabled:!root.busy
                        onVisibleChanged:if(!visible)checked=false
                        onToggled:root.cancelMining()}
                    CryptoButton{objectName:"connectionMiningReview";visible:root.ownMiningNode
                        text:root.relayMiningSelected?"Granska relädokument":"Granska miningstart"
                        enabled:root.ownFullNode&&!root.busy&&!root.recovering&&root.network.worker_active!==true&&(!root.relayMiningSelected||root.relayMiningReady)
                        onClicked:root.reviewMining()}
                    CryptoButton{objectName:"connectionPoolReview";visible:root.ownPoolNode;text:"Granska poolarbete";enabled:root.ownPoolNode&&root.connected&&!root.busy&&!root.recovering&&root.poolWallets.length>0&&root.network.worker_active!==true;onClicked:root.reviewPool()}
                    ColumnLayout{Layout.fillWidth:true;visible:root.miningReview.state==="MINING_REVIEW"&&!!root.miningReview.review_id;spacing:7
                        Info{visible:!!root.miningReview.start_at_unix_ms;text:visible?
                            "Gemensam start "+Qt.formatTime(new Date(root.miningReview.start_at_unix_ms),"HH:mm:ss"):""}
                        Info{objectName:"connectionMiningSummary";text:"Starta mining på denna fullnod · producent "+
                            String(Number(root.miningReview.producer_slot||0)+1)+" · "+
                            String(root.miningReview.compute||"CPU").replace("CPU_GPU","CPU + GPU")+" · "+
                            String(root.miningReview.duration_seconds||60)+" sekunder · "+
                            (root.miningReview.relay_only===true?"ett relädokument":root.miningReview.produce_empty===false?"köade betalningar":"även tomma block")+"."}
                        Info{objectName:"connectionMiningAccountSummary";visible:!!root.miningReview.account_profile;Layout.fillWidth:true
                            text:typeof root.miningReview.account_eligible_payments==="number"?
                                "Redan signerade betalningar från "+String(root.miningReview.account_profile||"")+" · "+
                                    Number(root.miningReview.account_eligible_payments).toLocaleString(Qt.locale("sv_SE"),"f",0)+
                                    " redo för mining.":
                                "Redan signerade betalningar från "+String(root.miningReview.account_profile||"")+"."}
                        Info{visible:!!root.miningReview.account_profile;Layout.fillWidth:true
                            text:"Noden försöker förnya utgångna arbetsbevis för samma signerade original under körningen."}
                        Info{objectName:"connectionMiningRelaySummary";visible:root.miningReview.relay_documents>0;Layout.fillWidth:true
                            text:root.miningReview.relay_only===true?
                                Number(root.miningReview.relay_payment_count).toLocaleString(Qt.locale("sv_SE"),"f",0)+
                                    " signerade betalningar · nonce "+String(root.miningReview.relay_first_nonce)+"–"+String(root.miningReview.relay_last_nonce)+
                                    "\nAvsändare "+String(root.miningReview.relay_sender):
                                root.miningReview.relay_slot===root.miningReview.producer_slot?
                                "Wallet och relä använder samma producent och växlar vid certifierad blockgräns.\nRelä: "+
                                Number(root.miningReview.relay_payment_count).toLocaleString(Qt.locale("sv_SE"),"f",0)+
                                " betalningar · nonce "+String(root.miningReview.relay_first_nonce)+"–"+String(root.miningReview.relay_last_nonce)+
                                "\nAvsändare "+String(root.miningReview.relay_sender):
                                "Producent "+String(Number(root.miningReview.relay_slot||0)+1)+" · "+
                                String(root.miningReview.relay_documents||0)+" mottagna betalningsdokument från reläkön."}
                        Info{objectName:"connectionMiningRelayRemaining";Layout.fillWidth:true
                            visible:typeof root.miningReview.relay_remaining_payment_count==="number"
                            text:visible?"Kvar i reläkön · "+
                                Number(root.miningReview.relay_remaining_payment_count).toLocaleString(Qt.locale("sv_SE"),"f",0)+" betalningar.":""}
                        RowLayout{id:miningConfirmation
                            onYChanged:if(visible)Qt.callLater(root.revealReviewPanel,miningConfirmation)
                            CryptoButton{objectName:"connectionMiningConfirm";text:"Godkänn start";primary:true
                                enabled:root.ownFullNode&&!root.busy&&!root.recovering&&!!root.miningReview.review_id&&
                                    (root.miningReview.relay_only!==true||root.relayMiningReady)
                                onClicked:root.confirmMining()}
                            CryptoButton{objectName:"connectionMiningCancel";text:"Avbryt";enabled:!root.busy;onClicked:root.cancelMining()}
                        }
                    }
                    ColumnLayout{Layout.fillWidth:true;visible:root.miningReview.state==="POOL_WORK_REVIEW"&&!!root.miningReview.review_id;spacing:7
                        Info{objectName:"connectionPoolSummary";text:"Pool: "+String((root.miningReview.pool||{}).pool_name||"")+" · provision: "+(Number((root.miningReview.pool||{}).commission_bps||0)/100).toFixed(2).replace(".",",")+" % · "+String(root.miningReview.duration_seconds||60)+" sekunder."}
                        Info{objectName:"connectionPoolPayout";text:"Utbetalningswallet: "+String((root.miningReview.pool||{}).payout_address||"")}
                        Info{text:"Operatörens konto: "+String((root.miningReview.pool||{}).operator_address||"")+"\nPoolens belöningskonto: "+String((root.miningReview.pool||{}).reward_address||"")}
                        Info{text:"Villkoren är operatörens signerade löfte. Operatören ansvarar för utbetalningen; den är inte automatisk eller garanterad. Andelar är inte pengar."}
                        RowLayout{id:poolConfirmation
                            CryptoButton{objectName:"connectionPoolConfirm";text:"Godkänn poolstart";primary:true;enabled:root.ownPoolNode&&root.connected&&!root.busy&&!root.recovering&&!!root.miningReview.review_id;onClicked:root.confirmPool()}
                            CryptoButton{objectName:"connectionPoolCancel";text:"Avbryt";enabled:!root.busy;onClicked:root.cancelMining()}
                        }
                    }
                    CryptoButton{objectName:"connectionMiningStop";text:root.ownPoolNode?"Stoppa poolarbete":"Stoppa mining";enabled:(root.ownMiningNode||root.ownPoolNode)&&!root.busy;onClicked:root.stopMining()}
                    Info{objectName:"connectionMiningStatus";visible:root.ownMiningNode;text:root.network.worker_wait==="WAITING_FOR_SCHEDULED_START"?
                        "Inväntar den gemensamma starttiden." : root.network.worker_active===true?
                        "Mining pågår · "+String(root.network.worker_compute||"CPU").replace("CPU_GPU","CPU + GPU"):"Mining är inte aktiv."}
                    Info{objectName:"connectionGpuQueueStatus";visible:root.ownMiningNode&&root.gpuMeasured
                        text:{
                            if(!root.gpuMeasured)return ""
                            var work=root.gpuWork, percent=work.queue_kernel_percent, ns=work.kernel_ns
                            var usage=percent>0&&percent<0.01?"<0,01 %":percent.toFixed(2).replace(".",",")+" %"
                            var duration=""
                            if(Number.isSafeInteger(ns)&&ns>0){
                                if(ns<1000)duration=ns+" ns"
                                else if(ns<1000000)duration=(ns/1000).toFixed(1).replace(".",",")+" µs"
                                else duration=(ns/1000000).toFixed(2).replace(".",",")+" ms"
                            }
                            return String(work.device||"GPU")+" · "+usage+" kerneltid i nodens GPU-kö"+
                                (duration?" · "+duration:"")
                        }}
                    Info{objectName:"connectionHybridHashRates";visible:root.ownMiningNode&&text.length>0
                        text:{
                            var work=root.gpuWork, rows=[], cpu=(work.cpu||({})).hashes_per_second
                            var gpu=work.hashes_per_second, locale=Qt.locale("sv_SE")
                            if(typeof cpu==="number"&&cpu>=0)rows.push("CPU · "+cpu.toLocaleString(locale,"f",0)+" hash/s")
                            if(typeof gpu==="number"&&gpu>=0)rows.push("GPU · "+gpu.toLocaleString(locale,"f",0)+" hash/s")
                            return rows.join("  ·  ")
                        }}
                    Info{objectName:"connectionPoolStatus";visible:root.ownPoolNode;text:(root.poolWorker.state==="RUNNING"?"Poolarbete pågår.":"Poolarbete är inte aktivt.")+" Andelar funna: "+String(root.poolWorker.shares_found||0)+" · bevarade: "+String(root.poolWorker.shares_retained||0)+" · nätverksarbete funnet: "+String(root.poolWorker.network_work_found||0)}
                    Info{visible:root.ownPoolNode&&!!root.poolWorker.last_error;text:root.errorText(String(root.poolWorker.last_error||""));color:RuntimeTheme.GGTheme.muted}
                    Info{objectName:"connectionMiningWait";visible:root.ownMiningNode&&text!=="";text:root.miningWaitSummary(root.network);color:RuntimeTheme.GGTheme.muted}
                    Info{visible:!!root.network.last_error;text:"Arbets-/nodfel: "+root.errorText(String(root.network.last_error||""));color:RuntimeTheme.GGTheme.muted}
                    Info{objectName:"connectionMiningResult";visible:root.miningMessage!=="";text:root.miningMessage;color:RuntimeTheme.GGTheme.muted}
                    Info{text:"Arbetsstatus är inte ett kvitto på utbetald belöning.";color:RuntimeTheme.GGTheme.muted}
                }
                CryptoButton{objectName:"connectionWorkToggle";visible:root.ownFullNode||(root.ownMiningNode&&root.workOpen);text:root.workOpen?"Dölj producentåterhämtning":"Producentåterhämtning";enabled:!root.busy;onClicked:{root.workOpen=!root.workOpen;if(!root.workOpen)root.cancelWork()}}
                ColumnLayout{Layout.fillWidth:true;visible:root.workOpen&&root.ownMiningNode;spacing:7
                    Info{text:"Förnya arbetsbeviset för ett sparat original med tidigare eller okänd sändning. Granskningen sker på producentens egen fullnod.";color:RuntimeTheme.GGTheme.muted}
                    ComboBox{id:producerChoice;objectName:"connectionWorkProducer";Layout.fillWidth:true;model:["Producent 1","Producent 2"];enabled:!root.busy;onActivated:root.cancelWork()}
                    CryptoButton{objectName:"connectionWorkReview";text:"Granska arbetsförnyelse";enabled:root.ownFullNode&&!root.busy;onClicked:root.reviewWork()}
                    ColumnLayout{id:workReviewPanel;Layout.fillWidth:true;visible:!!root.workReview.review_id;spacing:7
                        onHeightChanged:if(visible)Qt.callLater(root.revealReviewPanel,workReviewPanel)
                        Info{objectName:"connectionWorkLegacyStatus";visible:root.workReview.original_submission_state==="LEGACY_UNKNOWN";text:"Tidigare sändning är okänd. Den verifierade kedjehöjden har passerat det sparade arbetsbevisets sista giltiga höjd."}
                        Info{objectName:"connectionWorkSummary";text:"Betalningar: "+String(root.workReview.payment_count===undefined?"":root.workReview.payment_count)+" · belopp: "+String(root.workReview.total_amount_atomic||"0")+" atomer · befintliga avgiftstak: högst "+String(root.workReview.max_total_fee_atomic||"0")+" atomer sammanlagt."}
                        Info{text:"Samma producentoriginal, betalnings-ID:n, belopp och signaturer behålls. Ingen ny betalning eller avgiftsauktorisering skapas."}
                        Info{text:"Godkänn ett lokalt engångsarbete och högst ett ytterligare sändningsförsök med samma betalningsoriginal. Inga automatiska återförsök."}
                        RowLayout{
                            CryptoButton{objectName:"connectionWorkConfirm";text:"Godkänn ett försök";primary:true;enabled:root.ownFullNode&&!root.busy&&!!root.workReview.review_id;onClicked:root.confirmWork()}
                            CryptoButton{objectName:"connectionWorkCancel";text:"Avbryt";enabled:!root.busy;onClicked:root.cancelWork()}
                        }
                        Info{visible:root.workReview.queue_recovery_available===true
                            text:"Du kan också spara samma original i återhämtningen för "+String(root.workReview.queue_account||"")+". Nästa tidsbegränsade betalningsjobb förnyar arbetsbeviset vid behov."}
                        CryptoButton{objectName:"connectionWorkAuthorizeQueue";visible:root.workReview.queue_recovery_available===true
                            text:"Godkänn återhämtning i betalningskön";enabled:root.ownFullNode&&!root.busy;onClicked:root.authorizeWorkQueue()}
                    }
                    Info{
                        objectName:"connectionWorkResult"
                        visible:text!==""
                        text:{
                            if(root.workBusy)return root.workMessage||"Hämtar arbetsgranskningen…"
                            if(root.workMessage)return root.workMessage
                            if(!root.ownFullNode)return "Inväntar verifierad kontakt med noden."
                            return ""
                        }
                        color:RuntimeTheme.GGTheme.muted
                    }
                }
                CryptoButton{objectName:"connectionPoolOperatorToggle";visible:root.ownMiningNode;text:root.poolOperatorOpen?"Dölj min pool":"Min pool / utbetalningar";enabled:!root.busy;onClicked:{root.poolOperatorOpen=!root.poolOperatorOpen;if(!root.poolOperatorOpen)poolOperatorPane.clearReview()}}
                ProtocolPoolOperatorPane{id:poolOperatorPane;surfaceHost:root.surfaceHost;Layout.fillWidth:true;visible:root.poolOperatorOpen&&root.ownMiningNode}
                CryptoButton{objectName:"connectionProducerRegistrationToggle";visible:root.ownMiningNode;text:root.producerRegistrationOpen?"Dölj producentregistrering":"Registrera egen producent";enabled:!root.busy;onClicked:root.producerRegistrationOpen=!root.producerRegistrationOpen}
                ProtocolParticipationPane{id:producerRegistrationPane;kind:"producer";surfaceHost:root.surfaceHost;Layout.fillWidth:true;visible:root.producerRegistrationOpen&&root.ownMiningNode
                    onRevealReview:function(panel){root.revealReviewPanel(panel)}}
                CryptoButton{objectName:"connectionGovernanceToggle";visible:root.active&&!root.managedTestnet;text:root.governanceOpen?"Dölj nätverksstyrning":"Nätverksstyrning / förslag";enabled:!root.busy;onClicked:root.governanceOpen=!root.governanceOpen}
                ProtocolParticipationPane{id:governancePane;kind:"governance";surfaceHost:root.surfaceHost;Layout.fillWidth:true;visible:root.governanceOpen&&root.active}
                CryptoButton{objectName:"connectionHostToggle";visible:root.ownHostNode;text:root.hostOpen?"Dölj enhetsparning":"Dela nätverket / para enhet";enabled:!root.busy;onClicked:{root.hostOpen=!root.hostOpen;if(root.hostOpen)root.loadHost();else root.cancelHost()}}
                ColumnLayout{Layout.fillWidth:true;visible:root.hostOpen&&root.ownHostNode;spacing:7
                    CryptoButton{objectName:"connectionHostResume";text:"Öppna sparat relä";visible:root.hostCanResume
                        enabled:!root.busy&&!root.hostReview.review_id;onClicked:root.resumeHost()}
                    Info{text:"1. Skapa anslutningsfiler. 2. Den nya enheten skapar ett offentligt klientkort. 3. Granska och para klientkortet här. Enheten blir Light och får ingen rösträtt.";color:RuntimeTheme.GGTheme.muted}
                    CryptoField{id:hostBootstrap;objectName:"connectionHostBootstrap";Layout.fillWidth:true;maximumLength:512;placeholderText:"Offentlig bootstrap-fil · valfritt om startunderlaget är sparat";enabled:!root.busy;onTextEdited:root.cancelHost()}
                    CryptoField{id:hostIp;objectName:"connectionHostIp";Layout.fillWidth:true;maximumLength:64;placeholderText:"Värdens IP · tomt = nodens befintliga adress";enabled:!root.busy;onTextEdited:root.cancelHost()}
                    CryptoField{id:hostPort;objectName:"connectionHostPort";Layout.fillWidth:true;maximumLength:5;placeholderText:"Port · 51830";inputMethodHints:Qt.ImhDigitsOnly;enabled:!root.busy;onTextEdited:root.cancelHost()}
                    CryptoButton{objectName:"connectionHostInvite";text:"Skapa anslutningsfiler";enabled:root.ownHostNode&&!root.busy&&!root.hostReview.review_id;onClicked:root.exportHost()}
                    CryptoField{id:hostClientCard;objectName:"connectionHostClientCard";Layout.fillWidth:true;maximumLength:512;placeholderText:"Signerad offentlig klientfil";enabled:!root.busy;onTextEdited:root.cancelHost()}
                    CryptoToggle{id:hostProofOnly;objectName:"connectionHostProofOnly";text:"Endast läsbevis";enabled:!root.busy;onToggled:{hostQueue.currentIndex=0;root.cancelHost()}}
                    ComboBox{id:hostQueue;objectName:"connectionHostPaymentQueue";Layout.fillWidth:true;visible:root.nodeState.environment==="TESTNET"&&!hostProofOnly.checked;
                        model:["Befintlig reläpolicy","Köa betalningar · producent 1","Köa betalningar · producent 2"];enabled:!root.busy;onActivated:root.cancelHost()}
                    CryptoButton{objectName:"connectionHostReview";text:"Granska ny enhet";enabled:root.ownHostNode&&!root.busy&&hostClientCard.text.trim()!=="";onClicked:root.reviewHost()}
                    CryptoButton{objectName:"connectionHostRefresh";text:"Uppdatera parade enheter";enabled:root.ownHostNode&&!root.busy;onClicked:root.loadHost()}
                    ComboBox{id:hostClientChoice;objectName:"connectionHostClients";Layout.fillWidth:true;visible:root.hostClients.length>0;model:root.hostClients;textRole:"label";enabled:!root.busy}
                    CryptoButton{objectName:"connectionHostRemove";text:"Granska borttagning";visible:root.hostClients.length>0;enabled:root.ownHostNode&&!root.busy;onClicked:root.removeHost()}
                    ColumnLayout{Layout.fillWidth:true;visible:!!root.hostReview.review_id;spacing:7
                        Info{objectName:"connectionHostSummary";text:(root.hostReview.mode==="REMOVE"?"Ta bort: ":"Para: ")+String(root.hostReview.label||"")+(root.hostReview.role==="LIGHT"?" · Light":" · Konfigurerad klient")}
                        Info{objectName:"connectionHostPermissions";text:"Skapa wallet: "+root.permissionText(root.hostReview.wallet_creation_allowed)+" · skicka betalningsoriginal: "+root.permissionText(root.hostReview.payments_allowed)+". Ingen konsensusbehörighet eller rösträtt."}
                        Info{objectName:"connectionHostQueueSummary";visible:root.hostReview.deferred_payment_queue===true;
                            text:"Producent "+(Number(root.hostReview.producer_slot)+1)+" tar emot signerade betalningar från enheten. Kön väntar på en separat godkänd miningstart."}
                        Info{visible:root.hostReview.relay_restart_required===true;text:"Bevisreläet behöver öppnas om. GG och validatornoden startas inte om."}
                        Info{visible:root.hostReview.local_route_only===true;text:"Adressen gäller bara den här datorn. För en annan enhet behövs en nåbar adress."}
                        RowLayout{
                            CryptoButton{objectName:"connectionHostConfirm";text:"Godkänn ändringen";primary:true;enabled:root.ownHostNode&&!root.busy&&!!root.hostReview.review_id;onClicked:root.confirmHost()}
                            CryptoButton{objectName:"connectionHostCancel";text:"Avbryt";enabled:!root.busy;onClicked:root.cancelHost()}
                        }
                    }
                    Info{objectName:"connectionHostResult";visible:root.hostMessage!=="";text:root.hostMessage;color:RuntimeTheme.GGTheme.muted}
                    Info{objectName:"connectionHostFiles";visible:root.hostBootstrapPath!==""||root.hostEndpointPath!=="";text:"Offentlig bootstrap-fil:\n"+root.hostBootstrapPath+"\nOffentlig endpoint-fil:\n"+root.hostEndpointPath;wrapMode:Text.WrapAnywhere}
                }
            }
            CryptoButton{objectName:"connectionAdvanced";text:"Avancerade LAN-verktyg";onClicked:{root.close();root.advancedRequested()}}
        }
    }
}
