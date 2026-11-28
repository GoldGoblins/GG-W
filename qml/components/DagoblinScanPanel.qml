import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "." as RuntimeTheme

Item {
    id: root
    objectName: "dagoblinScanPanel"
    property var surfaceHost: null
    signal dagoblinRequested()

    property var result: ({})
    property var currentRequest: ({action: "overview", args: {}})
    property var pendingRequest: null
    property var backStack: []
    property string message: ""
    property string direction: "ALL"
    readonly property bool busy: pendingRequest !== null
    readonly property string kind: String(result.kind || "overview")
    readonly property string address: kind === "address" ? String(result.address || currentRequest.args.query || "") : ""
    readonly property var account: result.account || ({})
    readonly property var blocks: Array.isArray(result.blocks) ? result.blocks : (result.block ? [result.block] : [])
    readonly property var rows: Array.isArray(result.rows) ? result.rows.filter(function(row) {
        return direction === "ALL" || transferDirection(row) === direction
    }) : []

    function value(raw) { return raw === undefined || raw === null || raw === "" ? "—" : String(raw) }
    function short(raw) {
        var label = value(raw)
        return label.length > 24 ? label.slice(0, 13) + "…" + label.slice(-8) : label
    }
    function integer(raw) {
        var label = value(raw)
        return /^\d+$/.test(label) ? label.replace(/\B(?=(\d{3})+(?!\d))/g, " ") : label
    }
    function certificate(raw) { return raw === undefined || raw === null || raw === "" ? "" : "Certifikat " + integer(raw) }
    function verification(row) {
        return row.verification === "SDK_VERIFIED_RECEIPT" ? "SDK-verifierat kvitto" : ""
    }
    function outcome(raw) {
        switch (String(raw || "").toUpperCase()) {
        case "APPLIED": case "CONFIRMED": case "SUCCESS": return "Utförd"
        case "REJECTED": case "FAILED": return "Avvisad"
        case "INCLUDED": return "Ingår i block"
        case "PENDING": return "Väntar"
        default: return value(raw)
        }
    }
    function outcomeColor(raw) {
        var label = outcome(raw)
        return label === "Utförd" ? RuntimeTheme.GGTheme.positive
            : label === "Avvisad" ? RuntimeTheme.GGTheme.negative : RuntimeTheme.GGTheme.muted
    }
    function transferDirection(row) {
        var account = address.toLowerCase().replace(/^0x/, "")
        if (!account) return ""
        var incoming = String(row.recipient || "").toLowerCase().replace(/^0x/, "") === account
        var outgoing = String(row.sender || "").toLowerCase().replace(/^0x/, "") === account
        return incoming && outgoing ? "SELF" : incoming ? "IN" : outgoing ? "OUT" : ""
    }
    function amount(row) {
        if (row.amount !== undefined && row.amount !== null && row.amount !== "")
            return String(row.amount) + (row.symbol ? " " + row.symbol : "")
        return row.amount_atomic === undefined || row.amount_atomic === null || row.amount_atomic === ""
            ? "—" : integer(row.amount_atomic) + " atomer"
    }
    function decoded(raw) {
        try { return JSON.parse(raw) || ({}) } catch (_) { return ({}) }
    }
    function resultMessage(response) {
        if (response.message) return String(response.message)
        switch (response.state) {
        case "NOT_FOUND": return "Ingen träff i den certifierade historiken."
        case "PARTIAL": return "Ingen träff i de lästa blocken. Läs vidare för att söka i äldre block."
        case "UNAVAILABLE": return "Ingen verifierad historik är sparad för det här nätverket."
        default: return ""
        }
    }
    function receive(raw) {
        if (!pendingRequest) return
        var next = decoded(raw)
        var operation = next.ui_operation || ({})
        if (operation.state === "running") return
        if (!next.result && operation.state !== "error" && operation.state !== "done") return
        var request = pendingRequest
        pendingRequest = null
        if (operation.state === "error" || !next.result) {
            message = String((next.result || {}).message || "Kunde inte läsa data från DAGoblin.")
            return
        }
        if (request.remember && result.kind) {
            backStack = backStack.slice(-15).concat([{
                result: result, request: currentRequest, direction: direction, position: scroll.contentY
            }])
        }
        result = next.result
        currentRequest = request
        direction = request.keepDirection ? direction : "ALL"
        message = resultMessage(result)
        scroll.contentY = 0
    }
    function submit(action, args, remember, keepDirection) {
        if (busy) return
        if (!surfaceHost || !surfaceHost.dagoblinScanRequest) {
            message = "DAGoblin-källan är inte tillgänglig."
            return
        }
        pendingRequest = {action: action, args: args, remember: remember, keepDirection: keepDirection}
        message = ""
        var raw = surfaceHost.dagoblinScanRequest(action, JSON.stringify(args))
        if (decoded(raw).request_accepted === false) {
            pendingRequest = null
            message = "En läsning pågår. Försök igen när den är klar."
            return
        }
        receive(raw)
    }
    function searchFor(query) {
        var term = String(query || "").trim()
        if (term) {
            search.text = term
            submit("search", {query: term}, true, false)
        }
    }
    function openReceipt(row) {
        if (row.transaction_id && row.block_hash && row.index !== undefined && row.index !== null)
            submit("receipt", {transaction_id: row.transaction_id, block_hash: row.block_hash, index: Number(row.index)}, true, false)
        else if (row.transaction_id) searchFor(row.transaction_id)
    }
    function previous() {
        if (!backStack.length || busy) return
        var entry = backStack[backStack.length - 1]
        backStack = backStack.slice(0, -1)
        result = entry.result
        currentRequest = entry.request
        direction = entry.direction
        search.text = String(currentRequest.args.query || currentRequest.args.address || "")
        message = resultMessage(result)
        Qt.callLater(function() { scroll.contentY = entry.position })
    }
    function pageNext() {
        if (result.next_cursor === undefined || result.next_cursor === null || result.next_cursor === "") return
        submit(currentRequest.action, Object.assign({}, currentRequest.args, {cursor: result.next_cursor}), true, true)
    }
    function initialize() {
        if (visible && surfaceHost && !busy && !result.kind) submit("overview", {}, false, false)
    }

    Component.onCompleted: Qt.callLater(initialize)
    onSurfaceHostChanged: Qt.callLater(initialize)
    Connections {
        target: root.surfaceHost
        ignoreUnknownSignals: true
        function onDagoblinScanUpdated(raw) { root.receive(raw) }
    }
    Timer {
        interval: 800
        repeat: true
        running: root.visible && root.busy && !!root.surfaceHost && !!root.surfaceHost.dagoblinScanStatus
        onTriggered: root.receive(root.surfaceHost.dagoblinScanStatus())
    }

    component ScanText: GGText {
        color: RuntimeTheme.GGTheme.text
        font.pixelSize: 11
        font.family: "monospace"
        textFormat: Text.PlainText
        wrapMode: Text.WrapAnywhere
    }
    component ScanHeading: ScanText {
        font.pixelSize: 13
        font.bold: true
        color: RuntimeTheme.GGTheme.bright
    }
    component DetailValue: ColumnLayout {
        id: detailValue
        property string label: ""
        property string detail: ""
        property bool searchable: false
        spacing: 3
        Layout.fillWidth: true
        visible: detail !== "" && detail !== "—"
        RowLayout {
            Layout.fillWidth: true
            ScanText { text: detailValue.label; color: RuntimeTheme.GGTheme.muted; Layout.fillWidth: true }
            CryptoButton {
                text: "Visa adress"
                visible: detailValue.searchable
                flat: true
                font.pixelSize: 10
                enabled: !root.busy
                onClicked: root.searchFor(detailValue.detail)
            }
        }
        TextEdit {
            Layout.fillWidth: true
            text: detailValue.detail
            readOnly: true
            selectByMouse: true
            selectByKeyboard: true
            textFormat: TextEdit.PlainText
            wrapMode: TextEdit.WrapAnywhere
            color: RuntimeTheme.GGTheme.text
            selectionColor: RuntimeTheme.GGTheme.selected
            selectedTextColor: RuntimeTheme.GGTheme.bright
            font.family: "monospace"
            font.pixelSize: 12
        }
    }
    component ListRow: CryptoButton {
        Layout.fillWidth: true
        horizontalAlignment: Text.AlignLeft
        flat: true
        enabled: !root.busy
        font.pixelSize: 11
        implicitHeight: 52
    }

    Rectangle { anchors.fill: parent; color: RuntimeTheme.GGTheme.canvas }
    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 8
            Layout.rightMargin: 8
            Layout.topMargin: 3
            Layout.bottomMargin: 3
            spacing: 5
            CryptoButton {
                objectName: "ggScanDagMode"
                text: "DAGoblin"
                flat: true
                onClicked: root.dagoblinRequested()
            }
            CryptoButton {
                objectName: "ggScanScanMode"
                text: "GGScan"
                flat: true
                checked: true
                onClicked: {
                    search.clear()
                    root.submit("overview", {}, true, false)
                }
            }
            Item { Layout.fillWidth: true }
            ScanText { visible: root.width >= 425; text: root.certificate(root.result.certificate_height); color: RuntimeTheme.GGTheme.muted }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: RuntimeTheme.GGTheme.line }
        RowLayout {
            Layout.fillWidth: true
            Layout.margins: 12
            spacing: 6
            CryptoField {
                id: search
                objectName: "ggScanSearch"
                Layout.fillWidth: true
                placeholderText: "TX-hash, blocknummer, blockhash eller adress"
                maximumLength: 132
                enabled: !root.busy
                onAccepted: root.searchFor(text)
            }
            CryptoButton {
                objectName: "ggScanSubmit"
                text: "Sök"
                primary: true
                enabled: !root.busy && search.text.trim().length > 0
                onClicked: root.searchFor(search.text)
            }
            CryptoButton {
                objectName: "ggScanAccountProof"
                text: "Kontobevis"
                visible: /^0x[0-9a-f]{64}$/i.test(search.text.trim())
                enabled: !root.busy
                onClicked: root.submit("account", {address: search.text.trim().toLowerCase()}, true, false)
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 12
            Layout.rightMargin: 12
            Layout.bottomMargin: 8
            visible: root.backStack.length > 0 || root.busy || root.message !== ""
            CryptoButton {
                objectName: "ggScanBack"
                text: "Tillbaka"
                visible: root.backStack.length > 0
                enabled: !root.busy
                onClicked: root.previous()
            }
            ScanText {
                objectName: "ggScanStatus"
                Layout.fillWidth: true
                text: root.busy ? "Läser certifierad historik…" : root.message
                visible: text.length > 0
                color: RuntimeTheme.GGTheme.muted
            }
        }
        Flickable {
            id: scroll
            objectName: "ggScanResults"
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: width
            contentHeight: body.implicitHeight + 20
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            ColumnLayout {
                id: body
                x: 12
                width: Math.max(0, scroll.width - 30)
                spacing: 10
                ScanText {
                    Layout.fillWidth: true
                    visible: root.result.source === "RETAINED"
                    text: "Sparad verifierad historik · " + root.certificate(root.result.certificate_height)
                    color: RuntimeTheme.GGTheme.muted
                }
                ColumnLayout {
                    objectName: "ggScanAccount"
                    Layout.fillWidth: true
                    visible: root.kind === "account" && root.account.verification === "SDK_VERIFIED_ACCOUNT"
                    spacing: 7
                    DetailValue { label: "Adress"; detail: root.value(root.account.address) }
                    DetailValue { label: "Verifierat saldo"; detail: root.account.exists ? root.value(root.account.balance) + " GG-TEST" : "" }
                    DetailValue { label: "Nonce"; detail: root.account.exists ? root.integer(root.account.nonce) : "" }
                    ScanText { visible: root.account.exists === false; text: "Adressen saknas i det certifierade tillståndet." }
                    CryptoButton {
                        text: "Transaktioner"
                        visible: root.account.exists === true
                        enabled: !root.busy
                        onClicked: root.searchFor(root.account.address)
                    }
                }
                Rectangle {
                    id: receiptCard
                    objectName: "ggScanTransaction"
                    visible: root.kind === "transaction" && !!root.result.transaction
                    Layout.fillWidth: true
                    implicitHeight: transactionDetails.implicitHeight + 24
                    color: RuntimeTheme.GGTheme.panel
                    border.color: RuntimeTheme.GGTheme.line
                    radius: 2
                    property var transaction: root.result.transaction || ({})
                    ColumnLayout {
                        id: transactionDetails
                        anchors.fill: parent
                        anchors.margins: 12
                        spacing: 11
                        RowLayout {
                            Layout.fillWidth: true
                            ScanHeading { text: "Transaktion"; Layout.fillWidth: true }
                            ScanText { text: root.outcome(receiptCard.transaction.status); color: root.outcomeColor(receiptCard.transaction.status) }
                        }
                        DetailValue { label: "Transaktionshash"; detail: root.value(receiptCard.transaction.transaction_id) }
                        DetailValue { label: "Från"; detail: root.value(receiptCard.transaction.sender); searchable: true }
                        DetailValue { label: "Till"; detail: root.value(receiptCard.transaction.recipient); searchable: true }
                        DetailValue { label: "Belopp"; detail: root.amount(receiptCard.transaction) }
                        DetailValue {
                            label: "Avgift"
                            detail: receiptCard.transaction.fee_atomic === undefined || receiptCard.transaction.fee_atomic === null
                                ? "" : root.integer(receiptCard.transaction.fee_atomic) + " atomer"
                        }
                        DetailValue { label: "Tid"; detail: root.value(receiptCard.transaction.time) }
                        DetailValue { label: "Blockhash"; detail: root.value(receiptCard.transaction.block_hash) }
                        DetailValue { label: "Bevis"; detail: root.verification(receiptCard.transaction) }
                        RowLayout {
                            Layout.fillWidth: true
                            CryptoButton {
                                objectName: "ggScanTransactionBlock"
                                text: "Block " + root.integer(receiptCard.transaction.block_number)
                                visible: !!receiptCard.transaction.block_hash
                                enabled: !root.busy
                                onClicked: root.searchFor(receiptCard.transaction.block_hash)
                            }
                            Item { Layout.fillWidth: true }
                            ScanText {
                                text: root.certificate(receiptCard.transaction.certificate_height)
                                color: RuntimeTheme.GGTheme.muted
                            }
                        }
                    }
                }
                ColumnLayout {
                    visible: root.blocks.length > 0
                    Layout.fillWidth: true
                    spacing: 4
                    ScanHeading { Layout.fillWidth: true; text: root.kind === "block" ? "Block" : "Senaste block" }
                    Repeater {
                        model: root.blocks
                        ListRow {
                            required property var modelData
                            objectName: "ggScanBlockRow"
                            text: "Block " + root.integer(modelData.block_number) + "  ·  " + root.integer(modelData.transactions) + " TX"
                            tip: String(modelData.block_hash || "")
                            enabled: !root.busy && root.kind !== "block"
                            onClicked: root.searchFor(modelData.block_hash || modelData.block_number)
                            contentItem: ColumnLayout {
                                spacing: 4
                                RowLayout {
                                    ScanText {
                                        text: "Block " + root.integer(modelData.block_number)
                                        color: RuntimeTheme.GGTheme.cyan
                                        Layout.fillWidth: true
                                    }
                                    ScanText { text: root.integer(modelData.transactions) + " TX" }
                                }
                                ScanText {
                                    Layout.fillWidth: true
                                    text: root.short(modelData.block_hash)
                                        + (modelData.producer && root.kind !== "block" ? "  ·  " + root.short(modelData.producer) : "")
                                    color: RuntimeTheme.GGTheme.muted
                                }
                            }
                        }
                    }
                }
                ColumnLayout {
                    id: blockDetails
                    Layout.fillWidth: true
                    visible: root.kind === "block" && root.blocks.length > 0
                    property var block: root.blocks.length ? root.blocks[0] : ({})
                    DetailValue { label: "Blockhash"; detail: root.value(blockDetails.block.block_hash) }
                    DetailValue { label: "Producent"; detail: root.value(blockDetails.block.producer) }
                    RowLayout {
                        Layout.fillWidth: true
                        ScanText { text: root.integer(blockDetails.block.applied) + " utförda"; color: RuntimeTheme.GGTheme.positive }
                        ScanText { text: root.integer(blockDetails.block.rejected) + " avvisade"; color: RuntimeTheme.GGTheme.negative }
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    visible: root.kind === "address"
                    spacing: 7
                    DetailValue { label: "Adress"; detail: root.address }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 5
                        Repeater {
                            model: [{key:"ALL", label:"Alla"}, {key:"IN", label:"In"}, {key:"OUT", label:"Ut"}]
                            CryptoButton {
                                required property var modelData
                                text: modelData.label
                                checked: root.direction === modelData.key
                                onClicked: root.direction = modelData.key
                            }
                        }
                        Item { Layout.fillWidth: true }
                    }
                }
                ColumnLayout {
                    visible: root.rows.length > 0 && root.kind !== "transaction"
                    Layout.fillWidth: true
                    spacing: 2
                    ScanHeading { text: "Transaktioner"; Layout.fillWidth: true }
                    Repeater {
                        model: root.rows
                        ListRow {
                            required property var modelData
                            objectName: "ggScanTransactionRow"
                            text: root.short(modelData.transaction_id)
                            tip: String(modelData.transaction_id || "")
                            onClicked: root.openReceipt(modelData)
                            contentItem: ColumnLayout {
                                spacing: 4
                                RowLayout {
                                    ScanText {
                                        text: root.short(modelData.transaction_id)
                                        color: RuntimeTheme.GGTheme.cyan
                                        Layout.fillWidth: true
                                    }
                                    ScanText { text: root.amount(modelData) + "  ·  " + root.outcome(modelData.status); color: root.outcomeColor(modelData.status) }
                                }
                                ScanText {
                                    Layout.fillWidth: true
                                    text: (root.transferDirection(modelData) === "IN" ? "In  ·  " : root.transferDirection(modelData) === "OUT" ? "Ut  ·  " : "")
                                        + root.short(modelData.sender) + " → " + root.short(modelData.recipient)
                                    color: RuntimeTheme.GGTheme.muted
                                }
                            }
                        }
                    }
                }
                ScanText {
                    visible: !root.busy && !root.message && !!root.result.kind && root.kind !== "transaction" && !root.blocks.length && !root.rows.length
                    Layout.fillWidth: true
                    text: root.direction === "ALL" ? "Inga poster i den lästa historiken." : "Inga poster med vald riktning på sidan."
                    color: RuntimeTheme.GGTheme.muted
                }
                CryptoButton {
                    objectName: "ggScanNextPage"
                    text: root.kind === "overview" ? "Äldre block" : "Läs vidare"
                    visible: root.result.next_cursor !== undefined && root.result.next_cursor !== null && root.result.next_cursor !== ""
                    enabled: !root.busy
                    onClicked: root.pageNext()
                }
            }
        }
    }
}
