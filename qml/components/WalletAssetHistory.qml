import QtQuick
import QtQuick.Controls
import "." as RuntimeTheme
import "MarketFormat.js" as Format

Column {
    id: root
    objectName: "walletAssetHistory"
    property var surfaceHost: null
    property var walletPosition: ({})
    property Flickable scrollArea: null
    property bool suspended: false
    property var rows: []
    property var cursor: null
    property var selectedTransaction: null
    property var pending: null
    property real resultRevision: -1
    property bool laneBusy: false
    property bool deferredLoad: false
    property string message: ""
    property string coverage: ""
    readonly property string chainId: String(walletPosition.chain_id || "")
    readonly property string assetId: String(walletPosition.asset_id || "")
    readonly property string address: String(walletPosition.address || "")
    readonly property string symbol: String(walletPosition.symbol || "")
    readonly property string positionKey: JSON.stringify([chainId, assetId, address])
    readonly property bool dagoblin: walletPosition.scope === "DAGOBLIN_TESTNET"
    readonly property bool supported: chainId !== "" && assetId !== "" && address !== ""
        && !!surfaceHost && !!surfaceHost.walletAssetHistoryRequest && !!surfaceHost.walletAssetHistoryStatus
    readonly property bool busy: laneBusy || !!pending
    visible: supported
    spacing: 7

    function resetView() {
        rows = []
        cursor = null
        selectedTransaction = null
        pending = null
        message = ""
        coverage = ""
        deferredLoad = false
    }

    function reloadForPosition() {
        if (visible && supported && dagoblin) {
            deferredLoad = true
            loadDeferred()
        }
    }

    function loadDeferred() {
        if (!deferredLoad || !visible || !supported || suspended || busy) return
        deferredLoad = false
        request("list")
    }

    function matchesPosition(result) {
        return result.chain_id === chainId && result.asset_id === assetId && result.address === address
    }

    function identity(row) {
        return JSON.stringify([row.transaction_id, row.block_hash || "", row.index === undefined ? null : row.index])
    }

    function request(action, row, nextPage) {
        if (!visible || !supported || suspended || busy) return
        var args = {chain_id: chainId, asset_id: assetId, address: address}
        if (action === "receipt") {
            args.transaction_id = row.transaction_id
            if (row.block_hash) args.block_hash = row.block_hash
            if (row.index !== undefined && row.index !== null) args.index = row.index
        } else if (nextPage) {
            args.cursor = cursor
        }
        message = ""
        pending = {action: action, position: positionKey, revision: resultRevision,
            transaction: action === "receipt" ? identity(row) : "", append: !!nextPage}
        try {
            var payload = JSON.parse(surfaceHost.walletAssetHistoryRequest(action, JSON.stringify(args)))
            if (payload.request_accepted === false) {
                pending = null
                apply(payload)
                message = "Historiken läses redan. Försök igen när läsningen är klar."
                return
            }
            apply(payload)
        } catch (_) {
            pending = null
            message = "Transaktionshistoriken kunde inte läsas."
        }
    }

    function apply(raw) {
        var payload
        try { payload = typeof raw === "string" ? JSON.parse(raw) : raw } catch (_) { return }
        if (!payload || typeof payload !== "object") return
        var revision = payload.result_revision
        if (Number.isSafeInteger(revision)) {
            if (revision < resultRevision) return
            resultRevision = revision
        }
        var operation = payload.ui_operation || ({})
        laneBusy = operation.state === "running"
        if (!laneBusy && deferredLoad) Qt.callLater(root.loadDeferred)
        if (!visible || !pending || pending.position !== positionKey || laneBusy
                || operation.name !== "wallet.asset_history." + pending.action) return
        var result = payload.result || ({})
        var freshResult = Number.isSafeInteger(revision) && revision > pending.revision
        if (freshResult && !matchesPosition(result)) return
        if (!freshResult && operation.state !== "error") return

        var completed = pending
        pending = null
        if (operation.state === "error" || result.error || ["UNAVAILABLE", "UNSUPPORTED", "READ_FAILED"].indexOf(result.state) >= 0) {
            message = freshResult && result.message ? String(result.message)
                : completed.action === "receipt" ? "Kvitto kunde inte läsas."
                : result.state === "UNSUPPORTED" ? "Nätverket har ingen tillgänglig historikkälla."
                : "Historikkällan är inte tillgänglig."
            return
        }
        if (completed.action === "receipt") {
            var detail = result.transaction
            if (detail && selectedTransaction && identity(selectedTransaction) === completed.transaction
                    && identity(detail) === completed.transaction)
                selectedTransaction = Object.assign({}, selectedTransaction, detail)
            return
        }

        var page = Array.isArray(result.rows) ? result.rows : []
        var combined = completed.append ? rows.slice() : []
        var seen = ({})
        combined.forEach(function(row) { seen[identity(row)] = true })
        page.forEach(function(row) {
            if (!row || typeof row.transaction_id !== "string" || !row.transaction_id || seen[identity(row)]) return
            seen[identity(row)] = true
            combined.push(row)
        })
        rows = combined
        cursor = result.next_cursor === undefined || result.next_cursor === "" ? null : result.next_cursor
        coverage = result.source === "RETAINED" ? "Sparad verifierad historik."
            : result.message ? String(result.message)
            : result.partial === true || result.state === "PARTIAL" ? "Visar tillgänglig historik." : ""
        if (!rows.length && cursor === null && !coverage) message = "Inga transaktioner hittades för tillgången."
    }

    function direction(row) {
        var normalize = function(value) {
            var text = String(value || "")
            return /^0x[0-9a-fA-F]+$/.test(text) ? text.toLowerCase() : text
        }
        var owner = normalize(address)
        var from = normalize(row.sender) === owner
        var to = normalize(row.recipient) === owner
        if (from && to) return "Eget konto"
        if (from || row.direction === "OUTGOING") return "Utgående"
        if (to || row.direction === "INCOMING") return "Inkommande"
        return "Överföring"
    }

    function status(row) {
        return ({APPLIED: "Utförd", REJECTED: "Avvisad", INCLUDED: "Inkluderad · kvitto krävs",
            CONFIRMED: "Bekräftad", FINALIZED: "Slutligt bekräftad",
            PENDING: "Väntar på bekräftelse", SUBMITTED: "Sänd", FAILED: "Misslyckad", CANCELLED: "Avbruten",
            SIGNED_UNSENT: "Signerad", OUTCOME_PENDING: "Inväntar kvitto"})[row.status] || "Utfall saknas"
    }

    function amount(row) {
        var quantity = Format.exactQuantity(row.amount)
        if (quantity !== "—") return quantity + " " + String(row.symbol || symbol)
        var atomic = Format.exactQuantity(row.amount_atomic)
        return atomic === "—" ? "Belopp saknas" : atomic + (dagoblin ? " atomer" : " basenheter")
    }

    function verificationLabel(row) {
        return ({SDK_CERTIFIED_BLOCK: "SDK-certifierat block", SDK_VERIFIED_RECEIPT: "SDK-verifierat kvitto",
            RPC_FINALIZED: "Slutligt bekräftad enligt nätverkets RPC",
            RPC_CONFIRMED: "Bekräftad enligt nätverkets RPC",
            RPC_ACCEPTED: "Accepterad enligt nätverkets RPC",
            LOCAL_LEDGER_REPLAY: "Verifierad lokalt i GG-labbet"})[row.verification] || ""
    }

    function feeLabel(row) {
        var fee = Format.exactQuantity(row.fee_atomic)
        if (fee === "—") return ""
        if (dagoblin) return "Avgift " + fee + " atomer"
        if (row.fee_asset_symbol === "SOL") return "Avgift " + fee + " lamports"
        if (row.fee_asset_symbol === "BTC") return "Avgift " + fee + " satoshi"
        return "Avgift " + fee + " basenheter" + (row.fee_asset_symbol ? " · " + row.fee_asset_symbol : "")
    }

    function timeLabel(row) {
        if (row.time === undefined || row.time === null || row.time === "") return ""
        var stamp = typeof row.time === "number" && row.time < 100000000000 ? row.time * 1000 : row.time
        var date = new Date(stamp)
        return isNaN(date.getTime()) ? "" : Qt.formatDateTime(date, "yyyy-MM-dd HH:mm:ss")
    }

    function openTransaction(row) {
        selectedTransaction = row
        Qt.callLater(root.revealTransaction)
        if (!suspended && !busy) request("receipt", row)
    }

    function revealTransaction() {
        if (!scrollArea || !visible || !selectedTransaction) return
        var start = scrollArea.originY
        var end = start + Math.max(0, scrollArea.contentHeight - scrollArea.height)
        var top = transactionBody.mapToItem(scrollArea.contentItem, 0, 0).y
        scrollArea.contentY = Math.max(start, Math.min(top, end))
    }

    onPositionKeyChanged: { resetView(); Qt.callLater(root.reloadForPosition) }
    onVisibleChanged: {
        if (!visible) resetView()
        else Qt.callLater(root.reloadForPosition)
    }
    onSuspendedChanged: if (!suspended) Qt.callLater(root.loadDeferred)
    Component.onCompleted: {
        if (supported) {
            try { apply(surfaceHost.walletAssetHistoryStatus()) } catch (_) {}
        }
        Qt.callLater(root.reloadForPosition)
    }
    Connections {
        target: root.surfaceHost
        ignoreUnknownSignals: true
        function onWalletAssetHistoryUpdated(raw) { root.apply(raw) }
    }

    Rectangle { width: parent.width; height: 1; color: RuntimeTheme.GGTheme.line }
    Row {
        width: parent.width
        spacing: 8
        HistoryText {
            width: Math.max(0, parent.width - refresh.width - parent.spacing)
            height: refresh.height
            verticalAlignment: Text.AlignVCenter
            text: "Transaktioner"
            color: RuntimeTheme.GGTheme.bright
            font.pixelSize: 13
        }
        CryptoButton {
            id: refresh
            objectName: "walletAssetHistoryRefresh"
            text: root.rows.length || root.message ? "Uppdatera" : "Hämta historik"
            enabled: !root.busy && !root.suspended
            onClicked: {
                root.selectedTransaction = null
                root.request("list")
            }
        }
    }
    HistoryText {
        objectName: "walletAssetHistoryMessage"
        visible: root.busy || root.message !== "" || root.coverage !== ""
        text: root.busy ? "Läser transaktioner …" : root.message || root.coverage
        color: RuntimeTheme.GGTheme.muted
    }
    Column {
        id: transactionBody
        width: parent.width
        spacing: 6
        visible: !!root.selectedTransaction
        property var row: root.selectedTransaction || ({})
        CryptoButton {
            objectName: "walletAssetHistoryBack"
            text: "← Transaktioner"
            onClicked: root.selectedTransaction = null
        }
        HistoryText {
            text: root.direction(parent.row) + " · " + root.amount(parent.row) + " · " + root.status(parent.row)
            color: RuntimeTheme.GGTheme.bright
        }
        HistoryText { visible: !!parent.row.sender; text: "Från\n" + String(parent.row.sender || "") }
        HistoryText { visible: !!parent.row.recipient; text: "Till\n" + String(parent.row.recipient || "") }
        HistoryText { objectName: "walletAssetHistoryTxId"; text: "TX-hash\n" + String(parent.row.transaction_id || "") }
        HistoryText { text: root.feeLabel(parent.row); visible: text !== "" }
        HistoryText { visible: !!parent.row.block_number; text: "Block " + Format.exactQuantity(String(parent.row.block_number || "")) }
        HistoryText { visible: !!parent.row.certificate_height; text: "Certifikat " + Format.exactQuantity(String(parent.row.certificate_height || "")) }
        HistoryText { visible: !!parent.row.block_hash; text: "Blockhash\n" + String(parent.row.block_hash || "") }
        HistoryText { text: root.timeLabel(parent.row); visible: text !== ""; color: RuntimeTheme.GGTheme.muted }
        HistoryText { text: root.verificationLabel(parent.row); visible: text !== ""; color: RuntimeTheme.GGTheme.muted }
        CryptoButton {
            objectName: "walletAssetHistoryCopyTxId"
            text: "Kopiera TX-hash"
            visible: !!root.surfaceHost && !!root.surfaceHost.tmogCopy
            enabled: !!parent.row.transaction_id
            onClicked: root.surfaceHost.tmogCopy(parent.row.transaction_id)
        }
    }
    Column {
        width: parent.width
        spacing: 4
        visible: !root.selectedTransaction
        Repeater {
            model: root.rows
            delegate: CryptoButton {
                required property var modelData
                objectName: "walletAssetHistoryRow"
                width: parent.width
                height: 42
                enabled: !root.busy && !root.suspended
                text: root.direction(modelData) + " · " + root.amount(modelData) + " · " + root.status(modelData)
                onClicked: root.openTransaction(modelData)
                contentItem: Column {
                    spacing: 2
                    HistoryText {
                        text: root.direction(modelData) + " · " + root.amount(modelData)
                        wrapMode: Text.NoWrap
                        elide: Text.ElideRight
                    }
                    HistoryText {
                        text: root.status(modelData) + (root.timeLabel(modelData) ? " · " + root.timeLabel(modelData) : "")
                        color: RuntimeTheme.GGTheme.muted
                        font.pixelSize: 10
                        wrapMode: Text.NoWrap
                        elide: Text.ElideRight
                    }
                }
            }
        }
        CryptoButton {
            objectName: "walletAssetHistoryMore"
            visible: root.cursor !== null
            text: "Visa fler"
            enabled: !root.busy && !root.suspended
            onClicked: root.request("list", null, true)
        }
    }

    component HistoryText: Label {
        width: parent.width
        font.family: "monospace"
        font.pixelSize: 11
        color: RuntimeTheme.GGTheme.text
        wrapMode: Text.WrapAnywhere
        textFormat: Text.PlainText
    }
}
