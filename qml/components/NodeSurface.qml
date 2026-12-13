pragma ComponentBehavior: Bound


import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls

Item {
    id: root
    objectName: "workspaceNodePane"

    property var surfaceHost: null
    property color frameBorder: RuntimeTheme.GGTheme.edge
    property int frameRadius: 4
    property string statusJson: "{}"
    property string pendingFromNode: ""
    property string pendingFromPort: ""
    property real pendingX: 0
    property real pendingY: 0
    property string dragNode: ""
    property real dragOffX: 0
    property real dragOffY: 0
    readonly property int blockW: 176
    readonly property int portPitch: 16
    readonly property int portTop: 36

    readonly property var status: {
        try {
            return JSON.parse(root.statusJson || "{}")
        } catch (err) {
            return {}
        }
    }
    readonly property var blocks: root.status.blocks || []
    readonly property var wires: root.status.wires || []
    readonly property var evalRow: root.status.eval || {}
    readonly property var values: root.evalRow.values || {}
    readonly property string legend: "FLOW · MACHINE GRAPH"

    property int snapshotEpoch: 0
    property bool snapshotBusy: false
    property string snapshotNotice: ""
    property string snapshotTarget: ""

    function knownNumber(value) { return typeof value === "number" && isFinite(value) }
    function numberText(value, digits) {
        return root.knownNumber(value) ? (digits === undefined ? String(value) : value.toFixed(digits)) : "okänt"
    }
    function applyRaw(raw) { return root.installSnapshot(raw,undefined,"") }
    function installSnapshot(raw, epoch, target) {
        if (epoch !== undefined && epoch !== root.snapshotEpoch) return false
        var parsed
        try { parsed=JSON.parse(String(raw)) } catch(error) { parsed={error:"Ogiltigt statussvar"} }
        if (!parsed || typeof parsed!=="object" || parsed.error
                || parsed.schema!=="gg.node-flow.v1" || !Array.isArray(parsed.blocks) || !Array.isArray(parsed.wires)) {
            root.snapshotBusy=false
            root.snapshotNotice=String(target || root.snapshotTarget || "NODES")+": "+String((parsed || {}).error || "Status saknas")
            return false
        }
        root.statusJson=String(raw)
        root.snapshotNotice=""
        root.snapshotBusy=false
        if (wireCanvas) wireCanvas.requestPaint()
        return true
    }
    function readSnapshot(target, action) {
        var epoch=++root.snapshotEpoch,host=root.surfaceHost
        root.snapshotTarget=String(target || "NODES")
        root.snapshotBusy=true
        var raw
        try { raw=action() } catch(error) { raw=JSON.stringify({error:String(error)}) }
        if (!root || root.surfaceHost!==host || epoch!==root.snapshotEpoch) return false
        return root.installSnapshot(raw,epoch,target)
    }

    function refresh() {
        if (root.surfaceHost && root.surfaceHost.nodeFlowStatus)
            root.readSnapshot("NODES",function(){return root.surfaceHost.nodeFlowStatus()})
    }

    function resetFlow() {
        if (root.surfaceHost && root.surfaceHost.nodeFlowReset)
            root.readSnapshot("NODES RESET",function(){return root.surfaceHost.nodeFlowReset()})
    }

    function blockById(nodeId) {
        var rows = root.blocks
        for (var i = 0; i < rows.length; i++) {
            if (String((rows[i] || {}).node_id || "") === String(nodeId || ""))
                return rows[i]
        }
        return ({})
    }

    function portsOf(block, direction) {
        var ports = (block || {}).ports || []
        var out = []
        for (var i = 0; i < ports.length; i++) {
            if (String((ports[i] || {}).direction || "") === direction)
                out.push(ports[i])
        }
        return out
    }

    function portY(block, direction, portId) {
        var ports = root.portsOf(block, direction)
        for (var i = 0; i < ports.length; i++) {
            if (String((ports[i] || {}).port_id || "") === String(portId || ""))
                return Number(block.y || 0) + root.portTop + i * root.portPitch
        }
        return Number(block.y || 0) + root.portTop
    }

    function portX(block, direction) {
        var x = Number(block.x || 0)
        return direction === "OUTPUT" ? x + root.blockW : x
    }

    function blockHeight(block) {
        var ins = root.portsOf(block, "INPUT").length
        var outs = root.portsOf(block, "OUTPUT").length
        return Math.max(118, root.portTop + Math.max(ins, outs) * root.portPitch + 52)
    }

    function hitInput(px, py) {
        var rows = root.blocks
        for (var i = 0; i < rows.length; i++) {
            var block = rows[i] || {}
            var ports = root.portsOf(block, "INPUT")
            var x = Number(block.x || 0)
            for (var p = 0; p < ports.length; p++) {
                var y = Number(block.y || 0) + root.portTop + p * root.portPitch
                if (Math.abs(px - x) <= 10 && Math.abs(py - y) <= 10)
                    return {
                        "node": String(block.node_id || ""),
                        "port": String((ports[p] || {}).port_id || "")
                    }
            }
        }
        return null
    }

    function connectPending(px, py) {
        if (!root.pendingFromNode.length || !root.surfaceHost || !root.surfaceHost.nodeFlowConnect)
            return
        var hit = root.hitInput(px, py)
        if (hit && hit.node.length && hit.port.length)
            root.readSnapshot(root.pendingFromNode,function(){return root.surfaceHost.nodeFlowConnect(
                root.pendingFromNode,
                root.pendingFromPort,
                hit.node,
                hit.port
            )})
        root.pendingFromNode = ""
        root.pendingFromPort = ""
        wireCanvas.requestPaint()
    }


    function wireAt(px,py) {
        // Same cubic geometry as Canvas; bounded samples only for pointer hit testing.
        for(var i=0;i<root.wires.length;i++) {
            var wire=root.wires[i] || {}
            if(wire.enabled===false)continue
            var src=root.blockById(wire.from_node_id),dst=root.blockById(wire.to_node_id)
            if(!src.node_id || !dst.node_id)continue
            var x1=root.portX(src,"OUTPUT"),y1=root.portY(src,"OUTPUT",wire.from_port_id)
            var x2=root.portX(dst,"INPUT"),y2=root.portY(dst,"INPUT",wire.to_port_id),mid=(x1+x2)/2
            for(var step=0;step<=32;step++) {
                var t=step/32,u=1-t,x=u*u*u*x1+3*u*u*t*mid+3*u*t*t*mid+t*t*t*x2
                var y=u*u*u*y1+3*u*u*t*y1+3*u*t*t*y2+t*t*t*y2
                if(Math.abs(px-x)<=8 && Math.abs(py-y)<=8)return wire
            }
        }
        return ({})
    }

    function dropWire(edgeId) {
        if (!root.surfaceHost || !root.surfaceHost.nodeFlowDisconnect)
            return
        root.readSnapshot(String(edgeId || "NODES"),function(){return root.surfaceHost.nodeFlowDisconnect(String(edgeId || ""))})
    }

    function moveBlock(nodeId, x, y) {
        if (!root.surfaceHost || !root.surfaceHost.nodeFlowMove)
            return
        root.readSnapshot(String(nodeId || "NODES"),function(){return root.surfaceHost.nodeFlowMove(String(nodeId || ""), x, y)})
    }

    function beginEdit() {
        if(root.surfaceHost && root.surfaceHost.nodeFlowBeginEdit)
            root.readSnapshot("NODES",function(){return root.surfaceHost.nodeFlowBeginEdit()})
    }
    function finishEdit() {
        if(root.surfaceHost && root.surfaceHost.nodeFlowFinishEdit)
            root.readSnapshot("NODES",function(){return root.surfaceHost.nodeFlowFinishEdit()})
    }

    function setParam(nodeId, key, value) {
        if (!root.surfaceHost || !root.surfaceHost.nodeFlowSetParam)
            return
        root.readSnapshot(String(nodeId || "NODES"),function(){return root.surfaceHost.nodeFlowSetParam(
            String(nodeId || ""),
            String(key || ""),
            Number(value)
        )})
    }

    onSurfaceHostChanged: {
        root.snapshotEpoch++;root.snapshotBusy=false
        Qt.callLater(function(){if(root)root.refresh()})
    }
    Component.onCompleted: root.refresh()
    onVisibleChanged: if (root.visible)
        root.refresh()

    Rectangle {
        anchors.fill: parent
        color: RuntimeTheme.GGTheme.canvas
        border.width: 1
        border.color: root.frameBorder
        radius: root.frameRadius
    }

    GGText { colorKey: "ui.NodeSurface.1";
        anchors.left: parent.left
        anchors.leftMargin: 12
        anchors.top: parent.top
        anchors.topMargin: 8
        text: "NODES"
        color: RuntimeTheme.GGTheme.text
        font.family: "monospace"
        font.pixelSize: 12
        font.bold: true
        z: 8
    }

    GGText { colorKey: "ui.NodeSurface.2";
        objectName:"nodeFlowStatus"
        ToolTip.visible:statusHover.containsMouse
        ToolTip.text:String(root.status.inspection_text || "")
        ToolTip.delay:350;ToolTip.timeout:15000
        anchors.left:parent.left;anchors.leftMargin:100
        horizontalAlignment:Text.AlignRight;elide:Text.ElideRight
        anchors.right: parent.right
        anchors.rightMargin: 12
        anchors.top: parent.top
        anchors.topMargin: 8
        text: root.snapshotNotice.length ? "FEL · "+root.snapshotNotice+" · RESET"
            : root.snapshotBusy ? "LADDAR · "+root.snapshotTarget
            : "STREAM " + root.numberText(root.evalRow.stream)
            + "  ·  CONTRAST " + root.numberText(root.evalRow.contrast) + "  ·  RESET"
        color: RuntimeTheme.GGTheme.accent
        font.family: "monospace"
        font.pixelSize: 12
        z: 8
        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            id:statusHover
            hoverEnabled:true
            onClicked: root.resetFlow()
        }
    }

    Flickable {
        id: board
        objectName: "nodeFlowBoard"
        anchors.fill: parent
        anchors.topMargin: 26
        anchors.margins: 8
        clip: true
        contentWidth: 1600
        contentHeight: 900
        boundsBehavior: Flickable.StopAtBounds

        Canvas {
            id: wireCanvas
            width: board.contentWidth
            height: board.contentHeight
            z: 1
            onPaint: {
                var ctx = getContext("2d")
                ctx.clearRect(0, 0, width, height)
                var rows = root.wires
                for (var i = 0; i < rows.length; i++) {
                    var wire = rows[i] || {}
                    if (wire.enabled === false)
                        continue
                    var src = root.blockById(wire.from_node_id)
                    var dst = root.blockById(wire.to_node_id)
                    if (!src.node_id || !dst.node_id)
                        continue
                    var x1 = root.portX(src, "OUTPUT")
                    var y1 = root.portY(src, "OUTPUT", wire.from_port_id)
                    var x2 = root.portX(dst, "INPUT")
                    var y2 = root.portY(dst, "INPUT", wire.to_port_id)
                    var mid = (x1 + x2) / 2
                    ctx.strokeStyle = RuntimeTheme.GGTheme.accent
                    ctx.lineWidth = 1.5
                    ctx.beginPath()
                    ctx.moveTo(x1, y1)
                    ctx.bezierCurveTo(mid, y1, mid, y2, x2, y2)
                    ctx.stroke()
                }
                if (root.pendingFromNode.length) {
                    var pend = root.blockById(root.pendingFromNode)
                    if (pend.node_id) {
                        var px = root.portX(pend, "OUTPUT")
                        var py = root.portY(pend, "OUTPUT", root.pendingFromPort)
                        ctx.strokeStyle = RuntimeTheme.GGTheme.positive
                        ctx.beginPath()
                        ctx.moveTo(px, py)
                        ctx.lineTo(root.pendingX, root.pendingY)
                        ctx.stroke()
                    }
                }
            }
            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.RightButton
                hoverEnabled:true
                property var inspectionWire:({})
                onPositionChanged:function(mouse){inspectionWire=root.wireAt(mouse.x,mouse.y)}
                onExited:inspectionWire=({})
                ToolTip.visible:containsMouse && !pressed && !!inspectionWire.edge_id
                ToolTip.text:String(inspectionWire.inspection_text || "")
                ToolTip.delay:350
                ToolTip.timeout:15000
                onClicked: {
                    var rows = root.wires
                    for (var i = 0; i < rows.length; i++) {
                        var wire = rows[i] || {}
                        if (wire.enabled === false)
                            continue
                        var src = root.blockById(wire.from_node_id)
                        var dst = root.blockById(wire.to_node_id)
                        if (!src.node_id || !dst.node_id)
                            continue
                        var x1 = root.portX(src, "OUTPUT")
                        var y1 = root.portY(src, "OUTPUT", wire.from_port_id)
                        var x2 = root.portX(dst, "INPUT")
                        var y2 = root.portY(dst, "INPUT", wire.to_port_id)
                        var mx = (x1 + x2) / 2
                        var my = (y1 + y2) / 2
                        if (Math.abs(mouse.x - mx) < 24 && Math.abs(mouse.y - my) < 18) {
                            root.dropWire(wire.edge_id)
                            return
                        }
                    }
                }
            }
        }

        Repeater {
            model: root.blocks.length
            delegate: Rectangle {
                id: blockCard
                required property int index
                readonly property var block: root.blocks[index] || ({})
                readonly property var inPorts: root.portsOf(blockCard.block, "INPUT")
                readonly property var outPorts: root.portsOf(blockCard.block, "OUTPUT")
                x: Number(blockCard.block.x || 0)
                y: Number(blockCard.block.y || 0)
                width: root.blockW
                height: root.blockHeight(blockCard.block)
                z: 2
                color: RuntimeTheme.GGTheme.panel
                border.width: 1
                border.color: blockCard.block.enabled === false ? "#4c4c4c" : RuntimeTheme.GGTheme.edge
                radius: 2

                GGText { colorKey: "ui.NodeSurface.3";
                    anchors.left: parent.left
                    anchors.leftMargin: 10
                    anchors.top: parent.top
                    anchors.topMargin: 8
                    text: String(blockCard.block.node_id || "BLOCK")
                    color: RuntimeTheme.GGTheme.text
                    font.family: "monospace"
                    font.pixelSize: 12
                    font.bold: true
                }

                GGText { colorKey: "ui.NodeSurface.4";
                    anchors.right: parent.right
                    anchors.rightMargin: 10
                    anchors.top: parent.top
                    anchors.topMargin: 8
                    text: String((root.values[blockCard.block.node_id] !== undefined)
                                 ? root.numberText(root.values[blockCard.block.node_id]) : "okänt")
                    color: RuntimeTheme.GGTheme.positive
                    font.family: "monospace"
                    font.pixelSize: 12
                }

                MouseArea {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    height: 28
                    hoverEnabled:true
                    preventStealing:true
                    objectName:"nodeFlowHeader_"+String(blockCard.block.node_id || "")
                    property string inspectionText:String(blockCard.block.inspection_text || "")
                    ToolTip.visible:containsMouse && !pressed
                    ToolTip.text:inspectionText
                    ToolTip.delay:350
                    ToolTip.timeout:15000
                    cursorShape: Qt.SizeAllCursor
                    onPressed: {
                        root.beginEdit()
                        root.dragNode = String(blockCard.block.node_id || "")
                        root.dragOffX = mouse.x
                        root.dragOffY = mouse.y
                    }
                    onPositionChanged: {
                        if (!root.dragNode.length)
                            return
                        root.moveBlock(
                            root.dragNode,
                            blockCard.x + mouse.x - root.dragOffX,
                            blockCard.y + mouse.y - root.dragOffY
                        )
                    }
                    onReleased: {root.dragNode = "";root.finishEdit()}
                    onCanceled: {root.dragNode = "";root.finishEdit()}
                }

                Repeater {
                    model: blockCard.inPorts.length
                    delegate: Rectangle {
                        required property int index
                        width: 8
                        height: 8
                        radius: 4
                        x: -4
                        y: root.portTop + index * root.portPitch - 4
                        color: RuntimeTheme.GGTheme.positive
                        border.width: 1
                        border.color: RuntimeTheme.GGTheme.canvas
                        MouseArea {
                            anchors.fill:parent;anchors.margins:-5
                            acceptedButtons:Qt.NoButton;hoverEnabled:true
                            property string inspectionText:String((blockCard.inPorts[parent.index] || {}).inspection_text || "")
                            ToolTip.visible:containsMouse
                            ToolTip.text:inspectionText
                            ToolTip.delay:350;ToolTip.timeout:15000
                        }
                    }
                }

                Repeater {
                    model: blockCard.outPorts.length
                    delegate: Rectangle {
                        required property int index
                        width: 8
                        height: 8
                        radius: 4
                        x: blockCard.width - 4
                        y: root.portTop + index * root.portPitch - 4
                        color: RuntimeTheme.GGTheme.accent
                        border.width: 1
                        border.color: RuntimeTheme.GGTheme.canvas
                        MouseArea {
                            anchors.fill: parent
                            anchors.margins: -6
                            cursorShape: Qt.CrossCursor
                            hoverEnabled:true
                            property string inspectionText:String((blockCard.outPorts[parent.index] || {}).inspection_text || "")
                            ToolTip.visible:containsMouse && !pressed
                            ToolTip.text:inspectionText
                            ToolTip.delay:350;ToolTip.timeout:15000
                            onPressed: {
                                root.pendingFromNode = String(blockCard.block.node_id || "")
                                root.pendingFromPort = String((blockCard.outPorts[index] || {}).port_id || "")
                                root.pendingX = blockCard.x + blockCard.width
                                root.pendingY = blockCard.y + root.portTop + index * root.portPitch
                                wireCanvas.requestPaint()
                            }
                            onPositionChanged: {
                                root.pendingX = blockCard.x + blockCard.width + mouse.x
                                root.pendingY = blockCard.y + root.portTop + index * root.portPitch + mouse.y
                                wireCanvas.requestPaint()
                            }
                            onReleased: {
                                root.connectPending(
                                    blockCard.x + blockCard.width + mouse.x,
                                    blockCard.y + root.portTop + index * root.portPitch + mouse.y
                                )
                            }
                        }
                    }
                }

                Column {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    anchors.margins: 8
                    spacing: 2

                    GgSlider { property string uiColorScope: "ui.widget.NodeSurface.GgSlider.1";
                        objectName:"nodeFlowGain_"+String(blockCard.block.node_id || "")
                        onPressedChanged: {if(pressed)root.beginEdit();else root.finishEdit()}
                        width: parent.width
                        from: 0
                        to: 2
                        enabled:root.knownNumber((blockCard.block.params || {}).gain)
                        value: root.knownNumber((blockCard.block.params || {}).gain) ? (blockCard.block.params || {}).gain : 0
                        onMoved: root.setParam(blockCard.block.node_id, "gain", value)
                    }
                    GGText { colorKey: "ui.NodeSurface.5";
                        text: "GAIN " + root.numberText((blockCard.block.params || {}).gain,2)
                        color: RuntimeTheme.GGTheme.dim
                        font.family: "monospace"
                        font.pixelSize: 10
                    }
                    GgSlider { property string uiColorScope: "ui.widget.NodeSurface.GgSlider.2";
                        onPressedChanged: {if(pressed)root.beginEdit();else root.finishEdit()}
                        width: parent.width
                        from: 0
                        to: 1
                        enabled:root.knownNumber((blockCard.block.params || {}).mix)
                        value: root.knownNumber((blockCard.block.params || {}).mix) ? (blockCard.block.params || {}).mix : 0
                        onMoved: root.setParam(blockCard.block.node_id, "mix", value)
                    }
                    GGText { colorKey: "ui.NodeSurface.6";
                        text: "MIX " + root.numberText((blockCard.block.params || {}).mix,2)
                        color: RuntimeTheme.GGTheme.dim
                        font.family: "monospace"
                        font.pixelSize: 10
                    }
                }
            }
        }
    }

    GGText { colorKey: "ui.NodeSurface.7";
        anchors.left: parent.left
        anchors.bottom: parent.bottom
        anchors.margins: 10
        width: parent.width - 20
        text: "Drag a gold output to a green input. Right-click a wire midpoint to cut it. "
            + "GAIN/MIX retune the stream. Linked to the Workbench machine-graph; retained-source controls create no agent jobs."
        color: RuntimeTheme.GGTheme.dim
        font.family: "monospace"
        font.pixelSize: 11
        wrapMode: Text.WordWrap
        z: 8
    }
}
