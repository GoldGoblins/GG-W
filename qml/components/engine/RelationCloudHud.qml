import QtQuick

Item {
    id: hud
    property var pose: ({})
    property var book: ({})
    property string panel: ""
    property string pixels: ""
    property string world: ""
    property int chosen: 0
    property bool merlin: true
    property bool inspectWizard: true
    property bool boots: false
    property bool glass: false
    readonly property color gilt: "#eac986"
    readonly property color cream: "#fff2ca"
    readonly property color oak: "#ed191915"
    readonly property var names: ["Skrivare","Stjärnräknare","Stenhuggare","Köpman","Läkare","Kurir","Skriftlärd","Urmakare","Vävare","Gotisk resenär","Sjöfarare","Bågmakare","Budbärare","Ryttare","Tryckarlärling","Gjutare","Fjäderkonstnär","Keramiker","Bronsgjutare","Jägare","Navigatör","Ljusvävare","Sändebud","Pilot","Spjutvakt","Bågskytt","Vagnsvakt","Sjökrigare","Hoplit","Legionär","Stadsvakt","Janitsjar","Keltisk vakt","Gotisk fotsoldat","Nordisk vakt","Spejare","Utryttare","Livvakt","Stadsknekt","Pikenerare","Örnkrigare","Byvakt","Palatsvakt","Kustvakt","Havsvakt","Solriddare","Fältvakt","Hamnväktare","Tempelprästinna","Hovastronom","Överstepräst","Drottning","Prästinna","Pontifex","Rabbin","Imam","Äldste","Biskop","Lagman","Rådsäldste","Khan","Munk","Predikant","Klosterbroder","Kalenderpräst","Byäldste","Tempelpräst","Berättare","Havsdrottning","Soldrottning","Stjärnäldste","Arkivarie"]
    property int tool: 0
    property int outfit: 5
    property bool shield: false
    property int tint: 0
    readonly property bool matching: !merlin && outfit%24===portrait%24
    readonly property var kit:(book.gear||[])[portrait%24]||["","Sköld","Vapen","Redskap"]
    function wear(){inspectWizard=false;merlin=false;outfit=portrait;command("gear",outfit,"outfit")}
    property int portrait: 5
    readonly property var tones: ["#123447","#255362","#4e9188","#deba7e","#aca966","#849153","#455f42","#ac784b","#85583e","#e8dec2"]
    signal command(string kind, real amount, string key)
    function receive(data) {
        const d=JSON.parse(data)
        if (d.world) { world=d.world; atlas.requestPaint(); return }
        if (d.entries) { book=d; return }
        pose=d
        if(d.pixels)pixels=d.pixels
        if(inGame)dial.requestPaint()
        if(inGame||d.route)compass.requestPaint()
    }
    function toggle(code) {
        panel=code===panel?"":code
        command("stop",0,"")
        if(panel)command("panel",0,panel)
    }
    function press(k) {
        if (["m","j","c","l","h"].indexOf(k)>=0) toggle(k)
        else if(k==="escape")toggle("")
        else {
            command("key",1,k)
            command("key",0,k)
        }
    }
    component Chip: Rectangle {
        id: chip
        property string label
        property bool picked: false
        signal fired()
        color: hit.pressed?"#845839":picked?"#55442c":hit.containsMouse?"#443624":hud.oak
        border.color: picked||hit.containsMouse?hud.cream:"#a68250"
        radius: 4
        height: 32
        width: copy.implicitWidth+22
        Text {
            id: copy
            anchors.centerIn: parent
            text: chip.label
            font.family: "Georgia"
            font.pixelSize: 14
            color: hud.cream
        }
        MouseArea {
            id: hit
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: chip.fired()
        }
    }
    Item {
        visible: !!hud.pose.sight && hud.panel===""
        anchors.fill: parent
        readonly property real reach: Math.max(8, height*(locked ? .02 : (hud.pose.aperture || .02))/.55/2)
        readonly property bool locked: hud.pose.aimX!==undefined
        Repeater {
            model: 4
            Item {
                required property int index
                anchors.centerIn: parent
                rotation: index*90
                Rectangle {
                    x: parent.parent.reach; y:-1
                    width: 7; height: 2; radius:1
                    color:hud.cream
                    border.width:.5; border.color:"#9534230d"
                }
            }
        }
        Rectangle {
            visible:parent.locked
            x:parent.width*(1+(hud.pose.aimX||0))/2-width/2
            y:parent.height*(1-(hud.pose.aimY||0))/2-height/2
            width:parent.reach*1.35; height:width; radius:width/2
            color:"transparent"; border.width:1.5; border.color:"#79f5e1"
        }
    }
    readonly property bool inGame: !!pose.walking && panel===""
    readonly property int bearing: Math.round((pose.yaw||0)*180/Math.PI+360)%360
    function distanceText(m){return m>=1000?Math.round(m/1000)+" km":m+" m"}
    Item {
        visible:hud.inGame || (!!hud.pose.route && hud.panel==="")
        anchors {top:parent.top;topMargin:7;horizontalCenter:parent.horizontalCenter}
        width:Math.min(394,hud.width*.51); height:66
        Canvas {
            id:compass
            anchors.fill:parent
            onVisibleChanged:if(visible)requestPaint()
            onPaint:{
                const c=getContext("2d"),r=width/2
                c.clearRect(0,0,width,height)
                const g=c.createLinearGradient(0,0,width,0)
                g.addColorStop(0,"#00100e0d");g.addColorStop(.24,"#b7101014")
                g.addColorStop(.76,"#b7101014");g.addColorStop(1,"#00100e0d")
                c.fillStyle=g;c.fillRect(0,0,width,55)
                c.fillStyle="#efd097";c.fillRect(5,27,width-10,1)
                for(let a=-60;a<=60;a++){
                    const x=r+a*width/123,deg=(hud.bearing+a+360)%360
                    if(deg%5)continue
                    c.fillStyle=deg%45?"#c5af81":"#fff7bf"
                    c.fillRect(x,deg%15?22:19,1,deg%15?5:8)
                    if(!(deg%45)){
                        c.font="bold 13px Georgia";c.textAlign="center"
                        c.fillText(["N","NO","O","SO","S","SV","V","NV"][deg/45],x,15)
                    }
                }
                c.fillStyle="#ffe4a0";c.strokeStyle="#452916";c.lineWidth=1.5
                c.beginPath();c.moveTo(r-5,20);c.lineTo(r+5,20);c.lineTo(r,31);c.closePath();c.fill();c.stroke()
                if(hud.pose.goal){
                    const d=(hud.pose.needle-hud.pose.yaw)*180/Math.PI
                    const x=r+width*Math.max(-.48,Math.min(.48,((d+540)%360-180)/123))
                    c.save();c.translate(x,27);c.rotate(Math.PI/4)
                    c.fillStyle="#ffba52";c.fillRect(-4,-4,8,8);c.strokeRect(-4,-4,8,8);c.restore()
                }
            }
        }
        Text {
            anchors.horizontalCenter:parent.horizontalCenter;y:30
            font.family:"Georgia";font.pixelSize:16;font.bold:true
            color:hud.cream;text:hud.pose.area||"";width:parent.width*.9;elide:Text.ElideRight
            horizontalAlignment:Text.AlignHCenter;style:Text.Outline;styleColor:"#77110d09"
        }
        Text {
            anchors.horizontalCenter:parent.horizontalCenter;y:51
            font.family:"Georgia";font.pixelSize:12;color:"#ffe7ad";style:Text.Outline;styleColor:"#aa181615"
            text:hud.pose.route || (hud.pose.goal?hud.pose.goal+"   "+hud.distanceText(hud.pose.metres):hud.pose.mode||"")
        }
    }
    Rectangle {
        visible:hud.inGame&&!hud.pose.space
        anchors { right:parent.right; top:parent.top; margins:17 }
        width:Math.min(156,hud.width*.185);height:width;radius:width/2
        border.width:2;border.color:"#37221b"
        gradient:Gradient {
            GradientStop {position:0;color:"#ffe3a2"}
            GradientStop {position:.28;color:"#a57236"}
            GradientStop {position:.66;color:"#38211d"}
            GradientStop {position:1;color:"#d7a05d"}
        }
        Rectangle {
            anchors {fill:parent;margins:5}
            radius:width/2;color:"#201f20";border.color:"#f1cb85"
        }
        Canvas {
            id:dial
            anchors { fill:parent; margins:8 }
            onVisibleChanged:if(visible)requestPaint()
            onPaint:{
                const c=getContext("2d"),r=width/2,t=hud.pose
                c.clearRect(0,0,width,width);c.save();c.translate(r,r)
                c.beginPath();c.arc(0,0,r,0,Math.PI*2);c.clip()
                const p=hud.pixels,cell=r/26
                for(let i=0;i<p.length;i++){
                    const x=(i%63-31.5+(t.dx||0)*26)*cell,y=(Math.floor(i/63)-31.5+(t.dy||0)*26)*cell
                    c.fillStyle=hud.tones[Number(p[i])];c.fillRect(x,y,cell+1,cell+1)
                    if(p[i-63]>p[i]){c.fillStyle="#45271b12";c.fillRect(x,y,cell+1,cell)}
                    if(p[i-63]<p[i]){c.fillStyle="#4cfce8ae";c.fillRect(x,y,cell+1,cell)}
                }
                const edge=c.createRadialGradient(0,0,.62*r,0,0,r)
                edge.addColorStop(0,"#00121919");edge.addColorStop(1,"#af0f1213")
                c.fillStyle=edge;c.fillRect(-r,-r,r*2,r*2)
                for(let j=0;j<60;j++){
                    c.fillStyle=j%5?"#accca86d":"#fff3c8"
                    c.fillRect(-.65,-r,1.3,j%5?2:6);c.rotate(Math.PI/30)
                }
                const marks=t.markers||[]
                for(let j=0;j<marks.length;j++){
                    const a=marks[j]
                    c.fillStyle=a[2]?"#ffe784":a[3]==="fyr"?"#ff8b67":"#f5f2d0"
                    c.strokeStyle="#352419"
                    c.beginPath();c.arc(a[0]*r,a[1]*r,a[2]?5:3,0,Math.PI*2);c.fill();c.stroke()
                }
                c.rotate(t.yaw||0);c.fillStyle="#fff6c1";c.strokeStyle="#251905";c.lineWidth=1.6
                c.beginPath();c.moveTo(0,-11);c.lineTo(7,8);c.lineTo(0,4);c.lineTo(-7,8);c.closePath();c.fill();c.stroke()
                c.fillStyle="#cb8133";c.beginPath();c.moveTo(0,-9);c.lineTo(5,6);c.lineTo(0,3);c.fill();c.restore()
            }
        }
        Text {anchors.horizontalCenter:parent.horizontalCenter;y:-8;color:hud.cream;style:Text.Outline;styleColor:"black";font.bold:true;text:"N"}
        Text {anchors.horizontalCenter:parent.horizontalCenter;y:parent.height+1;color:hud.cream;style:Text.Outline;styleColor:"#89100b04";font.pixelSize:11;text:hud.bearing+"°   ·   "+hud.distanceText(hud.pose.range||0)}
        MouseArea {anchors.fill:parent;onClicked:hud.toggle("m");cursorShape:Qt.PointingHandCursor}
    }
    Rectangle {
        visible:hud.inGame&&hud.pose.riding===true
        anchors {left:parent.left;bottom:parent.bottom;margins:17}
        width:122;height:hud.pose.altitude?56:40;radius:5;color:"#b612191b";border.color:hud.pose.boost?"#60eee5":"#a98149"
        Column {
            anchors.centerIn:parent
            Text {anchors.horizontalCenter:parent.horizontalCenter;font.pixelSize:16;font.family:"Georgia";color:hud.pose.boost?"#89f9ff":hud.cream;text:hud.pose.speedText||((hud.pose.kmh||0)+" km/h")}
            Text {anchors.horizontalCenter:parent.horizontalCenter;visible:!!hud.pose.altitude;font.pixelSize:12;color:hud.cream;text:"Höjd "+(hud.pose.altitude||"")}
        }
    }
    Rectangle {
        anchors {horizontalCenter:parent.horizontalCenter;bottom:parent.bottom;bottomMargin:13}
        height:55;width:bar.width+22;radius:11
        color:"#dc110f12";border.color:"#c29554";visible:hud.inGame
        scale:Math.min(1,(hud.width-(hud.pose.riding?266:24))/width)
        Row {
            id:bar;anchors.centerIn:parent;spacing:5
            Repeater {
                model:[["e","Använd"],["space","Hopp / stig"],["p","Svävare"],["m","Karta"],["j","Journal"],["l","Fältbok"],["c","Figur"],["h","Sällskap"],["g","Kamera"]]
                Rectangle {
                    id:slot
                    required property var modelData
                    required property int index
                    width:46;height:46;radius:5
                    property string key:modelData[0]
                    color:hit.containsMouse?"#fff1c1":"#ab7c41"
                    scale:hit.pressed ? .94:hit.containsMouse?1.12:1
                    Behavior on scale {NumberAnimation{duration:75}}
                    Item {
                        anchors {fill:parent;margins:2}
                        clip:true
                        Image {
                            source:"RelationCloudActions.png"
                            width:parent.width*3;height:parent.height*3.23
                            x:-parent.width*(slot.index%3)
                            y:-parent.height*[0,.982,2.067][Math.floor(slot.index/3)]
                            mipmap:true
                        }
                    }
                    Rectangle {
                        x:-2;y:-2;width:slot.key==="space"?25:16;height:16;radius:4
                        color:"#dc111214";border.color:"#bd9456"
                        Text {anchors.centerIn:parent;text:slot.key==="space"?"␣":slot.key.toUpperCase();color:hud.cream;font.bold:true;font.pixelSize:11}
                    }
                    Rectangle {
                        anchors {bottom:parent.top;horizontalCenter:parent.horizontalCenter;bottomMargin:7}
                        width:caption.implicitWidth+20;height:26;radius:4;visible:hit.containsMouse
                        color:"#ed191821";border.color:hud.gilt
                        Text {id:caption;anchors.centerIn:parent;text:slot.modelData[1];color:hud.cream;font.family:"Georgia";font.pixelSize:13}
                    }
                    MouseArea {
                        id:hit;anchors.fill:parent;hoverEnabled:true;cursorShape:Qt.PointingHandCursor
                        onPressed:if(slot.key==="space")hud.command("key",1,"space")
                        onReleased:if(slot.key==="space")hud.command("key",0,"space")
                        onCanceled:if(slot.key==="space")hud.command("key",0,"space")
                        onClicked:if(slot.key!=="space")hud.press(slot.key)
                    }
                }
            }
        }
    }
    Rectangle {
        visible:hud.panel!==""
        anchors.centerIn:parent
        width:Math.min(990,parent.width-22); height:Math.min(592,parent.height-16)
        gradient:Gradient {
            GradientStop {position:0;color:"#fc24252a"}
            GradientStop {position:.28;color:"#f5161d20"}
            GradientStop {position:1;color:"#fa151314"}
        }
        border.color:"#b08a54";border.width:2;radius:9
        Rectangle {anchors.fill:parent;anchors.margins:5;radius:6;color:"transparent";border.color:"#816744"}
        MouseArea { anchors.fill:parent; acceptedButtons: Qt.AllButtons; onWheel:function(wheel){wheel.accepted=true} }
        Row {
            x:15;y:14;spacing:6
            transformOrigin:Item.Left;scale:Math.min(1,(parent.width-92)/Math.max(1,width))
            Repeater {
                model:[["m","Världskarta"],["j","Journal"],["l","Fälthandbok"],["c","Karaktär"],["h","Sällskap"]]
                Chip {
                    required property var modelData
                    picked:hud.panel===modelData[0]
                    label:modelData[1]
                    onFired:hud.toggle(modelData[0])
                }
            }
        }
        Chip { anchors { right:parent.right; top:parent.top; margins:14 } label:"×"; onFired:hud.toggle("") }
        Item {
            id:societies
            visible:hud.panel==="h"
            anchors {fill:parent;leftMargin:16;rightMargin:16;bottomMargin:16;topMargin:60}
            property int index:0
            readonly property var state:hud.book.society||{}
            readonly property var groups:state.list||[]
            readonly property var row:groups[index]||{}
            readonly property var job:row.job||[]
            readonly property bool current:state.active===index
            function act(what){hud.command("society",index,what)}
            ListView {
                id:roster; width:Math.min(282,parent.width*.37);height:parent.height
                clip:true;spacing:6;model:societies.groups
                delegate:Rectangle {
                    required property int index
                    required property var modelData
                    height:61;width:roster.width;radius:4
                    color:index===societies.index?"#553d24":rosterClick.containsMouse?"#433625":"#282820"
                    border.color:index===societies.index?hud.gilt:"#614b32"
                    Text {x:11;y:8;width:parent.width-20;font.family:"Georgia";font.pixelSize:16;color:hud.cream
                        text:modelData.name;elide:Text.ElideRight}
                    Text {x:11;y:34;width:parent.width-20;color:hud.gilt;font.pixelSize:12;elide:Text.ElideRight
                        text:(modelData.member?"Medlem":"Fri")+"   ·   "+modelData.relation+"  "+modelData.score+(societies.state.active===index?"   ◆":"")}
                    MouseArea {id:rosterClick;anchors.fill:parent;hoverEnabled:true;cursorShape:Qt.PointingHandCursor
                        onClicked:{societies.index=index;guildPage.contentY=0}}
                }
            }
            Flickable {
                id:guildPage
                anchors {left:roster.right;leftMargin:21;top:parent.top;right:parent.right;bottom:parent.bottom}
                contentHeight:contract.height;clip:true;boundsBehavior:Flickable.StopAtBounds
                Column {
                    id:contract;width:parent.width;spacing:11
                    Text {width:parent.width;wrapMode:Text.Wrap;color:hud.gilt;font.pixelSize:14
                        text:(societies.row.type||"")+"   ·   "+(societies.row.goal||"")}
                    Text {width:parent.width;wrapMode:Text.Wrap;color:hud.cream;font.family:"Georgia";font.pixelSize:24;text:societies.row.name||""}
                    Text {width:parent.width;wrapMode:Text.Wrap;color:hud.cream;font.pixelSize:14
                        text:"Du kan tillhöra alla, några eller inga. Ditt rykte finns kvar när du lämnar ett sällskap."}
                    Chip {label:societies.row.member?"Lämna sällskapet":"Gå med";onFired:societies.act(societies.row.member?"leave":"join")}
                    Rectangle {width:parent.width;height:1;color:"#765a37"}
                    Text {width:parent.width;wrapMode:Text.Wrap;color:hud.gilt;font.pixelSize:17;font.family:"Georgia"
                        text:(societies.row.partner||"")+"   ·   "+(societies.row.done||0)+" / 2 uppdrag klara"}
                    Text {width:parent.width;wrapMode:Text.Wrap;color:hud.cream;font.pixelSize:15
                        text:societies.job[2]||"Alla uppdrag här är klara."}
                    Flow {
                        width:parent.width;spacing:6
                        Chip {label:"Ta uppdrag";visible:societies.state.active===-1 && !!societies.row.job;onFired:societies.act("take")}
                        Chip {label:"Visa pågående";visible:societies.state.active>=0&&!societies.current
                            onFired:societies.index=societies.state.active}
                        Chip {label:"Res till @"+(societies.state.target||"")+" · E";visible:societies.current&&!!societies.state.target
                            onFired:{hud.command("travel",0,societies.state.target);hud.toggle("")}}
                        Chip {label:"Avbryt uppdrag";visible:societies.current;onFired:societies.act("cancel")}
                    }
                    Column {
                        visible:societies.current&&societies.state.step===2;width:parent.width;spacing:8
                        Text {width:parent.width;wrapMode:Text.Wrap;color:hud.gilt;text:"Vem hjälper du? Motparten är "+(societies.row.rival||"")+"."}
                        Flow {
                            width:parent.width;spacing:5
                            Chip {label:(societies.job[3]||"")+"  +2 / −1";onFired:societies.act("back")}
                            Chip {label:(societies.job[4]||"")+"  −1 / +2";onFired:societies.act("rival")}
                        }
                        Text {width:parent.width;wrapMode:Text.Wrap;color:hud.cream;text:"Medlemsväg · "+(societies.job[5]||"")}
                        Chip {visible:!!societies.row.member;label:"Samarbeta  +1 / +1";onFired:societies.act("share")}
                    }
                    Chip {visible:societies.state.suggestion>=0
                        label:"Logiklabb föreslår "+(societies.groups[societies.state.suggestion]?.name||"")
                        onFired:societies.index=societies.state.suggestion}
                    Text {width:parent.width;wrapMode:Text.Wrap;color:"#d8cbb1";font.pixelSize:14;text:societies.state.last||""}
                }
            }
        }
        Item {
            id:field
            visible:hud.panel==="l"
            anchors {fill:parent;leftMargin:16;rightMargin:16;bottomMargin:16;topMargin:60}
            property int page:0
            property int cell:0
            readonly property var sheets:hud.book.fieldGuide||[]
            readonly property var spread:sheets[page]||["",[]]
            readonly property var entry:spread[1][cell]||[]
            Image {
                id:plate
                source:field.visible?"RelationCloudField"+field.page+".png":""
                asynchronous:true
                anchors.verticalCenter:parent.verticalCenter
                width:Math.min(field.width*.56,field.height*((field.page===5||field.page===8)?.75:1))
                height:width*((field.page===5||field.page===8)?4/3:1)
                Repeater {
                    model:12
                    Rectangle {
                        required property int index
                        width:plate.width/3;height:plate.height/4
                        x:index%3*width;y:Math.floor(index/3)*height
                        color:tap.containsMouse?"#24fffbdb":"transparent"
                        border.width:field.cell===index?3:0
                        border.color:"#955415"
                        MouseArea {
                            id:tap;anchors.fill:parent;hoverEnabled:true
                            cursorShape:Qt.PointingHandCursor
                            onClicked:field.cell=index
                        }
                    }
                }
            }
            Flickable {
                id:pageText
                anchors {left:plate.right;leftMargin:19;top:parent.top;right:parent.right;bottom:parent.bottom}
                contentHeight:description.height;clip:true
                Column {
                    id:description;width:parent.width;spacing:10
                    Row {
                        spacing:8
                        Chip {label:"‹";onFired:{field.cell=0;field.page=(field.page+field.sheets.length-1)%field.sheets.length}}
                        Text {text:"Blad "+(field.page+1)+" / "+field.sheets.length;color:hud.cream;anchors.verticalCenter:parent.verticalCenter}
                        Chip {label:"›";onFired:{field.cell=0;field.page=(field.page+1)%field.sheets.length}}
                    }
                    Text {width:parent.width;wrapMode:Text.Wrap;color:hud.gilt;font.pixelSize:17;text:field.spread[0]}
                    Text {width:parent.width;wrapMode:Text.Wrap;color:hud.cream;font.family:"Georgia";font.pixelSize:23;text:field.entry[0]||""}
                    Text {width:parent.width;wrapMode:Text.Wrap;color:hud.cream;font.pixelSize:15;text:field.entry[2]||""}
                    Text {width:parent.width;wrapMode:Text.Wrap;color:hud.gilt;font.pixelSize:13
                        text:(field.entry[3]?"I scenen":field.page===8?"I berättelsen":field.page>4?"Sägen i spelet":"Biom i spelet")+"  ·  @"+(field.entry[1]||"")}
                    Flow {
                        width:parent.width;spacing:6
                        Chip {label:"Följ plats";visible:field.entry[1]!=="agartha"&&field.entry[1]!=="lyshamn"
                            onFired:{hud.command("pin",0,field.entry[1]);hud.toggle("")}}
                        Chip {label:"Res dit";onFired:{hud.command("travel",0,field.entry[1]);hud.toggle("")}}
                    }
                    Text {width:parent.width;wrapMode:Text.Wrap;color:"#c4b799";font.pixelSize:13
                        text:"Välj en bild på bladet. Resan går till platsen. Bara motiv märkta ”I scenen” har ett eget möte här."}
                }
            }
        }
        Item {
            id:mapPage
            anchors {fill:parent;leftMargin:16;rightMargin:16;bottomMargin:16;topMargin:60}
            visible:hud.panel==="m"
            readonly property var stops: hud.book.destinations||[]
            readonly property var selected: stops[hud.chosen]||{}
            Canvas {
                id:atlas
                width:parent.width-Math.min(parent.width*.31,238)-14
                height:Math.min(width*.5,parent.height-58)
                anchors.verticalCenter:parent.verticalCenter
                onVisibleChanged:if(visible)requestPaint()
                onPaint:{
                    const c=getContext("2d"),p=hud.world
                    const x=width/480,y=height/240
                    c.fillStyle="#244e56";c.fillRect(0,0,width,height)
                    for(let i=0;i<p.length;i++){
                        const u=(i%480)*x,v=Math.floor(i/480)*y
                        const a=Number(p[i]),b=Number(p[i-480])
                        c.fillStyle=a===2&&b>2?"#a2bb91":a>2&&b<3?"#efce94":hud.tones[a]
                        c.fillRect(u,v,x+.6,y+.6)
                        if(a!==b&&a>=3){
                            c.fillStyle=b>a?"#6228180d":"#40fff1be"
                            c.fillRect(u,v,x+.8,y+.5)
                        }
                    }
                    c.fillStyle="#20e3c48f"
                    for(let j=1;j<12;j++)c.fillRect(width*j/12,0,1,height)
                    for(let k=1;k<6;k++)c.fillRect(0,height*k/6,width,1)
                    c.strokeStyle="#c6a066";c.lineWidth=2;c.strokeRect(0,0,width,height)
                    c.lineWidth=.7;c.strokeRect(4,4,width-8,height-8)
                }
                Repeater {
                    model:mapPage.stops
                    Rectangle {
                        required property var modelData
                        required property int index
                        visible:!!modelData.point
                        property bool picked:index===hud.chosen||hover.containsMouse
                        width:picked?14:9;height:width;radius:modelData.city?1:width/2
                        x:(modelData.point?modelData.point[0]*atlas.width:0)-width/2
                        y:(modelData.point?modelData.point[1]*atlas.height:0)-height/2
                        rotation:45
                        color:picked?"#ffe16a":modelData.city?"#f3bf74":"#fdf1cf"
                        Rectangle {
                            rotation:-45;visible:hover.containsMouse||index===hud.chosen
                            anchors.centerIn:parent
                            anchors.verticalCenterOffset:-19;anchors.horizontalCenterOffset:-19
                            height:21;width:mapLabel.implicitWidth+12;color:"#ee111a1d";border.color:hud.gilt;radius:3
                            Text {id:mapLabel;text:modelData.title;anchors.centerIn:parent;color:hud.cream;font.family:"Georgia";font.pixelSize:11}
                        }
                        border.color:"#322319"
                        z:picked?2:1
                        MouseArea {
                            id:hover
                            anchors { fill:parent; margins:-2 }
                            hoverEnabled:true
                            cursorShape:Qt.PointingHandCursor
                            onClicked:{hud.chosen=index;list.positionViewAtIndex(index,ListView.Contain)}
                        }
                    }
                }
                Rectangle {
                    visible:!!hud.pose.point
                    width:12;height:12;radius:6;color:"#71edff";border.color:"black";z:3
                    x:(hud.pose.point?hud.pose.point[0]*atlas.width:0)-6
                    y:(hud.pose.point?hud.pose.point[1]*atlas.height:0)-6
                }
                Text {
                    anchors.top:parent.bottom; anchors.topMargin:7
                    color:hud.gilt
                    text:"●   Du      ◆   Stad      ○   Resmål      "+(mapPage.selected.title||"")
                    font.family:"Georgia"; font.pixelSize:14
                }
            }
            ListView {
                id:list
                anchors {right:parent.right; left:atlas.right; top:parent.top;bottom:mapControls.top;bottomMargin:10;leftMargin:14}
                clip:true
                spacing:2
                model:mapPage.stops
                delegate:Rectangle {
                    required property int index
                    required property var modelData
                    width:list.width; height:29
                    color:index===hud.chosen?"#5d482b":rowMouse.containsMouse?"#322e26":"transparent"
                    Text {anchors { fill:parent; leftMargin:9 }verticalAlignment:Text.AlignVCenter;text:modelData.title;color:hud.cream;elide:Text.ElideRight;font.pixelSize:14}
                    MouseArea {id:rowMouse;anchors.fill:parent;hoverEnabled:true;onClicked:hud.chosen=index}
                }
            }
            Row {
                id:mapControls
                anchors {right:parent.right;bottom:parent.bottom}
                spacing:4
                Chip {label:"Följ";visible:!!mapPage.selected.point;onFired:{hud.command("pin",0,mapPage.selected.id);hud.toggle("")}}
                Chip {label:"Res";onFired:{hud.command("travel",0,mapPage.selected.id);hud.toggle("")}}
            }
        }
        Flickable {
            visible:hud.panel==="j"
            anchors {fill:parent;topMargin:66;leftMargin:28;rightMargin:28;bottomMargin:25}
            clip:true
            contentHeight:diary.implicitHeight
            Text {
                id:diary
                width:parent.width
                text:hud.book.entries||""
                textFormat:Text.PlainText
                font.family:"Georgia";font.pixelSize:17;lineHeight:1.28
                wrapMode:Text.WordWrap
                color:hud.cream
            }
        }
        Item {
            visible:hud.panel==="c"
            anchors {fill:parent;topMargin:63;leftMargin:23;rightMargin:28;bottomMargin:20}
            Item {
                id:figure
                width:Math.min(height*(hud.inspectWizard?1:.5),parent.width*.42)
                anchors {top:parent.top;bottom:pages.top;bottomMargin:8}
                clip:true
                Image {
                    property int idx:hud.portrait%8
                    source:figure.visible&&!hud.inspectWizard?"RelationCloudCast"+Math.floor(hud.portrait/8)+".png":""
                    width:parent.width*4;height:width
                    x:-width*(idx%4)/4
                    y:parent.height/2-height*(idx<4?.225:.735)
                    asynchronous:true
                }
            }
            Image {
                anchors.fill:figure
                source:visible?"RelationCloudAstronomer.png":""
                fillMode: Image.PreserveAspectFit
                asynchronous:true
                visible:hud.inspectWizard
                Text {
                    anchors { left:parent.left; right:parent.right; bottom:parent.bottom }
                    text:"Merlin   ·   Dubbelhoppa och håll kvar för att flyga."
                    color:hud.gilt;horizontalAlignment:Text.AlignHCenter;wrapMode:Text.Wrap
                }
            }
            Row {
                id:pages
                anchors {horizontalCenter:figure.horizontalCenter;bottom:parent.bottom}
                spacing:8
                Chip {label:"‹";onFired:{hud.inspectWizard=false;hud.portrait=(hud.portrait+hud.names.length-1)%hud.names.length}}
                Text {text:(hud.portrait+1)+" / "+hud.names.length;color:hud.cream;anchors.verticalCenter:parent.verticalCenter}
                Chip {label:"›";onFired:{hud.inspectWizard=false;hud.portrait=(hud.portrait+1)%hud.names.length}}
            }
            Flickable {
                anchors {left:figure.right;leftMargin:18;right:parent.right;top:parent.top;bottom:parent.bottom}
                clip:true;contentHeight:gear.height
                Column {
                    id:gear
                    width:parent.width
                    spacing:8
                    Row {
                        spacing:6
                        Chip {
                            label:"Merlin · flygkvast"
                            picked:hud.merlin
                            onFired:{hud.merlin=!hud.merlin;hud.inspectWizard=hud.merlin;hud.command("gear",hud.merlin?1:0,"merlin")}
                        }

                    }
                    Text {color:hud.gilt;text:hud.kit[0]+"     /     "+hud.names[hud.portrait];font.family:"Georgia";font.pixelSize:18;width:parent.width;wrapMode:Text.Wrap}
                    Row {
                        spacing:5
                        Repeater {
                            model:["Invånare","Vakter","Ledare"]
                            Chip {
                                required property int index
                                required property string modelData
                                picked: Math.floor(hud.portrait/24)===index
                                label:modelData
                                onFired:{hud.inspectWizard=false;hud.portrait=hud.portrait%24+index*24}
                            }
                        }
                    }
                    Flow {
                        width:parent.width
                        spacing:7
                        Chip {label:!hud.merlin&&hud.outfit===hud.portrait?"✓   Bär tyget":"Bär dräktens tyg";picked:!hud.merlin&&hud.outfit===hud.portrait;onFired:hud.wear()}
                        Row {
                            spacing:5
                            Repeater {
                                model:["#e3cfb6","#7695aa","#ce7251","#669570","#ca943e","#965f91","#596a85","#7f4936"]
                                Rectangle {
                                    required property int index
                                    required property string modelData
                                    width:27;height:27;radius:14;y:2
                                    color:modelData;border.color:hud.tint===index?hud.cream:"#554b38";border.width:hud.tint===index?3:1
                                    MouseArea {
                                        anchors.fill:parent
                                        cursorShape:Qt.PointingHandCursor
                                        onClicked:{hud.tint=parent.index;hud.command("gear",hud.tint,"tint")}
                                    }
                                }
                            }
                        }
                    }
                    Row {
                        spacing:13
                        Item {
                            id:props
                            clip:true
                            width:Math.min(135,gear.width*.36)
                            height:width
                            Image {
                                property int n:hud.portrait%6
                                width:parent.width*3;height:parent.height*2
                                x:-parent.width*(n%3)
                                y:-parent.height*Math.floor(n/3)
                                asynchronous:true
                                source:figure.visible?"RelationCloudGear"+Math.floor((hud.portrait%24)/6)+".png":""
                            }
                        }
                        Column {
                            spacing:7
                            Chip {
                                label:hud.kit[1]
                                picked:hud.shield&&hud.matching
                                onFired:{hud.shield=!picked;hud.wear();hud.command("gear",hud.shield?1:0,"shield")}
                            }
                            Repeater {
                                model:[7,8]
                                Chip {
                                    required property int modelData
                                    label:hud.kit[modelData-5]
                                    picked:hud.tool===modelData&&hud.matching
                                    onFired:{hud.tool=picked?0:modelData;hud.wear();hud.command("gear",hud.tool,"tool")}
                                }
                            }
                        }
                    }
                    Text {color:hud.cream;text:"Din utrustning";font.family:"Georgia";font.pixelSize:18}
                    Flow {
                        width:parent.width
                        spacing:6
                        Chip {label:"Vindstövlar  ·  +25 %";picked:hud.boots;onFired:{hud.boots=!hud.boots;hud.command("gear",hud.boots?1:0,"boots")}}
                        Chip {label:"Närlins";picked:hud.glass;onFired:{hud.glass=!hud.glass;hud.command("gear",hud.glass?1:0,"lens")}}

                    }
                    Text {color:hud.gilt;text:"I handen";font.family:"Georgia";font.pixelSize:16}
                    Flow {
                        width:parent.width
                        spacing:6
                        Repeater {
                            model:["Tom","Hammare","Hacka","Stav","Lykta","Skriftrulle","Bok"]
                            Chip {
                                required property int index
                                required property string modelData
                                label:modelData
                                picked:hud.tool===index
                                onFired:{hud.inspectWizard=false;hud.merlin=false;hud.tool=index;hud.command("gear",index,"tool")}
                            }
                        }
                    }
                    Text {color:hud.gilt;text:"Fynd";font.family:"Georgia";font.pixelSize:18}
                    Text {color:hud.cream;text:(hud.book.tokens||[]).join("\n")||"Inga fynd ännu";lineHeight:1.45}
                }
            }
        }
    }
}
