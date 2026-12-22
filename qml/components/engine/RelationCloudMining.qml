import QtQuick
import GG.Logiklabb 1.0

Item {
    id: view
    objectName: "hyperspaceMining"
    property var deck
    property var stats: ({})
    property bool solo: false
    property bool shared: false
    readonly property bool live: solo || shared
    function selectMode(mode) {
        solo=mode==="solo"
        shared=mode==="shared"
        stats={}
        history=[]
        plot.requestPaint()
    }
    property int profile: 0
    readonly property var capacity: miner.capacity(profile)
    readonly property real fleet: Number(capacity[0]) || 10000
    readonly property int perPoint: fleet/10000
    property var history: []
    readonly property var orbit: deck && deck.world.orbit || []
    readonly property bool busy: !!stats.active
    readonly property color gold: "#f2cd88"
    readonly property color cream: "#fff1ce"
    readonly property color green: "#a2deb0"
    readonly property color mute: "#ccc6ba"
    readonly property real rate: !busy && stats.average!==undefined ? stats.average : (stats.rate || 0)
    readonly property int wins: (stats.blocks || 0) + (stats.candidates || 0)
    property real flash: 0
    onWinsChanged: if (wins) pulse.restart()
    NumberAnimation { id: pulse; target: view; property: "flash"; from: 1; to: 0; duration: 1350 }
    MiningControl { id: miner }
    Component.onDestruction: miner.stop()
    function number(x) { return Number(x||0).toLocaleString(Qt.locale("sv_SE"),'f',0) }
    function refresh() {
        stats=miner.poll()
        if (stats.active && stats.total) {
            history=history.slice(-53).concat([rate])
            plot.requestPaint()
        }
    }
    function run() {
        if (busy) miner.stop()
        else {
            history=[]
            plot.requestPaint()
            address.focus=false
            miner.start(live,live ? address.text.trim() : "",profile,shared)
        }
        refresh()
    }
    Timer { interval: 180; repeat: true; running: view.busy && view.visible; onTriggered: view.refresh() }

    // The compact profile assigns virtual lanes to the ring by ID modulo 10,000.
    // Reproject one texture as the pilot turns. No frame-by-frame point uploads.
    Item {
        width: 720; height: width
        visible: view.orbit.length===6
        opacity: view.busy && view.stats.total ? 1 : .46
        transform: Matrix4x4 {
            matrix: {
                const v=view.orbit
                if (v.length!==6) return Qt.matrix4x4()
                const a=v[2]*view.width/250,b=v[4]*view.width/250
                const c=v[3]*view.height/250,d=v[5]*view.height/250
                return Qt.matrix4x4(a,b,0,v[0]*view.width-360*(a+b),
                                    c,d,0,v[1]*view.height-360*(c+d),
                                    0,0,1,0,0,0,0,1)
            }
        }
        Canvas {
            id: lanes
            objectName: "miningLanes"
            anchors.fill: parent
            onPaint: {
                const ctx=getContext("2d")
                ctx.clearRect(0,0,width,height)
                for (let band=0; band<20; band++) {
                    const r=298+band*1.65
                    ctx.fillStyle=band%5===0 ? "#ffd590" : band%2===0 ? "#af8951" : "#b2a183"
                    for (let k=0;k<500;k++) {
                        const t=k*Math.PI/250
                        const size=k%25===0 ? 2 : 1.3
                        ctx.fillRect(360+r*Math.cos(t)-size/2,360+r*Math.sin(t)-size/2,size,size)
                    }
                }
                ctx.strokeStyle="#bf9c65"
                ctx.beginPath()
                for(let j=0;j<100;j++){
                    const t=j*Math.PI/50
                    ctx.moveTo(360+332*Math.cos(t),360+332*Math.sin(t))
                    const r=j%5===0?338:335
                    ctx.lineTo(360+r*Math.cos(t),360+r*Math.sin(t))
                }
                ctx.stroke()
            }
        }
        // The large profile tracks completed 1,000-attempt jobs.
        Item {
            anchors.fill: parent
            visible: view.busy && !!view.stats.total
            rotation: view.profile===3 ? (view.stats.completedLanes||0)*.036 :
                      Math.floor((view.stats.total||0)/10000)*3.6
            Behavior on rotation { NumberAnimation { duration: 178 } }
            Repeater {
                model: 12
                Item {
                    required property int index
                    anchors.fill: parent
                    rotation: -index*.72
                    Rectangle {
                        x: 657; y: 358; width: 35; height: 3
                        opacity: (12-parent.index)/12
                        color: view.cream
                    }
                }
            }
        }
        Rectangle {
            visible: view.wins>0
            readonly property int lane: view.profile===3 ? (view.stats.winner||0)%10000 :
                Math.floor((view.stats.winner||0)%view.fleet/view.perPoint)
            readonly property real theta: (lane%500)*Math.PI/250
            readonly property real r: 298+Math.floor(lane/500)*1.65
            x: 360+r*Math.cos(theta)-width/2
            y: 360+r*Math.sin(theta)-height/2
            width: 10+view.flash*24; height: width; radius: width/2
            border.width: 2; border.color: view.green
            color: "#703b754c"
            Rectangle { anchors.centerIn: parent; width: 5; height: 5; radius: 3; color: "#ffffff" }
        }
    }
    component Readout: Text {
        color: view.mute
        textFormat: Text.PlainText
        font.family: "Consolas"
        font.pixelSize: 12
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    component Button: Rectangle {
        id: button
        property string label
        property bool picked: false
        signal fire()
        height: 28
        radius: 4
        border.color: picked ? view.cream : "#aa8a54"
        color: hit.pressed ? "#826443" : picked ? "#584930" : hit.containsMouse ? "#413a30" : "#242320"
        opacity: enabled ? 1 : .5
        Accessible.role: Accessible.Button
        Accessible.name: label
        Accessible.onPressAction: if (enabled) fire()
        Readout {
            anchors.centerIn: parent
            text: button.label; color: view.cream; font.family: "Georgia"; font.weight: Font.DemiBold
        }
        MouseArea {
            id: hit; anchors.fill: parent; hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: button.fire()
        }
    }
    component Pair: Item {
        property string caption
        property string value
        width: body.width; height: 17
        Readout { text: parent.caption; anchors.left: parent.left }
        Readout { text: parent.value; color: view.cream; anchors.right: parent.right }
    }
    Rectangle {
        id: card
        objectName: "miningPanel"
        anchors { right: parent.right; rightMargin: 14; top: parent.top; topMargin: 56 }
        width: 264; height: body.height+26
        color: "#f01c1b19"; radius: 7; border.color: "#a58b5e"
        Rectangle { anchors.fill: parent; anchors.margins: 3; color: "transparent"; radius: 5; border.color: "#56776447" }
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: wheel=>{wheel.accepted=true} }
        Column {
            id: body
            x: 13; y: 13; width: parent.width-26; spacing: 3
            Item {
                width: parent.width; height: 20
                Readout { text: "Bitcoin  ·  SHA-256d"; font.family: "Georgia"; font.pixelSize: 15; color: view.gold }
                Readout { anchors.right: parent.right; color: view.busy?view.green:view.mute; text: view.busy?view.stats.seconds+" s":view.stats.average!==undefined?"Snitt":"WebGPU" }
            }
            Row {
                spacing: 5
                Button {
                    objectName: "miningLocal"
                    label: "Lokalt"; width: 68; picked: !view.live; enabled: !view.busy
                    onFire: view.selectMode("local")
                }
                Button {
                    objectName: "miningShared"
                    label: "Delad pool"; width: 86; picked: view.shared; enabled: !view.busy
                    onFire: view.selectMode("shared")
                }
                Button {
                    objectName: "miningSolo"
                    label: "BTC solo"; width: 74; picked: view.solo; enabled: !view.busy
                    onFire: view.selectMode("solo")
                }
            }
            Readout {
                text: view.shared ? "DirectPool · PPLNS · 1 % · 2 min" : view.solo ? "SoloPool.eu · TLS · 2 min" : "Lokala testblock · inga BTC"
                color: view.gold
            }
            Rectangle {
                visible: view.live && !view.busy
                width: body.width; height: 30; radius: 3; color: "#171615"
                border.color: address.activeFocus?view.cream:"#806b4e"
                TextInput {
                    id: address
                    objectName: "miningPayout"
                    anchors.fill: parent; anchors.margins: 5
                    verticalAlignment: TextInput.AlignVCenter
                    color: view.cream; font.family: "Consolas"; font.pixelSize: 12
                    maximumLength: 90; clip: true; selectByMouse: true
                    inputMethodHints: Qt.ImhNoPredictiveText
                    Accessible.name: "Offentlig BTC-adress för blockbelöning"
                    Readout { anchors.verticalCenter: parent.verticalCenter; visible: !address.text; text: "Offentlig BTC-adress · 1, 3, bc1…" }
                }
            }
            Readout {
                visible: view.live
                text: address.text.length>14 ? "Till  "+address.text.slice(0,9)+"…"+address.text.slice(-7) : "Poolen får adress och IP"
            }
            Button {
                objectName: "miningCapacity"
                label: (view.profile===3 ? "5 biljoner GPU-jobb" :
                        view.number(view.fleet)+" virtuella miners")+(view.busy?"":"  ↻")
                width: body.width; height: 24
                enabled: !view.busy
                onFire: {
                    view.profile=(view.profile+1)%4
                    view.stats={};view.history=[];plot.requestPaint()
                }
            }
            Item {
                width: parent.width; height: 30
                Readout {
                    objectName: "miningRate"
                    text: view.rate>=1e6 ? (view.rate/1e6).toFixed(2)+" MH/s" : (view.rate/1000).toFixed(1)+" kH/s"
                    color: view.green; font.pixelSize: 19
                }
                Canvas {
                    id: plot
                    anchors.right: parent.right; width: 97; height: 24
                    onPaint: {
                        const ctx=getContext("2d"), h=view.history
                        ctx.clearRect(0,0,width,height)
                        ctx.strokeStyle="#685943";ctx.beginPath();ctx.moveTo(0,23);ctx.lineTo(width,23);ctx.stroke()
                        const peak=Math.max(1,...h)
                        ctx.beginPath()
                        for(let i=0;i<h.length;i++){
                            const x=width-1-(h.length-1)*1.8,y=22-19*h[i]/peak
                            if(i)ctx.lineTo(x+i*1.8,y)
                            else ctx.moveTo(x,y)
                        }
                        ctx.strokeStyle="#abe0ad";ctx.lineWidth=1.4;ctx.stroke()
                    }
                }
            }
            Pair { caption: "Försök"; value: view.number(view.stats.total) }
            Pair {
                visible: view.profile===3
                caption: "Klara GPU-jobb"
                value: view.number(view.stats.completedLanes)
            }
            Pair {
                visible: view.profile===3
                caption: "GPU-data / omgång"
                value: view.stats.packetBytes ? view.stats.packetBytes+" B" : "128 in · 384 ut"
            }
            Pair { caption: "Höjd / jobb"; value: (view.stats.height||"–")+" / "+(view.stats.jobs||0) }
            Pair {
                caption: "Pbit · XYZ"
                value: (view.stats.vendor||"WebGPU")+"  ↺ "+view.number(view.stats.batches)
            }
            Pair { visible: view.live; caption: "Skickat / OK / nekat"; value: (view.stats.sent||0)+" / "+(view.stats.accepted||0)+" / "+(view.stats.rejected||0) }
            Pair { caption: view.live?"Blockkandidater":"Testblock"; value: view.number(view.wins) }
            Readout {
                text: view.wins ? "Senaste träff · #"+((view.stats.winner%view.fleet)+1) :
                      view.stats.nonce!==undefined ? "Stickprov · nonce "+view.stats.nonce : "SHA-256d · 80 byte in"
                color: view.gold
            }
            Readout {
                width: body.width; height: 30; wrapMode: Text.WrapAnywhere
                font.pixelSize: 11
                text: view.stats.last||view.stats.digest||"Väntar på första beräkningen"
                color: view.cream
            }
            Readout {
                objectName: "miningStatus"
                width: body.width; height: 32; wrapMode: Text.WordWrap
                text: !view.busy && view.stats.average!==undefined && !view.stats.candidates ?
                    view.stats.status+" · "+Number(view.stats.elapsed).toFixed(2).replace(".",",")+" s\n"+
                    view.number(view.stats.pbitRows)+" Pbit-intervall återställda" :
                    view.stats.status || (view.shared ?
                    "Okrypterad TCP · adress och IP. Utdelning vid poolblock." : view.solo ?
                    "Belöning vid eget giltigt block. GPU-drift drar el." :
                    view.profile===3 ? "1 000 försök per jobb. Upp till 4 000 jobb per omgång." :
                    "Aquarius · två minuter · "+view.perPoint+" virtuella miners per punkt.")
            }
            Button {
                objectName: "miningRun"
                width: body.width; height: 30
                label: view.busy?"Stoppa":view.shared?"Starta DirectPool · 2 min":view.solo?"Starta BTC solo · 2 min":"Starta lokalt prov"
                picked: true
                enabled: !view.live||view.busy||address.text.length>=14
                onFire: view.run()
            }
        }
    }
}
