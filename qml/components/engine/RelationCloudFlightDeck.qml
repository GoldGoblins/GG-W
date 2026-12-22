import QtQuick

// Controls live in the pilot's window, on top of the WebEngine projection.
// The two viewport rectangles must match StarChart.layout, including on resize.
Item {
    id: deck
    required property var host
    readonly property bool full: host.panel === "m"
    readonly property bool pilot: !!host.pose.walking || !!host.pose.space
    readonly property bool expanded: full || pilot || open || exploring
    property bool open: false
    property bool armed: false
    property string notice: ""
    property var chart: ({})
    property var world: ({})
    readonly property bool exploring: !!world.active && !full
    readonly property bool outerSky: exploring && !!world.skyMode
    property bool miningOpen: false
    property int miningView: 0
    readonly property bool miningAvailable: outerSky && (world.skyMode==="curve"||world.skyMode==="both")
    onMiningAvailableChanged: if (!miningAvailable) miningOpen=false
    readonly property int suggested: (exploring ? world.suggested : chart.suggested)??0
    onSuggestedChanged: if (!ownScale && !direction && !ruler.pressed) dial=suggested
    property var clock: ({})
    readonly property color ink: "#191919"
    readonly property color gilt: host.gilt
    readonly property color light: "#f3efe6"
    readonly property color subdued: "#cec9bf"
    readonly property color amber: "#ffe4a0"
    readonly property color edge: "#9a8056"
    readonly property string digits: "Consolas"
    readonly property real factor: Math.max(.25, Math.min(1.38, width/1100, height/605))
    function route() {
        armed=false
        send("panel:"+host.panel)
        if (!full) search.focus = false
        if (!visible) stop()
    }
    function receive(d) {
        if (d.world) {
            world=d.world
            if (world.miningView && miningView!==world.miningView) {
                miningView=world.miningView
                miningOpen=true
            }
            if(world.error){ notice=world.error; message.restart() }
        }
        else if (d.clock) clock=d.clock
        else if (d.probe) {
            if(d.probe==="hit"){
                notice=""
                if(visible&&!full)host.toggle("m")
            }else{
                notice="Ingen säker träff. Välj en tydlig yta med Prov."
                message.restart()
            }
        }else {
            chart=d
        }
    }
    function send(code,x=0,y=0) { host.pilot("chart",x,y,code) }
    function scaleInput(code,x=0) { send(full ? code : "world:"+code,x) }
    function wheelStep(wheel) {
        wheel.accepted=true
        return wheel.angleDelta.y/120||wheel.pixelDelta.y/45
    }
    function exitSearch() {
        if (search.activeFocus) host.command("stop",0,"")
        search.focus=false
    }
    function mini(value) { open = value; send("mini",value ? 1 : 0) }
    function travel(key,waypoint=false) {
        if (!key) return
        host.command(waypoint ? "pin" : "travel",0,key)
        host.toggle("")
    }
    function clampUnit(x) { return Math.max(0,Math.min(1,x)) }
    function readNumber(x,n=2) { return Number(x.toFixed(n)).toString().replace(".",",") }
    // A dial gesture is relative to the instant of the initial press. The
    // epoch scale is absolute and uses the nonuniform simulation checkpoints.
    readonly property var spans: [
        [0,30,"30 s"],[0,3600,"1 h"],[1,86400,"1 dygn"],[1,31557600,"1 år"],
        [1,1577880000,"50 år"],[3,1,"Epok"],[2,500,"500 ys"],[2,1e12,"1 ps"]]
    // Follow the map down to the molecular clock or out to cosmological
    // epochs until the user explicitly chooses a different interval.
    property bool ownScale: false
    property int dial: 0
    readonly property int unit: spans[dial][0]
    readonly property real span: spans[dial][1]
    property real thumb: .5
    property int direction: 0
    property real started: 0
    property real offset: 0
    readonly property real indicator: unit===3 ? (clock.epoch || 0) : thumb
    readonly property string instant: {
        if (unit===3) return clock.age||"Idag"
        if (unit===2) return (clock.fine||0)+" ys"
        if (unit===1) return new Date(946728000000+(clock.days||0)*86400000).toISOString().slice(0,19).replace("T"," ")+" UTC"
        const t=Math.max(0,clock.scene||0)
        return Math.floor(t/3600)+":"+("0"+Math.floor(t/60)%60).slice(-2)+":"+("0"+Math.floor(t)%60).slice(-2)+" · "+("0"+Math.floor(t*60)%60).slice(-2)
    }
    function dialTime(action,t=0) { host.pilot("dialTime",t,unit,action) }
    function finishSeek() {
        dialTime("release")
        // All except epoch are relative dials. The new origin is the
        // reached instant. Re-centre before another independent gesture.
        thumb=.5
    }
    function stop() {
        if (direction!==0||ruler.pressed) finishSeek()
        direction=0
    }
    onVisibleChanged: if (!visible) stop()
    function rotate(s) {
        stop(); thumb=.5
        const n=(dial+s+spans.length)%spans.length
        ownScale=n!==suggested
        dial=n
    }
    function play(dir) {
        const previous=direction
        stop()
        if (dir===previous) return
        started=Date.now(); offset=unit===3?indicator:0
        direction=dir
        dialTime("begin")
    }
    Timer {
        interval: deck.unit===3?130:66
        repeat: true; running: deck.direction!==0 && deck.visible
        onTriggered: {
            const delta=(Date.now()-deck.started)/1000*deck.direction
            const t=deck.unit===3 ? deck.clampUnit(deck.offset+delta/60) : delta*deck.span/12
            deck.dialTime("seek",t)
            if (deck.unit!==3) deck.thumb=.5+.5*(delta/12%1)
            else if (t===0||t===1) deck.stop()
        }
    }
    component Label: Text {
        color: deck.light
        font.pixelSize: 13
        font.family: "Georgia"
        textFormat: Text.PlainText
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }
    component Micro: Label {
        color: deck.subdued
        font.family: deck.digits
        font.pixelSize: 12
    }
    component Plate: Rectangle {
        radius: 7
        border.color: deck.edge
        gradient: Gradient {
            GradientStop { position: 0; color: "#e6333333" }
            GradientStop { position: .5; color: "#d9212121" }
            GradientStop { position: 1; color: "#e6181818" }
        }
        Rectangle {
            anchors.fill: parent
            anchors.margins: 3
            color: "transparent"
            radius: 5
            border.color: "#557f704f"
        }
    }
    component Key: Rectangle {
        id: keyCap
        property string label: ""
        property string help: ""
        property bool picked: false
        property bool hot: false
        property int size: 13
        signal fire()
        width: copy.implicitWidth+21
        height: 29
        radius: 4
        color: hit.pressed ? "#756044" : picked ? "#594b34" : hit.containsMouse ? "#443e33" : deck.host.oak
        border.color: picked||hit.containsMouse ? deck.host.cream : deck.edge
        opacity: enabled ? 1 : .45
        Accessible.role: Accessible.Button
        Accessible.name: help||label
        Accessible.onPressAction: fire()
        Label {
            id: copy
            anchors.centerIn: parent
            width: parent.width-8
            horizontalAlignment: Text.AlignHCenter
            font.pixelSize: keyCap.size
            font.weight: Font.DemiBold
            text: keyCap.label
            color: keyCap.picked||hit.containsMouse ? deck.host.cream : keyCap.hot ? deck.amber : deck.light
        }
        MouseArea {
            id: hit
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: keyCap.fire()
        }
    }
    component CountRow: Item {
        id: countRow
        required property string caption
        required property string reading
        required property real count
        height: 30
        Accessible.role: Accessible.StaticText
        Accessible.name: caption+" "+reading
        Label {
            anchors { left:parent.left; right:amount.left; rightMargin:3 }
            height:18; text:countRow.caption; font.pixelSize:12
        }
        Micro {
            id:amount
            anchors.right:parent.right
            height:18; text:countRow.reading; color:deck.amber
        }
        // All three bars span 1 to 10^80. A zero or hidden count has no marker.
        Rectangle {
            id: track
            y:22; width:parent.width; height:2; color:"#554e43"
            Rectangle {
                id: fill
                width:parent.width*deck.clampUnit(Math.log10(Math.max(1,countRow.count))/80)
                height:parent.height; color:deck.gilt
            }
            Repeater {
                model:9
                Rectangle {
                    required property int index
                    x:Math.round((track.width-1)*index/8); y:-2
                    width:1; height:6; color:deck.edge
                }
            }
            Rectangle {
                visible:countRow.count>0
                x:fill.width-2; y:-1; width:4; height:4; rotation:45; color:deck.amber
            }
        }
    }
    component Rail: Item {
        id: rail
        required property int channel
        required property real value
        property real held: 0
        property real dragValue: zone.pressed ? held : deck.clampUnit(value)
        readonly property color accent: channel===2 ? deck.host.cream : deck.gilt
        readonly property real maxLog: deck.host.pose.riding ? 0 : 4
        readonly property real logPace: -4+(4+maxLog)*dragValue
        readonly property string caption: ["FART","LINS","SKALA"][channel]
        readonly property string reading: channel===2 ? (deck.full ? deck.chart.range : deck.world.range||deck.chart.homeRange)||"—" :
            "×"+deck.readNumber(channel===0 ? 2**logPace : 6**dragValue)
        function adjust(v) {
            held=deck.clampUnit(v)
            if(channel===2) deck.scaleInput("scale",held)
            else if(channel===0) deck.host.command("pace",2**(-4+(4+maxLog)*held),"")
            else deck.host.command("lens",6**held,"")
        }
        width: channel===2 ? 56 : 43
        Accessible.role: Accessible.Slider
        Accessible.name: caption+" "+reading
        Accessible.onIncreaseAction: adjust(value+(channel===2?.003:.04))
        Accessible.onDecreaseAction: adjust(value-(channel===2?.003:.04))
        Micro {
            visible: !deck.full
            anchors { top: parent.top; horizontalCenter: parent.horizontalCenter }
            font.family: "Georgia"; font.pixelSize: 10; font.letterSpacing: .5
            text: rail.caption; color: deck.host.cream
        }
        Item {
            id: track
            width: parent.width
            y: deck.full ? 14 : 26
            height: parent.height-y-(deck.full?14:28)
            Rectangle { x:parent.width/2-1; width:2; height:parent.height; color:deck.edge }
            Rectangle {
                x:parent.width/2-1; width:2; anchors.bottom:parent.bottom; height:parent.height*rail.dragValue
                color:rail.accent; opacity:.72
            }
            Repeater {
                model: deck.full ? 41 : 17
                Rectangle {
                    required property int index
                    x: parent.width/2-width-4
                    y: parent.height*(1-index/(deck.full?40:16))
                    width: index%4===0 ? 9 : 4; height:1
                    color: index%4===0 ? "#c5af81" : deck.edge
                }
            }
            Rectangle {
                x: parent.width/2-width/2; y: parent.height*(1-rail.dragValue)-height/2
                width: zone.containsMouse || zone.pressed ? 13 : 11; height: width
                rotation: 45; antialiasing: true
                color: deck.ink; border.color: rail.accent
                Rectangle {
                    anchors.fill: parent; anchors.margins: 2
                    color: zone.containsMouse || zone.pressed ? "#ffba52" : rail.accent
                    antialiasing: true
                }
            }
            MouseArea {
                id: zone
                anchors { fill:parent; topMargin:-12; bottomMargin:-12 }
                hoverEnabled:true; preventStealing:true; cursorShape:Qt.SizeVerCursor
                function seek(y) { rail.adjust(1-(y-12)/track.height) }
                onPressed: mouse=>seek(mouse.y)
                onPositionChanged: mouse=>{ if(pressed) seek(mouse.y) }
                onWheel: wheel=>{
                    if (rail.channel===2) deck.scaleInput("zoom",deck.wheelStep(wheel))
                    else rail.adjust(rail.value+wheel.angleDelta.y/1920)
                }
                onDoubleClicked: {
                    if(rail.channel===2) deck.scaleInput("reset")
                    else rail.adjust(rail.channel===0?4/(4+rail.maxLog):0)
                }
            }
        }
        Micro {
            visible: !deck.full
            anchors { horizontalCenter:parent.horizontalCenter; bottom:parent.bottom }
            font.pixelSize:11; color:rail.accent
            width:parent.width; horizontalAlignment:Text.AlignHCenter
            text: rail.reading
            minimumPixelSize: 9
            fontSizeMode: Text.HorizontalFit
        }
    }
    Item {
        id: stage
        transformOrigin: Item.TopLeft
        scale: deck.factor
        width: deck.width/scale
        height: deck.height/scale
        MouseArea {
            id: mainView
            objectName: "pilotWorld"
            anchors.fill: parent
            visible: deck.exploring
            acceptedButtons: Qt.LeftButton|Qt.RightButton
            preventStealing: true
            property point last
            property real distance
            onPressed: mouse=>{ last=Qt.point(mouse.x,mouse.y); distance=0 }
            onPositionChanged: mouse=>{
                if (!pressed) return
                const dx=mouse.x-last.x, dy=mouse.y-last.y
                distance+=Math.hypot(dx,dy)
                if (distance>=3) deck.send("world:turn",dx/width,dy/height)
                last=Qt.point(mouse.x,mouse.y)
            }
            onReleased: mouse=>{
                if (distance<3) deck.send(mouse.button===Qt.RightButton?"world:scoop":"world:pick",
                                         mouse.x/width,mouse.y/height)
                else deck.send("world:endTurn")
            }
            onCanceled: deck.send("world:endTurn")
            onWheel: wheel=>deck.scaleInput("zoom",deck.wheelStep(wheel))
        }
        MouseArea {
            anchors.fill: parent
            visible: deck.full
            acceptedButtons: Qt.AllButtons
            onPressed: deck.exitSearch()
            onWheel: wheel=>{wheel.accepted=true}
        }
        MouseArea {
            id: map
            objectName: "pilotChart"
            visible: deck.full || deck.pilot || deck.open
            x: stage.width*(deck.full?.05:.74)
            y: stage.height*(deck.full?.08:.59)
            width: stage.width*(deck.full?.72:.26)
            height: stage.height*(deck.full?.8:.4)
            acceptedButtons: Qt.LeftButton|Qt.RightButton|Qt.MiddleButton
            hoverEnabled: true
            preventStealing: true
            cursorShape: pressed?Qt.ClosedHandCursor:Qt.OpenHandCursor
            property point origin
            property point last
            property bool drag
            onPressed: mouse=>{
                deck.exitSearch()
                last=origin=Qt.point(mouse.x,mouse.y)
                drag=false
            }
            onPositionChanged: mouse=>{
                if(!pressed) return
                if(!drag&&Math.hypot(mouse.x-origin.x,mouse.y-origin.y)<3) return
                drag=true
                deck.send(pressedButtons&Qt.LeftButton ? "turn":"move",(mouse.x-last.x)/width,(mouse.y-last.y)/height)
                last=Qt.point(mouse.x,mouse.y)
            }
            onReleased: mouse=>{
                if(!drag&&mouse.button===Qt.LeftButton) deck.send("tap",mouse.x/width,mouse.y/height)
            }
            onDoubleClicked: mouse=>deck.send("centre",mouse.x/width,mouse.y/height)
            onWheel: wheel=>deck.send("zoom",deck.wheelStep(wheel))
        }
        Row {
            visible: !deck.full
            spacing: 4
            anchors { right:parent.right; bottom:parent.bottom; rightMargin:14; bottomMargin:10 }
            Key {
                label: deck.expanded ? "◎  "+(deck.chart.range||"Till mig") : "Visa karta"
                picked:deck.expanded
                help:"Centrera på mig"
                onFire: { deck.mini(true); deck.send("reset") }
            }
            Key {
                objectName:"chartButton"
                label: "M  ·  3D"; hot:true
                onFire:deck.host.toggle("m")
            }
            Key {
                visible:deck.open&&!deck.pilot
                label:"×"; help:"Dölj minikartan"; onFire: deck.mini(false)
            }
        }
        Plate {
            visible: !deck.full
            anchors { left:parent.left; verticalCenter:parent.verticalCenter; leftMargin:14 }
            width: rails.width+8; height:Math.min(298,stage.height*.425)
            Row {
                id: rails
                anchors.centerIn: parent
                height: parent.height-20
                Rail {
                    objectName:"pilotPace"
                    channel:0; height:parent.height
                    value:(4+Math.log2(deck.clock.pace||1))/(4+maxLog)
                }
                Rail {
                    objectName:"pilotLens"
                    visible:!deck.host.pose.inspecting&&(!deck.exploring||!!deck.world.native)
                    channel:1; height:parent.height
                    value:Math.log(deck.clock.lens||1)/Math.log(6)
                }
                Rail {
                    objectName:"pilotScale"
                    channel:2; height:parent.height
                    value:deck.world.scale??deck.chart.homeScale??0
                }
            }
        }
        Plate {
            visible:deck.exploring
            anchors { horizontalCenter:parent.horizontalCenter; bottom:deck.miningOpen?parent.bottom:timeBar.top; bottomMargin:8 }
            readonly property real textWidth:(fields.visible?fields.x:history.visible?history.x:leaveWorld.x)-20
            width:history.visible||deck.world.coordinates ? Math.min(stage.width*.67,735) : Math.min(stage.width*.48,620)
            height:deck.world.coordinates ? Math.max(88,coordinateText.contentHeight+54) : 64
            Key {
                id: leaveWorld
                objectName:"worldReturn"
                anchors {right:parent.right;rightMargin:9;verticalCenter:parent.verticalCenter}
                label:"Tillbaka"
                onFire:deck.send("world:reset")
            }
            Row {
                id: history
                visible:deck.outerSky
                anchors {right:leaveWorld.left;rightMargin:6;verticalCenter:parent.verticalCenter}
                spacing:3
                Key {
                    objectName:"undoStars"
                    width:32;label:"↶";size:17;help:"B · Ångra";enabled:!!deck.world.canUndo
                    onFire:deck.send("world:history",-1)
                }
                Key {
                    objectName:"redoStars"
                    width:32;label:"↷";size:17;help:"N · Gör om";enabled:!!deck.world.canRedo
                    onFire:deck.send("world:history",1)
                }
            }
            Row {
                id: fields
                visible:history.visible&&deck.world.field!==undefined&&!deck.world.coordinates
                anchors {right:history.left;rightMargin:6;verticalCenter:parent.verticalCenter}
                spacing:3
                Key {
                    width:30;label:"‹";size:19;help:"Föregående stjärnfält"
                    enabled:deck.world.field!=="0"
                    onFire:deck.send("world:field",-1)
                }
                Key {
                    objectName:"nextStarField"
                    label:"Nästa ›";help:"Nästa stjärnfält"
                    onFire:deck.send("world:field",1)
                }
            }
            Label {
                x:12;y:6;height:20;width:parent.textWidth
                color:deck.gilt
                text:(deck.world.info||"")+"  ·  "+(deck.world.range||"")
            }
            Micro {
                x:12;y:26;height:deck.world.coordinates ? 16 : 34;width:parent.textWidth
                wrapMode:Text.WordWrap;maximumLineCount:2
                text:deck.world.note||"Dra för att vrida · rulla för att zooma"
            }
            TextEdit {
                id:coordinateText
                objectName:"curveCoordinates"
                visible:!!deck.world.coordinates
                x:12;y:44;width:parent.textWidth;height:contentHeight
                text:deck.world.coordinates||""
                color:deck.host.cream;selectionColor:"#76592d";selectedTextColor:deck.light
                textFormat:TextEdit.PlainText;wrapMode:TextEdit.WrapAnywhere
                font.family:deck.digits;font.pixelSize:Math.min(13,Math.floor(width/46))
                readOnly:true;selectByMouse:true
            }
        }
        // A low-profile time ruler stays clear of the action strip and the globe.
        Plate {
            id: timeBar
            visible: deck.expanded && !deck.miningOpen
            objectName:"pilotTime"
            height: deck.full?61:54
            width: Math.min(deck.full?970:645,stage.width*(deck.full?.716:.485))
            x: deck.full ? stage.width*.051 : (stage.width-width)*.5-12
            anchors { bottom:parent.bottom; bottomMargin:deck.full?8:deck.host.pose.walking ? 56:11 }
            Row {
                id: transport
                anchors { left:parent.left; verticalCenter:parent.verticalCenter; leftMargin:9 }
                spacing:3
                Key {
                    objectName:"pilotBack"
                    label:"◀◀"; size:11; width:36; help:"Bakåt";picked:deck.direction===-1
                    onFire:deck.play(-1)
                }
                Key {
                    label:deck.direction!==0||deck.unit===0&&!deck.clock.paused ? "Ⅱ" : "▶"
                    objectName:"pilotPlay"; width:32; hot:true
                    help:"Paus eller spela"
                    onFire:{
                        if(deck.direction) deck.stop()
                        else if(deck.unit===0) deck.dialTime(deck.clock.paused?"resume":"pause")
                        else deck.play(1)
                    }
                }
                Key {
                    objectName:"pilotAhead"
                    label:"▶▶"; size:11; width:36; help:"Framåt";picked:deck.direction===1
                    onFire:deck.play(1)
                }
            }
            Row {
                id: timescale
                anchors { right:parent.right; verticalCenter:parent.verticalCenter; rightMargin:8 }
                spacing:4
                Key {
                    width:84; label: (deck.unit===3?"":"± ")+deck.spans[deck.dial][2]
                    objectName:"pilotInterval"
                    help:deck.ownScale ? "Rulla tillbaka till kartans intervall för automatisk tidsskala." :
                        "Automatisk tidsskala. Klicka eller rulla för att välja intervall."
                    picked:!deck.ownScale
                    onFire:deck.rotate(1)
                    MouseArea {
                        anchors.fill:parent
                        acceptedButtons:Qt.RightButton
                        onClicked: deck.rotate(-1)
                        onWheel: wheel=>deck.rotate(wheel.angleDelta.y>0 ? 1 : -1)
                    }
                }
                Key {
                    width:30; label:"↺"; size:17; help:"Återställ tiden"
                    onFire: { deck.stop(); deck.thumb=.5; deck.dialTime("reset") }
                }
            }
            Item {
                id: axis
                anchors { left:transport.right; right:timescale.left; margins:14; verticalCenter:parent.verticalCenter }
                height:42
                Micro {
                    text: ["LOKAL","DATUM","MIKRO","KOSMOS"][deck.unit]+"    "+deck.instant
                    anchors.horizontalCenter:parent.horizontalCenter
                    width:parent.width
                    horizontalAlignment:Text.AlignHCenter
                    color:deck.light
                }
                Rectangle { width:parent.width; y:30; height:1; color:"#978362" }
                Rectangle {
                    y:29; height:2; color:deck.gilt
                    width:parent.width*deck.indicator
                }
                Repeater {
                    model:41
                    Rectangle {
                        required property int index
                        x:parent.width*index/40; y:30-height; height:index%5===0 ? 9:4
                        width:1; color:index/40<=deck.indicator ? deck.gilt : deck.subdued
                    }
                }
                Rectangle {
                    x:parent.width*deck.indicator-width/2;y:25
                    width:10;height:10;radius:2;rotation:45
                    color:deck.amber; border.color:deck.ink
                }
                MouseArea {
                    id:ruler
                    objectName:"pilotSeek"
                    anchors.fill:parent
                    hoverEnabled:true; cursorShape:Qt.SizeHorCursor
                    preventStealing:true
                    function seek(x) {
                        deck.thumb=deck.clampUnit(x/width)
                        deck.dialTime("seek",deck.unit===3?deck.thumb:(2*deck.thumb-1)*deck.span)
                    }
                    onPressed: mouse=>{ deck.stop(); deck.dialTime("begin"); seek(mouse.x) }
                    onPositionChanged: mouse=>{ if(pressed) seek(mouse.x) }
                    onReleased: deck.finishSeek()
                    onCanceled: deck.finishSeek()
                    onWheel: wheel=>deck.rotate(wheel.angleDelta.y>0 ? 1 : -1)
                }
            }
        }
        Row {
            id: head
            readonly property real titleWidth: stage.width<880 ? 0 : stage.width<1152 ? 80 : 143
            readonly property real presetWidth: Math.min(87,Math.floor((stage.width*.738-titleWidth-220)/7))
            visible: deck.full
            x:stage.width*.026; y:Math.round((stage.height*.08-height)*.5)
            spacing:5
            Label {
                visible: head.titleWidth>0
                text: head.titleWidth<100 ? "ATLAS" : "ATLAS   /   3D"
                font { pixelSize:17; weight:Font.DemiBold; letterSpacing:1.55 }
                color: deck.gilt; height:32; width:head.titleWidth
            }
            Repeater {
                model:["Prov","Plats","Område","Planet","Banor","Stoft","Nätet"]
                Key {
                    required property int index
                    required property string modelData
                    objectName:"chartLevel"+index
                    label:modelData
                    width:head.presetWidth; size:head.presetWidth<64?11:13
                    height:32
                    onFire:deck.send("level",index)
                }
            }
            Item { width:3; height:1 }
            Key {
                objectName:"zoomInRun"
                width:50; height:32; size:12
                picked:deck.chart.speed<0
                label:picked?"Paus":"In ↓"
                help:"Zooma kontinuerligt inåt eller pausa"
                onFire:deck.send("dive",-1)
            }
            Key {
                objectName:"zoomRate"
                width:46; height:32; size:12
                label:deck.chart.rate>1?"×3":deck.chart.rate<.6?"×⅓":"×1"
                help:"Växla mellan tre zoomhastigheter"
                hot:true
                onFire:deck.send("diveRate")
            }
            Key {
                objectName:"zoomOutRun"
                width:50; height:32; size:12
                picked:deck.chart.speed>0
                label:picked?"Paus":"Ut ↑"
                help:"Zooma kontinuerligt utåt eller pausa"
                onFire:deck.send("dive",1)
            }
        }
        Column {
            visible:deck.full
            x:Math.round((stage.width*.05-width)/2)
            y:stage.height*.09
            spacing:7
            Key { label:"+"; size:19; width:36; help:"Zooma in"; onFire:deck.send("zoom",2) }
            Rail { channel:2; value:deck.chart.scale||0; width:36; height:stage.height*.76-74 }
            Key { label:"−"; size:19; width:36; help:"Zooma ut"; onFire:deck.send("zoom",-2) }
        }
        Rectangle {
            visible: deck.full
            x: map.x; y: map.y; width: map.width; height: 55
            gradient:Gradient {
                GradientStop { position:0; color:"#ff191919" }
                GradientStop { position:.66; color:"#e5191919" }
                GradientStop { position:1; color:"#00191919" }
            }
        }
        Micro {
            visible:deck.full; x:map.x+15; y:map.y+6
            width: map.width-(microButtons.visible ? microButtons.width+34 : 24)
            font.pixelSize:13
            color:deck.gilt
            text:(deck.chart.info||"").toUpperCase()+"    /    "+(deck.chart.range||"…")
        }
        Micro {
            visible:deck.full; x:map.x+16; y:map.y+26
            width:map.width-(microButtons.visible?microButtons.width+34:24)
            text:microButtons.visible?"Vrid  ·  Högerdra för att flytta  ·  Hjul för zoom":
                "Dra för att vrida   ·   Högerdra för att flytta   ·   Dubbelklicka för fokus"
        }
        Loader {
            id: mining
            anchors.fill: parent
            z: 6
            active: deck.visible && deck.miningOpen && deck.miningAvailable
            source: "RelationCloudMining.qml"
            onLoaded: item.deck = deck
            onStatusChanged: if (status===Loader.Error) {
                deck.miningOpen=false
                deck.notice="Starta om Logiklabb för att ladda CPU-minern."
                message.restart()
            }
        }
        // Stay in the left margin of Point View, above the flight controls.
        Plate {
            id: counts
            objectName:"skyCounts"
            visible:deck.outerSky
            z:7; x:14; y:9
            width:expanded ? 164 : 83
            height:expanded ? 149 : 43
            property bool expanded:true
            MouseArea {
                anchors.fill:parent
                acceptedButtons:Qt.AllButtons
                onWheel: wheel=>{wheel.accepted=true}
            }
            Key {
                objectName:"toggleSkyCounts"
                x:7; y:7; width:69
                label:counts.expanded ? "Antal ▴" : "Antal ▾"
                help:counts.expanded ? "Dölj jämförelsen av antal" : "Jämför stjärnadresser, kurvpunkter och öppet fält"
                picked:counts.expanded
                Accessible.checkable:true; Accessible.checked:picked
                onFire:counts.expanded=!counts.expanded
            }
            Micro {
                visible:counts.expanded
                anchors {right:parent.right;rightMargin:10}
                y:7;height:29;text:"Logskala"
            }
            Column {
                visible:counts.expanded
                x:10;y:40;width:parent.width-20
                CountRow {
                    width:parent.width
                    caption:"Stjärnadresser"; reading:"10²⁴"; count:1e24
                }
                CountRow {
                    width:parent.width
                    caption:"Kurvan"; reading:"≈ 1,16 × 10⁷⁷"; count:1.16e77
                }
                CountRow {
                    objectName:"currentSkyCount"
                    width:parent.width
                    readonly property bool hiddenLayer:deck.world.skyMode==="universe"
                    count:hiddenLayer ? 0 : (deck.world.grid?.count ?? deck.world.loadedPoints ?? 0)
                    caption:hiddenLayer ? "Kurvlager" : deck.world.grid ? "Egna rutor" :
                        deck.world.field==="0" ? "Urval · inlästa" : "Fält · inlästa"
                    reading:hiddenLayer ? "Dolt" : count.toLocaleString(Qt.locale("sv_SE"),"f",0)
                }
                Micro {
                    width:parent.width;height:13;font.pixelSize:11
                    text:"1"; color:deck.subdued
                    Micro {
                        anchors.right:parent.right
                        height:parent.height;font.pixelSize:11;text:"10⁸⁰"
                    }
                }
            }
        }
        Row {
            visible:deck.outerSky
            z:7;spacing:4
            anchors { right:parent.right; rightMargin:14; top:parent.top; topMargin:14 }
            Key {
                objectName:"copyPointAddress"
                visible:!!deck.world.pointAddress
                label:"Kopiera adress"
                help:"Kopiera @kurvpunkt med exakta x och y för att öppna punkten igen"
                onFire:{
                    addressText.selectAll()
                    addressText.copy()
                    addressText.deselect()
                    deck.notice="Punktadress kopierad · klistra in den i Logiklabb"
                    message.restart()
                }
                TextEdit {
                    id:addressText
                    objectName:"pointAddressText"
                    visible:false;readOnly:true;textFormat:TextEdit.PlainText
                    text:deck.world.pointAddress||""
                }
            }
            Key {
                objectName:"skyMining";label:"₿ Mining";help:"Öppna eller stäng WebGPU-mining i Hyperspace"
                visible:deck.miningAvailable
                picked:deck.miningOpen
                Accessible.checkable:true;Accessible.checked:picked
                onFire:{
                    deck.miningOpen=!deck.miningOpen
                    if(deck.miningOpen)deck.send("world:scale",1)
                }
            }
            Key {
                objectName:"skyMode_both";label:"Båda";help:"Visa kurvan och universum"
                picked:deck.world.skyMode==="both"
                Accessible.checkable:true;Accessible.checked:picked
                onFire:deck.send("world:both")
            }
            Key {
                objectName:"skyMode_curve";label:"Kurvan";help:"Visa bara kurvan"
                picked:deck.world.skyMode==="curve"
                Accessible.checkable:true;Accessible.checked:picked
                onFire:deck.send("world:curve")
            }
            Key {
                objectName:"skyMode_universe";label:"Universum";help:"Visa bara universum"
                picked:deck.world.skyMode==="universe"
                Accessible.checkable:true;Accessible.checked:picked
                onFire:deck.send("world:universe")
            }
            Key {
                objectName:"skyMode_grid";label:"Punktvy";help:"Visa varje punkt i det öppna fältet i en egen ruta"
                picked:deck.world.skyMode==="grid"
                Accessible.checkable:true;Accessible.checked:picked
                onFire:deck.send("world:grid")
            }
        }
        Key {
            id: probe
            z:7
            objectName:"pilotProbe"
            visible:!deck.full&&!deck.outerSky
            anchors { right:parent.right; rightMargin:14; top:parent.top; topMargin:14 }
            label:deck.armed?"Avbryt":"Prov"
            enabled:!deck.host.pose.inspecting&&(!deck.exploring||!!deck.world.native)
            picked:deck.armed
            help:"Ta ett materialprov ur bilden"
            onFire:{deck.armed=!deck.armed;deck.notice=""}
        }
        MouseArea {
            objectName:"sampleScene"
            visible:deck.armed&&!deck.full
            anchors.fill:parent
            z:6
            cursorShape:Qt.CrossCursor
            acceptedButtons:Qt.LeftButton|Qt.RightButton
            onPressed:mouse=>{
                deck.armed=false
                if(mouse.button===Qt.LeftButton){
                    deck.notice="Läser av ytan …"
                    deck.send("inspect",deck.clampUnit(mouse.x/width),deck.clampUnit(mouse.y/height))
                    message.restart()
                }
            }
        }
        Rectangle {
            visible:!deck.full && (deck.armed||!!deck.notice)
            z:7; anchors { horizontalCenter:parent.horizontalCenter; top:parent.top; topMargin:110 }
            width:instruction.implicitWidth+26; height:36
            color:"#e61c1c1c"; border.color:deck.gilt; radius:6
            Label {
                id:instruction
                anchors.centerIn:parent
                text:deck.armed?"Klicka på ytan du vill undersöka   ·   Högerklicka för att avbryta":deck.notice
            }
        }
        Timer { id:message; interval:3800; onTriggered:deck.notice="" }
        Row {
            id:microButtons
            visible:deck.full && (deck.chart.scale<.572||!!deck.chart.leaf)
            readonly property bool tissue:!!deck.chart.leaf
            readonly property var sizes:tissue?[["mm",-3],["Cell",-4.32],["Cellk.",-5.06],["DNA",-7.77],["Atom",-9.85],["Kärna",-13.92],["Kvark",-16.6],["Sträng",-28]]:
                [["mm",-3],["Molekyl",-8.95],["Atom",-9.85],["Kärna",-13.92],["Kvark",-16.6],["Sträng",-28]]
            anchors { right:map.right; top:map.top; topMargin:4; rightMargin:8 }
            spacing:4
            Repeater {
                model:microButtons.sizes
                Key {
                    required property var modelData
                    required property int index
                    objectName:"chartDetail"+index
                    label:modelData[0]; size:width<49?10:12
                    picked:Math.abs((deck.chart.logMetres??99)-modelData[1])<.2
                    hot:index===microButtons.sizes.length-1
                    width:index===0?37:Math.min(59,Math.floor((map.width-190)/(microButtons.sizes.length-1)-5))
                    help:modelData[0]==="Cellk."?"Cellkärna":label
                    onFire:deck.send("metres",modelData[1])
                }
            }
        }
        Rectangle {
            visible:deck.full
            x:Math.round(stage.width*.774)
            width:stage.width-x; height:stage.height
            color:"#242424"
            Rectangle { width:1; height:parent.height; color:deck.edge }
            Item {
                id:side
                anchors { fill:parent; margins:15 }
                Key {
                    objectName:"applyChartWorld"
                    label:"Visa i 3D"
                    onFire:{ deck.send("world:focus"); deck.host.toggle("") }
                }
                Key {
                    anchors.right:parent.right
                    objectName:"closeAtlas"
                    label:"M   ×"; help:"Stäng kartan"; hot:true
                    onFire: deck.host.toggle("")
                }
                Rectangle {
                    id:searchBar
                    y:44; width:parent.width; height:35
                    radius:5; color:"#161616"
                    border.color:search.activeFocus?deck.gilt:deck.edge
                    Micro {
                        anchors { left:parent.left; leftMargin:10; verticalCenter:parent.verticalCenter }
                        visible: !search.text
                        text:"Sök plats eller objekt"
                    }
                    TextInput {
                        id:search
                        objectName:"chartSearch"
                        anchors { left:parent.left; leftMargin:10; right:parent.right; rightMargin:30; verticalCenter:parent.verticalCenter }
                        selectByMouse:true; clip:true; maximumLength:68
                        font.pixelSize:15
                        color:deck.light; selectionColor:"#7a5e2e"; selectedTextColor:deck.host.cream
                        Accessible.name:"Sök plats eller objekt"
                        onTextChanged: debounce.restart()
                        onAccepted:{
                            debounce.stop()
                            if(text.trim())deck.send("go:"+text)
                            else deck.send("search:")
                            deck.exitSearch()
                        }
                        Keys.onEscapePressed:{ if(text.length)text=""; else deck.host.toggle("") }
                        Timer { id:debounce; interval:155; onTriggered:deck.send("search:"+search.text) }
                    }
                    Label {
                        anchors.right:parent.right
                        width:30; height:parent.height; horizontalAlignment:Text.AlignHCenter
                        text:search.text.length?"×":"⌕"; font.pixelSize:18; color:deck.gilt
                        MouseArea {
                            anchors.fill:parent; cursorShape:Qt.PointingHandCursor
                            onClicked:{ search.text=""; search.forceActiveFocus() }
                        }
                    }
                }
                Row {
                    id:switches
                    y:90; spacing:4; width:parent.width
                    Repeater {
                        model: ["Höjd","Modell","Linjer"]
                        Key {
                            required property int index
                            required property string modelData
                            width:(side.width-8)/3; label:modelData; picked:deck.chart.style===index
                            onFire:deck.send("style",index)
                        }
                    }
                }
                Row {
                    y:125; spacing:4
                    Key {
                        label:"Rutnät"; picked:!!deck.chart.axial; width:(side.width-4)*.395
                        onFire:deck.send("grid")
                    }
                    Key {
                        label:deck.chart.moving?"Solen i rörelse":"Följ solen"; width:(side.width-4)*.605
                        picked:!!deck.chart.moving; hot:true
                        objectName:"chartDrift"
                        onFire: deck.send("moving")
                    }
                }
                Column {
                    id:detail
                    width:parent.width; y:170; spacing:6
                    Label {
                        width:parent.width
                        font { pixelSize:19; weight:Font.DemiBold }
                        text:deck.chart.selected||deck.chart.focus||"Din position"
                    }
                    Micro {
                        width:parent.width; visible:!!deck.chart.selected
                        color:deck.amber; text:"AVSTÅND   "+(deck.chart.distance||"—")
                    }
                    Label {
                        visible:!!text; width:parent.width
                        wrapMode:Text.Wrap; maximumLineCount:2
                        text:deck.chart.material||deck.chart.region||""
                        color:deck.gilt
                    }
                    Row {
                        visible:(deck.chart.samples||[]).length>1
                        spacing:5
                        Repeater {
                            model:deck.chart.samples||[]
                            Key {
                                required property int index
                                required property string modelData
                                objectName:"chartElement"+index
                                label:modelData
                                picked:deck.chart.element===modelData
                                width:Math.min(42,(side.width-20)/5);height:26
                                onFire:deck.send("element",index)
                            }
                        }
                    }
                    Label {
                        width:parent.width; visible:!!text; wrapMode:Text.Wrap
                        maximumLineCount:stage.height<705?3:5
                        text:deck.chart.error||deck.chart.bookError||deck.chart.description||"Välj en punkt på kartan. Dubbelklicka för att flytta fokus."
                        color:deck.chart.error?deck.amber:deck.subdued
                    }
                    Row {
                        visible:!!deck.chart.selected
                        spacing:4
                        Key {
                            label:"Fokus"; width:(side.width-4)*.35; onFire:deck.send("focus")
                        }
                        Key {
                            label:deck.chart.pinned?"Ta bort mål":"+  Sätt mål"
                            width:(side.width-4)*.65; hot:true
                            objectName:"chartWaypoint"
                            help:"Spara upp till åtta mål i pågående simulering"
                            onFire:{
                                deck.send("pin")
                                search.text=""
                                tabs.page=1
                            }
                        }
                    }
                    Row {
                        spacing:4
                        Key {
                            width: deck.chart.travel ? (side.width-(deck.chart.pin?8:4))/(deck.chart.pin?3:2) : side.width
                            label:"Till mig"; picked:true
                            onFire:deck.send("reset")
                        }
                        Key {
                            visible:!!deck.chart.pin && !!deck.chart.travel
                            label:"Följ"; width:(side.width-8)/3
                            onFire:deck.travel(deck.chart.travel,true)
                        }
                        Key {
                            visible:!!deck.chart.travel; label:"Res"; objectName:"chartTravel"
                            width:(side.width-(deck.chart.pin?8:4))/(deck.chart.pin?3:2)
                            onFire:deck.travel(deck.chart.travel)
                        }
                    }
                }
                Row {
                    id:tabs
                    y:detail.y+detail.height+14
                    spacing:4
                    property int page:0
                    Key {
                        width:(side.width-12)*.225; label:"Mål "+(deck.chart.points||[]).length; size:12
                        picked:tabs.page===1&&!search.text
                        onFire:{search.text="";tabs.page=1}
                    }
                    Key {
                        width:(side.width-12)*.25; label:search.text?"Träffar":"I vyn"; size:12
                        help:"Synliga objekt i kartans utsnitt"
                        picked:tabs.page===0||!!search.text
                        onFire:{search.text="";tabs.page=0}
                    }
                    Key {
                        width:(side.width-12)*.255; label:"Platser"; size:12
                        picked:tabs.page===2&&!search.text
                        onFire:{search.text="";tabs.page=2}
                    }
                    Key {
                        objectName:"chartLibrary"
                        width:(side.width-12)*.27; label:"Prov "+(deck.chart.allSamples||0); size:12
                        picked:tabs.page===3&&!search.text
                        onFire:{search.text="";tabs.page=3}
                    }
                }
                Row {
                    id:bookTools
                    anchors { left:parent.left; top:tabs.bottom; topMargin:5 }
                    spacing:4;visible:tabs.page===3&&!search.text
                    Key {
                        objectName:"saveSpecimen"
                        width:(side.width-76)*.56; height:26; size:12
                        label:"Spara prov"; hot:true; enabled:!!deck.chart.canSave
                        help:"Spara adress, skala och valt ämne under pågående simulering"
                        onFire:deck.send("saveSample")
                    }
                    Key {
                        objectName:"undoSpecimen"
                        width:(side.width-76)*.44; height:26; size:12
                        label:"Ångra"; enabled:!!deck.chart.canUndo
                        onFire:deck.send("undoSample")
                    }
                    Key {
                        width:32; height:26; label:"‹"; enabled:deck.chart.page>0
                        onFire:deck.send("bookPage",-1)
                    }
                    Key {
                        width:32; height:26; label:"›"; enabled:deck.chart.lastPage===false
                        onFire:deck.send("bookPage",1)
                    }
                }
                ListView {
                    id:dest
                    objectName:"chartDestinations"
                    anchors { left:parent.left; right:parent.right; top:bookTools.visible?bookTools.bottom:tabs.bottom; topMargin:7; bottom:parent.bottom }
                    clip:true; spacing:1
                    // Keep the scroll offset and pressed delegate through camera telemetry.
                    readonly property string source: JSON.stringify(search.text?(deck.chart.results||[]):
                        tabs.page===3?(deck.chart.library||[]):tabs.page===1?(deck.chart.points||[]):tabs.page===0?(deck.chart.nearby||[]):deck.host.book.destinations||[])
                    model:JSON.parse(source)
                    boundsBehavior:Flickable.StopAtBounds
                    onModelChanged: if(!moving)currentIndex=0
                    Micro {
                        width:parent.width; wrapMode:Text.Wrap; visible:dest.count===0
                        text:search.text?"Inga träffar":tabs.page===3?
                            (deck.chart.bookError||"Zooma in på ett material till millimeterskala och spara provet här."):tabs.page===0?
                            "Välj en punkt i kartan eller sök på namn eller latitud och longitud.":"Välj en plats och tryck på Sätt mål."
                    }
                    delegate: Rectangle {
                        id:entry
                        required property var modelData
                        required property int index
                        readonly property bool location: typeof modelData==="object"
                        readonly property string title: location ? modelData.title : modelData
                        width:ListView.view.width; height:32; radius:3
                        color:rowHit.containsMouse?"#433e35":title===deck.chart.selected?"#504431":"transparent"
                        Label {
                            width:parent.width-45; x:6; height:parent.height
                            color:entry.title===deck.chart.selected?deck.amber:deck.light
                            text:entry.title
                        }
                        Micro {
                            anchors { right:parent.right; rightMargin:7; verticalCenter:parent.verticalCenter }
                            color:entry.location&&!entry.modelData.point ? deck.amber : deck.gilt
                            text:entry.location&&!entry.modelData.point?"Res":"↗"
                        }
                        MouseArea {
                            id:rowHit
                            anchors.fill:parent; cursorShape:Qt.PointingHandCursor; hoverEnabled:true
                            onClicked:{
                                deck.exitSearch()
                                if(entry.location){
                                    if(entry.modelData.point)deck.send("find:"+entry.modelData.id)
                                    else deck.travel(entry.modelData.id)
                                }else deck.send(search.text?"result":tabs.page===3?"loadSample":tabs.page===0?"nearby":"nextPin",entry.index)
                            }
                        }
                    }
                    Rectangle {
                        parent:dest
                        visible:dest.contentHeight>dest.height
                        color:deck.edge; radius:2; width:3
                        x:dest.width-width
                        height:dest.visibleArea.heightRatio*dest.height
                        y:dest.visibleArea.yPosition*dest.height
                    }
                }
            }
        }
    }
}
