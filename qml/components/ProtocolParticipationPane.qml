import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "." as RuntimeTheme

// Embedded drawer content. Shared core reviews own signing and submission.
ColumnLayout {
    id:root
    objectName:"protocolParticipationPane"
    property string kind:"producer"
    property var surfaceHost:null
    property var payload:({})
    property var status:({})
    property var review:({})
    property var certified:({})
    property var observed:({})
    property var lastProducerOriginal:({})
    property string message:""
    property string resultKey:""
    property bool requestPending:false
    property bool initialized:false
    property bool showPublicDetails:false
    property bool advancedCommittee:false
    property var committeeSelections:({})
    signal revealReview(Item panel)
    spacing:8
    readonly property bool producerMode:kind==="producer"
    readonly property var operation:payload.ui_operation||({})
    readonly property bool busy:requestPending||operation.state==="running"
    readonly property bool reviewing:!!review.review_id
    readonly property var wallets:status.wallets||[]
    readonly property var wallet:wallets[walletChoice.currentIndex]||({})
    readonly property var slots:status.slots||[]
    readonly property var slot:slots[slotChoice.currentIndex]||({})
    readonly property var validators:status.validators||[]
    readonly property var validator:validators[validatorChoice.currentIndex]||({})
    readonly property var proposals:status.proposals||[]
    readonly property var proposal:proposals[proposalChoice.currentIndex]||({})
    readonly property var governanceActions:["draft_upgrade","draft_committee","ballot","readiness","consent","submit","import","export","draft_holder_fees","draft_work_overlap"]
    readonly property string governanceAction:governanceActions[actionChoice.currentIndex]||"draft_upgrade"
    readonly property bool holderDraft:governanceAction==="draft_holder_fees"
    readonly property bool workOverlapDraft:governanceAction==="draft_work_overlap"
    readonly property bool activationDraft:governanceAction==="draft_upgrade"||holderDraft||workOverlapDraft
    readonly property bool draft:activationDraft||governanceAction==="draft_committee"
    readonly property bool holderDraftAvailable:status.holder_fees_draft_available===true
    readonly property bool workOverlapDraftAvailable:status.work_overlap_draft_available===true
    readonly property bool needsProposal:!draft&&governanceAction!=="import"
    readonly property bool needsValidator:["ballot","readiness","consent"].indexOf(governanceAction)>=0
    readonly property bool needsPath:governanceAction==="import"||governanceAction==="export"

    function address(value){var text=String(value||"");return !text||text.indexOf("0x")===0?text:"0x"+text}
    function sourceKey(){return JSON.stringify([kind,status.source_generation])}
    function digits(value){return /^(0|[1-9][0-9]*)$/.test(String(value).trim())}
    function plusSmall(value,amount){
        var text=String(value),carry=amount,result=""
        if(!digits(text))return ""
        for(var i=text.length-1;i>=0;i--){var total=Number(text.charAt(i))+carry;result=String(total%10)+result;carry=Math.floor(total/10)}
        return (carry?String(carry):"")+result
    }
    function holderProposal(value){return value.rule_schema==="gg.financial.wallet-fee-sharing.v1"}
    function holderSplitText(){return "90 % av avgifterna till blockproducenten · 10 % fördelas proportionellt efter verifierade walletsaldon."}
    function workOverlapProposal(value){return value.rule_schema==="gg.financial.producer-work-overlap.v1"}
    function workOverlapText(){return "Producentarbete från föregående epok kan godtas kort efter epokskiftet om det uppfyller båda epokernas arbetsmål."}
    function workOverlapDraftUnavailable(){
        if(certified.rule_upgrade_pending===true)return "Invänta aktiveringen av den föregående regeländringen."
        return "Förslaget om överlappande producentarbete är inte tillgängligt i aktuellt certifierat läge."
    }
    function holderDraftUnavailable(){
        if(certified.holder_fees_active===true)return "90/10-utdelningen är redan aktiv."
        if(certified.rule_upgrade_pending===true)return "Invänta aktiveringen av den föregående regeländringen."
        return "90/10-förslag är inte tillgängligt med aktuellt nätverksunderlag. Uppdatera certifierad status."
    }
    function proposalLabel(value){
        if(value.kind==="upgrade"){
            var label=holderProposal(value)?"90/10-utdelning · ":workOverlapProposal(value)?"Överlappande producentarbete · ":value.supply_expansion?"Utgivning på testnätet · ":""
            return label+"Protokoll "+String(value.from_version)+" → "+String(value.next_version)+" · aktivering "+String(value.activation_height)
        }
        if(value.kind==="committee")return "Kommittéförslag · giltigt till höjd "+String(value.expires_height)
        return "Bevarat förslag · kan inte användas i aktuellt nätverksläge"
    }
    function committeeSelected(candidate){
        var selected=committeeSelections[String((candidate.member||{}).validator_key||"")]
        return selected?selected.selected===true:candidate.existing===true
    }
    function committeePower(candidate){
        var selected=committeeSelections[String((candidate.member||{}).validator_key||"")]
        return selected?String(selected.power):String((candidate.member||{}).power||"1")
    }
    function setCommitteeMember(candidate,selected,power){
        var values=JSON.parse(JSON.stringify(committeeSelections))
        values[String((candidate.member||{}).validator_key||"")]={selected:selected,power:String(power)}
        committeeSelections=values
    }
    function committeeDraft(){
        var current=status.current_committee||({}),candidates=status.committee_candidates||[],members=[]
        for(var i=0;i<candidates.length;i++){
            var candidate=candidates[i]
            if(!committeeSelected(candidate))continue
            var power=committeePower(candidate).trim()
            if(!digits(power))throw new Error("Ange röstmakt med hela tal för varje vald medlem.")
            var member=JSON.parse(JSON.stringify(candidate.member));member.power=power;members.push(member)
        }
        members.sort(function(left,right){return left.validator_key<right.validator_key?-1:left.validator_key>right.validator_key?1:0})
        return {schema:current.schema,epoch:plusSmall(current.epoch,1),members:members}
    }
    function toggleCommitteeAdvanced(){
        if(busy||reviewing)return
        if(!advancedCommittee){
            try{committeeJson.text=JSON.stringify(committeeDraft(),null,2)}catch(error){message=String(error.message);return}
        }
        advancedCommittee=!advancedCommittee
    }
    function proposalText(value){
        if(!value||!value.kind)return ""
        var lines=[proposalLabel(value)]
        if(value.kind==="unavailable")return lines[0]
        lines.push("Röstmakt: "+String(value.approved_power||"0")+" av "+String(value.committee_power||"?")+" · röster "+String(value.ballots||0)+" · beredskap/samtycken "+String(value.consents||0))
        lines.push("Redo för inlämning enligt nätverkets regler: "+(value.submission_ready===true?"ja":"nej"))
        lines.push("Sista giltiga nätverkshöjd: "+String(value.expires_height))
        if(value.kind==="upgrade"){
            if(holderProposal(value))lines.push(holderSplitText())
            if(workOverlapProposal(value))lines.push(workOverlapText())
            if(value.supply_expansion){
                lines.push("Föreslaget utbudstak  "+String(value.supply_expansion.max_supply_atomic)+" atomer")
                var allocations=value.supply_expansion.allocations
                for(var allocation of allocations)lines.push(address(allocation.address)+"  +"+String(allocation.amount_atomic)+" atomer")
            }
            if(value.quorum_required_power!==undefined){
                lines.push("Krav: minst "+String(value.quorum_required_power)+" i röstmakt, mer än 2/3 av hela föregångarkommittén")
                lines.push("Både ja-röst och beredskap: "+String(value.approved_ready_power)+" · saknas till tröskeln: "+String(value.missing_ready_power)+". Samma signerare krävs för båda.")
            }
            var policy=value.wallet_registration||({})
            lines.push("Walletpolicy: arbetsfönster "+String(policy.max_work_heights||"?")+" höjder · högst "+String(policy.max_registrations_per_block||"?")+" registreringar per block")
            lines.push("Installerad verifierad källbindning matchar: "+(value.installed_source_matches===true?"ja":"nej"))
        }else{
            lines.push("Föreslagna medlemmar: "+String(((value.next_committee||{}).members||[]).length))
            var changes=value.committee_changes||[]
            for(var i=0;i<changes.length;i++)lines.push(String(changes[i].label)+": röstmakt "+String(changes[i].previous_power)+" → "+String(changes[i].proposed_power))
        }
        return lines.join("\n")
    }
    function certifiedText(){
        if(certified.state!=="CERTIFIED_GOVERNANCE")return "Hämta certifierad version och policy för aktuell nätverksstatus."
        var lines=["Aktiv regelversion: "+String(certified.version)+" · certifikathöjd "+String(certified.certificate_height),
                   "Walletregistrering aktiv: "+(certified.wallet_registration_active===true?"ja":"nej"),
                   "Kommitté: "+String(certified.committee_members)+" medlemmar · epok "+String(certified.committee_epoch),
                   "Uppgradering beslutad: "+(certified.upgrade_decided===true?"ja":"nej")+" · väntande kommittébeslut: "+(certified.pending_committee===true?"ja":"nej")]
        if(certified.state_height!==undefined)lines.push("Verifierad tillståndshöjd: "+String(certified.state_height))
        if(typeof certified.holder_fees_active==="boolean")lines.push("90/10-utdelning · "+(certified.holder_fees_active?"aktiv":"inaktiv"))
        if(certified.rule_upgrade_pending===true)lines.push("Nästa regelversion: "+String(certified.rule_upgrade_version)+" · aktivering vid tillståndshöjd "+String(certified.rule_upgrade_activation_height))
        var policy=certified.wallet_registration_policy
        if(policy)lines.push("Walletpolicy: arbetsfönster "+String(policy.max_work_heights)+" höjder · högst "+String(policy.max_registrations_per_block)+" registreringar per block")
        return lines.join("\n")
    }
    function errorText(value){
        var code=String(value||"")
        if(code==="GG_PAYMENT_NETWORK_UNVERIFIED")return "Inväntar ett färskt verifierat certifikat från nätverket."
        if(code.indexOf("HOLDER_FEES_DRAFT")>=0)return holderDraftUnavailable()
        if(code.indexOf("WORK_OVERLAP_DRAFT")>=0)return workOverlapDraftUnavailable()
        if(code.indexOf("UPGRADE_CONTEXT")>=0)return "Förslaget matchar inte aktuellt uppgraderingsläge. Uppdatera certifierad status; en väntande regeländring måste aktiveras före nästa förslag."
        if(code.indexOf("SUBMISSION_ALREADY_ATTEMPTED")>=0)return "Originalets sändning har redan försökts. Kontrollera certifierat utfall; inget skickas igen automatiskt."
        if(code.indexOf("SOURCE_CHANGED")>=0||code.indexOf("CERTIFICATE_CHANGED")>=0||code.indexOf("GENERATION")>=0)return "Noden eller nätverkets certifierade regler har ändrats. Granska åtgärden igen."
        if(code.indexOf("ACCOUNT_CHANGED")>=0||code.indexOf("ORIGINAL_CHANGED")>=0||code.indexOf("PENDING_ORIGINAL")>=0)return "Walletens bevarade original eller nonce har ändrats. Kontrollera utfallet och granska igen."
        if(code.indexOf("REVIEW")>=0)return "Granskningen gäller inte längre. Ett nytt uttryckligt godkännande krävs."
        if(code.indexOf("FULL_NODE")>=0||code.indexOf("OWNED_NODE")>=0)return "Anslut din egen fullnod och invänta verifierade nätverksbevis."
        if(code.indexOf("REGISTERED_WALLET")>=0)return "Välj en egen wallet med verifierad registrering."
        if(code.indexOf("ALREADY_REGISTERED")>=0)return "Producenten är redan registrerad. Kontrollera dess certifierade status."
        if(code.indexOf("QUORUM")>=0||code.indexOf("CONSENT")>=0)return "Förslaget saknar nätverkets nödvändiga röstmakt eller samtycken. Lokal administratörsbehörighet ersätter inte konsensus."
        if(code.indexOf("SIGNER")>=0||code.indexOf("OWNED_VALIDATOR")>=0||code.indexOf("VALIDATOR_PROFILE")>=0)return "Den valda egna validatorn är inte behörig för denna förslagsroll i aktuellt nätverksläge."
        if(code.indexOf("SOURCE_MISMATCH")>=0)return "Den installerade verifierade programversionen matchar inte förslaget."
        if(code.indexOf("PROPOSAL_CHANGED")>=0)return "Det offentliga förslaget har ändrats. Hämta och granska det igen."
        if(code.indexOf("PROPOSAL_LIMIT")>=0||code.indexOf("STORE_LIMIT")>=0)return "Den begränsade lokala förslagslagringen är full. Inget tidigare underlag rensas automatiskt."
        if(code.indexOf("EXPORT_PATH")>=0)return "Välj en ny offentlig målfil i en befintlig mapp."
        if(code.indexOf("CHANGE_BUDGET")>=0)return "Medlemsändringen överskrider nätverkets beslutade ändringsgräns."
        if(code.indexOf("READINESS")>=0)return "Förslaget saknar verifierad uppgraderingsberedskap enligt nätverkets regler."
        if(code.indexOf("LABEL")>=0)return "Ange ett producentnamn utan kontrolltecken, högst 96 UTF-8-byte."
        if(code.indexOf("FEE")>=0)return "Avgiftsunderlaget gäller inte längre. Granska åtgärdens exakta avgift igen."
        return "Åtgärden kunde inte genomföras. Kontrollera den verifierade anslutningen och dina val."
    }
    function resultText(value){
        var state=String(value.state||""),lines=[]
        if(state==="PUBLIC_PROPOSAL_SAVED")lines.push("Det offentliga förslaget och dess bevarade signaturer är sparade.",proposalText(value.proposal))
        else if(state==="PUBLIC_PROPOSAL_EXPORTED")lines.push("Den valda offentliga förslagsfilen är exporterad. Den innehåller inga privata nycklar.")
        else if(state==="REGISTERED")lines.push("Producentregistreringen är verifierad i nätverkets certifierade register.")
        else if(state==="NOT_REGISTERED")lines.push("Producenten saknar ännu verifierad registrering i nätverkets register.")
        else if(state==="MEMPOOL_ACCEPTED")lines.push("Nätverket tog emot originalet i kön. Utförandet är ännu inte certifierat.")
        else if(state==="MEMPOOL_REJECTED")lines.push("Kön avvisade sändningen. Kontrollera certifierat utfall; inget skickas igen automatiskt.")
        else if(state==="WORK_ATTEMPTS_FINISHED")lines.push("Arbetsbeviset hittades inte inom det valda antalet försök. Samma original finns kvar osänt.")
        else if(state==="WAIT_FOR_CERTIFIED_WORK_WINDOW")lines.push("Noden inväntar nästa verifierade arbetsfönster. Samma original finns kvar osänt.")
        else if(state==="WAIT_FOR_NODE_SYNC")lines.push("Noden håller på att synka. Samma original finns kvar osänt.")
        else if(state==="STALE_WORK_NOT_BROADCAST")lines.push("Arbetsfönstret ändrades före sändningen. Samma original finns kvar osänt.")
        else if(state==="CANCELLED")lines.push("Granskningen avbröts.")
        else if(state!=="CERTIFIED_GOVERNANCE")lines.push("Kontrollera certifierat utfall. Inget nytt försök sker automatiskt.")
        var receipt=value.operation
        if(receipt){
            if(receipt.receipt_verified===true){
                lines.push("Exakt original har verifierat kvitto vid certifikathöjd "+String(receipt.certificate_height)+".")
                if(receipt.operation_executed_asserted===true)lines.push(receipt.decision_certified===true?"Beslutet är certifierat. Aktuell protokollstatus visar när ändringen aktiveras.":"Producentregistreringen är certifierat utförd.")
                else lines.push("Kvittot bekräftar originalets utfall utan att påstå att åtgärden utfördes.")
                if(receipt.fee_atomic!==undefined&&receipt.fee_atomic!==null)lines.push("Verifierad nätverksavgift: "+String(receipt.fee_atomic)+" atomer")
            }else lines.push(receipt.state==="NO_GOVERNANCE_ORIGINAL_IN_SELECTED_BATCH"?"Den valda walleten har inget bevarat styrningsoriginal att verifiera här.":"Exakt original saknar ännu verifierat kvitto.")
        }
        if(value.proposal&&state==="CERTIFIED_GOVERNANCE")lines.push(proposalText(value.proposal))
        return lines.filter(function(line){return !!line}).join("\n")
    }
    function seedFields(){
        if(producerMode){if(!attempts.text&&status.default_attempts!==undefined)attempts.text=String(status.default_attempts);return}
        if(!expiresHeight.text&&status.height!==undefined)expiresHeight.text=plusSmall(status.height,100)
        if(!activationHeight.text&&status.height!==undefined)activationHeight.text=plusSmall(status.height,20)
        var policy=status.wallet_policy_template||({})
        if(!workHeights.text&&policy.max_work_heights!==undefined)workHeights.text=String(policy.max_work_heights)
        if(!registrationsPerBlock.text&&policy.max_registrations_per_block!==undefined)registrationsPerBlock.text=String(policy.max_registrations_per_block)
        if(!committeeJson.text&&status.current_committee){
            var next=JSON.parse(JSON.stringify(status.current_committee));next.epoch=plusSmall(next.epoch,1)
            committeeJson.text=JSON.stringify(next,null,2)
        }
    }
    function revealCurrentReview(){
        if(reviewing&&reviewPanel.visible&&reviewPanel.height>0)revealReview(reviewPanel)
    }
    onReviewingChanged:if(reviewing)Qt.callLater(root.revealCurrentReview)
    function apply(raw){
        var value
        try{value=typeof raw==="string"?JSON.parse(raw):raw}catch(_){message="Deltagandestatus kunde inte läsas.";return}
        if(!value||typeof value!=="object")return
        var before=sourceKey(),previousProposal=String(proposal.proposal_id||""),previousWallet=String(wallet.profile||"")
        payload=value
        if(value.status&&typeof value.status==="object")status=value.status
        var changedSource=before!==sourceKey()
        if(changedSource){
            review=({});observed=({});certified=({});lastProducerOriginal=({});message="";showPublicDetails=false;advancedCommittee=false;committeeSelections=({})
            activationHeight.text="";expiresHeight.text="";workHeights.text="";registrationsPerBlock.text="";committeeJson.text=""
        }
        for(var i=0;i<proposals.length;i++)if(proposals[i].proposal_id===previousProposal){proposalChoice.currentIndex=i;break}
        for(var j=0;j<wallets.length;j++)if(wallets[j].profile===previousWallet){walletChoice.currentIndex=j;break}
        if(status.certified_status)certified=status.certified_status
        seedFields()
        var result=value.result||({}),key=String(value.result_revision===undefined?JSON.stringify(result):value.result_revision)
        if(key!==resultKey){
            resultKey=key
            if(result.error){review=({});message=errorText(result.error)}
            else if(!changedSource&&(result.state==="PRODUCER_REGISTRATION_REVIEW"||result.state==="GOVERNANCE_REVIEW")){review=result;showPublicDetails=false;message="Granska effekten och avgiften innan du godkänner."}
            else if(changedSource&&(result.state==="PRODUCER_REGISTRATION_REVIEW"||result.state==="GOVERNANCE_REVIEW"))message="Anslutningen har ändrats. Granska åtgärden igen."
            else if(result.state){
                review=({});observed=result;message=resultText(result)
                if(result.state==="CERTIFIED_GOVERNANCE")certified=result
                if(producerMode&&result.profile&&result.batch_number&&lastProducerOriginal.profile===result.profile)lastProducerOriginal={profile:result.profile,producer_slot:lastProducerOriginal.producer_slot,batch_number:result.batch_number}
            }
        }
        if(value.error)message=errorText(value.error)
    }
    function refresh(){if(initialized&&surfaceHost&&surfaceHost.participationStatus&&!busy)apply(surfaceHost.participationStatus(kind))}
    function request(action,args){
        if(!surfaceHost||!surfaceHost.participationRequest||busy)return false
        args.expected_generation=status.source_generation===undefined?0:status.source_generation
        requestPending=true
        try{apply(surfaceHost.participationRequest(kind,action,JSON.stringify(args)));return payload.request_accepted!==false}
        finally{requestPending=false}
    }
    function prepare(){
        if(busy||reviewing)return
        var args={}
        if(producerMode){
            if(!wallet.profile||slot.producer_slot===undefined||slot.registered!==false){message="Välj en egen verifierad wallet och en ännu inte registrerad producentslot.";return}
            if(!producerLabel.text.trim()||!digits(attempts.text)){message="Ange producentnamn och antal engångsförsök.";return}
            args={profile:wallet.profile,producer_slot:slot.producer_slot,label:producerLabel.text.trim(),platform:platformChoice.currentText,attempts:Number(attempts.text.trim())}
            if(feeCap.text.trim()){
                if(!digits(feeCap.text)){message="Ange högsta nätverksavgift i hela atomära enheter.";return}
                args.max_fee_atomic=feeCap.text.trim()
            }
        }else{
            args.action=governanceAction
            if(needsProposal){
                if(!proposal.proposal_id||proposal.kind==="unavailable"){message="Välj ett lokalt offentligt förslag som gäller i aktuellt nätverksläge.";return}
                args.proposal_id=proposal.proposal_id
            }
            if(needsValidator){if(!validator.profile){message="Välj en egen befintlig validator.";return};args.profile=validator.profile}
            if(governanceAction==="submit"){
                if(!wallet.profile){message="Välj en egen registrerad avgiftswallet.";return}
                args.funding_profile=wallet.profile
                if(feeCap.text.trim()){
                    if(!digits(feeCap.text)){message="Ange högsta nätverksavgift i hela atomära enheter.";return}
                    args.max_fee_atomic=feeCap.text.trim()
                }
            }
            if(needsPath){if(!publicPath.text.trim()){message="Välj den offentliga förslagsfilens sökväg.";return};args.path=publicPath.text.trim()}
            if(draft){
                if(holderDraft&&!holderDraftAvailable){message=holderDraftUnavailable();return}
                if(workOverlapDraft&&!workOverlapDraftAvailable){message=workOverlapDraftUnavailable();return}
                if(!digits(expiresHeight.text)){message="Ange förslagets sista giltiga nätverkshöjd.";return}
                args.expires_height=expiresHeight.text.trim()
                if(activationDraft){
                    if(!digits(activationHeight.text)){message="Ange aktiveringshöjd med hela tal.";return}
                    args.activation_height=activationHeight.text.trim()
                }
                if(governanceAction==="draft_upgrade"){
                    if(!digits(workHeights.text)||!digits(registrationsPerBlock.text)){message="Ange walletpolicy med hela tal.";return}
                    args.wallet_registration=JSON.parse(JSON.stringify(status.wallet_policy_template||{}))
                    args.wallet_registration.max_work_heights=workHeights.text.trim()
                    args.wallet_registration.max_registrations_per_block=registrationsPerBlock.text.trim()
                }else if(governanceAction==="draft_committee"){
                    if(advancedCommittee){
                        if(committeeJson.length>20000){message="Det avancerade offentliga kommittéunderlaget får vara högst 20 000 tecken.";return}
                        try{args.next_committee=JSON.parse(committeeJson.text)}catch(_){message="Kommittéunderlaget måste vara giltig offentlig JSON.";return}
                    }else{
                        try{args.next_committee=committeeDraft()}catch(error){message=String(error.message);return}
                    }
                }
            }
        }
        message=holderDraft?"Hämtar kärnans granskning av 90/10-förslaget…":"Hämtar kärnans granskning av exakt åtgärd och avgift…"
        request("review",args)
    }
    function confirm(){
        if(busy||!review.review_id)return
        var identifier=review.review_id
        if(producerMode)lastProducerOriginal={profile:review.profile,producer_slot:review.producer_slot}
        review=({});message="Behandlar den uttryckligen godkända engångsåtgärden…"
        request("confirm",{review_id:identifier})
    }
    function cancel(){
        if(busy||!review.review_id)return
        var identifier=review.review_id;review=({});request("cancel",{review_id:identifier})
    }
    function observeProducer(){
        if(busy||reviewing||slot.producer_slot===undefined)return
        var args={producer_slot:slot.producer_slot}
        if(wallet.profile)args.profile=wallet.profile
        if(lastProducerOriginal.producer_slot===slot.producer_slot&&lastProducerOriginal.profile===wallet.profile&&lastProducerOriginal.batch_number)args.batch_number=lastProducerOriginal.batch_number
        request("status",args)
    }
    function observeGovernance(which){
        if(busy||reviewing)return
        var args={}
        if(which==="proposal"){if(!proposal.proposal_id)return;args.proposal_id=proposal.proposal_id}
        if(which==="wallet"){if(!wallet.profile)return;args.profile=wallet.profile}
        request("status",args)
    }
    function reviewText(){
        if(!review.review_id)return ""
        var lines=[]
        if(producerMode){
            lines.push("Registrera producent "+String(Number(review.producer_slot)+1)+": "+String(review.label)+" · "+String(review.platform),"Belöningswallet: "+address(review.reward_address),"Lokalt engångsarbete: högst "+String(review.work_attempts)+" försök · högst "+String(review.maximum_broadcast_attempts)+" sändning.")
        }else{
            var labels={draft_upgrade:"Spara offentligt uppgraderingsförslag",draft_committee:"Spara offentligt kommittéförslag",ballot:"Signera egen röst",readiness:"Signera egen lokal uppgraderingsberedskap",consent:"Signera eget medlemssamtycke",submit:"Signera avgiftsmandat och lämna in exakt förslag",import:"Importera offentligt förslag",export:"Exportera offentligt förslag",draft_holder_fees:"Spara offentligt 90/10-förslag",draft_work_overlap:"Spara offentligt förslag om överlappande producentarbete"}
            lines.push(labels[review.action]||"Granska styrningsåtgärd",proposalText(review.proposal))
            if(review.funding_address)lines.push("Avgiftswallet: "+address(review.funding_address))
            if(review.signer_label)lines.push("Egen signerande validator: "+String(review.signer_label))
            if(review.path)lines.push("Vald offentlig fil: "+String(review.path))
            if(review.action==="readiness")lines.push("Beredskapen gäller din lokalt verifierade programbindning och ditt operatörsintyg.")
            if(review.signatures_will_be_created===true)lines.push("Godkännandet skapar den valda rollens signatur i skyddad lokal lagring.")
            if(review.network_submission===true)lines.push("Högst "+String(review.maximum_broadcast_attempts)+" sändningsförsök med exakt original. Inget automatiskt återförsök sker.")
            else if(review.action==="draft_holder_fees"||review.action==="draft_work_overlap")lines.push("Förslaget sparas osignerat. Röst, beredskap och inlämning görs i egna steg.")
            else lines.push("Åtgärden sänder inte förslaget till nätverket.")
        }
        if(review.continues_unsent_original===true)lines.push("Det tidigare signerade exakta originalet bevaras. Det har inget tidigare sändningsförsök.")
        lines.push("Nätverksavgift: högst "+String(review.max_fee_atomic||"0")+" atomer · tokenöverföring: "+String(review.amount_transferred_atomic||"0")+" atomer.")
        lines.push(producerMode?"Registreringen ger producentbehörighet. Kontinuerlig mining och ändrad rösträtt ingår inte.":"Nätverkets befintliga konsensusregler avgör beslut och aktivering. Lokal administratörsbehörighet ger inget ensidigt beslut.")
        return lines.join("\n")
    }
    onVisibleChanged:{if(visible)refresh()}
    onSurfaceHostChanged:{if(visible)refresh()}
    onKindChanged:{status=({});review=({});certified=({});observed=({});lastProducerOriginal=({});committeeSelections=({});advancedCommittee=false;resultKey="";if(visible)refresh()}
    Component.onCompleted:{initialized=true;if(visible)refresh()}
    Connections{target:root.surfaceHost;ignoreUnknownSignals:true;function onParticipationUpdated(updatedKind,raw){if(updatedKind===root.kind)root.apply(raw)}}

    component Info:Label{
        Layout.fillWidth:true;font.family:"monospace";font.pixelSize:12
        color:RuntimeTheme.GGTheme.text;textFormat:Text.PlainText;wrapMode:Text.WrapAnywhere
    }
    component Choice:ComboBox{
        id:choice
        Layout.fillWidth:true;font.family:"monospace";font.pixelSize:12
        enabled:!root.busy&&!root.reviewing
        contentItem:GGText{text:choice.displayText;textFormat:Text.PlainText;font:choice.font;color:choice.enabled?RuntimeTheme.GGTheme.text:RuntimeTheme.GGTheme.dim;verticalAlignment:Text.AlignVCenter;elide:Text.ElideRight;leftPadding:8;rightPadding:26}
        background:Rectangle{color:RuntimeTheme.GGTheme.panel;border.width:1;border.color:choice.activeFocus?RuntimeTheme.GGTheme.muted:RuntimeTheme.GGTheme.dim;radius:2}
        delegate:ItemDelegate{
            required property var modelData
            width:choice.width
            contentItem:GGText{text:typeof modelData==="string"?modelData:modelData.kind?root.proposalLabel(modelData):modelData.address?String(modelData.label||"Wallet")+" · "+root.address(modelData.address):String(modelData.label||"");textFormat:Text.PlainText;font:choice.font;color:RuntimeTheme.GGTheme.text;elide:Text.ElideRight}
            background:Rectangle{color:parent.highlighted?RuntimeTheme.GGTheme.raised:RuntimeTheme.GGTheme.panel}
        }
    }
    component PublicText:TextArea{
        Layout.fillWidth:true;color:RuntimeTheme.GGTheme.text;placeholderTextColor:RuntimeTheme.GGTheme.muted
        font.family:"monospace";font.pixelSize:11;selectByMouse:true;wrapMode:TextEdit.WrapAnywhere
        background:Rectangle{color:RuntimeTheme.GGTheme.canvas;border.width:1;border.color:RuntimeTheme.GGTheme.dim;radius:2}
    }
    RowLayout{
        Layout.fillWidth:true
        Info{text:root.producerMode?"PRODUCENTREGISTRERING":"STYRNING OCH PROTOKOLL";font.bold:true;color:RuntimeTheme.GGTheme.bright}
        CryptoButton{objectName:"participationRefresh";text:"Uppdatera";enabled:!root.busy&&!root.reviewing;onClicked:root.refresh()}
    }
    Info{visible:root.busy;text:"Arbetar…";color:RuntimeTheme.GGTheme.muted}
    Info{visible:!root.producerMode;objectName:"participationCertifiedPolicy";text:root.certifiedText()}
    CryptoButton{visible:!root.producerMode;objectName:"participationPolicyStatus";text:"Hämta certifierad policy";enabled:!root.busy&&!root.reviewing;onClicked:root.observeGovernance("policy")}
    Info{visible:root.producerMode;text:"Välj din befintliga verifierade wallet och en ledig producentplats. Registreringen utför ett avgränsat försök och startar ingen kontinuerlig mining.";color:RuntimeTheme.GGTheme.muted}
    Info{text:root.producerMode?"Egen verifierad belöningswallet":"Egen verifierad wallet för avgift eller kvittokontroll"}
    Choice{id:walletChoice;objectName:"participationWallet";model:root.wallets;textRole:"label";displayText:root.wallet.profile?String(root.wallet.label||"Wallet")+" · "+root.address(root.wallet.address):"Ingen verifierad egen wallet"}
    Info{visible:root.producerMode;text:"Producentplats"}
    Choice{id:slotChoice;objectName:"participationProducerSlot";visible:root.producerMode;model:root.slots;textRole:"label";displayText:root.slot.producer_slot===undefined?"Ingen producentplats":String(root.slot.label||"Producent")+(root.slot.registered===true?" · registrerad":root.slot.registered===false?" · ledig":" · inte verifierad")}
    ColumnLayout{
        visible:root.producerMode;Layout.fillWidth:true;spacing:7
        Info{text:"Producentnamn"}
        CryptoField{id:producerLabel;objectName:"participationProducerName";Layout.fillWidth:true;maximumLength:96;placeholderText:"Namn på producenten";enabled:!root.busy&&!root.reviewing}
        Info{text:"Plattform"}
        Choice{id:platformChoice;objectName:"participationProducerPlatform";model:root.status.platforms||[]}
        Info{text:"Högsta antal lokala engångsförsök"}
        CryptoField{id:attempts;objectName:"participationProducerAttempts";Layout.fillWidth:true;maximumLength:7;inputMethodHints:Qt.ImhDigitsOnly;enabled:!root.busy&&!root.reviewing}
        CryptoButton{objectName:"participationProducerStatus";text:"Kontrollera registrering / kvitto";enabled:!root.busy&&!root.reviewing&&root.slot.producer_slot!==undefined;onClicked:root.observeProducer()}
    }
    ColumnLayout{
        visible:!root.producerMode;Layout.fillWidth:true;spacing:7
        Info{text:"Åtgärd"}
        Choice{id:actionChoice;objectName:"participationGovernanceAction";model:["Skapa uppgraderingsförslag","Skapa kommittéförslag","Signera egen röst","Signera lokal beredskap","Signera eget medlemssamtycke","Lämna in färdigt förslag","Importera offentlig förslagsfil","Exportera offentlig förslagsfil","Skapa förslag om 90/10-utdelning","Skapa förslag om överlappande producentarbete"]}
        Info{objectName:"participationHolderFeesSplit";visible:root.holderDraft;text:root.holderSplitText()}
        Info{objectName:"participationHolderFeesUnavailable";visible:root.holderDraft&&!root.holderDraftAvailable;text:root.holderDraftUnavailable();color:RuntimeTheme.GGTheme.warning}
        Info{visible:root.workOverlapDraft;text:root.workOverlapText()}
        Info{visible:root.workOverlapDraft&&!root.workOverlapDraftAvailable;text:root.workOverlapDraftUnavailable();color:RuntimeTheme.GGTheme.warning}
        Info{visible:root.proposals.length>0;text:"Lokalt offentligt förslag"}
        Choice{id:proposalChoice;objectName:"participationProposal";visible:root.proposals.length>0;model:root.proposals;displayText:root.proposal.kind?root.proposalLabel(root.proposal):"Inget lokalt offentligt förslag"}
        Info{visible:!!root.proposal.kind;text:root.proposalText(root.proposal)}
        CryptoButton{objectName:"participationProposalStatus";visible:!!root.proposal.proposal_id;text:"Kontrollera förslagets status";enabled:!root.busy&&!root.reviewing;onClicked:root.observeGovernance("proposal")}
        Info{visible:root.needsValidator;text:"Egen befintlig validator"}
        Choice{id:validatorChoice;objectName:"participationValidator";visible:root.needsValidator;model:root.validators;textRole:"label";displayText:root.validator.profile?String(root.validator.label):"Ingen egen validator tillgänglig"}
        Info{visible:root.draft;text:"Sista giltiga nätverkshöjd"}
        CryptoField{id:expiresHeight;objectName:"participationExpiresHeight";visible:root.draft;Layout.fillWidth:true;maximumLength:20;inputMethodHints:Qt.ImhDigitsOnly;enabled:!root.busy&&!root.reviewing}
        Info{visible:root.activationDraft;text:"Föreslagen aktiveringshöjd · tillståndshöjd"}
        CryptoField{id:activationHeight;objectName:"participationActivationHeight";visible:root.activationDraft;Layout.fillWidth:true;maximumLength:20;inputMethodHints:Qt.ImhDigitsOnly;enabled:!root.busy&&!root.reviewing}
        ColumnLayout{
            visible:root.governanceAction==="draft_upgrade";Layout.fillWidth:true;spacing:7
            Info{text:"Walletregistrering · arbetsfönster i höjder"}
            CryptoField{id:workHeights;objectName:"participationRegistrationWorkHeights";Layout.fillWidth:true;maximumLength:5;inputMethodHints:Qt.ImhDigitsOnly;enabled:!root.busy&&!root.reviewing}
            Info{text:"Högsta antal walletregistreringar per block"}
            CryptoField{id:registrationsPerBlock;objectName:"participationRegistrationsPerBlock";Layout.fillWidth:true;maximumLength:2;inputMethodHints:Qt.ImhDigitsOnly;enabled:!root.busy&&!root.reviewing}
            Info{text:"Arbetsmålet och källbindningen hämtas från nätverkets verifierade underlag.";color:RuntimeTheme.GGTheme.muted}
        }
        Info{visible:root.activationDraft;text:"SDK-certifikatets höjd ligger ett steg före tillståndshöjden. Ett nytt förslag väntar tills föregående regeländring aktiverats.";color:RuntimeTheme.GGTheme.muted}
        ColumnLayout{
            visible:root.governanceAction==="draft_committee";Layout.fillWidth:true;spacing:7
            Info{text:"Välj medlemmar och ange föreslagen röstmakt. Nuvarande medlemmar är förvalda. Nätverkets kärna verifierar medlemskap, ändringsgränser och kvorum.";color:RuntimeTheme.GGTheme.muted}
            ColumnLayout{
                visible:!root.advancedCommittee;Layout.fillWidth:true;spacing:6
                Info{visible:(root.status.committee_candidates||[]).length===0;text:"Inga verifierade medlemsval är tillgängliga. Uppdatera nätverksunderlaget.";color:RuntimeTheme.GGTheme.muted}
                Repeater{
                    model:root.status.committee_candidates||[]
                    delegate:RowLayout{
                        required property var modelData
                        Layout.fillWidth:true;spacing:7
                        CheckBox{
                            id:memberIncluded
                            Layout.fillWidth:true
                            text:String(modelData.label||"Medlem")
                            checked:root.committeeSelected(modelData)
                            enabled:!root.busy&&!root.reviewing
                            onClicked:root.setCommitteeMember(modelData,checked,memberPower.text)
                            indicator:Rectangle{
                                implicitWidth:16;implicitHeight:16;x:memberIncluded.leftPadding;y:(memberIncluded.height-height)/2
                                color:RuntimeTheme.GGTheme.canvas;border.width:1;border.color:memberIncluded.activeFocus?RuntimeTheme.GGTheme.muted:RuntimeTheme.GGTheme.dim;radius:2
                                GGText{anchors.centerIn:parent;text:memberIncluded.checked?"✓":"";color:RuntimeTheme.GGTheme.bright;font.pixelSize:12}
                            }
                            contentItem:GGText{text:memberIncluded.text;textFormat:Text.PlainText;font.family:"monospace";font.pixelSize:12;color:memberIncluded.enabled?RuntimeTheme.GGTheme.text:RuntimeTheme.GGTheme.dim;leftPadding:memberIncluded.indicator.width+memberIncluded.spacing;verticalAlignment:Text.AlignVCenter;elide:Text.ElideRight}
                        }
                        CryptoField{
                            id:memberPower
                            Layout.preferredWidth:88;maximumLength:80
                            text:root.committeePower(modelData);placeholderText:"Röstmakt"
                            Accessible.name:"Föreslagen röstmakt för "+String(modelData.label||"medlem")
                            enabled:!root.busy&&!root.reviewing&&root.committeeSelected(modelData)
                            inputMethodHints:Qt.ImhDigitsOnly
                            onTextEdited:root.setCommitteeMember(modelData,root.committeeSelected(modelData),text)
                        }
                    }
                }
            }
            CryptoButton{objectName:"participationCommitteeAdvancedToggle";text:root.advancedCommittee?"Använd medlemsvalen":"Avancerat: använd offentlig JSON";enabled:!root.busy&&!root.reviewing;onClicked:root.toggleCommitteeAdvanced()}
            Info{visible:root.advancedCommittee;text:"Avancerat läge använder offentlig JSON i stället för medlemsvalen (högst 20 000 tecken). Underlaget förfylls från valda medlemmar och nästa epok. Inga privata nycklar hör hemma här.";color:RuntimeTheme.GGTheme.muted}
            ScrollView{
                visible:root.advancedCommittee
                Layout.fillWidth:true;Layout.preferredHeight:180;clip:true
                ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
                PublicText{id:committeeJson;objectName:"participationCommitteeJson";enabled:!root.busy&&!root.reviewing;placeholderText:"Offentligt kommittéförslag"}
            }
            Info{visible:root.advancedCommittee&&committeeJson.length>20000;text:"Underlaget är för långt. Granskning kräver högst 20 000 tecken.";color:RuntimeTheme.GGTheme.warning}
        }
        Info{visible:root.needsPath;text:root.governanceAction==="import"?"Sökväg till offentlig förslagsfil att importera":"Sökväg till ny offentlig målfil att exportera"}
        CryptoField{id:publicPath;objectName:"participationPublicPath";visible:root.needsPath;Layout.fillWidth:true;maximumLength:1024;placeholderText:"Välj offentlig fil via dess sökväg";enabled:!root.busy&&!root.reviewing}
        CryptoButton{objectName:"participationGovernanceReceipt";text:"Kontrollera eget styrningskvitto";enabled:!root.busy&&!root.reviewing&&!!root.wallet.profile;onClicked:root.observeGovernance("wallet")}
        Info{text:"Röster, beredskap och samtycken följer nätverkets befintliga roller och kvorum. Lokal adminbehörighet ändrar ingen rösträtt.";color:RuntimeTheme.GGTheme.muted}
    }
    Info{visible:root.producerMode||root.governanceAction==="submit";text:"Valfri avgiftsgräns i atomer · lämna tomt för kärnans granskningsbelopp"}
    CryptoField{id:feeCap;objectName:"participationFeeCap";visible:root.producerMode||root.governanceAction==="submit";Layout.fillWidth:true;maximumLength:80;placeholderText:"Avgiftsgräns (valfri)";inputMethodHints:Qt.ImhDigitsOnly;enabled:!root.busy&&!root.reviewing}
    CryptoButton{objectName:"participationReview";text:root.producerMode?"Granska registreringen":"Granska styrningsåtgärden"
        enabled:!root.busy&&!root.reviewing&&(root.producerMode?root.slot.registered===false&&!!root.wallet.profile:
            !!root.status.state&&(!root.holderDraft||root.holderDraftAvailable)&&(!root.workOverlapDraft||root.workOverlapDraftAvailable))
        onClicked:root.prepare()}
    ColumnLayout{
        id:reviewPanel
        visible:root.reviewing;Layout.fillWidth:true;spacing:8
        onHeightChanged:if(root.reviewing)Qt.callLater(root.revealCurrentReview)
        Info{objectName:"participationReviewSummary";text:root.reviewText();color:RuntimeTheme.GGTheme.bright}
        CryptoButton{objectName:"participationPublicDetailsToggle";visible:!root.producerMode&&(root.review.proposal||{}).kind==="committee";text:root.showPublicDetails?"Dölj offentliga medlemsuppgifter":"Visa exakta offentliga medlemsuppgifter";enabled:!root.busy;onClicked:root.showPublicDetails=!root.showPublicDetails}
        ScrollView{
            visible:root.showPublicDetails&&!root.producerMode&&(root.review.proposal||{}).kind==="committee"
            Layout.fillWidth:true;Layout.preferredHeight:180;clip:true
            ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
            PublicText{objectName:"participationPublicReviewDetails";readOnly:true;text:JSON.stringify(((root.review.proposal||{}).next_committee)||{},null,2)}
        }
        RowLayout{
            CryptoButton{objectName:"participationConfirm";text:"Godkänn åtgärden";primary:true;enabled:root.reviewing&&!root.busy;onClicked:root.confirm()}
            CryptoButton{objectName:"participationCancel";text:"Avbryt";enabled:!root.busy;onClicked:root.cancel()}
        }
    }
    Info{objectName:"participationResult";visible:root.message!=="";text:root.message;color:RuntimeTheme.GGTheme.muted}
    Info{text:"Ett köbesked är inget utförandekvitto. Status läser certifierat utfall och sänder aldrig om ett original.";color:RuntimeTheme.GGTheme.muted}
}
