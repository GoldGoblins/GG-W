
import "." as RuntimeTheme
import QtQuick
import "LiveEyesStatus.js" as EyesStatus
import QtQuick.Controls

Item {
    id: root

    property string modelState: "READY"
    property string engineTarget: "GROK_TUI"
    readonly property bool gptEngine: root.engineTarget === "GPT_TUI" || root.engineTarget === "FLOW_TUI"
    property string grokWalletJson: "{}"
    property string gptWalletJson: "{}"
    property string liveVisionStatusJson: '{"state":"off"}'
    readonly property var eyes: {
        try { return JSON.parse(root.liveVisionStatusJson) } catch (err) { return {state: "off"} }
    }
    property string bridgeState: "CONNECTED"
    property bool compactMode: true
    readonly property Item vaultContainer: vaultFrame.contentItem
    property string chatSessionsJson: "[]"
    property string activeChatSession: ""
    property string cryptoStatusJson: "{}"
    property var cryptoSnapshot: null
    signal modelDetailsRequested()
    signal chatSessionChosen(string sessionId, string engine)
    signal cryptoAccountChosen(string pubkey)

    readonly property var observation: root.wallet.observation || ({})
    readonly property string modelDetails: {
        var o=root.observation, now=Date.now()/1000
        function age(v){return typeof v==="number" ? Math.max(0,Math.floor(now-v))+" s" : "okänd"}
        return "Motorval: "+root.engineTarget+". Modell: ej observerad.\n"
            +"Källa: "+(o.source||"ej observerad")+". Kontoåtkomst: ej verifierad.\n"
            +"Kvotålder: "+age(o.quota_observed_at)+". Abonnemangets slutdatum: okänt.\n"
            +"Senaste framgång: "+age(o.last_success_at)+". Senaste försök: "+age(o.last_attempt_at)+".\n"
            +(o.state==="UNAVAILABLE" ? "Källfel: "+(o.error||"SOURCE_UNAVAILABLE")+(o.retained ? ". Äldre observation behållen." : ". Ingen lyckad observation.") : o.state==="EMPTY" ? "Lyckad läsning: tomt resultat." : o.state==="READY" ? "Lyckad lokal läsning." : "Ingen källobservation.")
            +"\nLokal statistik visar inte behörighet att använda en tjänst."
    }
    property real statusNow:Date.now()/1000
    Timer {interval:1000;repeat:true;running:root.visible;onTriggered:root.statusNow=Date.now()/1000}
    readonly property bool oldQuota: !!root.observation.quota_observed_at && root.statusNow-root.observation.quota_observed_at>300
    readonly property string bridgeDetails:
        "Skriv vad du vill göra i chatten.\n"
        + "Om uppgiften behöver ett godkännande frågar chatten en gång: "
        + "svara ja för att fortsätta eller nej för att avbryta.\n"
        + "Inga hashvärden, tokens eller specialkommandon behövs.\n"
        + "Login och 2FA görs synligt av dig när en tjänst frågar efter det.\n"
        + "Lösenord stannar utanför chat, loggar och filer. Backup, verifiering "
        + "och rollback hanteras inom den aktuella uppgiften."

    property color frameBorder: RuntimeTheme.GGTheme.edge
    property int frameRadius: 4

    readonly property var wallet: {
        var empty = {
            "context_label": "—",
            "session_total_label": "—",
            "turn_label": "—",
            "live_label": "—",
            "live_tokens": 0,
            "weekly_percent": null
        }
        try {
            var parsed = JSON.parse(
                root.gptEngine
                    ? (root.gptWalletJson || "{}")
                    : (root.grokWalletJson || "{}")
            )
            if (!parsed || typeof parsed !== "object")
                return empty
            parsed.context_label = parsed.context_label || "—"
            parsed.session_total_label = parsed.session_total_label || "—"
            parsed.turn_label = parsed.turn_label || "—"
            parsed.live_label = parsed.live_label || "—"
            if (parsed.live_tokens === undefined)
                parsed.live_tokens = 0
            if (parsed.weekly_percent === undefined || parsed.weekly_percent === "")
                parsed.weekly_percent = null
            return parsed
        } catch (err) {
            return empty
        }
    }

    readonly property var chatSessions: {
        try {
            var parsed = JSON.parse(root.chatSessionsJson || "[]")
            if (parsed && parsed.length !== undefined)
                return parsed
        } catch (err) {
        }
        return []
    }

    property bool activityCoverageOpen:false
    function toggleCoverageInfo(){
        var window=root.Window.window
        if(!window||!root.visible||!root.enabled)return
        if(activityCoveragePopup.visible){activityCoveragePopup.close();return}
        var at=chatFrame.mapToItem(window.contentItem,0,0)
        activityCoveragePopup.x=Math.max(0,Math.min(window.width-activityCoveragePopup.width,at.x-activityCoveragePopup.width-8))
        activityCoveragePopup.y=Math.max(0,Math.min(window.height-activityCoveragePopup.height,at.y))
        activityCoveragePopup.open()
    }
    onVisibleChanged:if(!visible)activityCoveragePopup.close()
    Popup {
        id:activityCoveragePopup
        objectName:"activityCoveragePopup"
        parent:root.Window.window?root.Window.window.contentItem:root
        popupType:Popup.Item
        modal:false;dim:false;focus:false;padding:0
        closePolicy:Popup.CloseOnEscape
        width:Math.min(360,Math.max(168,root.Window.window?root.Window.window.width-24:root.width))
        onOpened:root.activityCoverageOpen=true
        onClosed:root.activityCoverageOpen=false
        background:Item {}
        contentItem:GgFrame {
            leftLegend:"TÄCKNING";rightLegend:"SESSIONER";compact:true
            backgroundColor:RuntimeTheme.GGTheme.panel;borderColor:root.frameBorder;radius:root.frameRadius
            Column {
                width:parent.width;spacing:8
                GgButton {
                    objectName:"activityCoverageFilter";width:parent.width
                    text:"Motor: "+({ALL:"Alla",GPT:"GPT",GROK:"Grok",LOCAL:"Lokal",UNKNOWN:"Okänd"}[root.activityFilter]||"Alla")
                    Accessible.name:"Filtrera aktivitetsunderlag efter dokumenterad motor"
                    onClicked:{var filters=["ALL","GPT","GROK","LOCAL","UNKNOWN"];root.activityFilter=filters[(filters.indexOf(root.activityFilter)+1)%filters.length]}
                }
                GGText {
                    objectName:"activityCoverageCopy";width:parent.width
                    text:root.activityCoverageText();textFormat:Text.PlainText;wrapMode:Text.Wrap
                    color:RuntimeTheme.GGTheme.muted;font.pixelSize:11
                }
            }
        }
    }

    property string activityFilter:"ALL"
    function activityFamily(row) {
        var engine=String(row.engine||"UNKNOWN")
        return engine==="GPT_TUI"||engine==="FLOW_TUI" ? "GPT" : engine==="GROK_TUI"||engine==="GROK_WORKER" ? "GROK" : engine==="LOCAL_QWEN" ? "LOCAL" : "UNKNOWN"
    }
    function activityModeKnown(row) {
        var mode=String(row.mode||"UNKNOWN"),family=activityFamily(row)
        return (family==="GPT" && (mode==="GPT_TUI"||mode==="FLOW_TUI")) || (family==="GROK"&&(mode==="GROK_TUI"||mode==="GROK_WORKER")) || (family==="LOCAL"&&mode==="LOCAL_QWEN")
    }
    readonly property var filteredSessions: root.chatSessions.filter(function(row){return root.activityFilter==="ALL"||root.activityFamily(row)===root.activityFilter})
    readonly property var activityCoverage: {
        var all=root.chatSessions,chosen=root.filteredSessions
        function known(rows,mode){return rows.filter(function(row){return mode ? root.activityModeKnown(row) : root.activityFamily(row)!=="UNKNOWN"}).length}
        return {total:all.length,shown:chosen.length,known_engines:known(chosen,false),known_modes:known(chosen,true),all_engines:known(all,false),all_modes:known(all,true)}
    }
    function activityCoverageText() {
        var c=root.activityCoverage
        function share(n,total){return n+"/"+total+" ("+(total?Math.round(n*100/total)+" %":"—")+")"}
        return "Sparade sessioner: "+c.shown+" av "+c.total+".\nMotor känd: "+share(c.known_engines,c.shown)+". Läge känt: "+share(c.known_modes,c.shown)+".\nOfiltrerat: motor "+share(c.all_engines,c.total)+", läge "+share(c.all_modes,c.total)+".\nKälla: lokal sessionskatalog. Körningar, senaste aktivitet och saknade motorer/lägen är ej uppmätta."
    }

    readonly property real limitPercent: {
        var value = root.wallet.limit_percent
        if (value === undefined && root.engineTarget === "GROK_TUI")
            value = root.wallet.weekly_percent
        // Older backend payloads may carry the Codex percentage only as a
        // label. Grok's live_tokens is a token count, never a percentage.
        if (value === undefined && root.gptEngine
                && /^\d+(?:\.\d+)?%$/.test(String(root.wallet.live_label || "")))
            value = Number(String(root.wallet.live_label).slice(0, -1))
        return typeof value === "number" && isFinite(value) && value >= 0 && value <= 100 ? value : NaN
    }
    readonly property bool limitKnown: isFinite(root.limitPercent)

    readonly property var crypto: {
        var empty = {
            "legend": "",
            "signer": false,
            "accounts": [],
            "holdings": [],
            "wallet": {}
        }
        try {
            var parsed = root.cryptoSnapshot || JSON.parse(root.cryptoStatusJson || "{}")
            if (!parsed || typeof parsed !== "object" || Array.isArray(parsed))
                return empty
            return Object.assign({}, parsed, {
                holdings: Array.isArray(parsed.holdings) ? parsed.holdings : [],
                accounts: Array.isArray(parsed.accounts) ? parsed.accounts : [],
                wallet: parsed.wallet || ({})
            })
        } catch (err) {
            return empty
        }
    }

    implicitWidth: root.compactMode ? 168 : 220
    implicitHeight: 560

    Column {
        id: topStack
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        spacing: 10

        GgFrame { property string uiColorScope: "ui.widget.TelemetryRail.GgFrame.1";
            objectName: "modelUsageFrame"
            width: parent.width
            leftLegend: "MODEL"
            rightLegend: root.modelState
            busy: root.modelState === "BUSY"
            backgroundColor: RuntimeTheme.GGTheme.panel
            borderColor: root.frameBorder
            radius: root.frameRadius
            compact: true

            Column {
                width: parent.width
                spacing: 4

                GGText { colorKey: "ui.TelemetryRail.1";
                    width: parent.width
                    text: (
                        root.gptEngine ? "GPTUI" :
                        root.engineTarget === "GROK_TUI"
                            ? "GROK TUI"
                            : (
                                root.engineTarget === "GROK_WORKER"
                                    ? "GROK WORKER"
                                    : "LOCAL QWEN"
                            )
                    )
                        + " · "
                        + root.modelState
                    color: RuntimeTheme.GGTheme.text
                    wrapMode: Text.WordWrap
                    font.pixelSize: 12
                }

                Column {
                    width: parent.width
                    spacing: 2
                    visible: root.engineTarget === "GROK_TUI" || root.gptEngine
                    objectName: "grokWallet"

                    GGText { colorKey: "ui.TelemetryRail.2";
                        objectName: "liveEyesTelemetry"
                        width: parent.width
                        visible: root.eyes.state !== "off"
                        wrapMode: Text.WordWrap
                        textFormat: Text.PlainText
                        font.pixelSize: 11
                        color: EyesStatus.fresh(root.eyes) ? "#9ed5a4" : "#e4c06a"
                        text: EyesStatus.details(root.eyes)
                    }

                    GGText { colorKey: "ui.TelemetryRail.3";
                        width: parent.width
                        text: "WALLET"
                        color: RuntimeTheme.GGTheme.muted
                        font.family: "monospace"
                        font.pixelSize: 12
                    }
                    GGText { colorKey: "ui.TelemetryRail.4";
                        width: parent.width
                        text: "CTX  " + root.wallet.context_label
                        color: RuntimeTheme.GGTheme.text
                        font.family: "monospace"
                        font.pixelSize: 12
                    }
                    GGText { colorKey: "ui.TelemetryRail.5";
                        width: parent.width
                        text: "ALL  " + root.wallet.session_total_label
                        color: RuntimeTheme.GGTheme.text
                        font.family: "monospace"
                        font.pixelSize: 12
                    }
                    GGText { colorKey: "ui.TelemetryRail.6";
                        width: parent.width
                        text: "TURN " + root.wallet.turn_label
                        color: RuntimeTheme.GGTheme.text
                        font.family: "monospace"
                        font.pixelSize: 12
                    }
                    GGText { colorKey: "ui.TelemetryRail.7";
                        objectName: "modelLimitLabel"
                        width: parent.width
                        text: "LIMIT " + (root.limitKnown ? Math.round(root.limitPercent) + "%" : "—")
                        color: root.limitKnown && root.limitPercent > 0 ? RuntimeTheme.GGTheme.accent : RuntimeTheme.GGTheme.text
                        font.family: "monospace"
                        font.pixelSize: 12
                    }
                    Rectangle {
                        objectName: "modelLimitTrack"
                        width: parent.width
                        height: 6
                        color: RuntimeTheme.GGTheme.hover
                        radius: 1

                        Rectangle { GGColorTarget { colorKey: "ui.fill.TelemetryRail.1"; percentageCapable: true; fraction: root.limitKnown ? root.limitPercent / 100 : NaN }
                            objectName: "modelLimitFill"
                            height: parent.height
                            width: parent.width * (root.limitKnown ? root.limitPercent / 100 : 0)
                            color: RuntimeTheme.GGTheme.accent
                            radius: 1
                        }
                    }
                    GGText { colorKey: "ui.TelemetryRail.8";
                        objectName: "modelLimitReset"
                        width: parent.width
                        text: "RESET " + (root.wallet.limit_reset_label || root.wallet.live_reset_label || "—")
                        wrapMode: Text.WordWrap
                        color: RuntimeTheme.GGTheme.dim
                        font.family: "monospace"
                        font.pixelSize: 11
                    }
                }
            }
        }

        GgFrame { property string uiColorScope: "ui.widget.TelemetryRail.GgFrame.2";
            width: parent.width
            leftLegend: "BRIDGE"
            rightLegend: root.bridgeState
            busy: root.bridgeState === "BUSY"
            backgroundColor: RuntimeTheme.GGTheme.panel
            borderColor: root.frameBorder
            radius: root.frameRadius
            compact: true

            GGText { colorKey: "ui.TelemetryRail.10";
                width: parent.width
                text: "CHAT → MOTOR\n" + root.bridgeState + "\nÅTKOMST EJ VERIFIERAD"
                color: RuntimeTheme.GGTheme.text
                wrapMode: Text.WordWrap
                font.family: "monospace"
                font.pixelSize: 12
            }
        }
    }

    GgFrame { property string uiColorScope: "ui.widget.TelemetryRail.GgFrame.3";
        id: vaultFrame
        objectName: "telemetryDataVault"
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: topStack.bottom
        anchors.topMargin: 10
        height: Math.max(
            64,
            Math.round(
                (root.height - topStack.height - 20) * 2 / 5
            )
        )
        leftLegend: "DATAVALV"
        backgroundColor: RuntimeTheme.GGTheme.panel
        borderColor: root.frameBorder
        radius: root.frameRadius
        compact: true

    }

    GgFrame { property string uiColorScope: "ui.widget.TelemetryRail.GgFrame.5";
        id: chatFrame
        objectName: "telemetryChatList"
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: vaultFrame.bottom
        anchors.topMargin: 10
        height: Math.max(
            56,
            Math.round(
                (root.height - vaultFrame.y - vaultFrame.height - 10) / 2
            )
        )
        leftLegend: "CHATS"
        rightLegend: "MEMORY"
        topRightReserved:18
        topGaps: [{start:coverageInfoToggle.x,end:coverageInfoToggle.x+coverageInfoToggle.width}]
        GGText {
            id:coverageInfoToggle
            parent:chatFrame
            objectName:"activityCoverageInfoToggle"
            x:parent.width-20;y:-8;width:16;height:16
            text:"i";textFormat:Text.PlainText
            color:RuntimeTheme.GGTheme.muted;font.family:"monospace";font.pixelSize:12
            horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
            activeFocusOnTab:visible&&enabled
            Accessible.role:Accessible.Button
            Accessible.name:"Visa aktivitetsunderlag"
            Accessible.checkable:true
            Accessible.checked:root.activityCoverageOpen
            Accessible.onPressAction:root.toggleCoverageInfo()
            Accessible.onToggleAction:root.toggleCoverageInfo()
            Keys.onPressed:function(event){
                if(!event.isAutoRepeat&&(event.key===Qt.Key_Return||event.key===Qt.Key_Enter||event.key===Qt.Key_Space)){
                    root.toggleCoverageInfo();event.accepted=true
                }
            }
            Rectangle {anchors.fill:parent;color:"transparent";border.width:parent.activeFocus?1:0;border.color:RuntimeTheme.GGTheme.dim;radius:2}
            MouseArea {anchors.fill:parent;acceptedButtons:Qt.LeftButton;cursorShape:Qt.PointingHandCursor;onClicked:root.toggleCoverageInfo()}
        }
        backgroundColor: RuntimeTheme.GGTheme.panel
        borderColor: root.frameBorder
        radius: root.frameRadius
        compact: true

        Flickable {
            id: chatFlick
            objectName:"telemetrySessionViewport"
            width: parent.width
            height: Math.max(48, chatFrame.height - 28)
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            flickableDirection: Flickable.VerticalFlick
            contentWidth: width
            contentHeight: chatColumn.height
            interactive: contentHeight > height

            Column {
                id: chatColumn
                width: chatFlick.width
                spacing: 6

                GGText { colorKey: "ui.TelemetryRail.12";
                    width: chatColumn.width
                    visible: root.chatSessions.length === 0
                    text: "NO DESKTOP CHATS"
                    color: RuntimeTheme.GGTheme.muted
                    font.family: "monospace"
                    font.pixelSize: 12
                }

                Repeater {
                    model: root.chatSessions

                    delegate: Rectangle {
                        required property var modelData
                        objectName:"telemetrySessionRow"
                        width: chatColumn.width
                        height: 18
                        color: chatMouse.containsMouse ? "#242424" : "transparent"

                        GGText { colorKey: "ui.TelemetryRail.13";
                            anchors.fill: parent
                            text: String(modelData.label || "")
                            color: String(modelData.session_id) === root.activeChatSession
                                ? RuntimeTheme.GGTheme.text
                                : RuntimeTheme.GGTheme.dim
                            font.family: "monospace"
                            font.pixelSize: 12
                            font.bold: String(modelData.session_id) === root.activeChatSession
                            verticalAlignment: Text.AlignVCenter
                            wrapMode: Text.NoWrap
                            elide: Text.ElideRight
                        }

                        MouseArea {
                            id: chatMouse
                            objectName:"telemetrySessionHit"
                            enabled:root.activityFamily(modelData)!=="UNKNOWN"
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.chatSessionChosen(
                                String(modelData.session_id),
                                String(modelData.engine || "UNKNOWN")
                            )
                        }
                    }
                }
            }

            ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.TelemetryRail.GgScrollBar.6";}
        }
    }

    GgFrame { property string uiColorScope: "ui.widget.TelemetryRail.GgFrame.7";
        id: cryptoFrame
        objectName: "telemetryCryptoWallet"
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: chatFrame.bottom
        anchors.topMargin: 10
        anchors.bottom: parent.bottom
        leftLegend: "CRYPTO"
        rightLegend: String(root.crypto.legend || "—")
        backgroundColor: RuntimeTheme.GGTheme.panel
        borderColor: root.frameBorder
        radius: root.frameRadius
        compact: true

        Flickable {
            id: cryptoFlick
            width: parent.width
            height: Math.max(48, cryptoFrame.height - 28)
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            flickableDirection: Flickable.VerticalFlick
            contentWidth: width
            contentHeight: cryptoColumn.height
            interactive: contentHeight > height

            Column {
                id: cryptoColumn
                width: cryptoFlick.width
                spacing: 8
                readonly property var wallet: root.crypto.wallet || ({})
                readonly property bool connected: String(wallet.pubkey || "").length > 12
                readonly property bool observe: ["MAINNET", "OBSERVE"].indexOf(String(root.crypto.legend || "")) >= 0
                    || String(wallet.network || "").toLowerCase() === "mainnet"

                GGText { colorKey: "ui.TelemetryRail.14";
                    width: parent.width
                    text: cryptoColumn.observe ? "MAINNET · READ ONLY"
                        : ["LOCALNET", "TESTNET"].indexOf(String(root.crypto.legend || "")) >= 0 ? "PAPER / LAB"
                        : "NÄTVERK OKÄNT"
                    color: RuntimeTheme.GGTheme.bright
                    font.family: "monospace"; font.pixelSize: 10
                    elide: Text.ElideRight
                }
                Rectangle {
                    width: parent.width; height: railBalance.height + 18
                    color: RuntimeTheme.GGTheme.panel; radius: 3; border.color: RuntimeTheme.GGTheme.edge
                    Column {
                        id: railBalance
                        x: 8; y: 9; width: parent.width - 16; spacing: 4
                        GGText { colorKey: "ui.TelemetryRail.15";
                            width: parent.width
                            text: cryptoColumn.connected
                                ? String(cryptoColumn.wallet.pubkey).slice(0, 4) + "…" + String(cryptoColumn.wallet.pubkey).slice(-4)
                                : "INGET KONTO"
                            color: cryptoColumn.connected ? RuntimeTheme.GGTheme.bright : RuntimeTheme.GGTheme.muted
                            font.family: "monospace"; font.pixelSize: 11; font.bold: true
                            elide: Text.ElideMiddle; textFormat: Text.PlainText
                        }
                        GGText { colorKey: "ui.TelemetryRail.16";
                            objectName: "cryptoRailBalance"
                            width: parent.width; visible: cryptoColumn.connected
                            text: String(cryptoColumn.wallet.balance_sol === undefined || cryptoColumn.wallet.balance_sol === null
                                ? "—" : cryptoColumn.wallet.balance_sol) + " SOL"
                            color: RuntimeTheme.GGTheme.text
                            font.family: "monospace"; font.pixelSize: 11
                            elide: Text.ElideRight; textFormat: Text.PlainText
                        }
                    }
                }

                Repeater {
                    model: root.crypto.accounts || []
                    delegate: CryptoButton { property string uiColorScope: "ui.control.TelemetryRail.1";
                        id: accountButton
                        required property var modelData
                        width: cryptoColumn.width; height: 26
                        enabled: String((root.crypto.ui_operation || {}).state || "") !== "running"
                        hoverEnabled: true; activeFocusOnTab: true
                        Accessible.name: "Välj kryptokonto " + String(modelData.short || "")
                        tip: String(modelData.pubkey || "")
                        text: (modelData.active ? "● " : "  ") + String(modelData.short || "Konto")
                        color: modelData.active ? RuntimeTheme.GGTheme.bright : RuntimeTheme.GGTheme.muted
                        checked: Boolean(modelData.active)
                        font.family: "monospace"; font.pixelSize: 10
                        font.bold: Boolean(modelData.active)
                        horizontalAlignment: Text.AlignLeft
                        onClicked: {
                            var key = String(modelData.pubkey || "")
                            if (key && !modelData.active) root.cryptoAccountChosen(key)
                        }
                    }
                }

                GGText { colorKey: "ui.TelemetryRail.17";
                    width: parent.width
                    text: String((root.crypto.lab && root.crypto.lab.label) || "LAB · OKÄND")
                    color: (root.crypto.lab && root.crypto.lab.healthy) ? RuntimeTheme.GGTheme.positive : RuntimeTheme.GGTheme.muted
                    font.family: "monospace"; font.pixelSize: 10
                    elide: Text.ElideRight; textFormat: Text.PlainText
                }
                GGText { colorKey: "ui.TelemetryRail.18";
                    objectName: "cryptoRailPumpState"
                    width: parent.width
                    readonly property var pump: root.crypto.pump || ({})
                    visible: String(pump.mint || "").length > 0
                    text: "PUMP · " + String(pump.state || "idle").toUpperCase()
                        + (pump.stale === true ? " · STALE" : "") + "\nMAINNET · READ ONLY"
                    color: pump.error ? RuntimeTheme.GGTheme.negative : RuntimeTheme.GGTheme.text
                    font.family: "monospace"; font.pixelSize: 10
                    wrapMode: Text.WrapAnywhere; textFormat: Text.PlainText
                }
                GGText { colorKey: "ui.TelemetryRail.19";
                    objectName: "cryptoRailRpcStatus"
                    width: parent.width
                    visible: cryptoColumn.connected && (cryptoColumn.wallet.rpc_loading === true
                        || cryptoColumn.wallet.rpc_stale === true || String(cryptoColumn.wallet.rpc_error || "").length > 0)
                    text: cryptoColumn.wallet.rpc_loading ? "HÄMTAR SALDO…"
                        : cryptoColumn.wallet.rpc_error ? "HÄMTNING MISSLYCKADES" : "SENAST HÄMTADE SALDO"
                    color: RuntimeTheme.GGTheme.accent
                    font.family: "monospace"; font.pixelSize: 10; wrapMode: Text.WordWrap
                }
                Rectangle { width: parent.width; height: 1; color: RuntimeTheme.GGTheme.edge }
                GGText { colorKey: "ui.TelemetryRail.20";
                    width: parent.width
                    text: "TILLGÅNGAR · " + root.crypto.holdings.length
                    color: RuntimeTheme.GGTheme.muted
                    font.family: "monospace"; font.pixelSize: 10
                }
                GGText { colorKey: "ui.TelemetryRail.21";
                    width: parent.width; visible: root.crypto.holdings.length === 0
                    text: !cryptoColumn.connected ? "Anslut en plånbok"
                        : root.crypto.refreshing || cryptoColumn.wallet.rpc_loading ? "Hämtar tillgångar…"
                        : cryptoColumn.wallet.rpc_error ? "Tillgångar ej tillgängliga" : "Inga tillgångar"
                    color: RuntimeTheme.GGTheme.muted
                    font.family: "monospace"; font.pixelSize: 11; wrapMode: Text.WordWrap
                }
                Repeater {
                    model: root.crypto.holdings
                    delegate: Item {
                        required property var modelData
                        width: cryptoColumn.width; height: 34
                        GGText { colorKey: "ui.TelemetryRail.22";
                            width: parent.width
                            text: String(modelData.symbol || "TOKEN")
                            color: RuntimeTheme.GGTheme.text
                            font.family: "monospace"; font.pixelSize: 10; font.bold: true
                            elide: Text.ElideRight; textFormat: Text.PlainText
                        }
                        GGText { colorKey: "ui.TelemetryRail.23";
                            y: 16; width: parent.width
                            text: String(modelData.display === undefined || modelData.display === null ? "—" : modelData.display)
                            color: RuntimeTheme.GGTheme.bright
                            font.family: "monospace"; font.pixelSize: 11
                            elide: Text.ElideRight; textFormat: Text.PlainText
                        }
                    }
                }
            }
            ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.TelemetryRail.GgScrollBar.9";}
        }
    }
}
