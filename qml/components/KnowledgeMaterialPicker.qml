import QtQuick
import QtQuick.Window
import QtQuick.Controls
import QtQuick.Controls as PickerControls
import QtQuick.Layouts
import Qt.labs.folderlistmodel
import "." as RuntimeTheme

Dialog {
    id:picker
    objectName:"knowledgeMaterialDialog"
    property var parentWindow:null
    parent:parentWindow ? parentWindow.contentItem:null
    modal:false;dim:false;focus:true;popupType:Popup.Item
    width:Math.min(720,parent ? parent.width-32:720)
    height:Math.min(570,parent ? parent.height-32:570)
    x:parent ? (parent.width-width)/2:0;y:parent ? (parent.height-height)/2:0
    readonly property int maxFiles:32
    property url currentFolder:Qt.resolvedUrl("../..")
    property var nameFilters:["Kunskapsmaterial (*.pdf *.md *.txt *.rst *.json *.png *.jpg *.jpeg *.webp *.zip)","Alla filer (*)"]
    property var selection:[]
    readonly property var selectedFiles:selection.slice()
    readonly property QtObject locationField:location
    property int rangeAnchor:-1
    property string notice:""
    property string pendingUrl:""
    property int filterIndex:0

    function displayUrl(value){
        var text=decodeURIComponent(String(value).replace(/^file:\/\//,""))
        return /^\/[A-Za-z]:\//.test(text)?text.slice(1):text
    }
    function localUrl(value){
        var text=String(value || "").trim().replace(/\\/g,"/")
        if(text.indexOf("file:///")===0)return text
        if(/^[A-Za-z]:\//.test(text))return "file:///"+text[0]+":"+text.slice(2).split("/").map(encodeURIComponent).join("/")
        if(text[0]==="/" && text[1]!=="/")return "file://"+text.split("/").map(encodeURIComponent).join("/")
        if(text && text.indexOf(":")<0 && text.indexOf("/")<0)return String(currentFolder).replace(/\/$/,"")+"/"+encodeURIComponent(text)
        return ""
    }
    function commitSelection(next){
        if(next.length>maxFiles){notice="Välj högst 32 filer åt gången.";return false}
        selection=next;notice="";return true
    }
    function choose(index,modifiers){
        fileList.currentIndex=index
        var next=[]
        if(modifiers & Qt.ShiftModifier){
            var first=rangeAnchor<0?index:rangeAnchor
            for(var i=Math.min(first,index);i<=Math.max(first,index);i++)if(!files.isFolder(i))next.push(String(files.get(i,"fileUrl")))
        }else{
            rangeAnchor=index
            if(files.isFolder(index)){if(!(modifiers & Qt.ControlModifier))commitSelection([]);return}
            var url=String(files.get(index,"fileUrl"))
            next=(modifiers & Qt.ControlModifier)?selection.slice():[]
            var found=next.indexOf(url)
            if(found>=0 && (modifiers & Qt.ControlModifier))next.splice(found,1);else next.push(url)
        }
        commitSelection(next)
    }
    function navigate(url){selection=[];rangeAnchor=-1;pendingUrl="";currentFolder=url;fileList.currentIndex=0}
    function resolvePending(){
        if(!visible || !pendingUrl || files.status!==FolderListModel.Ready)return
        var url=pendingUrl,index=files.indexOf(url);pendingUrl=""
        if(index<0){notice="Sökvägen finns inte i den valda mappen.";return}
        if(files.isFolder(index)){navigate(url);return}
        if(commitSelection([String(files.get(index,"fileUrl"))]))picker.accept()
    }
    function openLocation(){
        var url=localUrl(location.text)
        if(!url){notice="Ange en lokal mapp eller fil.";return}
        if(/\/$/.test(url)){navigate(url);return}
        pendingUrl=url;selection=[]
        currentFolder=url.slice(0,url.lastIndexOf("/"))
        Qt.callLater(resolvePending)
    }
    function openCurrent(){
        if(selection.length){picker.accept();return}
        if(fileList.currentIndex>=0 && files.isFolder(fileList.currentIndex))navigate(files.get(fileList.currentIndex,"fileUrl"))
    }
    onOpened:{selection=[];rangeAnchor=-1;notice="";pendingUrl="";Qt.callLater(function(){if(picker.visible)fileList.forceActiveFocus()})}
    onClosed:pendingUrl=""
    onCurrentFolderChanged:location.text=displayUrl(currentFolder)

    FolderListModel {
        id:files;folder:picker.currentFolder;showDirsFirst:true;showDotAndDotDot:false
        nameFilters:{var value=String(picker.nameFilters[picker.filterIndex] || "(*)");var match=/\(([^)]+)\)/.exec(value);return match?match[1].split(/\s+/):["*"]}
        onStatusChanged:if(status===FolderListModel.Ready)Qt.callLater(function(){if(picker && picker.visible)picker.resolvePending()})
    }
    background:Rectangle {color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:7}
    contentItem:ColumnLayout {
        spacing:8
        RowLayout {
            Layout.fillWidth:true
            Button {text:"Upp";onClicked:picker.navigate(String(picker.currentFolder).replace(/\/$/,"").replace(/\/[^/]*$/,"/"))}
            TextField {
                id:location;objectName:"knowledgePickerLocation";Layout.fillWidth:true
                text:picker.displayUrl(picker.currentFolder)
                selectByMouse:true;onAccepted:picker.openLocation()
                Keys.onEscapePressed:function(event){picker.reject();event.accepted=true}
            }
        }
        ComboBox {Layout.fillWidth:true;model:picker.nameFilters;currentIndex:picker.filterIndex;onActivated:picker.filterIndex=currentIndex}
        ListView {
            id:fileList;objectName:"knowledgePickerFileList";Layout.fillWidth:true;Layout.fillHeight:true;clip:true
            model:files;currentIndex:0;keyNavigationEnabled:false
            ScrollBar.vertical:ScrollBar {}
            delegate:Rectangle {
                required property int index
                required property string fileName
                required property url fileUrl
                required property bool fileIsDir
                objectName:"knowledgePickerRow";width:ListView.view.width;height:34
                color:picker.selection.indexOf(String(fileUrl))>=0?RuntimeTheme.GGTheme.edge:"transparent"
                border.color:fileList.currentIndex===index?RuntimeTheme.GGTheme.accent:"transparent"
                Text {anchors.fill:parent;anchors.margins:7;color:RuntimeTheme.GGTheme.text
                    text:(fileIsDir?"▸ ":picker.selection.indexOf(String(fileUrl))>=0?"✓ ":"□ ")+fileName;elide:Text.ElideMiddle}
                MouseArea {anchors.fill:parent
                    onClicked:function(mouse){fileList.forceActiveFocus();picker.choose(index,mouse.modifiers)}
                    onDoubleClicked:{if(fileIsDir)picker.navigate(fileUrl);else{picker.commitSelection([String(fileUrl)]);picker.accept()}}
                }
            }
            Keys.onPressed:function(event){
                var index=currentIndex
                if(event.key===Qt.Key_Up)index=Math.max(0,index-1)
                else if(event.key===Qt.Key_Down)index=Math.min(count-1,index+1)
                else if(event.key===Qt.Key_Home)index=0
                else if(event.key===Qt.Key_End)index=count-1
                else if(event.key===Qt.Key_Space){if(index>=0)picker.choose(index,Qt.ControlModifier);event.accepted=true;return}
                else if(event.key===Qt.Key_A && (event.modifiers & Qt.ControlModifier)){
                    var all=[];for(var i=0;i<count;i++)if(!files.isFolder(i))all.push(String(files.get(i,"fileUrl")))
                    picker.commitSelection(all);event.accepted=true;return
                }else if(event.key===Qt.Key_Return || event.key===Qt.Key_Enter){picker.openCurrent();event.accepted=true;return}
                else if(event.key===Qt.Key_Escape){picker.reject();event.accepted=true;return}
                else return
                if(index>=0){currentIndex=index;positionViewAtIndex(index,ListView.Contain);if(!(event.modifiers & Qt.ControlModifier))picker.choose(index,event.modifiers)}
                event.accepted=true
            }
        }
        Text {Layout.fillWidth:true;color:RuntimeTheme.GGTheme.muted;wrapMode:Text.WordWrap
            text:picker.notice || (picker.selection.length+" valda · högst 32 · Ctrl/Skift+klick eller mellanslag för urval")}
    }
    footer:DialogButtonBox {
        Button {objectName:"knowledgePickerOpen";text:"Öppna";enabled:picker.selection.length>0;DialogButtonBox.buttonRole:DialogButtonBox.AcceptRole}
        Button {objectName:"knowledgePickerCancel";text:"Avbryt";DialogButtonBox.buttonRole:DialogButtonBox.RejectRole}
        onAccepted:picker.accept();onRejected:picker.reject()
    }
}