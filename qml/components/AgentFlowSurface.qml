import "." as RuntimeTheme
import QtQuick

Item {
    id: root
    objectName: "workspaceAgentFlowPane"
    property var surfaceHost: null
    property color frameBorder: RuntimeTheme.GGTheme.edge
    property int frameRadius: 4

    FlowTuiHole {
        anchors.fill: parent
        surfaceHost: root.surfaceHost
    }
}
