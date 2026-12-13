
import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls

Item {
    id: root
    objectName: "knowledgeRasterView"
    clip: true

    property url imageSource: ""
    property bool pdfPaper: false
    property var selectionRects: []
    property var pendingPosition:null
    property int zoomSerial:0
    signal transformMeasured(real elapsed)
    signal regionSelected(var rect)
    property real regionX:0
    property real regionY:0
    property var regionDraft:null
    property bool regionDragging:false
    function capturePosition(){return {zoom:root.zoom,x:Math.max(0,Math.min(1,viewport.contentX/Math.max(1,viewport.contentWidth-viewport.width))),y:Math.max(0,Math.min(1,viewport.contentY/Math.max(1,viewport.contentHeight-viewport.height)))}}
    function restorePosition(value){root.pendingPosition=value;Qt.callLater(function(){if(root && root.imageReady)root.applyPosition()})}
    function applyPosition(){
        var value=root.pendingPosition
        if(!value)return
        root.pendingPosition=null;root.zoom=Math.max(1,Math.min(8,Number(value.zoom || 1)))
        Qt.callLater(function(){if(!root || !viewport)return;viewport.contentX=Number(value.x || 0)*Math.max(0,viewport.contentWidth-viewport.width);viewport.contentY=Number(value.y || 0)*Math.max(0,viewport.contentHeight-viewport.height)})
    }
    onImageReadyChanged:if(imageReady)root.applyPosition()
    property var hotspots: []
    property string selectedHotspotId: ""
    property real zoom: 1
    property bool annotationsVisible: true
    readonly property bool imageReady: raster.status === Image.Ready
    readonly property real imageAspect: dimensions.implicitWidth > 0 && dimensions.implicitHeight > 0
        ? dimensions.implicitWidth / dimensions.implicitHeight : 1.5
    readonly property real fitWidth: Math.min(width, height * imageAspect)
    readonly property real fitHeight: fitWidth / imageAspect
    signal hotspotActivated(var hotspot)

    function resetView() {
        root.zoom = 1
        viewport.contentX = 0
        viewport.contentY = 0
    }

    function zoomAt(factor, x, y) {
        var started=Date.now(),serial=++root.zoomSerial
        var nx = raster.width > 0 ? (viewport.contentX + x - raster.x) / raster.width : 0.5
        var ny = raster.height > 0 ? (viewport.contentY + y - raster.y) / raster.height : 0.5
        root.zoom = Math.max(1, Math.min(8, root.zoom * factor))
        Qt.callLater(function() {
            if(!root || serial!==root.zoomSerial)return
            viewport.contentX = Math.max(0, Math.min(viewport.contentWidth - viewport.width,
                raster.x + nx * raster.width - x))
            viewport.contentY = Math.max(0, Math.min(viewport.contentHeight - viewport.height,
                raster.y + ny * raster.height - y))
            root.transformMeasured(Date.now()-started)
        })
    }

    function focusPoint(x, y, level) {
        root.zoom = Math.max(1, Math.min(8, level || 2.3))
        Qt.callLater(function() {
            viewport.contentX = Math.max(0, Math.min(viewport.contentWidth - viewport.width,
                raster.x + Number(x) * raster.width - viewport.width / 2))
            viewport.contentY = Math.max(0, Math.min(viewport.contentHeight - viewport.height,
                raster.y + Number(y) * raster.height - viewport.height / 2))
        })
    }

    onImageSourceChanged: resetView()
    onWidthChanged: viewport.returnToBounds()
    onHeightChanged: viewport.returnToBounds()

    Rectangle { anchors.fill: parent; color: RuntimeTheme.GGTheme.canvas }

    // Keep intrinsic geometry independent of the fitted image's dimensions.
    // Sharing the source and requested size reuses Qt's image cache.
    Image {
        id: dimensions
        visible: false
        source: root.imageSource
        sourceSize.width: 2800
        asynchronous: true
        cache: true
    }

    Flickable {
        id: viewport
        objectName: "knowledgeRasterViewport"
        anchors.fill: parent
        contentWidth: Math.max(width, root.fitWidth * root.zoom)
        contentHeight: Math.max(height, root.fitHeight * root.zoom)
        boundsBehavior: Flickable.StopAtBounds
        flickableDirection: Flickable.HorizontalAndVerticalFlick
        interactive: root.zoom > 1
        clip: true

        Image {
            id: raster
            objectName: "knowledgeRasterImage"
            x: (viewport.contentWidth - width) / 2
            y: (viewport.contentHeight - height) / 2
            width: root.fitWidth * root.zoom
            height: root.fitHeight * root.zoom
            source: root.imageSource
            sourceSize.width: 2800
            asynchronous: true
            cache: true
            smooth: true
            mipmap: true
            fillMode: Image.PreserveAspectFit

            // Qt PDF rasters retain alpha. White paper belongs to this view,
            // below its ink; originals and cached/OCR raster bytes stay exact.
            Rectangle {
                objectName:"knowledgePdfPaper"
                anchors.fill:parent;z:-1;color:"white"
                visible:root.pdfPaper && root.imageReady
            }
            Repeater {
                model:root.selectionRects
                delegate:Rectangle {
                    required property var modelData
                    objectName:"knowledgeSourceRegion"
                    x:Number(modelData[0])*raster.width;y:Number(modelData[1])*raster.height
                    width:Number(modelData[2])*raster.width;height:Number(modelData[3])*raster.height
                    color:"#35c8a97e";border.color:RuntimeTheme.GGTheme.accent;border.width:1
                }
            }
            Rectangle {
                visible:root.regionDragging && !!root.regionDraft
                x:root.regionDraft?root.regionDraft[0]*raster.width:0;y:root.regionDraft?root.regionDraft[1]*raster.height:0
                width:root.regionDraft?root.regionDraft[2]*raster.width:0;height:root.regionDraft?root.regionDraft[3]*raster.height:0
                color:"#35c8a97e";border.color:RuntimeTheme.GGTheme.accent
            }
            MouseArea {
                anchors.fill:parent;acceptedButtons:Qt.LeftButton;propagateComposedEvents:true
                onPressed:function(mouse){
                    if(!(mouse.modifiers & Qt.ShiftModifier)){mouse.accepted=false;return}
                    root.regionX=mouse.x/raster.width;root.regionY=mouse.y/raster.height;root.regionDragging=true
                }
                onPositionChanged:function(mouse){
                    if(!root.regionDragging)return
                    var x=Math.max(0,Math.min(1,mouse.x/raster.width)),y=Math.max(0,Math.min(1,mouse.y/raster.height))
                    root.regionDraft=[Math.min(root.regionX,x),Math.min(root.regionY,y),Math.abs(x-root.regionX),Math.abs(y-root.regionY)]
                }
                onReleased:{if(root.regionDragging && root.regionDraft && root.regionDraft[2]>0.001 && root.regionDraft[3]>0.001)root.regionSelected(root.regionDraft);root.regionDragging=false;root.regionDraft=null}
                onCanceled:{root.regionDragging=false;root.regionDraft=null}
            }
            Repeater {
                model: root.annotationsVisible && root.imageReady ? root.hotspots : []
                delegate: Item {
                    id: point
                    required property var modelData
                    required property int index
                    readonly property bool selected: String(point.modelData.id || point.index) === root.selectedHotspotId
                    readonly property bool injury: point.modelData.injury === true
                    x: Math.max(0, Math.min(1, Number(modelData.x || 0))) * raster.width
                    y: Math.max(0, Math.min(1, Number(modelData.y || 0))) * raster.height
                    z: point.selected || target.hovered ? 4 : 2

                    Button { property string uiColorScope: "ui.control.KnowledgeRasterView.1";
                        id: target
                        objectName: "knowledgeHotspot" + point.index
                        x: -17
                        y: -17
                        width: 34
                        height: 34
                        hoverEnabled: true
                        padding: 0
                        Accessible.name: String(point.modelData.label || "Detalj")
                        background: Rectangle {
                            radius: 17
                            color: point.injury ? "#c05a2c2b" : point.selected ? "#a9b9b9b9" : "#8a151515"
                            border.color: point.injury ? "#f1a494" : point.selected || target.hovered ? RuntimeTheme.GGTheme.accent : RuntimeTheme.GGTheme.accent
                            border.width: point.selected || point.injury ? 2 : 1
                            Rectangle { GGColorTarget { colorKey: "ui.fill.KnowledgeRasterView.1"; }
                                anchors.centerIn: parent
                                width: 5; height: 5; radius: 2.5
                                visible: !point.injury
                                color: point.selected ? RuntimeTheme.GGTheme.accent : RuntimeTheme.GGTheme.accent
                            }
                            GGText { colorKey: "ui.KnowledgeRasterView.1";
                                objectName: "knowledgeInjuryMarker" + point.index
                                anchors.centerIn: parent
                                visible: point.injury
                                text: "×"; textFormat: Text.PlainText
                                color: RuntimeTheme.GGTheme.accent; font.pixelSize: 25
                                Accessible.name: "Markerad skada i övningen"
                            }
                        }
                        contentItem: Item {}
                        onClicked: {
                            root.selectedHotspotId = String(point.modelData.id || point.index)
                            root.hotspotActivated(point.modelData)
                        }
                    }

                    Rectangle {
                        visible: point.selected || target.hovered
                        x: Math.max(-point.x + 8, Math.min(24, raster.width - point.x - width - 8))
                        y: -15
                        width: Math.min(210, pointLabel.implicitWidth + 22)
                        height: 30
                        radius: 4
                        color: "#ee171717"
                        border.color: RuntimeTheme.GGTheme.edge
                        GGText { colorKey: "ui.KnowledgeRasterView.2";
                            id: pointLabel
                            anchors.fill: parent; anchors.leftMargin: 11; anchors.rightMargin: 11
                            verticalAlignment: Text.AlignVCenter
                            text: String(point.modelData.label || "Detalj")
                            textFormat: Text.PlainText
                            color: RuntimeTheme.GGTheme.bright
                            font.pixelSize: 12
                            elide: Text.ElideRight
                        }
                    }
                }
            }
        }
    }

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.NoButton
        onWheel: function(wheel) {
            root.zoomAt(wheel.angleDelta.y > 0 ? 1.18 : 1 / 1.18, wheel.x, wheel.y)
            wheel.accepted = true
        }
    }

    PinchArea {
        anchors.fill: parent
        enabled: root.imageReady
        property real startZoom: 1
        onPinchStarted: startZoom = root.zoom
        onPinchUpdated: function(pinch) {
            root.zoomAt((startZoom * pinch.scale) / root.zoom, pinch.center.x, pinch.center.y)
        }
    }

    Column {
        anchors.centerIn: parent
        width: Math.min(330, parent.width - 48)
        spacing: 12
        visible: !root.imageReady
        GGText { colorKey: "ui.KnowledgeRasterView.3";
            width: parent.width
            text: raster.status === Image.Error ? "Ingen bild i den här vyn" : "Bilden förbereds"
            horizontalAlignment: Text.AlignHCenter
            color: RuntimeTheme.GGTheme.text; font.pixelSize: 17
        }
        GGText { colorKey: "ui.KnowledgeRasterView.4";
            width: parent.width
            text: "Öppna en bild eller en PDF-sida. Klickbara detaljer ligger ovanpå bilden."
            horizontalAlignment: Text.AlignHCenter
            color: RuntimeTheme.GGTheme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap
        }
    }

    Rectangle {
        anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 16
        width: 112; height: 76
        visible: root.imageReady && root.zoom > 1.05
        radius: 4; color: "#d9171717"; border.color: RuntimeTheme.GGTheme.edge
        Image {
            id: overviewImage
            anchors.fill: parent
            anchors.margins: 3
            source: parent.visible ? root.imageSource : ""
            sourceSize: Qt.size(224, 152)
            asynchronous: true
            fillMode: Image.PreserveAspectFit
            smooth: true
        }
        Item {
            id: overviewRegion
            objectName: "knowledgeRasterOverview"
            anchors.centerIn: overviewImage
            width: overviewImage.paintedWidth
            height: overviewImage.paintedHeight
            visible: overviewImage.status === Image.Ready
            clip: true

            Rectangle {
                objectName: "knowledgeRasterVisibleRegion"
                readonly property real visibleLeft: Math.max(0, viewport.contentX - raster.x)
                readonly property real visibleTop: Math.max(0, viewport.contentY - raster.y)
                readonly property real visibleRight: Math.min(raster.width, viewport.contentX + viewport.width - raster.x)
                readonly property real visibleBottom: Math.min(raster.height, viewport.contentY + viewport.height - raster.y)
                x: visibleLeft / Math.max(1, raster.width) * overviewRegion.width
                y: visibleTop / Math.max(1, raster.height) * overviewRegion.height
                width: Math.max(0, visibleRight - visibleLeft) / Math.max(1, raster.width) * overviewRegion.width
                height: Math.max(0, visibleBottom - visibleTop) / Math.max(1, raster.height) * overviewRegion.height
                color: "#20c8a97e"; border.color: RuntimeTheme.GGTheme.accent; border.width: 1
            }
            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: function(mouse) {
                    root.focusPoint(mouse.x / overviewRegion.width, mouse.y / overviewRegion.height, root.zoom)
                }
            }
        }
    }

    Keys.onPressed: function(event) {
        if (event.key === Qt.Key_Plus || event.key === Qt.Key_Equal) {
            root.zoomAt(1.25, width / 2, height / 2); event.accepted = true
        } else if (event.key === Qt.Key_Minus) {
            root.zoomAt(0.8, width / 2, height / 2); event.accepted = true
        } else if (event.key === Qt.Key_0 || event.key === Qt.Key_Home) {
            root.resetView(); event.accepted = true
        }
    }
}
