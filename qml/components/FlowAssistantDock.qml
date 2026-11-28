pragma ComponentBehavior: Bound

import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// FLOW is a tool behind the current GPT conversation. This item is only its
// status/control dock; it never creates another chat composer or starts work.
Rectangle {
    id: root
    objectName: "flowTuiHost"
    property var surfaceHost: null
    property string statusJson: "{}"
    readonly property var status: parse(statusJson)
    readonly property var run: status.run || {}
    readonly property var counts: status.counts || {}
    readonly property string runState: String(run.state || "IDLE")
    readonly property bool hasActivity: Number(counts.running || 0) > 0
        || runState === "RUNNING" || runState === "PAUSED"
    signal detailsRequested()
    implicitHeight: 58
    color: RuntimeTheme.GGTheme.canvas
    border.color: RuntimeTheme.GGTheme.edge
    radius: 3

    component DockButton: Button {
        id: button
        implicitHeight: 27
        leftPadding: 8
        rightPadding: 8
        font.family: "monospace"
        font.pixelSize: 10
        contentItem: Text {
            text: button.text
            font: button.font
            color: button.enabled ? RuntimeTheme.GGTheme.text : RuntimeTheme.GGTheme.dim
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            color: button.down ? RuntimeTheme.GGTheme.selected : RuntimeTheme.GGTheme.canvas
            border.color: button.hovered ? RuntimeTheme.GGTheme.positive : RuntimeTheme.GGTheme.edge
            radius: 3
        }
    }

    function parse(raw) {
        try { return JSON.parse(String(raw || "{}")) } catch (err) { return {} }
    }
    function refresh() {
        if (root.surfaceHost && root.surfaceHost.flowTuiStatus)
            root.statusJson = String(root.surfaceHost.flowTuiStatus() || "{}")
    }
    function openDetails() { root.detailsRequested() }
    function stop() {
        if (root.surfaceHost && root.surfaceHost.flowTuiStop)
            root.statusJson = String(root.surfaceHost.flowTuiStop() || "{}")
    }
    function title() {
        if (root.status.budget_expired) return "FLOW · Tidsbudgeten slut"
        if (root.status.approval_route === "UNAVAILABLE") return "FLOW · Kopplingen saknas"
        if (root.status.approval_route === "CAPTURE_FAILED") return "FLOW · Kopplingsfel"
        if (root.runState === "RUNNING") return "FLOW · Arbetar åt samtalet"
        if (root.runState === "PAUSED") return "FLOW · Pausad"
        if (root.runState === "COMPLETED") return "FLOW · Resultat klart"
        if (root.runState === "FAILED") return "FLOW · Behöver uppföljning"
        if (root.runState === "CANCELLED") return "FLOW · Stoppad"
        return "FLOW · Samarbete vid behov"
    }
    function note() {
        if (root.status.budget_expired)
            return "Den sparade körningens tidsbudget är slut."
        if (root.status.approval_notice)
            return String(root.status.approval_notice)
        if (root.status.approval_required)
            return "Inväntar uppgiftens godkännande här i chatten."
        if (Number(root.counts.total || 0) > 0)
            return String(root.counts.running || 0) + " aktiva · "
                + String(root.counts.completed || 0) + " klara / "
                + String(root.counts.total || 0) + " uppgifter"
        return "Vi fortsätter i samma konversation. Jag tar hjälp av FLOW när det behövs."
    }

    onSurfaceHostChanged: refresh()
    onVisibleChanged: { if (visible) refresh() }
    Component.onCompleted: refresh()
    Connections {
        target: root.surfaceHost
        ignoreUnknownSignals: true
        function onFlowTuiChanged(raw) { root.statusJson = String(raw || "{}") }
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 7
        spacing: 7
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 4
            Text {
                objectName: "flowAssistantTitle"
                text: root.title()
                Layout.fillWidth: true
                elide: Text.ElideRight
                color: RuntimeTheme.GGTheme.text
                font.family: "monospace"
                font.pixelSize: 11
            }
            Text {
                objectName: "flowAssistantNote"
                text: root.note()
                Layout.fillWidth: true
                elide: Text.ElideRight
                color: RuntimeTheme.GGTheme.dim
                font.family: "monospace"
                font.pixelSize: 10
                ToolTip.visible: noteHover.hovered && truncated
                ToolTip.text: text
                HoverHandler { id: noteHover }
            }
        }
        DockButton {
            objectName: "flowAssistantStop"
            text: "Stopp"
            visible: root.hasActivity
            Layout.preferredHeight: 27
            onClicked: root.stop()
        }
        DockButton {
            objectName: "flowAssistantDetails"
            text: "Detaljer"
            Layout.preferredHeight: 27
            onClicked: root.openDetails()
        }
    }
}
