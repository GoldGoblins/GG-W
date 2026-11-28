import QtQuick
import QtQuick.Controls
import "." as RuntimeTheme
import "MarketFormat.js" as Format

Column {
    id: root
    objectName: "holderFeePanel"
    property var surfaceHost: null
    property var walletPosition: ({})
    property bool suspended: false
    property bool expanded: false
    property var pending: null
    property var certified: null
    property var review: null
    property string message: ""
    property string batchNumber: ""
    property real generation: -1
    property real resultRevision: 0
    property bool working: false
    readonly property string profile: String(walletPosition.profile || "")
    readonly property string address: String(walletPosition.address || "")
    readonly property string chainPrefix: "dagoblin-testnet:"
    readonly property string chain: String(walletPosition.chain_id || "")
    readonly property string genesisHash: chain.indexOf(chainPrefix) === 0 ? chain.slice(chainPrefix.length) : ""
    readonly property string accountKey: JSON.stringify([profile, genesisHash, address])
    readonly property string sourceKey: JSON.stringify([accountKey, generation])
    readonly property bool authorized: walletPosition.scope === "DAGOBLIN_TESTNET" && walletPosition.holder_actions === true
        && profile.length > 0 && /^[0-9a-f]{64}$/.test(genesisHash) && /^0x[0-9a-f]{64}$/.test(address)
        && surfaceHost && !!surfaceHost.participationStatus && !!surfaceHost.participationRequest
    readonly property bool busy: !!pending || working
    readonly property var original: certified ? certified.operation || ({}) : ({})
    readonly property var receipt: original.holder_credit || ({})
    readonly property bool credited: matchesWallet(receipt) && atomic(receipt.credited_atomic, true) && atomic(receipt.fee_atomic, false)
    readonly property bool otherAuthorization: original.submission_state === "OTHER_AUTHORIZATION_CONSUMED_NONCE"
    readonly property bool unsent: !credited && original.submission_state === "UNSENT" && atomic(original.amount_atomic, true)
    readonly property bool unresolved: !!original.batch_number && !credited && !unsent && !otherAuthorization
    readonly property bool ready: authorized && visible && expanded && generation >= 0 && !busy && !suspended
    readonly property bool canReview: ready && !!certified && !review && !unresolved
        && (unsent || (atomic(amount.text, true) && Format.compareExact(amount.text, certified.claimable_atomic) <= 0
            && (!feeCap.text || atomic(feeCap.text, false))))
    visible: authorized
    spacing: 8

    function atomic(value, positive) {
        return typeof value === "string" && /^(0|[1-9][0-9]{0,19})$/.test(value)
            && (!positive || value !== "0") && (value.length < 20 || value <= "18446744073709551615")
    }
    function atoms(value) {
        return Format.exactQuantity(value) + " atomer"
    }
    function decimalBatch(value) {
        if (typeof value === "number" && Number.isSafeInteger(value) && value > 0) value = String(value)
        return atomic(value, true) ? value : ""
    }
    function matchesWallet(result) {
        var sender = String(result.address || "")
        return result.genesis_hash === genesisHash && (sender === address || "0x" + sender === address)
            && (result.profile === undefined || result.profile === profile)
    }
    function reset() {
        pending = null
        certified = null
        review = null
        batchNumber = ""
        message = ""
        if (amount) amount.text = ""
        if (feeCap) feeCap.text = ""
    }
    function errorText(code) {
        if (/GG_LIGHT_/.test(code)) return "Den lokala webbverifieraren behöver byggas för den installerade kärnan."
        if (/HOLDER_FEES_INACTIVE/.test(code)) return "Avgiftsutdelningen är ännu inte aktiv på testnätet."
        if (/HOLDER_CLAIM_AMOUNT/.test(code)) return "Beloppet överstiger verifierad utdelning. Hämta status igen."
        if (/ALREADY_ATTEMPTED/.test(code)) return "Originalet har redan haft ett sändningsförsök. Kontrollera kvittot."
        if (/SOURCE_CHANGED|ACCOUNT_CHANGED|CERTIFICATE_CHANGED|STALE|REVIEW_EXPIRED|REVIEW_REQUIRED/.test(code))
            return "Granskningen gäller inte längre. Hämta aktuell status."
        if (/RELAY_UNAVAILABLE|CATCHING_UP|NODE_REQUIRED|NOT_CONNECTED|READY/.test(code))
            return "Inväntar en verifierad nod som kan ta emot anspråket."
        if (/FEE|REVIEW_FUNDS/.test(code)) return "Avgiften eller saldot kräver ett nytt underlag. Hämta status igen."
        if (/PENDING|ORIGINAL_CHANGED/.test(code)) return "Walleten har ett bevarat original. Kontrollera dess utfall."
        return "Åtgärden kunde inte slutföras. Hämta status för att kontrollera utfallet."
    }
    function resultText(state) {
        if (state === "MEMPOOL_ACCEPTED") return "Originalet finns i kön. Kontrollera kvittot när nätet har certifierat utfallet."
        if (state === "MEMPOOL_REJECTED") return "Kön avvisade originalet. Kontrollera kvittot innan du gör något mer."
        if (state === "WAIT_FOR_NODE_SYNC" || state === "STALE_WORK_NOT_BROADCAST")
            return "Originalet är bevarat. Hämta status när noden har synkat."
        return "Kontrollera originalets utfall via Hämta status."
    }
    function apply(raw, rejected) {
        var payload
        try { payload = typeof raw === "string" ? JSON.parse(raw) : raw } catch (_) { return }
        if (!payload || typeof payload !== "object") return
        var nextGeneration = (payload.status || {}).source_generation
        if (Number.isSafeInteger(nextGeneration) && nextGeneration >= 0 && nextGeneration !== generation) {
            if (generation >= 0) reset()
            generation = nextGeneration
            resultRevision = 0
        }
        var revision = payload.result_revision
        if (Number.isSafeInteger(revision) && revision >= 0) resultRevision = Math.max(resultRevision, revision)
        var work = payload.ui_operation || ({})
        working = work.state === "running"
        if (rejected || !pending || working || pending.source !== sourceKey || work.name !== pending.command) return
        if (!(revision > pending.revision) && work.state !== "error" && !payload.error) return
        var request = pending
        pending = null
        var result = payload.result || ({})
        if (work.state === "error" || payload.error || result.error || result.state === "ERROR" || result.state === "UNAVAILABLE") {
            if (request.action === "confirm" || request.action === "cancel") review = null
            message = errorText(String(revision > request.revision ? result.error || work.error || "" : work.error || ""))
            return
        }
        if (request.action === "cancel" && result.state === "CANCELLED") {
            review = null
            message = "Granskningen avbröts."
        } else if (result.profile === profile && matchesWallet(result) && request.action === "status"
                && result.state === "CERTIFIED_HOLDER_FEES" && atomic(result.claimable_atomic, false)
                && atomic(result.balance_atomic, false) && !!decimalBatch(result.certificate_height)) {
            certified = result
            batchNumber = decimalBatch((result.operation || {}).batch_number)
            message = ""
        } else if (result.profile === profile && matchesWallet(result) && request.action === "review" && result.state === "HOLDER_CLAIM_REVIEW"
                && /^[0-9a-f]{32}$/.test(result.review_id) && result.amount_atomic === request.amount
                && atomic(result.max_fee_atomic, false) && (!request.cap || result.max_fee_atomic === request.cap)) {
            review = result
            message = ""
        } else if (result.profile === profile && matchesWallet(result) && request.action === "confirm") {
            review = null
            batchNumber = decimalBatch(result.batch_number)
            message = resultText(result.state)
        } else if (result.profile === profile && matchesWallet(result) && request.action === "proof"
                && result.state === "PUBLIC_HOLDER_PROOF" && /^http:\/\/127\.0\.0\.1:[1-9][0-9]{0,4}\/$/.test(String(result.url || ""))) {
            if (!Qt.openUrlExternally(result.url)) message = "Beviskontrollen kunde inte öppnas."
        } else {
            review = null
            message = "Svaret gäller inte den aktuella granskningen. Hämta status igen."
        }
    }
    function refresh() {
        try { apply(surfaceHost.participationStatus("holder"), false) }
        catch (_) { message = "Utdelningsstatus kunde inte läsas." }
    }
    function request(action, args) {
        if (!ready) return false
        args.expected_generation = generation
        var command = "protocol.holder_wallet_" + action
        pending = {action: action, command: command, source: sourceKey, revision: resultRevision,
            amount: args.amount_atomic, cap: args.max_fee_atomic}
        try {
            var response = JSON.parse(surfaceHost.participationRequest("holder", action, JSON.stringify(args)))
            if (response.request_accepted === false) {
                pending = null
                apply(response, true)
                message = "Walleten arbetar. Försök igen när den pågående åtgärden är klar."
                return false
            }
            if (action === "confirm") {
                review = null
                batchNumber = ""
            }
            if (action === "status" || action === "confirm") certified = null
            message = ""
            apply(response, false)
            return true
        } catch (_) {
            pending = null
            if (action === "confirm") {
                review = null
                certified = null
                batchNumber = ""
            }
            message = "Åtgärdens status är okänd. Hämta status för att kontrollera utfallet."
            return false
        }
    }
    function walletArgs() {
        return {profile: profile, genesis_hash: genesisHash, address: address}
    }
    function checkStatus() {
        if (review) return
        var args = walletArgs()
        if (batchNumber && !credited && !otherAuthorization) args.batch_number = batchNumber
        request("status", args)
    }
    function prepareReview() {
        if (!canReview) return
        var args = walletArgs()
        args.amount_atomic = unsent ? original.amount_atomic : amount.text
        var cap = unsent ? original.max_fee_atomic : feeCap.text
        if (atomic(cap, false)) args.max_fee_atomic = cap
        request("review", args)
    }
    function cancelReview() {
        if (review) request("cancel", {review_id: review.review_id})
    }
    function toggle() {
        if (expanded) {
            cancelReview()
            expanded = false
            reset()
        } else {
            expanded = true
            refresh()
        }
    }

    onAccountKeyChanged: { expanded = false; reset() }
    onVisibleChanged: if (!visible) { expanded = false; reset() }
    Connections {
        target: root.surfaceHost
        ignoreUnknownSignals: true
        function onParticipationUpdated(kind, raw) {
            if (kind === "holder") root.apply(raw, false)
        }
    }

    Rectangle { width: parent.width; height: 1; color: RuntimeTheme.GGTheme.line }
    CryptoButton {
        objectName: "holderFeeToggle"
        text: root.expanded ? "Dölj avgiftsutdelning" : "Avgiftsutdelning"
        enabled: !root.busy && !root.suspended
        onClicked: root.toggle()
    }
    Column {
        width: parent.width
        spacing: 8
        visible: root.expanded
        Info {
            objectName: "holderFeeBalance"
            visible: !!root.certified
            text: root.certified ? "Upplupen utdelning · " + root.atoms(root.certified.claimable_atomic)
                + "\nDisponibelt saldo · " + root.atoms(root.certified.balance_atomic)
                + "\nCertifikathöjd · " + String(root.certified.certificate_height) : ""
        }
        Info {
            objectName: "holderFeeOutcome"
            visible: root.credited || root.otherAuthorization || root.unsent || root.unresolved
            text: root.credited ? "Verifierat kvitto · " + root.atoms(root.receipt.credited_atomic)
                + " · avgift " + root.atoms(root.receipt.fee_atomic)
                : root.otherAuthorization ? "Certifikatet visar att ett annat original förbrukade anspråkets nonce."
                : root.unsent ? "Bevarat osänt anspråk · " + root.atoms(root.original.amount_atomic)
                : "Ursprungligt anspråk bevarat. Kontrollera certifierat utfall."
        }
        CryptoButton {
            objectName: "holderFeeCheckStatus"
            text: root.batchNumber && !root.credited && !root.otherAuthorization ? "Kontrollera kvitto" : "Hämta verifierad status"
            enabled: root.ready && !root.review
            onClicked: root.checkStatus()
        }
        CryptoButton {
            objectName: "holderFeeOpenProof"
            visible: !!root.certified && !root.review
            enabled: root.ready
            text: root.credited ? "Verifiera kvittot i webbläsaren" : "Verifiera utdelningen i webbläsaren"
            onClicked: {
                var args = root.walletArgs()
                if (root.credited) args.batch_number = root.batchNumber
                root.request("proof", args)
            }
        }
        Column {
            width: parent.width
            spacing: 6
            visible: !!root.certified && root.certified.claimable_atomic !== "0"
                && !root.review && !root.unresolved && !root.unsent
            CryptoField {
                id: amount
                objectName: "holderFeeAmount"
                width: parent.width
                maximumLength: 20
                inputMethodHints: Qt.ImhDigitsOnly
                placeholderText: "Anspråksbelopp i atomer"
                Accessible.name: placeholderText
                enabled: root.ready
            }
            CryptoField {
                id: feeCap
                objectName: "holderFeeCap"
                width: parent.width
                maximumLength: 20
                inputMethodHints: Qt.ImhDigitsOnly
                placeholderText: "Avgiftstak i atomer (valfritt)"
                Accessible.name: placeholderText
                enabled: root.ready
            }
        }
        CryptoButton {
            objectName: "holderFeeReview"
            visible: !!root.certified && !root.review && !root.unresolved
                && (root.unsent || root.certified.claimable_atomic !== "0")
            text: root.unsent ? "Granska bevarat anspråk" : "Granska anspråk"
            enabled: root.canReview
            onClicked: root.prepareReview()
        }
        Column {
            width: parent.width
            spacing: 8
            visible: !!root.review
            Info {
                objectName: "holderFeeReviewSummary"
                text: root.review ? "Anspråk · " + root.atoms(root.review.amount_atomic)
                    + "\nHögsta avgift · " + root.atoms(root.review.max_fee_atomic) : ""
            }
            Flow {
                width: parent.width
                spacing: 6
                CryptoButton {
                    objectName: "holderFeeConfirm"
                    text: root.review && root.review.existing_original ? "Skicka bevarat anspråk" : "Signera och skicka"
                    primary: true
                    enabled: root.ready && !!root.review
                    onClicked: if (root.review) root.request("confirm", {review_id: root.review.review_id})
                }
                CryptoButton {
                    objectName: "holderFeeCancel"
                    text: "Avbryt"
                    enabled: root.ready && !!root.review
                    onClicked: root.cancelReview()
                }
            }
        }
        Info {
            objectName: "holderFeeMessage"
            visible: root.busy || root.message.length > 0
            text: root.busy ? "Inväntar noden …" : root.message
        }
    }

    component Info: Label {
        width: parent.width
        font.family: "monospace"
        font.pixelSize: 12
        color: RuntimeTheme.GGTheme.text
        wrapMode: Text.WrapAnywhere
        textFormat: Text.PlainText
    }
}
