
import "." as RuntimeTheme
import QtQuick

Item {
    id: root

    property var values: []
    property var overlayValues: []
    property real observationPressX:0
    property var observations: []
    property var overlayObservations: []
    signal observationSelected(var observation)
    function observationAt(x) {
        var index=primaryPlot.indexAtX(x)
        if(index<0 || index>=root.observations.length)return null
        var rows=[root.observations[index]],indices=[index]
        // Each series uses its actual drawn index; different cadences/spans
        // keep their own true timestamps rather than substituting another x.
        var overlayIndex=overlayPlot.indexAtX(x)
        if(overlayIndex>=0 && overlayIndex<root.overlayObservations.length){rows.push(root.overlayObservations[overlayIndex]);indices.push(overlayIndex)}
        return {schema:"gg.tmog-chart-selection.v1",observations:JSON.parse(JSON.stringify(rows)),index:index,indices:indices}
    }
    property color stroke: RuntimeTheme.GGTheme.positive
    property color overlayStroke: RuntimeTheme.GGTheme.accent
    property string seriesColorKey: ""
    property string overlayColorKey: ""
    property color fill: "#1c2a22"
    property real yMax: 100
    property bool selectable: false
    property bool rangeActive: false
    property real rangeStart: 0.72
    property real rangeEnd: 1.0
    property bool dragging: false
    signal rangeSelected(real start, real end)

    function clamp(value) {
        return Math.max(0, Math.min(1, Number(value || 0)))
    }

    function updateRange(x) {
        var point = root.width > 0 ? root.clamp(x / root.width) : 0
        if (!root.dragging)
            return
        root.rangeEnd = point
    }

    TmogSpark { property string uiColorScope: "ui.widget.TmogHistoryGraph.TmogSpark.1";
        anchors.fill: parent
        id:primaryPlot
        values: root.values
        yMax: root.yMax
        stroke: root.stroke
        seriesColorKey: root.seriesColorKey
        fill: root.fill
    }

    TmogSpark { property string uiColorScope: "ui.widget.TmogHistoryGraph.TmogSpark.2";
        anchors.fill: parent
        visible: root.overlayValues && root.overlayValues.length > 0
        id:overlayPlot
        values: root.overlayValues
        yMax: root.yMax
        stroke: root.overlayStroke
        seriesColorKey: root.overlayColorKey
        fill: "#00000000"
    }

    Rectangle {
        visible: root.selectable && (root.rangeActive || root.dragging)
        x: Math.min(root.rangeStart, root.rangeEnd) * root.width
        width: Math.max(2, Math.abs(root.rangeEnd - root.rangeStart) * root.width)
        y: 0
        height: root.height
        color: "#6f9d9a33"
        border.color: RuntimeTheme.GGTheme.positive
        border.width: 1
    }

    MouseArea {
        anchors.fill: parent
        enabled: root.selectable
        hoverEnabled: true
        cursorShape: Qt.CrossCursor
        onPressed: function(mouse) {
            root.dragging = true
            var point = root.width > 0 ? root.clamp(mouse.x / root.width) : 0
            root.observationPressX=mouse.x
        }
        onPositionChanged: function(mouse) {
            if(Math.abs(mouse.x-root.observationPressX)>5){root.rangeStart=root.width>0?root.clamp(root.observationPressX/root.width):0;root.updateRange(mouse.x)}
        }
        onReleased:function(mouse) {
            root.dragging = false
            if(Math.abs(mouse.x-root.observationPressX)<5 && root.observations.length){
                var observation=root.observationAt(mouse.x)
                if(observation)root.observationSelected(observation)
                return
            }
            var start = Math.min(root.rangeStart, root.rangeEnd)
            var end = Math.max(root.rangeStart, root.rangeEnd)
            root.rangeStart = start
            root.rangeEnd = end
            root.rangeSelected(start, end)
        }
    }
}
