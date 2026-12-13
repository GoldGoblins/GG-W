import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: card
    required property var controller
    required property string componentId
    readonly property var spec: controller.component(componentId)
    Layout.fillWidth: true
    spacing: 5
    GGText {Layout.fillWidth:true;text:card.spec.label || card.componentId;textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.bright;wrapMode:Text.WordWrap;font.pixelSize:13}
    GGText {Layout.fillWidth:true;visible:card.spec.status!=="CURRENT";text:String(card.spec.reason || "Komponenten saknas")+" · tidigare giltigt resultat bevaras där det finns";textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.negative;font.pixelSize:11}
    GGText {objectName:"panelRetainedState_"+card.componentId;Layout.fillWidth:true;visible:card.spec.read_only===true
        text:"Bevarat värde/urval · "+JSON.stringify(card.spec.state || {})+" · resultat räknas inte om med inkompatibla indata. Ett formulärfält kan korrigeras och valideras uttryckligt."
        textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;font.pixelSize:11}
    Loader {
        Layout.fillWidth: true
        sourceComponent:card.spec.read_only && card.spec.kind!=="FORM" && card.spec.kind!=="RESULT"?retainedBody:card.spec.kind==="FORM"?formBody:card.spec.kind==="SLIDER"?sliderBody:card.spec.kind==="RESULT"?resultBody:card.spec.kind==="TABLE"?tableBody:card.spec.kind==="MAP"?mapBody:unsupportedBody
    }
    Component {id:retainedBody
        GGText {text:"Skrivskyddad bevarad vy · "+JSON.stringify(card.spec.state || {});textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;font.pixelSize:11}
    }
    Component {id:unsupportedBody
        GGText {text:"Reservvy · okänd komponent: "+String(card.spec.requested_kind || "INVALID");textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;font.pixelSize:11}
    }
    Component {id:resultBody
        GGText {objectName:"panelResult_"+card.componentId;text:card.spec.value===null || card.spec.value===undefined?"Okänt":String(card.spec.value);textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.accent;font.pixelSize:20}
    }
    Component {id:sliderBody
        ColumnLayout {
            GGText {text:String(card.spec.state.value);textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.text}
            GgSlider {objectName:"panelSlider_"+card.componentId;Layout.fillWidth:true;from:card.spec.min;to:card.spec.max;stepSize:card.spec.step;value:card.spec.state.value;onMoved:card.controller.input(card.componentId,"value",value)}
        }
    }
    Component {id:formBody
        ColumnLayout {
            id: form
            property var fields:card.spec.fields || []
            function field(key) {return fields.find(function(f){return f.id===key}) || {}}
            function sync() {
                for(var i=0;i<fields.length;++i) {
                    var found=-1
                    for(var j=i;j<fieldIds.count;++j)if(fieldIds.get(j).fieldId===fields[i].id){found=j;break}
                    if(found<0)fieldIds.insert(i,{fieldId:fields[i].id})
                    else if(found!==i)fieldIds.move(found,i,1)
                }
                if(fieldIds.count>fields.length)fieldIds.remove(fields.length,fieldIds.count-fields.length)
            }
            onFieldsChanged:sync()
            Component.onCompleted:sync()
            ListModel {id:fieldIds}
            Repeater {model:fieldIds
                delegate:ColumnLayout {
                    id: fieldRow
                    required property string fieldId
                    readonly property var definition:form.field(fieldId)
                    readonly property var value:card.spec.state[fieldId]
                    readonly property var candidate:(card.controller.view.document.candidates || []).find(function(c){return c.component_id===card.componentId && c.field===fieldId})
                    Layout.fillWidth:true
                    GGText {Layout.fillWidth:true;text:fieldRow.definition.label || fieldRow.fieldId;textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;font.pixelSize:11}
                    GgField {
                        id: editor;objectName:"panelField_"+card.componentId+"_"+fieldRow.fieldId
                        Layout.fillWidth:true
                        visible:fieldRow.definition.type==="TEXT" || fieldRow.definition.type==="NUMBER"
                        property string draft:""
                        text:activeFocus?draft:String(fieldRow.value===undefined?"":fieldRow.value)
                        onActiveFocusChanged:if(activeFocus)draft=String(fieldRow.value===undefined?"":fieldRow.value)
                        onTextEdited:draft=text
                        onEditingFinished: {
                            var value=fieldRow.definition.type==="NUMBER" && draft.trim()!==""?Number(draft):draft
                            card.controller.input(card.componentId,fieldRow.fieldId,value)
                        }
                    }
                    GgCheck {objectName:"panelCheck_"+card.componentId+"_"+fieldRow.fieldId;visible:fieldRow.definition.type==="BOOLEAN";checked:fieldRow.value===true;onToggled:function(value){card.controller.input(card.componentId,fieldRow.fieldId,value)}}
                    ComboBox {objectName:"panelChoice_"+card.componentId+"_"+fieldRow.fieldId;Layout.fillWidth:true;visible:fieldRow.definition.type==="CHOICE";model:fieldRow.definition.choices || [];currentIndex:model.indexOf(fieldRow.value);onActivated:card.controller.input(card.componentId,fieldRow.fieldId,currentText)
                        contentItem:GGText {text:parent.currentText;textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.text;verticalAlignment:Text.AlignVCenter}
                        delegate:ItemDelegate {required property string modelData;width:ListView.view.width;contentItem:GGText {text:modelData;textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.text}}
                        background:Rectangle {color:RuntimeTheme.GGTheme.canvas;border.color:RuntimeTheme.GGTheme.edge;radius:2}
                    }
                    GGText {Layout.fillWidth:true;visible:!!fieldRow.candidate;text:fieldRow.candidate?"Extraherat förslag (ej validerat): "+JSON.stringify(fieldRow.candidate.raw_value)+" · "+fieldRow.candidate.origin:"";textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;font.pixelSize:10}
                    GgButton {objectName:"panelCandidate_"+card.componentId+"_"+fieldRow.fieldId;visible:!!fieldRow.candidate;text:"Validera och använd förslaget";onClicked:card.controller.applyCandidate(card.componentId,fieldRow.fieldId)}
                }
            }
        }
    }
    Component {id:tableBody
        ColumnLayout {
            RowLayout {Layout.fillWidth:true;Repeater {model:card.spec.columns || [];delegate:GGText {required property var modelData;Layout.fillWidth:true;text:modelData.label;textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.muted;font.bold:true;font.pixelSize:11}}}
            ListView {Layout.fillWidth:true;Layout.preferredHeight:Math.min(190,count*34);model:card.spec.rows || [];clip:true;ScrollBar.vertical:GgScrollBar {}
                delegate:ItemDelegate {id:tableRow;required property var modelData;width:ListView.view.width;height:34;objectName:"panelRow_"+card.componentId+"_"+modelData.id
                    onClicked:card.controller.input(card.componentId,"selected_id",modelData.id)
                    contentItem:RowLayout {Repeater {model:card.spec.columns || [];delegate:GGText {required property var modelData;Layout.fillWidth:true;text:String(tableRow.modelData[modelData.key]===undefined?"":tableRow.modelData[modelData.key]);textFormat:Text.PlainText;elide:Text.ElideRight;color:RuntimeTheme.GGTheme.text;font.pixelSize:11}}}
                    background:Rectangle {color:card.spec.state.selected_id===modelData.id?RuntimeTheme.GGTheme.selected:RuntimeTheme.GGTheme.canvas}
                }
            }
            GGText {objectName:"panelDetail_"+card.componentId;Layout.fillWidth:true;text:card.spec.selection_status==="MISSING"?"Vald rad saknas i aktuell datarevision · "+card.spec.state.selected_id:card.spec.selected_row?"Detalj · "+JSON.stringify(card.spec.selected_row):"Välj en rad för samma versionsbundna detaljdata";textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;font.pixelSize:10}
        }
    }
    Component {id:mapBody
        ColumnLayout {
            GGText {Layout.fillWidth:true;text:"LAT/LON · lokal koordinatvy, utan externa kartresurser";textFormat:Text.PlainText;color:RuntimeTheme.GGTheme.muted;font.pixelSize:10}
            Canvas {
                id:map;objectName:"panelMap_"+card.componentId;Layout.fillWidth:true;Layout.preferredHeight:160
                property var rows:card.spec.status==="CURRENT"?card.spec.rows || []:[]
                property var bounds: {
                    var x=rows.map(function(r){return r[card.spec.longitude]}),y=rows.map(function(r){return r[card.spec.latitude]})
                    return {w:x.length?Math.min.apply(null,x):0,e:x.length?Math.max.apply(null,x):1,s:y.length?Math.min.apply(null,y):0,n:y.length?Math.max.apply(null,y):1}
                }
                function point(row) {return {x:18+(row[card.spec.longitude]-bounds.w)/Math.max(.000001,bounds.e-bounds.w)*(width-36),y:18+(bounds.n-row[card.spec.latitude])/Math.max(.000001,bounds.n-bounds.s)*(height-36)}}
                onRowsChanged:requestPaint()
                Connections {target:card;function onSpecChanged(){map.requestPaint()}}
                onPaint: {
                    var ctx=getContext("2d");ctx.fillStyle=RuntimeTheme.GGTheme.canvas;ctx.fillRect(0,0,width,height);ctx.strokeStyle=RuntimeTheme.GGTheme.edge;ctx.strokeRect(1,1,width-2,height-2)
                    for(var i=0;i<rows.length;++i){var pos=point(rows[i]);ctx.fillStyle=rows[i].id===card.spec.state.selected_id?RuntimeTheme.GGTheme.bright:RuntimeTheme.GGTheme.accent;ctx.beginPath();ctx.arc(pos.x,pos.y,5,0,Math.PI*2);ctx.fill()}
                }
                MouseArea {anchors.fill:parent;onClicked:function(mouse){for(var i=0;i<map.rows.length;++i){var point=map.point(map.rows[i]);if(Math.abs(mouse.x-point.x)<10&&Math.abs(mouse.y-point.y)<10){card.controller.input(card.componentId,"selected_id",map.rows[i].id);break}}}}
            }
            GGText {objectName:"panelDetail_"+card.componentId;Layout.fillWidth:true;text:card.spec.selection_status==="MISSING"?"Vald punkt saknas i aktuell datarevision · "+card.spec.state.selected_id:card.spec.selected_row?"Vald punkt · "+JSON.stringify(card.spec.selected_row):"Punkt-ID och originalkoordinater bevaras";textFormat:Text.PlainText;wrapMode:Text.WordWrap;color:RuntimeTheme.GGTheme.muted;font.pixelSize:10}
        }
    }
}
