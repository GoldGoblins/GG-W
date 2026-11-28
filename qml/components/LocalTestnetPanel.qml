pragma ComponentBehavior: Bound

import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root
    objectName: "localTestnetPanel"
    property var surfaceHost: null
    property string statusJson: "{}"
    readonly property var snapshot: parse(statusJson)
    readonly property string nodeState: String(snapshot.state || "NOT_PREPARED")
    readonly property var validators: nodeRows()
    readonly property var liveWorkload: snapshot.live_workload || ({})
    readonly property bool liveWorkloadRunning: liveWorkload.state === "RUNNING" && currentNetwork && snapshot.stale !== true
    readonly property bool currentNetwork: (nodeState === "RUNNING" || nodeState === "DEGRADED") && snapshot.live !== false && snapshot.helper_alive !== false
    readonly property bool running: ["RUNNING", "DEGRADED", "WAITING_FOR_QUORUM", "STOP_PENDING"].indexOf(nodeState) >= 0
    readonly property bool ownsRuntime: snapshot.helper_alive === true || running || nodeState === "STARTING" || nodeState === "PREPARING" || nodeState === "STOPPING"
        || (nodeState !== "STOPPED" && validators.some(function(node) { return node.ready || node.connected || node.consensus_signing || ["RUNNING", "READY", "STARTING", "STOPPING", "STOP_PENDING"].indexOf(String(node.state || "")) >= 0 }))
    readonly property bool active: ownsRuntime
    readonly property var operation: snapshot.ui_operation || ({})
    readonly property bool approvalPending: snapshot.approval_pending === true
    readonly property bool busy: operation.state === "running" || liveWorkloadRunning || nodeState === "PREPARING" || nodeState === "STARTING" || nodeState === "STOPPING" || nodeState === "STOP_PENDING"
    readonly property bool canStart: !busy && !approvalPending && (!ownsRuntime || nodeState === "PREPARED")
    readonly property bool canProbe: (nodeState === "RUNNING" || nodeState === "DEGRADED") && snapshot.live !== false && !busy && !approvalPending && !snapshot.probing
    readonly property bool canLive: canProbe && !liveWorkload.state
    readonly property bool canRecover: canProbe && liveWorkload.state === "INCOMPLETE" && liveWorkload.recoverable === true
    readonly property string errorText: String(snapshot.last_error || snapshot.error || liveWorkload.error || operation.error || "")
    implicitHeight: content.implicitHeight + 20
    color: RuntimeTheme.GGTheme.canvas
    border.color: nodeState === "RUNNING" && snapshot.live !== false ? RuntimeTheme.GGTheme.positive : RuntimeTheme.GGTheme.edge
    radius: 4

    function parse(raw) {
        try { return JSON.parse(String(raw || "{}")) } catch (err) { return {} }
    }
    function nodeRows() {
        var rows = snapshot.nodes || snapshot.validators
        return Array.isArray(rows) ? rows.slice(0, 4) : []
    }
    function certificateHeight() {
        if (snapshot.certified_height !== undefined && snapshot.certified_height !== null)
            return String(snapshot.certified_height)
        if (validators.length !== 4)
            return "—"
        var heights = validators.map(function(node) { return node.certificate_height })
        if (heights.some(function(height) { return typeof height !== "number" || height < 1 }))
            return "—"
        return String(Math.min.apply(Math, heights))
    }
    function refresh() {
        if (surfaceHost && surfaceHost.localTestnetStatus)
            statusJson = String(surfaceHost.localTestnetStatus() || "{}")
    }
    function request(action) {
        if (!surfaceHost || !surfaceHost.localTestnetRequest)
            return
        statusJson = String(surfaceHost.localTestnetRequest(action) || "{}")
    }
    function title() {
        if (snapshot.clock_sync_pending === true)
            return "Synkroniserar verifierad tid"
        if ((nodeState === "RUNNING" || nodeState === "DEGRADED") && snapshot.live === false)
            return "Status behöver uppdateras"
        return ({NOT_PREPARED:"Redo att förberedas",PREPARING:"Förbereder skyddade profiler",PREPARED:"Förberett",
                 STARTING:"Startar validatorer",RUNNING:"Igång",DEGRADED:"Reducerat · kvorum finns",
                 WAITING_FOR_QUORUM:"Väntar på kvorum",STOP_PENDING:"Stopp begärt",STOPPING:"Stoppar",
                 STOPPED:"Stoppat",ERROR:"Behöver uppföljning"})[nodeState] || nodeState
    }
    function probeText() {
        var probe = snapshot.probe || {}
        var state = String(probe.state || "")
        if (state === "VERIFIED" && probe.current_revalidated === false)
            return "Överföring tidigare verifierad · återverifiering väntar"
        return ({VERIFIED:"Överföring verifierad",IN_PROGRESS:"Överföringsprov pågår",
                 INCOMPLETE:"Överföringsprov ofullständigt",SIGNED:"Överföring signerad · väntar på utförande",
                 CORE_READY:"Överföringsblock förberett",UNSIGNED_INTENT_PRESERVED:"Osignerad avsikt sparad · granskning behövs",
                 PASS:"Överföringsprov godkänt",COMPLETE:"Överföringsprov klart",RUNNING:"Överföringsprov pågår",FAIL:"Överföringsprov misslyckades"})[state] || "Överföringsprov ej kört"
    }
    function liveCountersValid() {
        var completed = liveWorkload.completed, requested = liveWorkload.requested
        return typeof completed === "number" && isFinite(completed) && Math.floor(completed) === completed
            && typeof requested === "number" && isFinite(requested) && Math.floor(requested) === requested
            && requested >= 1 && requested <= 100 && completed >= 0 && completed <= requested
    }
    function liveText() {
        var state = String(liveWorkload.state || "")
        if (!state)
            return "Liveprov ej startat"
        var counters = liveCountersValid() ? String(liveWorkload.completed) + " / " + String(liveWorkload.requested) + " verifierade betalningar" : "verifierade räknare saknas"
        if (state === "RUNNING" && !liveWorkloadRunning)
            return (snapshot.helper_alive === false || nodeState === "STOPPED" ? "Liveprov avbrutet · " : "Senaste liveprovstatus · ") + counters
        if (state === "COMPLETE" && liveCountersValid() && liveWorkload.completed === liveWorkload.requested)
            return (!currentNetwork || liveWorkload.current_revalidated === false ? "Tidigare liveprov klart · " : "Liveprov klart · ") + counters
        return (({RUNNING:"Liveprov pågår · ",INCOMPLETE:"Liveprov ofullständigt · ",CANCELLED:"Liveprov avbrutet · "})[state] || "Liveprov · " + state + " · ") + counters
    }
    function latestReceipt() {
        var rows = liveWorkload.latest_receipts
        return Array.isArray(rows) && rows.length ? rows[rows.length - 1] : ({})
    }
    function receiptVerified() {
        var receipt = latestReceipt(), height = receipt.certificate_height
        return receipt.receipt_outcome === "APPLIED" && typeof height === "number" && isFinite(height) && Math.floor(height) === height && height > 0
    }
    function receiptText() {
        if (!receiptVerified())
            return "Senaste verifierade kvitto saknas"
        return (!currentNetwork || liveWorkload.current_revalidated === false ? "Historiskt kvitto: " : "Senaste kvitto: ") + "APPLIED · certifikat " + String(latestReceipt().certificate_height)
    }
    function accountAddress(value) {
        var address = String(value || "")
        if (/^0x[0-9a-f]{64}$/.test(address))
            return address
        return /^[0-9a-f]{64}$/.test(address) ? "0x" + address : "—"
    }
    onSurfaceHostChanged: refresh()
    onVisibleChanged: if (visible) refresh()
    Component.onCompleted: refresh()
    Connections {
        target: root.surfaceHost
        ignoreUnknownSignals: true
        function onLocalTestnetUpdated(raw) { root.statusJson = String(raw || "{}") }
    }
    Timer { interval: 1000; running: root.visible; repeat: true; onTriggered: root.refresh() }

    ColumnLayout {
        id: content
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 10
        spacing: 6
        RowLayout {
            Layout.fillWidth: true
            Text { text: "DAGoblin · LOKALT TESTNET"; color: RuntimeTheme.GGTheme.text; font.family: "monospace"; font.pixelSize: 12; font.bold: true; Layout.fillWidth: true; elide: Text.ElideRight }
            Text { objectName: "localTestnetState"; text: root.title(); color: root.nodeState === "RUNNING" && root.snapshot.live !== false ? RuntimeTheme.GGTheme.positive : RuntimeTheme.GGTheme.muted; font.family: "monospace"; font.pixelSize: 11 }
        }
        Text {
            Layout.fillWidth: true
            text: "Denna dator · 127.0.0.1 · 4 validatorer · testmedel"
            color: RuntimeTheme.GGTheme.muted; font.family: "monospace"; font.pixelSize: 11
            wrapMode: Text.Wrap
        }
        Flow {
            Layout.fillWidth: true
            spacing: 6
            CryptoButton { objectName: "localTestnetStart"; text: "Starta 15 min"; enabled: root.canStart; onClicked: root.request("start") }
            CryptoButton { objectName: "localTestnetStop"; text: "Stopp"; enabled: root.active || root.approvalPending; onClicked: root.request("stop") }
            CryptoButton { objectName: "localTestnetProbe"; text: "Prova överföring"; enabled: root.canProbe; onClicked: root.request("probe") }
            CryptoButton { objectName: "localTestnetLive"; text: root.liveWorkload.state === "COMPLETE" ? "Liveprov klart" : root.liveWorkloadRunning ? "Liveprov pågår" : root.liveWorkload.state ? "Liveprov · granskning krävs" : "Liveprov · 60 betalningar"; enabled: root.canLive; onClicked: root.request("live") }
            CryptoButton { objectName: "localTestnetRecover"; text: "Återuppta sparat prov"; visible: root.liveWorkload.state === "INCOMPLETE"; enabled: root.canRecover; onClicked: root.request("recover") }
            CryptoButton { objectName: "localTestnetRefresh"; text: "Uppdatera"; onClicked: root.refresh() }
        }
        Text {
            Layout.fillWidth: true
            visible: root.approvalPending
            text: "Inväntar ja/nej i samma chatt."
            color: RuntimeTheme.GGTheme.accent; font.family: "monospace"; font.pixelSize: 11; wrapMode: Text.Wrap
        }
        RowLayout {
            Layout.fillWidth: true
            Text { text: "Certifierad höjd: " + root.certificateHeight(); color: RuntimeTheme.GGTheme.text; font.family: "monospace"; font.pixelSize: 11; Layout.fillWidth: true }
            Text { text: root.snapshot.genesis_hash ? "Publik genesis verifierad" : "Genesis ej verifierad"; color: RuntimeTheme.GGTheme.muted; font.family: "monospace"; font.pixelSize: 11 }
        }
        Flow {
            Layout.fillWidth: true
            spacing: 12
            Repeater {
                model: root.validators
                delegate: Text {
                    required property var modelData
                    text: String(modelData.label || "Validator") + ": " + String(modelData.state || "okänd") + (modelData.certificate_height === undefined || modelData.certificate_height === null ? " · certifikat väntar" : " · höjd " + String(modelData.certificate_height))
                    color: modelData.ready && modelData.connected ? RuntimeTheme.GGTheme.positive : RuntimeTheme.GGTheme.muted
                    font.family: "monospace"; font.pixelSize: 10
                }
            }
        }
        Text {
            Layout.fillWidth: true
            text: root.probeText() + (root.snapshot.remaining_seconds === undefined ? "" : " · " + String(Math.max(0, Math.floor(root.snapshot.remaining_seconds))) + " s kvar")
            color: RuntimeTheme.GGTheme.muted; font.family: "monospace"; font.pixelSize: 11; wrapMode: Text.Wrap
        }
        Text {
            objectName: "localTestnetLiveProgress"
            Layout.fillWidth: true
            text: root.liveText()
            color: root.liveWorkload.state === "COMPLETE" && root.liveCountersValid() && root.liveWorkload.completed === root.liveWorkload.requested ? RuntimeTheme.GGTheme.positive : RuntimeTheme.GGTheme.muted
            font.family: "monospace"; font.pixelSize: 11; wrapMode: Text.Wrap
        }
        Text {
            objectName: "localTestnetLiveReceipt"
            Layout.fillWidth: true; visible: !!root.liveWorkload.state
            text: root.receiptText()
            color: RuntimeTheme.GGTheme.muted; font.family: "monospace"; font.pixelSize: 11; wrapMode: Text.Wrap
        }
        Text {
            objectName: "localTestnetLiveAddresses"
            Layout.fillWidth: true; visible: root.receiptVerified()
            text: "Från " + root.accountAddress(root.latestReceipt().sender_address) + "\nTill " + root.accountAddress(root.latestReceipt().recipient_address)
            color: RuntimeTheme.GGTheme.muted; font.family: "monospace"; font.pixelSize: 10; wrapMode: Text.WrapAnywhere
        }
        Text { Layout.fillWidth: true; visible: root.errorText.length > 0; text: root.errorText; color: RuntimeTheme.GGTheme.negative; font.family: "monospace"; font.pixelSize: 11; wrapMode: Text.WrapAnywhere }
        Text { Layout.fillWidth: true; text: "Fler datorer och mobiler ansluts i nästa steg."; color: RuntimeTheme.GGTheme.dim; font.family: "monospace"; font.pixelSize: 10; wrapMode: Text.Wrap }
    }
}
