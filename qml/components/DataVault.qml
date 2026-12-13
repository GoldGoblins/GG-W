pragma ComponentBehavior: Bound

import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

Item {
    id: root

    property var host: null
    property var mountedFolders: []
    property string activeSiteFile: ""
    property bool expanded: false
    signal foldersEdited(var folders)
    signal siteChosen(string path)
    signal expandRequested()
    signal addReferenceRequested(string branch, string path, string source)
    signal textChosen(string branch, string path, var document)

    property string branch: ""
    property string folder: ""
    property string branchTitle: ""
    property string directoryUrl: ""
    property string mountedPath: ""
    property string message: ""
    property var rows: []
    readonly property var visibleRows: {
        var query = folderFilter.text.trim().toLowerCase()
        return query ? rows.filter(function(entry) { return entry.label.toLowerCase().includes(query) }) : rows
    }
    property var document: ({})
    property string filePath: ""
    property string editorMessage: ""

    property var listingState:null
    property int listingEpoch:0
    property int fileReadEpoch:0
    property bool listingReady:false
    property bool applyingListing:false
    property string selectedEntryKey:""
    property string fileBranch:""
    function entryKey(row){
        return row ? JSON.stringify([String(row.key || ""),String(row.path || ""),String(row.mount || "")]) : ""
    }
    function listingContext(){return JSON.stringify([root.branch,root.folder,root.mountedPath,root.mountedFolders])}
    function currentListingReady(){
        return root.listingReady && root.listingState && root.listingState.host===root.host
            && root.listingState.context===root.listingContext() && root.listingState.directory===root.directoryUrl
    }
    function shortcutToRemove(){
        if(root.folder!=="" || !root.listingState || root.listingState.host!==root.host
                || root.listingState.context!==root.listingContext())return ""
        if(root.branch!=="")return root.mountedPath!=="" && root.listingState.mount===root.mountedPath
                && root.mountedFolders.indexOf(root.mountedPath)>=0 ? root.mountedPath:""
        var row=entries.currentIndex>=0 ? root.visibleRows[entries.currentIndex]:null
        return row && row.folder===true && row.path==="" && String(row.key).indexOf("folder-")===0
                && typeof row.mount==="string" && row.mount!=="" && root.entryKey(row)===root.selectedEntryKey
                && root.mountedFolders.indexOf(row.mount)>=0 ? row.mount:""
    }
    function restoreEntrySelection(){
        if(!root)return
        var index=-1
        for(var i=0;i<root.visibleRows.length;i++)if(root.entryKey(root.visibleRows[i])===root.selectedEntryKey){index=i;break}
        root.applyingListing=true;entries.currentIndex=index;root.applyingListing=false
    }
    onVisibleRowsChanged:Qt.callLater(function(){if(root)root.restoreEntrySelection()})
    function refresh() {
        if(!root.host)return false
        var epoch=++root.listingEpoch,host=root.host,context=root.listingContext(),result
        try{result=JSON.parse(host.dataVaultList(root.branch,root.folder))}
        catch(error){result={error:"Datavalvet kunde inte läsas."}}
        if(!root || epoch!==root.listingEpoch || host!==root.host || context!==root.listingContext())return false
        if(!result || result.error || !Array.isArray(result.rows) || result.rows.some(function(row){
                return !row || typeof row!=="object" || typeof row.key!=="string" || typeof row.path!=="string" || typeof row.label!=="string"
            })){
            root.listingReady=false
            if(root.listingState){
                root.branch=root.listingState.branch;root.folder=root.listingState.folder
                root.branchTitle=root.listingState.title;root.mountedPath=root.listingState.mount
                root.directoryUrl=root.listingState.directory
            }
            root.message=String((result || {}).error || "Ogiltigt listsvar.")+" Tidigare lista visas; öppna eller uppdatera en fungerande mapp först."
            root.restoreEntrySelection();return false
        }
        var directory=String(result.directory || ""),previous=root.listingState
        var same=previous && previous.host===host && previous.context===context && previous.directory===directory
        var scroll=same ? entries.contentY:0,key=same ? root.selectedEntryKey:""
        root.applyingListing=true
        root.rows=result.rows;root.directoryUrl=directory;root.selectedEntryKey=key
        root.listingState={host:host,context:context,branch:root.branch,folder:root.folder,title:root.branchTitle,mount:root.mountedPath,directory:directory}
        root.listingReady=true;root.applyingListing=false
        root.message=result.truncated ? "Visar 2 000 poster. Öppna mappen för hela listan.":""
        if(key.length && !root.rows.some(function(row){return root.entryKey(row)===key}))root.message+=" Valt objekt saknas i aktuell lista."
        root.restoreEntrySelection();entries.contentY=Math.max(0,scroll)
        return true
    }

    function openEntry(entry) {
        if(!root.currentListingReady()){root.listingReady=false;root.message="Uppdatera mappen innan ett objekt öppnas.";return false}
        root.selectedEntryKey=root.entryKey(entry)
        if (entry.folder) {
            folderFilter.clear()
            if (!root.branch) {
                root.branchTitle = entry.label
                root.mountedPath = entry.mount || ""
            }
            root.branch = entry.key
            root.folder = entry.path
            root.refresh()
        } else if (entry.key === "site" && /\.(html?|css|js|php|json|md|txt)$/i.test(entry.path)) {
            root.siteChosen(entry.path)
        } else {
            root.openFile(entry.path)
        }
    }

    function goUp() {
        folderFilter.clear()
        if (root.folder) {
            root.folder = root.folder.slice(0, Math.max(0, root.folder.lastIndexOf("/")))
        } else {
            root.branch = ""
            root.branchTitle = ""
            root.mountedPath = ""
        }
        root.refresh()
    }

    function referenceAdded(ok) {
        if (ok)
            reader.close()
        else
            root.editorMessage = "Chatten är inte redo. Du kan kopiera sökvägen."
    }


    property var previewDocument: ({})
    property var previewSelection: null
    property var previewImage: ({})
    property var previewPositions: ({})
    property string previewPositionKey: ""
    property string previewBranch: ""
    property string previewPath: ""
    property string previewNotice: ""
    property var projectCatalog: ({contexts:[],projects:[]})
    property var projectContext: ({anchors:[],summaries:[],tasks:[]})
    property string projectNotice: ""
    property string activeAnchor: ""
    property string repairAnchor: ""
    property string repairAlias: ""
    property var repairSelector: null
    property bool previewTargetTouched: false
    property string packageJson: ""
    property var lintReport: ({findings:[]})
    property var lintHistory: []
    function openVaultLint() { lintDialog.open() }
    function scanVaultLint() {
        var planned
        try { planned=JSON.parse(lintPlanned.text || "[]") } catch(e) { root.projectNotice="Planerade länkar måste vara JSON.";return false }
        var result=root.vaultCall("lint",{context_id:root.projectContext.context_id,expected_head:root.projectContext.head,
            config:{allowed_tags:lintTags.text.split(",").map(function(s){return s.trim()}).filter(function(s){return s.length>0}),
                mocs:lintMocs.text.split(",").map(function(s){return s.trim()}).filter(function(s){return s.length>0}),planned_links:planned}})
        if(result.status!=="VAULT_LINT_REPORT"){root.projectNotice=String(result.reason);return false}
        root.lintReport=result;return true
    }
    function reopenVaultLint(id) {
        var result=root.vaultCall("lint-history",{context_id:root.projectContext.context_id,report_id:id})
        if(result.status!=="VAULT_LINT_REPORT"){root.projectNotice=String(result.reason);return false}
        root.lintReport=result;return true
    }
    function reviewVaultLint(issue,state) {
        var result=root.vaultCall("lint-review",{context_id:root.projectContext.context_id,report_id:root.lintReport.id,
            issue_id:issue.id,state:state,note:lintDecision.text})
        if(result.status!=="VAULT_LINT_REPORT"){root.projectNotice=String(result.reason);return false}
        root.lintReport=result;return true
    }
    function lintIssueText(issue) {
        var decisions=(root.lintReport.review_decisions || []).filter(function(d){return d.issue_id===issue.id})
        var last=decisions.length?decisions[decisions.length-1]:null
        return issue.kind+" · "+issue.path+(issue.tag?" · #"+issue.tag:"")+(issue.target?" → "+issue.target:"")
            +(issue.other?" ↔ "+issue.other:"")+(issue.quote?"\nGemensamt ordagrant stycke: "+issue.quote:"")
            +"\n"+(last?last.state+" · "+last.note:"Väntar på granskning")
    }
    function openLintSource(issue) {
        var result=root.vaultCall("lint-open",{context_id:root.projectContext.context_id,report_id:root.lintReport.id,path:issue.path})
        if(result.status!=="VAULT_LINT_SOURCE"){root.projectNotice=String(result.reason);return false}
        root.rememberPreview();root.activeAnchor=""
        lintDialog.close()
        root.showPreview(result.document,result.branch,result.path,null,null)
        if(result.source_state!=="CURRENT")root.previewNotice="Originalet har ändrats sedan kontrollen; förslaget gäller den äldre filversionen."
        return true
    }
    function previewUnits(points){return Array.from(String(root.previewDocument.text || "")).slice(0,points).join("").length}
    function previewPoints(units){return Array.from(String(root.previewDocument.text || "").slice(0,units)).length}
    function vaultCall(op,payload) {
        if(!root.host || typeof root.host.dataVaultContext!=="function")return {status:"ERROR",reason:"Datavalvets projektvy är inte tillgänglig."}
        try{return JSON.parse(root.host.dataVaultContext(JSON.stringify({op:op,payload:payload || {}})))}catch(e){return {status:"ERROR",reason:"Ogiltigt Datavalvssvar."}}
    }
    function rememberPreview() {
        if(!root.previewPositionKey)return
        var value={cursor:root.previewPoints(previewText.cursorPosition),scroll:previewScroll.contentY/Math.max(1,previewScroll.contentHeight-previewScroll.height)}
        var next=Object.assign({},root.previewPositions);next[root.previewPositionKey]=value
        var keys=Object.keys(next);if(keys.length>32)delete next[keys[0]]
        root.previewPositions=next
        if(root.activeAnchor && root.projectContext.context_id){
            var result=root.vaultCall("position",{context_id:root.projectContext.context_id,expected_head:root.projectContext.head,
                anchor_id:root.activeAnchor,expected_revision:root.previewDocument.revision,position:value})
            if(result.status==="VAULT_CONTEXT")root.projectContext=result
        }
    }
    function showPreview(document,branch,path,selection,position) {
        root.rememberPreview()
        if(!document || !document.source || !document.revision){root.previewNotice="Originalet kan inte förhandsvisas.";return false}
        root.previewDocument=document;root.previewBranch=branch;root.previewPath=path;root.previewSelection=selection || null
        root.previewPositionKey=JSON.stringify([document.source,document.revision]);root.previewImage=({});root.previewNotice=""
        var saved=position || root.previewPositions[root.previewPositionKey]
        previewText.text=String(document.text || "")
        previewText.cursorPosition=root.previewUnits(saved?Number(saved.cursor):selection?Number(selection.start || 0):0)
        root.previewTargetTouched=false
        previewTarget.currentIndex=selection?1+(document.targets || []).findIndex(function(t){return t.kind===selection.kind && t.target===selection.target}):0
        previewDialog.open()
        Qt.callLater(function(){if(root && previewDialog.visible)previewScroll.contentY=saved?Number(saved.scroll)*Math.max(0,previewScroll.contentHeight-previewScroll.height):0})
        if(document.image_url)root.previewImage={image_url:document.image_url}
        else{
            var image=(document.links || []).find(function(link){return link.image})
            if(image){var found=root.vaultCall("follow",{branch:branch,path:path,link:image});root.previewImage=found.status==="VAULT_LINK"?found.document:{error:found.reason || "Bilden saknas; originalet är bevarat."}}
        }
        return true
    }
    function previewCurrent() {
        if(!root.currentListingReady() || entries.currentIndex<0)return false
        var row=root.visibleRows[entries.currentIndex]
        if(!row || row.folder)return false
        var result=root.vaultCall("read",{branch:row.key,path:row.path})
        if(result.status!=="VAULT_SOURCE"){root.message=String(result.reason || "Originalet kunde inte öppnas.");return false}
        root.rememberPreview();root.activeAnchor="";return root.showPreview(result.document,row.key,row.path,null,null)
    }
    function previewFollow(link) {
        var result=root.vaultCall("follow",{branch:root.previewBranch,path:root.previewPath,link:link})
        if(result.status!=="VAULT_LINK"){root.previewNotice=String(result.reason || "Delmålet kunde inte öppnas.");return false}
        root.rememberPreview();root.activeAnchor="";return root.showPreview(result.document,root.previewBranch,result.path,result.selection,null)
    }
    function openProjects() {
        var result=root.vaultCall("catalog",{})
        if(result.status!=="VAULT_CATALOG"){root.projectNotice=String(result.reason);return false}
        root.projectCatalog=result;projectDialog.open();return true
    }
    function createVaultProject() {
        var result=root.vaultCall("project",{title:projectTitle.text})
        if(result.status!=="VAULT_PROJECT_READY"){root.projectNotice=String(result.reason);return false}
        root.projectCatalog=root.vaultCall("catalog",{});projectChoice.currentIndex=(root.projectCatalog.projects || []).findIndex(function(p){return p.id===result.project_id});return true
    }
    function createProjectContext() {
        var project=(root.projectCatalog.projects || [])[projectChoice.currentIndex]
        if(!project || !root.branch){root.projectNotice="Välj projekt och öppna dess exakta källmapp först.";return false}
        return root.acceptProject(root.vaultCall("create",{project_id:project.id,title:projectTitle.text || project.title,branch:root.branch,folder:root.folder}))
    }
    function acceptProject(result) {
        if(result.status!=="VAULT_CONTEXT"){root.projectNotice=String(result.reason || "Projektvyn kunde inte läsas.");return false}
        if(result.context_id!==root.projectContext.context_id){root.repairAnchor="";root.repairAlias="";root.activeAnchor=""}
        root.projectContext=result;root.projectNotice="Källmapp: "+(result.folder || "saknas")+" · "+root.vaultState(result.folder_state);return true
    }
    function refreshProject() {
        if(!root.projectContext.context_id)return false
        return root.acceptProject(root.vaultCall("view",{context_id:root.projectContext.context_id}))
    }
    function bindPreview(repair) {
        if(!root.projectContext.context_id || !root.previewDocument.source){root.projectNotice="Välj ett projekt och öppna ett original först.";return false}
        var folder=String(root.projectContext.folder).replace(/\\/g,"/")+"/",source=String(root.previewDocument.source).replace(/\\/g,"/")
        if(source.indexOf(folder)!==0){root.projectNotice="Originalet ligger utanför detta projekts källmapp.";return false}
        var target=previewTarget.currentIndex>0?(root.previewDocument.targets || [])[previewTarget.currentIndex-1]:{kind:"FILE",target:""}
        if(repair && !root.previewTargetTouched && root.repairSelector)target=root.repairSelector
        var payload={context_id:root.projectContext.context_id,expected_head:root.projectContext.head,path:source.slice(folder.length),
            expected_revision:root.previewDocument.revision,selector:{kind:target.kind,target:target.target},alias:memberAlias.text || target.label || root.previewDocument.label,
            role:["INSTRUCTIONS","STYLE","EXAMPLE","REQUIREMENT","DELIVERY","MEMORY","SOURCE"][memberRole.currentIndex]}
        if(repair){payload.anchor_id=root.repairAnchor;payload.confirmed=true}
        var saved=root.acceptProject(root.vaultCall(repair?"repair":"bind",payload))
        if(saved && repair){root.repairAnchor="";root.repairAlias=""}return saved
    }
    function openProjectAnchor(anchor) {
        var result=root.vaultCall("open",{context_id:root.projectContext.context_id,anchor_id:anchor.id})
        if(result.status!=="VAULT_ANCHOR" || result.anchor.state==="UNKNOWN"){
            root.activeAnchor="";root.repairAnchor=anchor.id;root.repairAlias=anchor.alias;root.repairSelector=(result.anchor || {}).selector || anchor.selector;root.projectNotice=String((result.anchor || {}).reason || result.reason || "Källidentiteten är okänd. Öppna rätt original och välj Rätta koppling.");return false
        }
        root.rememberPreview();root.activeAnchor="";root.showPreview(result.anchor.document,result.anchor.source_branch,result.anchor.source_path,result.anchor.selection,result.anchor.position)
        root.activeAnchor=anchor.id;return true
    }
    function saveProjectSummary() {
        var ids=String(summarySources.text).split(",").map(function(v){return Number(v.trim())-1}),refs=[]
        for(var i=0;i<ids.length;i++){var a=(root.projectContext.anchors || [])[ids[i]];if(!a || !a.document){root.projectNotice="Välj underlag med deras synliga radnummer.";return false}refs.push({anchor_id:a.id,revision:a.document.revision})}
        return root.acceptProject(root.vaultCall("summary",{context_id:root.projectContext.context_id,expected_head:root.projectContext.head,text:summaryText.text,sources:refs}))
    }
    function bindProjectTask() {
        var task=taskChoice.model[taskChoice.currentIndex];if(!task){root.projectNotice="Välj en uppgift i samma projekt.";return false}
        return root.acceptProject(root.vaultCall("task",{context_id:root.projectContext.context_id,expected_head:root.projectContext.head,task_id:task.id,recurrence:taskRecurrence.text,review_point:taskReview.text}))
    }
    function createProjectTask(){var r=root.vaultCall("new_task",{project_id:root.projectContext.project_id,title:taskTitle.text});if(!r.task_id){root.projectNotice=String(r.reason);return false}root.projectCatalog=root.vaultCall("catalog",{});taskChoice.currentIndex=taskChoice.model.findIndex(function(t){return t.id===r.task_id});return true}
    function vaultState(state){return ({CURRENT:"aktuell källrevision",CHANGED:"originalet har ändrats",NEEDS_REVIEW:"behöver granskas",UNKNOWN:"okänd – kontrollera kopplingen"})[state] || String(state || "okänt")}

    function openFile(path) {
        if(!root.currentListingReady() || !root.host)return false
        var epoch=++root.fileReadEpoch,host=root.host,branch=root.branch,context=root.listingContext(),data
        try{data=JSON.parse(host.dataVaultRead(branch,path))}
        catch(error){data={error:"Filen kunde inte läsas."}}
        if(!root || epoch!==root.fileReadEpoch || host!==root.host || branch!==root.branch || context!==root.listingContext())return false
        if(!data || data.error){
            if(reader.visible)root.editorMessage=String((data || {}).error || "Ogiltigt filsvar.")
            else root.message=String(path)+": "+String((data || {}).error || "Ogiltigt filsvar.")
            return false
        }
        if(data.text!==undefined){root.textChosen(branch,path,data);return true}
        root.filePath=path;root.fileBranch=branch;root.document=data
        root.editorMessage=data.message || "";reader.open();return true
    }

    onVisibleChanged:if(!visible){if(folderPicker)folderPicker.close();if(previewDialog)previewDialog.close();if(projectDialog)projectDialog.close();if(lintDialog)lintDialog.close()}
    onHostChanged: {
        if(lintDialog)lintDialog.close();root.lintReport=({findings:[]});root.lintHistory=[]
        root.listingEpoch++;root.fileReadEpoch++;root.listingReady=false
        Qt.callLater(function(){if(root)root.refresh()})
    }
    onMountedFoldersChanged: {
        root.listingEpoch++;root.fileReadEpoch++;root.listingReady=false
        Qt.callLater(function(){if(root)root.refresh()})
    }

    component HeaderButton: ToolButton {
        Layout.minimumWidth: 24
        Layout.preferredWidth: 24
        Layout.maximumWidth: 24
        Layout.minimumHeight: 28
        Layout.preferredHeight: 28
        Layout.maximumHeight: 28
        padding: 2
        font.pixelSize: 12
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 4

        RowLayout {
            objectName: "dataVaultHeader"
            Layout.fillWidth: true
            spacing: 2

            HeaderButton {objectName:"dataVaultPreviewButton";text:"◉";Accessible.name:"Förhandsvisa valt original";onClicked:root.previewCurrent()}
            HeaderButton {
                objectName:"dataVaultProjectsButton";text:"Projekt"
                Layout.minimumWidth:54;Layout.preferredWidth:54;Layout.maximumWidth:54
                onClicked:root.openProjects()
            }
            HeaderButton {
                objectName: "dataVaultUpButton"
                text: "←"
                enabled: root.branch !== ""
                onClicked: root.goUp()
                Accessible.name: "Upp en mapp"
                ToolTip.visible: hovered
                ToolTip.text: Accessible.name
            }

            GGText {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                Layout.preferredWidth: 0
                text: root.folder ? root.folder.split("/").pop() : root.branchTitle
                textFormat: Text.PlainText
                color: RuntimeTheme.GGTheme.dim
                font.family: "monospace"
                font.pixelSize: 11
                elide: Text.ElideMiddle
            }

            HeaderButton {
                objectName: "dataVaultAddFolderButton"
                text: "+"
                enabled: root.host !== null
                onClicked: folderPicker.open()
                Accessible.name: "Lägg till mapp eller Obsidian-valv"
                ToolTip.visible: hovered
                ToolTip.text: Accessible.name
            }

            HeaderButton {
                objectName: "dataVaultExpandButton"
                visible: !root.expanded
                text: "↗"
                onClicked: root.expandRequested()
                Accessible.name: "Öppna stort Datavalv"
                ToolTip.visible: hovered
                ToolTip.text: Accessible.name
            }
        }

        TextField {
            id: folderFilter
            Layout.fillWidth: true
            visible: root.expanded
            placeholderText: "Filtrera namn i mappen"
            font.family: "monospace"
        }

        GGText {
            Layout.fillWidth: true
            visible: root.message !== "" || root.visibleRows.length === 0
            text: root.message || (root.rows.length ? "Inga träffar." : "Mappen är tom.")
            textFormat: Text.PlainText
            color: RuntimeTheme.GGTheme.dim
            font.family: "monospace"
            font.pixelSize: 11
            wrapMode: Text.Wrap
        }

        ListView {
            id: entries
            objectName: "dataVaultEntries"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: root.visibleRows
            enabled:!!root.currentListingReady()
            onCurrentIndexChanged:{
                if(!root.applyingListing && currentIndex>=0 && root.visibleRows[currentIndex])root.selectedEntryKey=root.entryKey(root.visibleRows[currentIndex])
            }
            keyNavigationEnabled: true
            Keys.onReturnPressed: if (currentItem) root.openEntry(currentItem.modelData)
            delegate: ItemDelegate {
                id: entry
                required property var modelData
                width: entries.width
                height: 24
                highlighted: ListView.isCurrentItem || (modelData.key === "site" && !modelData.folder
                    && modelData.path === root.activeSiteFile)
                onClicked: root.openEntry(modelData)
                ToolTip.visible: hovered && Boolean(modelData.mount)
                ToolTip.text: modelData.mount || ""
                contentItem: GGText {
                    text: (entry.modelData.folder ? "› " : "  ") + entry.modelData.label
                    textFormat: Text.PlainText
                    elide: Text.ElideMiddle
                    verticalAlignment: Text.AlignVCenter
                    font.family: "monospace"
                    font.pixelSize: 12
                    color: entry.highlighted ? RuntimeTheme.GGTheme.accent : RuntimeTheme.GGTheme.text
                }
                background: Rectangle {
                    color: entry.highlighted || entry.hovered ? RuntimeTheme.GGTheme.raised : "transparent"
                }
            }
            ScrollBar.vertical: GgScrollBar {}
        }

        RowLayout {
            Layout.fillWidth: true
            visible: root.expanded && (root.branch !== "" || root.shortcutToRemove()!=="")
            GgButton {
                text: "Öppna mappen"
                visible: root.branch !== ""
                enabled: root.directoryUrl !== ""
                onClicked: Qt.openUrlExternally(root.directoryUrl)
            }
            GgButton {
                text: "Uppdatera"
                visible: root.branch !== ""
                onClicked: root.refresh()
            }
            GgButton {
                objectName: "dataVaultRemoveShortcutButton"
                text: "Ta bort genväg"
                visible: root.shortcutToRemove()!==""
                onClicked: {
                    var removed = root.shortcutToRemove()
                    if(!removed)return
                    root.foldersEdited(root.mountedFolders.filter(function(path) { return path !== removed }))
                    root.goUp()
                }
            }
        }
    }


    Dialog {
        id:previewDialog;objectName:"dataVaultSourceCard";parent:Overlay.overlay;anchors.centerIn:parent
        width:Math.max(280,Math.min(640,parent?parent.width-24:640));height:Math.max(280,Math.min(720,parent?parent.height-24:720))
        title:root.previewDocument.label || "Original";modal:false;dim:false;standardButtons:Dialog.Close
        onClosed:root.rememberPreview()
        contentItem:ColumnLayout {
            TextField {objectName:"dataVaultPreviewOrigin";Layout.fillWidth:true;readOnly:true;selectByMouse:true;text:root.previewDocument.source || "";color:RuntimeTheme.GGTheme.text}
            GGText {Layout.fillWidth:true;text:"Originalfil · revision "+String(root.previewDocument.revision || "okänd");color:RuntimeTheme.GGTheme.muted;wrapMode:Text.WrapAnywhere}
            Rectangle {Layout.fillWidth:true;Layout.preferredHeight:140;visible:!!root.previewImage.image_url || !!root.previewImage.error;color:RuntimeTheme.GGTheme.canvas
                Image {objectName:"dataVaultPreviewImage";anchors.fill:parent;fillMode:Image.PreserveAspectFit;asynchronous:true;source:root.previewImage.image_url || ""}
                GGText {anchors.centerIn:parent;width:parent.width-20;visible:!!root.previewImage.error;text:String(root.previewImage.error || "");color:RuntimeTheme.GGTheme.muted;wrapMode:Text.WordWrap}}
            Flickable {id:previewScroll;objectName:"dataVaultPreviewScroll";Layout.fillWidth:true;Layout.fillHeight:true;clip:true;contentWidth:width;contentHeight:previewText.implicitHeight+12
                TextEdit {id:previewText;objectName:"dataVaultPreviewText";width:parent.width-12;readOnly:true;selectByMouse:true;persistentSelection:true;textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text}
                ScrollBar.vertical:GgScrollBar {}}
            ComboBox {id:previewTarget;objectName:"dataVaultPreviewTarget";Layout.fillWidth:true;model:["Hela originalet"].concat((root.previewDocument.targets || []).map(function(t){return t.kind+" · "+(t.kind==="HEADING"?t.target:t.label || t.target)}))
                onActivated:{root.previewTargetTouched=true;if(currentIndex>0){var target=root.previewDocument.targets[currentIndex-1];root.previewSelection=target;previewText.cursorPosition=root.previewUnits(target.start);previewScroll.contentY=Math.max(0,previewText.positionToRectangle(root.previewUnits(target.start)).y-12)}}}
            GGText {objectName:"dataVaultCanvasNode";Layout.fillWidth:true;visible:root.previewSelection && root.previewSelection.kind==="CANVAS";text:root.previewSelection && root.previewSelection.node?"Canvas-nod: "+root.previewSelection.label+"\n"+String(root.previewSelection.node.text || root.previewSelection.node.file || root.previewSelection.node.url || "Grupp"):"";textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.text}
            Flow {Layout.fillWidth:true;spacing:5
                Repeater {model:(root.previewDocument.links || []).filter(function(l){return !l.image})
                    delegate:GgButton {required property var modelData;text:modelData.label;onClicked:root.previewFollow(modelData)}}
            }
            RowLayout {Layout.fillWidth:true
                GgButton {objectName:"dataVaultPreviewCode";text:"Öppna anteckning i CODE";enabled:root.previewDocument.text!==undefined;onClicked:root.textChosen(root.previewBranch,root.previewPath,root.previewDocument)}
                GgButton {text:"Öppna originalmapp";onClicked:Qt.openUrlExternally(root.previewDocument.directory || "")}
                GgButton {objectName:"dataVaultPreviewProject";text:"Projekturval";onClicked:root.openProjects()}}
            GGText {Layout.fillWidth:true;text:root.previewNotice;color:RuntimeTheme.GGTheme.warning;wrapMode:Text.WordWrap}
        }
        background:Rectangle {color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:5}
    }
    Dialog {
        id:projectDialog;objectName:"dataVaultProjectDialog";parent:Overlay.overlay;anchors.centerIn:parent
        width:Math.max(300,Math.min(1100,parent?parent.width-24:1100));height:Math.max(300,Math.min(760,parent?parent.height-24:760));title:"Projektets egna källurval";modal:false;dim:false;standardButtons:Dialog.Close
        contentItem:ColumnLayout {
            GGText {Layout.fillWidth:true;text:"Originalmapparna är genvägar. Projekturval och bearbetad text lagras separat; de ger ingen agent skrivåtkomst.";color:RuntimeTheme.GGTheme.muted;wrapMode:Text.WordWrap}
            RowLayout {Layout.fillWidth:true
                TextField {id:projectTitle;objectName:"dataVaultProjectTitle";Layout.fillWidth:true;placeholderText:"Projektets namn";color:RuntimeTheme.GGTheme.text}
                GgButton {text:"Nytt projekt";onClicked:root.createVaultProject()}
                ComboBox {id:projectChoice;objectName:"dataVaultProjectChoice";Layout.preferredWidth:240;model:root.projectCatalog.projects || [];textRole:"title"}
                GgButton {objectName:"dataVaultProjectCreate";text:"Använd öppnad källmapp";onClicked:root.createProjectContext()}}
            ComboBox {objectName:"dataVaultContextChoice";Layout.fillWidth:true;model:root.projectCatalog.contexts || [];textRole:"title";onActivated:root.acceptProject(root.vaultCall("view",{context_id:model[currentIndex].id}))}
            RowLayout {Layout.fillWidth:true;Layout.fillHeight:true
                ListView {Layout.preferredWidth:310;Layout.fillHeight:true;clip:true;spacing:5;model:root.projectContext.anchors || []
                    ScrollBar.vertical:GgScrollBar {}
                    delegate:GgButton {required property var modelData;required property int index;objectName:"dataVaultProjectMember"+index;width:ListView.view.width;implicitHeight:65
                        text:(index+1)+" · "+modelData.alias+" · "+modelData.role+"\n"+root.vaultState(modelData.state)
                        onClicked:root.openProjectAnchor(modelData)}}
                ScrollView {Layout.fillWidth:true;Layout.fillHeight:true;clip:true
                    ColumnLayout {width:parent.width;spacing:7
                        TextField {id:memberAlias;objectName:"dataVaultMemberAlias";Layout.fillWidth:true;placeholderText:"Visningsalias för öppnat original/delmål";color:RuntimeTheme.GGTheme.text}
                        ComboBox {id:memberRole;objectName:"dataVaultMemberRole";Layout.fillWidth:true;model:["Instruktioner","Röst/stilguide","Exempel","Krav","Tidigare leverans","Projektminne","Källa"]}
                        RowLayout {
                            GgButton {objectName:"dataVaultMemberBind";text:"Lägg öppnat delmål i projektet";onClicked:root.bindPreview(false)}
                            GgButton {objectName:"dataVaultMemberRepair";text:"Rätta koppling: "+(root.repairAlias || "välj okänt ankare");enabled:!!root.repairAnchor;onClicked:root.bindPreview(true)}}
                        GGText {Layout.fillWidth:true;text:"Bearbetad text med exakt primärunderlag";color:RuntimeTheme.GGTheme.bright}
                        TextField {id:summarySources;objectName:"dataVaultSummarySources";Layout.fillWidth:true;placeholderText:"Underlagens radnummer, exempelvis 1,2";color:RuntimeTheme.GGTheme.text}
                        TextArea {id:summaryText;objectName:"dataVaultSummaryText";Layout.fillWidth:true;Layout.preferredHeight:90;placeholderText:"Egen sammanfattning; originalen ligger kvar";textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text}
                        GgButton {objectName:"dataVaultSummarySave";text:"Spara spårbar sammanfattning";onClicked:root.saveProjectSummary()}
                        Repeater {model:root.projectContext.summaries || [];delegate:ColumnLayout {required property var modelData;Layout.fillWidth:true
                            GGText {Layout.fillWidth:true;text:root.vaultState(modelData.state)+"\n"+modelData.text;textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:modelData.state==="CURRENT"?RuntimeTheme.GGTheme.text:RuntimeTheme.GGTheme.warning}
                            Repeater {model:modelData.sources;delegate:GgButton {required property var modelData;readonly property var primary:(root.projectContext.anchors || []).find(function(a){return a.id===modelData.anchor_id})
                                objectName:"dataVaultSummaryPrimary";text:"Öppna primäranteckning: "+(primary?primary.alias:"saknas");enabled:!!primary;onClicked:root.openProjectAnchor(primary)}}}}
                        GGText {Layout.fillWidth:true;text:"Återkommande uppgift och granskningspunkt (ingen automatisk körning)";color:RuntimeTheme.GGTheme.bright;wrapMode:Text.WordWrap}
                        ComboBox {id:taskChoice;objectName:"dataVaultTaskChoice";Layout.fillWidth:true;textRole:"title";model:(root.projectCatalog.tasks || []).filter(function(t){return t.project_id===root.projectContext.project_id})}
                        RowLayout {Layout.fillWidth:true
                            TextField {id:taskTitle;Layout.fillWidth:true;placeholderText:"Ny återkommande uppgift i projektet";color:RuntimeTheme.GGTheme.text}
                            GgButton {text:"Skapa projektuppgift";onClicked:root.createProjectTask()}}
                        TextField {id:taskRecurrence;Layout.fillWidth:true;placeholderText:"Återkommer, exempelvis varje månadsleverans";color:RuntimeTheme.GGTheme.text}
                        TextField {id:taskReview;Layout.fillWidth:true;placeholderText:"Synlig granskningspunkt mot denna källmapp";color:RuntimeTheme.GGTheme.text}
                        GgButton {text:"Koppla uppgift";onClicked:root.bindProjectTask()}
                        Repeater {model:root.projectContext.tasks || [];delegate:GGText {required property var modelData;Layout.fillWidth:true;text:modelData.title+" · "+modelData.recurrence+"\n"+modelData.review_point+"\n"+modelData.folder;color:RuntimeTheme.GGTheme.text;wrapMode:Text.WordWrap}}
                        RowLayout {
                            GgButton {objectName:"dataVaultProjectRefresh";text:"Kontrollera originalen";onClicked:root.refreshProject()}
                            GgButton {objectName:"dataVaultLintOpen";text:"Valvkontroll";enabled:!!root.projectContext.context_id;onClicked:root.openVaultLint()}
                            GgButton {text:"Exportera urval";onClicked:{var r=root.vaultCall("export",{context_id:root.projectContext.context_id});root.packageJson=r.bundle?JSON.stringify(r.bundle,null,2):String(r.reason)}}
                            GgButton {text:"Återläs urval";onClicked:{try{root.acceptProject(root.vaultCall("import",{bundle:JSON.parse(root.packageJson),expected_head:root.projectContext.head || ""}))}catch(e){root.projectNotice="Ogiltigt paket."}}}}
                        TextArea {Layout.fillWidth:true;Layout.preferredHeight:100;visible:root.packageJson.length>0;text:root.packageJson;onTextChanged:root.packageJson=text;textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;selectByMouse:true;color:RuntimeTheme.GGTheme.text}
                    }}}
            GGText {objectName:"dataVaultProjectNotice";Layout.fillWidth:true;text:root.projectNotice;color:RuntimeTheme.GGTheme.warning;wrapMode:Text.WordWrap}
        }
        background:Rectangle {color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:5}
    }
    Timer {interval:5000;repeat:true;running:root.visible && projectDialog.visible && !!root.projectContext.context_id;onTriggered:root.refreshProject()}

    Dialog {
        id:lintDialog;objectName:"dataVaultLintDialog";parent:Overlay.overlay;anchors.centerIn:parent
        width:Math.max(300,Math.min(860,parent?parent.width-24:860));height:Math.max(300,Math.min(760,parent?parent.height-24:760))
        title:"Valvkontroll och granskningskö";modal:false;dim:false;standardButtons:Dialog.Close
        contentItem:ColumnLayout {
            GGText {Layout.fillWidth:true;text:"Kontrollerar projektets valda källmapp. Förslag och granskningar sparas separat; original ändras först genom ditt vanliga redigeringsflöde.";textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted}
            TextField {id:lintTags;objectName:"dataVaultLintTags";Layout.fillWidth:true;placeholderText:"Tillåtna taggar, separerade med komma";color:RuntimeTheme.GGTheme.text}
            TextField {id:lintMocs;objectName:"dataVaultLintMocs";Layout.fillWidth:true;placeholderText:"MOC-filer relativt källmappen, separerade med komma";color:RuntimeTheme.GGTheme.text}
            TextArea {id:lintPlanned;objectName:"dataVaultLintPlanned";Layout.fillWidth:true;Layout.preferredHeight:58;text:"[]";placeholderText:'Planerade länkar: [{"from":"Note.md","target":"Next"}]';textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text}
            Flow {Layout.fillWidth:true;spacing:5
                GgButton {objectName:"dataVaultLintScan";text:"Granska och spara förslag";enabled:!!root.projectContext.context_id;onClicked:root.scanVaultLint()}
                GgButton {objectName:"dataVaultLintHistory";text:"Sparade kontroller";onClicked:{var r=root.vaultCall("lint-history",{context_id:root.projectContext.context_id});root.lintHistory=r.reports || []}}
            }
            ComboBox {objectName:"dataVaultLintHistoryChoice";Layout.fillWidth:true;visible:root.lintHistory.length>0;model:root.lintHistory;textRole:"created";onActivated:root.reopenVaultLint(model[currentIndex].id)}
            GGText {objectName:"dataVaultLintCoverage";Layout.fillWidth:true;text:root.lintReport.id?String(root.lintReport.observed_notes)+" lästa anteckningar · "+root.lintReport.coverage+" · "+root.lintReport.source_state+"\n"+(root.lintReport.gaps || []).join(", "):"Ingen kontroll körd. Kodblock och nätadresser granskas inte som anteckningslänkar.";textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted}
            TextField {id:lintDecision;objectName:"dataVaultLintDecision";Layout.fillWidth:true;placeholderText:"Granskningsanteckning till valt förslag";color:RuntimeTheme.GGTheme.text}
            ListView {Layout.fillWidth:true;Layout.fillHeight:true;clip:true;spacing:8;model:root.lintReport.findings || []
                ScrollBar.vertical:GgScrollBar {}
                delegate:ColumnLayout {required property var modelData;required property int index;width:ListView.view.width
                    GGText {Layout.fillWidth:true;text:root.lintIssueText(modelData);textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.text}
                    Flow {Layout.fillWidth:true;spacing:5
                        GgButton {objectName:"dataVaultLintSource"+index;text:"Öppna original";onClicked:root.openLintSource(modelData)}
                        GgButton {objectName:"dataVaultLintAccept"+index;text:"Behåll förslaget";onClicked:root.reviewVaultLint(modelData,"ACCEPTED_PROPOSAL")}
                        GgButton {text:"Avvisa";onClicked:root.reviewVaultLint(modelData,"REJECTED")}
                    }
                }
            }
            GGText {Layout.fillWidth:true;text:root.projectNotice;textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.warning}
        }
        background:Rectangle {color:RuntimeTheme.GGTheme.panel;border.color:RuntimeTheme.GGTheme.edge;radius:5}
    }

    FolderDialog {
        id: folderPicker
        objectName: "dataVaultFolderPicker"
        options: FolderDialog.DontUseNativeDialog
        popupType: Popup.Item
        modality: Qt.NonModal
        parentWindow: root.Window.window
        title: "Välj en befintlig mapp eller ett Obsidian-valv"
        onAccepted: {
            var result = JSON.parse(root.host.dataVaultSelectFolder(String(selectedFolder)))
            if (result.error) {
                root.message = result.error
                return
            }
            if (root.mountedFolders.indexOf(result.path) < 0)
                root.foldersEdited(root.mountedFolders.concat([result.path]))
            root.branch = ""
            root.folder = ""
            root.branchTitle = ""
            root.mountedPath = ""
            root.refresh()
        }
    }

    Dialog {
        id: reader
        objectName: "dataVaultReader"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(560, parent ? parent.width - 24 : 560)
        modal: true; dim: false
        padding: 12
        title: root.document.label || "Datavalv"
        background: Rectangle {
            color: RuntimeTheme.GGTheme.panel
            border.color: RuntimeTheme.GGTheme.edge
            radius: 4
        }
        onClosed: root.document = ({})

        ColumnLayout {
            spacing: 8

            TextField {
                id: sourcePath
                Layout.fillWidth: true
                text: root.document.source || ""
                readOnly: true
                selectByMouse: true
                font.family: "monospace"
                Accessible.name: "Sökväg till originalfil"
            }

            GGText {
                Layout.fillWidth: true
                visible: text !== ""
                text: root.editorMessage
                textFormat: Text.PlainText
                color: RuntimeTheme.GGTheme.dim
                wrapMode: Text.Wrap
            }

            Flow {
                Layout.fillWidth: true
                spacing: 6
                GgButton {
                    text: "Kopiera sökväg"
                    onClicked: {
                        sourcePath.selectAll()
                        sourcePath.copy()
                        sourcePath.deselect()
                        root.editorMessage = "Sökvägen är kopierad."
                    }
                }
                GgButton {
                    text: "Lägg i chatten"
                    onClicked: root.addReferenceRequested(root.fileBranch, root.filePath, root.document.source)
                }
                GgButton {
                    text: "Öppna mappen"
                    onClicked: Qt.openUrlExternally(root.document.directory)
                }
                GgButton {
                    text: "Stäng"
                    onClicked: reader.close()
                }
            }
        }
    }
}
