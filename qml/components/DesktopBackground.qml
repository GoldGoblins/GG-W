pragma ComponentBehavior: Bound
import QtQuick
import "." as RuntimeTheme

Rectangle {
    id: root
    objectName: "desktopBackground"
    property string imageSource: ""
    property color baseColor: RuntimeTheme.GGTheme.canvas
    readonly property string imageState: !imageSource ? "OFF"
        : !picture.source.toString() ? "ERROR"
        : picture.status === Image.Ready ? "READY"
        : picture.status === Image.Error ? "ERROR" : "LOADING"
    color: root.baseColor
    clip: true
    Image {
        id: picture
        objectName: "desktopBackgroundImage"
        anchors.fill: parent
        source: /^file:\/\/\/[^/]/i.test(root.imageSource) ? root.imageSource : ""
        fillMode: Image.PreserveAspectCrop
        horizontalAlignment: Image.AlignHCenter
        verticalAlignment: Image.AlignVCenter
        asynchronous: true
        cache: false
        visible: status === Image.Ready
        // Bound decoding work for large originals while retaining aspect ratio.
        sourceSize.width: 2560
        sourceSize.height: 1440
    }
    Rectangle {
        anchors.fill: parent
        visible: picture.visible
        color: root.baseColor
        opacity: .8
    }
}
