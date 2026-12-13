import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id:root
    objectName:"declarativePanel"
    property var surfaceHost:null
    property var view:({})
    property string baseText:""
    property string currentBufferText:baseText
    property string currentBufferId:""
    property string baseBufferId:""
    property bool bufferWritable:true
    property var commitBuffer:null
    property string notice:"Öppna en deklarerad GG-panel från CODE-bufferten. Data skapar inga verktygseffekter."
    color:RuntimeTheme.GGTheme.panel
    readonly property bool bufferChanged:!!view.document && (baseText!==currentBufferText || baseBufferId!==currentBufferId)
    function component(id) {return (view.components || []).find(function(c){return c.id===id}) || {}}
    function request(args) {
        if(!surfaceHost || !surfaceHost.panelCommand){notice="Paneladaptern är inte laddad i denna process.";return false}
        var result
        try{result=JSON.parse(surfaceHost.panelCommand(JSON.stringify(args)))}catch(error){notice="Ogiltigt panelsvar; senaste panelen behålls.";return false}
        if(result.document){view=result;sync()}
        var reasons={PANEL_CATALOG_UNSUPPORTED:"Reservvy · katalogversionen stöds inte. Senaste panelen behålls.",PANEL_SCHEMA_UNSUPPORTED:"Reservvy · dokumentformatet stöds inte. Senaste panelen behålls.",PANEL_VALUE_OUT_OF_RANGE:"Fältet ligger utanför tillåtet intervall. Tidigare giltigt värde är kvar.",PANEL_DOCUMENT_CHANGED:"Panelrevisionen ändrades. Tidigare val är kvar."}
        notice=reasons[result.reason] || result.reason || (result.read_only?"BEVARAT UNDERLAG · sparade fält/resultat passar inte aktuellt schema. Inget har ersatts. Korrigera ett fält uttryckligt; export behåller annars den inaktuella bindningen.":result.stale?"INAKTUELLT UNDERLAG · schema, källa eller motor ändrades; tidigare val finns kvar.":result.status)
        return result
    }
    function sync() {
        var rows=view.components || []
        for(var i=0;i<rows.length;++i){var found=-1;for(var j=i;j<componentIds.count;++j)if(componentIds.get(j).componentId===rows[i].id){found=j;break}
            if(found<0)componentIds.insert(i,{componentId:rows[i].id});else if(found!==i)componentIds.move(found,i,1)}
        if(componentIds.count>rows.length)componentIds.remove(rows.length,componentIds.count-rows.length)
    }
    function loadBuffer(text) {
        var document
        try{document=JSON.parse(text)}catch(error){notice="Ofullständig JSON; senaste fungerande panel behålls.";return false}
        var result=request({op:"open",document:document})
        if(result && result.document){baseText=text;baseBufferId=currentBufferId;return true}return false
    }
    function operation(op,extra) {
        if(!view.document)return false
        return request(Object.assign({op:op,document:view.document,expected_revision:view.revision},extra || {}))
    }
    function input(id,field,value) {return operation("input",{component_id:id,field:field,value:value})}
    function applyCandidate(id,field) {return operation("apply_candidate",{component_id:id,field:field})}
    function fragment(text) {
        var value
        try{value=JSON.parse(text)}catch(error){notice="Ofullständigt fragment; senaste panelen behålls.";return false}
        if(value.op==="extract")return operation("extract",{component_id:value.component_id,field:value.field,raw_value:value.raw_value,origin:value.origin})
        if(value.op==="update")return operation("update",{sequence:value.sequence,patch:value.patch})
        notice="Bara fullständigt update- eller extract-underlag kan läsas här.";return false
    }
    function proposeBuffer() {
        if(bufferChanged){notice="CODE-bufferten ändrades. Dina panelval finns kvar; läs bufferten uttryckligt innan den ersätts.";return false}
        if(!bufferWritable || typeof commitBuffer!=="function"){notice="CODE-bufferten är skrivskyddad eller saknar mottagare; inget ersattes.";return false}
        var previous=view
        var result=operation("export",{})
        if(result && result.json){
            if(commitBuffer(result.json,baseText,baseBufferId)!==true){view=previous;sync();notice="Bufferten ändrades eller är skrivskyddad; inget ersattes.";return false}
            baseText=result.json;baseBufferId=currentBufferId;return true
        }return false
    }
    ListModel {id:componentIds}
    ColumnLayout {
        anchors.fill:parent;anchors.margins:10;spacing:7
        RowLayout {Layout.fillWidth:true
            GGText {Layout.fillWidth:true;text:"GG DATAPANEL · "+String(root.view.document?root.view.document.title:"");textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.bright;wrapMode:Text.WordWrap;font.pixelSize:15}
            GgButton {objectName:"panelReloadBuffer";text:"Läs CODE-buffer";onClicked:root.loadBuffer(root.currentBufferText)}
            GgButton {objectName:"panelToBuffer";text:"Till CODE-buffer";enabled:!!root.view.document&&!root.bufferChanged&&root.bufferWritable;onClicked:root.proposeBuffer()}
        }
        GGText {objectName:"panelProvenance";Layout.fillWidth:true;text:root.view.source?"Källa: "+root.view.source.id+" · "+root.view.source.version+" · data "+root.view.source.data_revision+"\nKatalog: "+root.view.catalog_id+" · motor "+root.view.engine_version:"Tabell, formulär, reglage och lokal koordinatvy använder samma ändliga komponentkatalog. Inga scripts laddas från underlaget.";textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;font.pixelSize:10}
        GGText {objectName:"panelNotice";Layout.fillWidth:true;text:(root.bufferChanged?"ÄNDRAD CODE-BUFFER · ":"")+root.notice;textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.accent;font.pixelSize:11}
        ScrollView {Layout.fillWidth:true;Layout.fillHeight:true;clip:true
            ColumnLayout {width:parent.width;spacing:14
                Repeater {model:componentIds;delegate:DeclarativePanelItem {controller:root;Layout.fillWidth:true}}
            }
        }
        TextArea {id:fragmentText;objectName:"panelFragment";Layout.fillWidth:true;Layout.preferredHeight:70;placeholderText:"Komplett update/extract-fragment som JSON (data)";textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap;color:RuntimeTheme.GGTheme.text;background:Rectangle {color:RuntimeTheme.GGTheme.canvas;border.color:RuntimeTheme.GGTheme.edge}}
        RowLayout {Layout.fillWidth:true
            GgButton {objectName:"panelApplyFragment";text:"Läs komplett fragment";enabled:!!root.view.document;onClicked:root.fragment(fragmentText.text)}
            GGText {Layout.fillWidth:true;text:"Till CODE-buffer följer CODE:s vanliga sparflöde; scratch kan autosparas. Använd vanliga SAVE för filen. Panelens API utför inga fil- eller verktygsåtgärder.";textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;font.pixelSize:10}
        }
    }
}
