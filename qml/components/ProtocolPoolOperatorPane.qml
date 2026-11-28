import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "." as RuntimeTheme

// Content for the existing resources drawer. All authority stays in the core.
ColumnLayout {
    id:root
    objectName:"protocolPoolOperatorPane"
    property var surfaceHost:null
    property var payload:({})
    property var status:({})
    property var review:({})
    property var receiptResult:({})
    property string message:""
    property string resultKey:""
    property bool requestPending:false
    property bool recoverOriginal:false
    spacing:8
    readonly property var operation:payload.ui_operation||({})
    readonly property bool busy:requestPending||operation.state==="running"
    readonly property bool reviewing:!!review.review_id
    readonly property var pools:status.pools||[]
    readonly property var selectedPool:pools[poolChoice.currentIndex]||({})
    readonly property var wallets:verifiedWallets()
    readonly property var producers:registeredProducers()
    readonly property var payouts:protectedPayouts()
    readonly property var wallet:wallets[rewardChoice.currentIndex]||({})
    readonly property var operatorWallet:wallets[operatorChoice.currentIndex]||({})
    readonly property var producer:producers[producerChoice.currentIndex]||({})
    readonly property var protectedPayout:payouts[payoutChoice.currentIndex]||({})
    readonly property var modes:["CREATE","OPEN","SHARE","STOP_SHARE","INCOME","PAYOUT","SUBMIT_PAYOUT","VERIFY_PAYOUT"]
    readonly property string mode:modes[actionChoice.currentIndex]||"CREATE"
    readonly property bool poolAccount:mode==="CREATE"||mode==="OPEN"
    readonly property bool payoutMode:mode==="PAYOUT"
    readonly property bool submitMode:mode==="SUBMIT_PAYOUT"
    readonly property bool verifyMode:mode==="VERIFY_PAYOUT"
    readonly property bool selectsPayout:payoutMode&&recoverOriginal||submitMode||verifyMode
    readonly property bool needsIncome:mode==="INCOME"||payoutMode&&!recoverOriginal

    function address(value){var text=String(value||"");return !text||text.indexOf("0x")===0?text:"0x"+text}
    function commission(value){return typeof value==="number"?String(Math.floor(value/100))+","+String(value%100).padStart(2,"0")+" %":"inte verifierad"}
    function sourceKey(){return JSON.stringify([status.source_generation,status.source_role])}
    function verifiedWallets(){
        var values=status.accounts||[],rows=[]
        for(var i=0;i<values.length;i++)if(values[i].registered===true)rows.push(values[i])
        return rows
    }
    function registeredProducers(){
        var values=status.producer_slots||[],rows=[]
        for(var i=0;i<values.length;i++)if(values[i].registered===true)rows.push(values[i])
        return rows
    }
    function protectedPayouts(){
        var rows=[],incomes=selectedPool.incomes||[]
        for(var i=0;i<incomes.length;i++){
            var values=incomes[i].payouts||[]
            for(var j=0;j<values.length;j++)rows.push(values[j])
        }
        return rows
    }
    function errorText(value){
        var code=String(value||"")
        if(code.indexOf("SOURCE_CHANGED")>=0||code.indexOf("CONTEXT_CHANGED")>=0||code.indexOf("GENERATION")>=0)return "Noden eller anslutningen har ändrats. Kontrollera status och granska igen."
        if(code.indexOf("REVIEW")>=0)return "Granskningen gäller inte längre. Kontrollera utfallet och granska igen."
        if(code==="GG_POOL_NAME"||code==="GG_POOL_OPERATOR_POOL_NAME")return "Poolnamnet ska börja med en bokstav och bara innehålla bokstäver, siffror, _ eller -."
        if(code==="GG_POOL_ALREADY_OPEN")return "Poolen är redan öppen. Välj den bland egna pooler."
        if(code==="GG_POOL_OPEN_REQUIRED"||code==="GG_POOL_OPERATOR_POOL_OPEN_REQUIRED")return "Öppna din befintliga pool först."
        if(code==="GG_POOL_OPERATOR_BOOK_ALREADY_EXISTS")return "Poolboken finns redan. Välj Öppna befintlig pool och använd dess sparade villkor."
        if(code==="GG_POOL_OPERATOR_IMMUTABLE_CONFIG")return "Poolens sparade belöningskonto, operatör eller provision stämmer inte med dina val."
        if(code==="GG_POOL_OPERATOR_BOOK_PATH")return "Den skyddade poolboken kan inte öppnas på den här platsen."
        if(code==="GG_POOL_OPERATOR_POOL_NOT_SHARED")return "Poolen delas inte via det nuvarande värdreläet."
        if(code==="GG_POOL_OPERATOR_PAYOUT_PREPARE_REQUIRED")return "Det finns ingen bevarad förberedelse för den valda utbetalningen."
        if(code==="GG_POOL_OPERATOR_PRODUCER_REWARD_ACCOUNT")return "Producentens registrerade belöningskonto stämmer inte med den valda poolwalleten."
        if(code==="GG_POOL_BOOK_IN_USE")return "Poolboken används redan. Kontrollera den befintliga nodens status."
        if(code==="GG_POOL_INCOME_REQUIRED")return "Registrera den certifierade inkomsten i poolboken först."
        if(code==="GG_POOL_PAYOUT_ALREADY_RESERVED")return "Utbetalningen är redan förberedd. Kontrollera eller återläs det skyddade originalet."
        if(code.indexOf("OWNED_VALIDATOR")>=0||code.indexOf("OWNED_NODE")>=0||code.indexOf("FULL_NODE")>=0)return "Anslut din egen fullnod och invänta verifierade nätverksbevis."
        if(code.indexOf("PRODUCER")>=0)return "Välj en registrerad producent för poolens verifierade belöningskonto."
        if(code.indexOf("ACCOUNT")>=0||code.indexOf("WALLET")>=0)return "Kontot kan inte verifieras för åtgärden. Välj en egen registrerad wallet."
        if(code.indexOf("RELAY")>=0)return "Värdreläet kunde inte ändras. Kontrollera nodens aktuella delningsstatus."
        return "Åtgärden kunde inte genomföras. Kontrollera poolens och nodens aktuella status."
    }
    function payoutState(value){
        var labels={UNSIGNED_REVIEW:"Granskning före signering · ingen betalning utförd",PREPARED:"Förberedd reservation · inte signerad eller betald",ORIGINAL:"Skyddat signerat original · inte ett betalningskvitto",ORIGINAL_RETAINED:"Skyddat signerat original · inte ett betalningskvitto",SIGNED:"Skyddat signerat original · inte ett betalningskvitto",SIGNED_UNSENT:"Signerad · inte sänd",DURABLE_SIGNED_POOL_PAYOUT:"Skyddat signerat original sparat · inte sänt",DURABLE_ORIGINAL_RECOVERED:"Befintligt skyddat original återläst · inte sänt",SUBMITTED:"Sänt · inväntar certifierat kvitto",OUTCOME_PENDING:"Sänt · utfallet är ännu inte certifierat",PAID:"Certifierat betald",SDK_CERTIFIED_APPLIED:"Certifierat betald",FRESH_REVIEW_REQUIRED_BEFORE_SIGNING:"Förberedd · ny granskning krävs före signering"}
        return labels[String(value||"")]||"Utfallet är inte certifierat"
    }
    function submissionText(value){
        var state=String(value.submission_state||value.state||"")
        var labels={MEMPOOL_ACCEPTED:"Noden tog emot sändningsförsöket. Utfallet är ännu inte certifierat.",BROADCAST_PREVIOUSLY_SEEN:"Noden känner redan till originalet. Kontrollera certifierade kvitton.",MEMPOOL_REJECTED:"Noden avvisade sändningsförsöket. Ingen betalning är verifierad.",SIGNED_UNSENT:"Originalet är signerat men sändningen är inte bekräftad.",UNRESOLVED:"Sändningsförsökets utfall är ännu inte verifierat."}
        var text=value.submission_requested===true?"Ett enda sändningsförsök med det befintliga originalet har begärts. Invänta SDK-verifierade betalningskvitton.":labels[state]||"Sändningsåtgärden är behandlad. Kontrollera originalets certifierade betalningskvitton."
        return text+" Sändningsstatus betyder inte betald. Ingen automatisk omsändning sker."
    }
    function receiptText(value){
        var lines=["Kontroll av certifierade betalningskvitton · inga betalningar sändes."]
        lines.push("Pool: "+String(value.pool||"")+" · utbetalning "+String(value.payout||""))
        if(value.checked_payments!==undefined)lines.push("Kontrollerade betalningar på sidan: "+String(value.checked_payments))
        var rows=value.receipts||[]
        for(var i=0;i<rows.length;i++)lines.push("Betalning "+String(rows[i].payment_index)+" · "+(rows[i].state==="SDK_CERTIFIED_APPLIED"?"Certifierat betald":"Utfallet är ännu inte verifierat"))
        var unresolved=value.unresolved||[]
        for(var j=0;j<unresolved.length;j++)lines.push("Betalning "+String(unresolved[j].payment_index)+" är fortfarande olöst och kvarstår som skuld.")
        if(value.history_discovery_bounded===true||value.discovery_complete===false)lines.push("Historiksökningen var avgränsad. Kontroll av en sida bevisar inte hela historiken.")
        if(value.more_payments===true&&value.next_offset!==undefined&&value.next_offset!==null)lines.push("Nästa betalningssida börjar vid "+String(value.next_offset)+". Granska nästa sida uttryckligen om du vill fortsätta.")
        return lines.join("\n")
    }
    function apply(raw){
        var value
        try{value=typeof raw==="string"?JSON.parse(raw):raw}catch(_){message="Poolstatus kunde inte läsas.";return}
        if(!value||typeof value!=="object")return
        var before=sourceKey(),previousPool=String(selectedPool.pool||"")
        payload=value
        var fresh=value.status||value.pool_operator_status||value.snapshot
        if(!fresh&&Array.isArray(value.pools))fresh=value
        if(fresh&&typeof fresh==="object")status=fresh
        for(var i=0;i<pools.length;i++)if(pools[i].pool===previousPool){poolChoice.currentIndex=i;break}
        var changed=before!==sourceKey()
        if(changed){review=({});receiptResult=({});message="";recoverOriginal=false}
        var result=value.result||value.pool_operator_result||({})
        var key=String(value.result_revision===undefined?value.pool_operator_result_revision===undefined?JSON.stringify(result):value.pool_operator_result_revision:value.result_revision)
        if(key!==resultKey){
            resultKey=key
            if(!changed&&result.state==="POOL_OPERATOR_REVIEW"&&result.review_id){review=result;message="Granska sammanfattningen innan du godkänner."}
            else if(result.error){review=({});message=errorText(result.error)}
            else if(result.state==="CANCELLED"){review=({});message="Granskningen avbröts."}
            else if(result.state){
                review=({})
                if(result.mode==="SUBMIT_PAYOUT")message=submissionText(result)
                else if(result.mode==="VERIFY_PAYOUT"){receiptResult=result;message="Kvittokontrollen är klar för den valda sidan. Aktuella skulder visas i poolstatus."}
                else if(result.mode==="PAYOUT"||String(result.state).indexOf("ORIGINAL")>=0||String(result.state).indexOf("PAYOUT")>=0)message=payoutState(result.state)
                else message="Den godkända poolåtgärden är behandlad. Kontrollera aktuell status."
            }
        }
        if(value.error)message=errorText(value.error)
    }
    function refresh(){
        if(surfaceHost&&surfaceHost.poolOperatorStatus&&!busy)apply(surfaceHost.poolOperatorStatus())
    }
    function request(action,args){
        if(!surfaceHost||!surfaceHost.poolOperatorRequest||busy)return false
        if(action!=="status")args.expected_generation=status.source_generation===undefined?0:status.source_generation
        requestPending=true
        try{apply(surfaceHost.poolOperatorRequest(action,JSON.stringify(args)));return payload.request_accepted!==false}
        finally{requestPending=false}
    }
    function clearReview(){
        if(!review.review_id)return
        var identifier=review.review_id;review=({})
        if(!busy)request("cancel",{review_id:identifier})
    }
    function numberText(value){return /^[0-9]+$/.test(String(value).trim())}
    function prepare(){
        if(busy||reviewing||(status.ready!==true&&mode!=="STOP_SHARE"))return
        receiptResult=({})
        var args={mode:mode,pool:poolAccount?poolName.text.trim():selectedPool.pool}
        if(!args.pool){message="Välj en egen pool eller ange poolnamnet.";return}
        if(poolAccount||payoutMode||submitMode){
            if(!wallet.account_profile){message="Välj poolens verifierade belöningswallet.";return}
            args.account_profile=wallet.account_profile
        }
        if(poolAccount||mode==="SHARE"||submitMode){
            if(producer.producer_slot===undefined){message="Välj en registrerad producent.";return}
            args.producer_slot=producer.producer_slot
        }
        if(poolAccount){
            if(!operatorWallet.address||!numberText(provision.text)){message="Välj operatörens wallet och ange provision i hela baspunkter.";return}
            args.operator=operatorWallet.address;args.commission_bps=Number(provision.text.trim())
        }
        if(needsIncome){
            if(!numberText(incomeIndex.text)){message="Ange nätverkets certifierade inkomstindex med siffror.";return}
            args.income_index=Number(incomeIndex.text.trim())
        }
        if(payoutMode){
            if(recoverOriginal){
                if(!protectedPayout.payout){message="Välj en bevarad utbetalning att återläsa.";return}
                args.payout=protectedPayout.payout
            }else{
                if(!numberText(allocationOffset.text)||!numberText(allocationLimit.text)){message="Ange ett fördelningsintervall med hela tal.";return}
                args.offset=Number(allocationOffset.text.trim());args.limit=Number(allocationLimit.text.trim())
            }
        }
        if(submitMode||verifyMode){
            if(!protectedPayout.payout){message="Välj en befintlig skyddad utbetalning i listan.";return}
            args.payout=protectedPayout.payout
        }
        if(verifyMode){
            if(!numberText(receiptOffset.text)||!numberText(receiptLimit.text)){message="Ange kvittosidans första betalning och antal med hela tal.";return}
            args.offset=Number(receiptOffset.text.trim());args.limit=Number(receiptLimit.text.trim())
        }
        message="Granskar åtgärden med kärnans verifierade underlag…"
        request("review",args)
    }
    function confirm(){
        if(busy||!review.review_id)return
        var identifier=review.review_id;review=({});message="Behandlar den uttryckligen godkända åtgärden…"
        request("confirm",{review_id:identifier})
    }
    function inspectIncome(){
        if(busy||reviewing||!selectedPool.pool||!numberText(incomeIndex.text))return
        request("status",{pool:selectedPool.pool,income_index:Number(incomeIndex.text.trim())})
    }
    function summaryText(){
        var value=review.summary||{},lines=["Pool: "+String(review.pool||"")]
        var labels={CREATE:"Skapa och öppna egen pool",OPEN:"Öppna befintlig egen pool",SHARE:"Dela via befintligt värdrelä",STOP_SHARE:"Sluta dela poolen",INCOME:"Registrera certifierad inkomst",PAYOUT:"Bevara skyddat utbetalningsoriginal",SUBMIT_PAYOUT:"Sänd det valda befintliga skyddade originalet en gång",VERIFY_PAYOUT:"Kontrollera det valda originalets certifierade kvitton"}
        lines.unshift(labels[review.mode]||"Granska poolåtgärd")
        var addresses={reward_address:"Belöningskonto",operator_address:"Operatör",account_address:"Signeringswallet"}
        for(var key in addresses)if(value[key])lines.push(addresses[key]+": "+address(value[key]))
        if(value.commission_bps!==undefined)lines.push("Provision: "+commission(value.commission_bps))
        if(value.producer_slot!==undefined)lines.push("Producent: "+String(Number(value.producer_slot)+1))
        var fields={income_index:"Inkomst",pool_income_index:"Inkomst",certified_income_atomic:"Certifierad inkomst i atomer",total_atomic:"Sammanlagt belopp i atomer",max_total_fee_atomic:"Högsta sammanlagda nätverksavgift i atomer",first_allocation:"Första fördelning",last_allocation_exclusive:"Slut på fördelningsintervall",first_payment:"Första betalning att kontrollera",last_payment_exclusive:"Slut på betalningssidan",payout:"Befintlig utbetalning"}
        for(var field in fields)if(value[field]!==undefined)lines.push(fields[field]+": "+String(value[field]))
        var outputs=value.outputs||value.payments||[]
        for(var i=0;i<outputs.length;i++){
            var row=outputs[i].body||outputs[i]
            lines.push("Till "+address(row.recipient||row.address)+" · "+String(row.amount_atomic||"0")+" atomer")
            if(row.max_fee_atomic!==undefined)lines.push("Högsta avgift för denna betalning: "+String(row.max_fee_atomic)+" atomer")
        }
        if(value.payout_stage)lines.push(payoutState(value.payout_stage))
        if(value.opens_producer===true)lines.push("Den befintliga registrerade producenten öppnas på noden.")
        if(value.pool_may_issue_block_jobs===true)lines.push("Poolen får dela ut blockarbetsuppdrag via värdreläet.")
        if(review.mode==="PAYOUT")lines.push("Godkännandet bevarar endast ett skyddat original. Ingen sändning eller automatisk omsändning sker.")
        if(review.mode==="SUBMIT_PAYOUT")lines.push("Godkänn högst ett sändningsförsök med exakt detta redan signerade original. Ingen ny betalning signeras och inget automatiskt återförsök sker. Ett sändningsbesked betyder inte betald.")
        if(review.mode==="VERIFY_PAYOUT")lines.push("Kontrollen läser en avgränsad sida med SDK-verifierade kvitton och sänder inga betalningar.")
        return lines.join("\n")
    }
    onVisibleChanged:{if(visible)refresh()}
    onSurfaceHostChanged:{if(visible)refresh()}
    Component.onCompleted:{if(visible)refresh()}
    Connections{target:root.surfaceHost;ignoreUnknownSignals:true;function onPoolOperatorUpdated(raw){root.apply(raw)}}

    component Info:Label{
        Layout.fillWidth:true
        font.family:"monospace";font.pixelSize:12
        color:RuntimeTheme.GGTheme.text;textFormat:Text.PlainText;wrapMode:Text.WrapAnywhere
    }
    component Choice:ComboBox{
        id:choice
        Layout.fillWidth:true
        font.family:"monospace";font.pixelSize:12
        enabled:!root.busy&&!root.reviewing
        contentItem:GGText{text:choice.displayText;font:choice.font;color:choice.enabled?RuntimeTheme.GGTheme.text:RuntimeTheme.GGTheme.dim;verticalAlignment:Text.AlignVCenter;elide:Text.ElideRight;leftPadding:8;rightPadding:26}
        background:Rectangle{color:RuntimeTheme.GGTheme.panel;border.width:1;border.color:choice.activeFocus?RuntimeTheme.GGTheme.muted:RuntimeTheme.GGTheme.dim;radius:2}
        delegate:ItemDelegate{
            required property var modelData
            width:choice.width
            contentItem:GGText{text:typeof modelData==="string"?modelData:modelData.account_profile?String(modelData.account_profile)+" · "+root.address(modelData.address):modelData.producer_slot!==undefined?"Producent "+String(Number(modelData.producer_slot)+1)+" · "+root.address(modelData.reward_address):modelData.payout?String(modelData.payout)+" · "+root.payoutState(modelData.stage||modelData.state):String(modelData.pool||modelData.label||"");font:choice.font;color:RuntimeTheme.GGTheme.text;elide:Text.ElideRight}
            background:Rectangle{color:parent.highlighted?RuntimeTheme.GGTheme.raised:RuntimeTheme.GGTheme.panel}
        }
    }
    RowLayout{
        Layout.fillWidth:true
        Info{text:"EGNA POOLER";font.bold:true;color:RuntimeTheme.GGTheme.bright}
        CryptoButton{objectName:"poolOperatorRefresh";text:"Uppdatera";enabled:!root.busy&&!root.reviewing;onClicked:root.refresh()}
    }
    Info{objectName:"poolOperatorReady";text:root.busy?"Arbetar…":root.status.ready===true?"Egen fullnod redo":"Inväntar verifierade nätverksbevis. Pågående pooldelning kan stoppas.";color:root.status.ready===true?RuntimeTheme.GGTheme.positive:RuntimeTheme.GGTheme.muted}
    Info{text:"Andelar är inte pengar. Operatören ansvarar för utbetalningarna; de är inte automatiska eller garanterade.";color:RuntimeTheme.GGTheme.muted}
    Info{visible:root.pools.length===0;text:"Ingen egen pool är öppen på den här noden.";color:RuntimeTheme.GGTheme.muted}
    Repeater{
        model:root.pools
        delegate:ColumnLayout{
            required property var modelData
            Layout.fillWidth:true;spacing:4
            Info{text:String(modelData.pool||modelData.name||"Pool")+(modelData.sharing===true?" · delas via värdreläet":" · delas inte")+" · provision "+root.commission((modelData.config||{}).commission_bps);font.bold:true}
            Info{text:"Belöningskonto: "+root.address((modelData.config||{}).reward_address|| (modelData.config||{}).reward_account)+"\nOperatör: "+root.address((modelData.config||{}).operator_address||(modelData.config||{}).operator)}
            Info{visible:!!modelData.error;text:root.errorText(modelData.error);color:RuntimeTheme.GGTheme.warning}
            Repeater{
                model:modelData.incomes||[]
                delegate:ColumnLayout{
                    required property var modelData
                    Layout.fillWidth:true;spacing:3
                    Info{text:"Inkomst "+String(modelData.income_index||"?")+" · epok "+String(modelData.epoch||"?")+" · certifierat "+String(modelData.certified_income_atomic||"?")+" atomer"}
                    Repeater{model:modelData.unpaid||[];delegate:Info{required property var modelData;text:"Kvar att betala: "+root.address(modelData.address||modelData.recipient)+" · "+String(modelData.amount_atomic||"0")+" atomer"}}
                    Repeater{model:modelData.retained_in_reward_account||[];delegate:Info{required property var modelData;text:"Behålls på belöningskontot: "+root.address(modelData.address)+" · "+String(modelData.amount_atomic||"0")+" atomer"}}
                    Repeater{model:modelData.payouts||[];delegate:Info{required property var modelData;text:"Utbetalning "+String(modelData.payout||"")+" · "+root.payoutState(modelData.stage||modelData.state)}}
                    Info{visible:modelData.fees_in_addition_to_worker_amounts===true;text:"Nätverksavgifter tillkommer utöver mottagarnas belopp.";color:RuntimeTheme.GGTheme.muted}
                    Info{visible:modelData.unpaid!==undefined&&(modelData.unpaid||[]).length===0;text:"Inga kvarvarande mottagarskulder registrerade för inkomsten."}
                }
            }
            Repeater{model:modelData.payouts||[];delegate:Info{required property var modelData;text:"Utbetalning "+String(modelData.payout||"")+" · "+root.payoutState(modelData.stage||modelData.state)}}
            Info{visible:modelData.history_complete===false;text:"En begränsad del av historiken visas. Ange ett exakt inkomstindex nedan för aktuella skulder.";color:RuntimeTheme.GGTheme.muted}
        }
    }
    Repeater{model:root.status.errors||[];delegate:Info{required property var modelData;text:root.errorText(modelData.error);color:RuntimeTheme.GGTheme.warning}}
    Rectangle{Layout.fillWidth:true;Layout.preferredHeight:1;color:RuntimeTheme.GGTheme.line}
    Info{text:"Åtgärd"}
    Choice{id:actionChoice;objectName:"poolOperatorAction";model:["Skapa egen pool","Öppna befintlig pool","Dela via värdrelä","Sluta dela poolen","Registrera certifierad inkomst","Granska / signera utbetalning","Sänd befintligt skyddat original","Kontrollera utbetalningskvitton"];onActivated:root.recoverOriginal=false}
    RowLayout{
        visible:root.pools.length>0
        CryptoButton{objectName:"poolOperatorSelectSubmit";text:"Sänd original";enabled:!root.busy&&!root.reviewing;onClicked:actionChoice.currentIndex=6}
        CryptoButton{objectName:"poolOperatorSelectVerify";text:"Kontrollera kvitton";enabled:!root.busy&&!root.reviewing;onClicked:actionChoice.currentIndex=7}
    }
    Info{visible:root.poolAccount;text:"Poolnamn"}
    CryptoField{id:poolName;objectName:"poolOperatorName";visible:root.poolAccount;Layout.fillWidth:true;maximumLength:32;placeholderText:"MinPool";enabled:!root.busy&&!root.reviewing}
    Info{visible:!root.poolAccount;text:"Egen öppen pool"}
    Choice{id:poolChoice;objectName:"poolOperatorPool";visible:!root.poolAccount;model:root.pools;textRole:"pool"}
    Info{visible:root.poolAccount||root.payoutMode||root.submitMode;text:"Poolens verifierade belöningswallet"}
    Choice{id:rewardChoice;objectName:"poolOperatorRewardWallet";visible:root.poolAccount||root.payoutMode||root.submitMode;model:root.wallets;displayText:root.wallet.account_profile?String(root.wallet.label||root.wallet.account_profile)+" · "+root.address(root.wallet.address):"Ingen verifierad wallet";textRole:"account_profile"}
    Info{visible:root.poolAccount;text:"Operatörens verifierade wallet"}
    Choice{id:operatorChoice;objectName:"poolOperatorWallet";visible:root.poolAccount;model:root.wallets;displayText:root.operatorWallet.account_profile?String(root.operatorWallet.label||root.operatorWallet.account_profile)+" · "+root.address(root.operatorWallet.address):"Ingen verifierad wallet";textRole:"account_profile"}
    Info{visible:root.poolAccount||root.mode==="SHARE"||root.submitMode;text:"Registrerad producent"}
    Choice{id:producerChoice;objectName:"poolOperatorProducer";visible:root.poolAccount||root.mode==="SHARE"||root.submitMode;model:root.producers;displayText:root.producer.producer_slot===undefined?"Ingen registrerad producent":"Producent "+String(Number(root.producer.producer_slot)+1)+" · "+root.address(root.producer.reward_address)}
    Info{visible:root.poolAccount;text:"Provision i baspunkter · 100 = 1 %"}
    CryptoField{id:provision;objectName:"poolOperatorCommission";visible:root.poolAccount;Layout.fillWidth:true;maximumLength:5;placeholderText:"Baspunkter";enabled:!root.busy&&!root.reviewing;inputMethodHints:Qt.ImhDigitsOnly}
    CryptoButton{objectName:"poolOperatorRecoverToggle";visible:root.payoutMode;text:root.recoverOriginal?"Återläs befintligt original ✓":"Återläs befintligt original";checkable:true;checked:root.recoverOriginal;enabled:!root.busy&&!root.reviewing;onClicked:root.recoverOriginal=!root.recoverOriginal}
    Info{visible:root.selectsPayout;text:"Bevarad utbetalning"}
    Choice{id:payoutChoice;objectName:"poolOperatorProtectedPayout";visible:root.selectsPayout;model:root.payouts;displayText:root.protectedPayout.payout?String(root.protectedPayout.payout)+" · "+root.payoutState(root.protectedPayout.stage||root.protectedPayout.state):"Ingen bevarad utbetalning";textRole:"payout"}
    Info{visible:root.needsIncome||root.pools.length>0;text:"Certifierat inkomstindex · anges från nätverkets faktiska kredit"}
    CryptoField{id:incomeIndex;objectName:"poolOperatorIncome";visible:root.needsIncome||root.pools.length>0;Layout.fillWidth:true;maximumLength:10;placeholderText:"Inkomstindex";enabled:!root.busy&&!root.reviewing;inputMethodHints:Qt.ImhDigitsOnly}
    CryptoButton{objectName:"poolOperatorLiabilities";visible:root.pools.length>0;text:"Visa skulder för inkomsten";enabled:!root.busy&&!root.reviewing&&!!root.selectedPool.pool&&root.numberText(incomeIndex.text);onClicked:root.inspectIncome()}
    ColumnLayout{
        visible:root.payoutMode&&!root.recoverOriginal;Layout.fillWidth:true;spacing:6
        Info{text:"Fördelningsintervall · kärnan granskar exakta mottagare, belopp och avgifter"}
        RowLayout{
            CryptoField{id:allocationOffset;objectName:"poolOperatorOffset";Layout.fillWidth:true;maximumLength:10;text:"0";placeholderText:"Första fördelning";enabled:!root.busy&&!root.reviewing;inputMethodHints:Qt.ImhDigitsOnly}
            CryptoField{id:allocationLimit;objectName:"poolOperatorLimit";Layout.fillWidth:true;maximumLength:4;text:"5000";placeholderText:"Antal";enabled:!root.busy&&!root.reviewing;inputMethodHints:Qt.ImhDigitsOnly}
        }
    }
    ColumnLayout{
        visible:root.verifyMode;Layout.fillWidth:true;spacing:6
        Info{text:"Kvittosida · första betalning och antal (högst 32)"}
        RowLayout{
            CryptoField{id:receiptOffset;objectName:"poolOperatorReceiptOffset";Layout.fillWidth:true;maximumLength:10;text:"0";placeholderText:"Första betalning";enabled:!root.busy&&!root.reviewing;inputMethodHints:Qt.ImhDigitsOnly}
            CryptoField{id:receiptLimit;objectName:"poolOperatorReceiptLimit";Layout.fillWidth:true;maximumLength:2;text:"32";placeholderText:"Antal";enabled:!root.busy&&!root.reviewing;inputMethodHints:Qt.ImhDigitsOnly}
        }
    }
    CryptoButton{objectName:"poolOperatorReview";text:"Granska åtgärden";enabled:(root.status.ready===true||root.mode==="STOP_SHARE"&&!!root.selectedPool.pool)&&!root.busy&&!root.reviewing;onClicked:root.prepare()}
    ColumnLayout{
        visible:root.reviewing;Layout.fillWidth:true;spacing:8
        Info{objectName:"poolOperatorReviewSummary";text:root.summaryText();color:RuntimeTheme.GGTheme.bright}
        RowLayout{
            CryptoButton{objectName:"poolOperatorConfirm";text:root.review.mode==="SUBMIT_PAYOUT"?"Ja, sänd en gång":root.review.mode==="VERIFY_PAYOUT"?"Ja, kontrollera kvitton":"Ja, godkänn åtgärden";primary:true;enabled:root.reviewing&&!root.busy;onClicked:root.confirm()}
            CryptoButton{objectName:"poolOperatorCancel";text:"Nej, avbryt";enabled:!root.busy;onClicked:root.clearReview()}
        }
    }
    Info{objectName:"poolOperatorResult";visible:root.message!=="";text:root.message;color:RuntimeTheme.GGTheme.muted}
    Info{objectName:"poolOperatorReceiptResult";visible:!!root.receiptResult.state;text:root.receiptText(root.receiptResult)}
    Info{text:"Förberedd, signerat original, sänt och certifierat betald är olika steg. Ett signerat original eller ett köbesked är inget betalningskvitto.";color:RuntimeTheme.GGTheme.muted}
}
