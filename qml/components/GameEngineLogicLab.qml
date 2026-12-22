pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import "." as RuntimeTheme

Rectangle {
    id: root
    objectName: "gameEngineLogicLab"
    property var surfaceHost: null
    property bool paneLive: true
    property bool workspaceNavigation: false
    property string experiment: "cloud"
    property bool panelsOpen: false
    readonly property bool gameOpen: !!cloudLoader.item && cloudLoader.item.gameOpen
    signal surfaceReleased()
    signal backRequested()
    Component.onDestruction: root.surfaceReleased()
    property var state: ({status: "IDLE"})
    readonly property string stateExperiment: String(state.experiment || (result.schema === "gg.game-engine.relations-lab.v1"
        ? "relations" : result.schema === "gg.game-engine.logic-lab.v1" ? "addition" : experiment))
    readonly property string runStatus: String(state.status || "IDLE") === "RUNNING" ? "RUNNING"
        : stateExperiment === experiment ? String(state.status || "IDLE") : "IDLE"
    readonly property bool running: String(state.status || "IDLE") === "RUNNING"
    readonly property var result: state.result || ({})
    readonly property bool hasResults: experiment === "addition" && !!result.results
    readonly property bool hasRelations: experiment === "relations" && !!result.cases
    readonly property bool bridgeReady: experiment !== "cloud" && !!surfaceHost
        && typeof surfaceHost.gameEngineLogicLabStart === "function"
        && typeof surfaceHost.gameEngineLogicLabStatus === "function"
        && (experiment !== "relations" || typeof surfaceHost.gameEngineRelationsLabStart === "function")
    color: RuntimeTheme.GGTheme.panel
    border.width: 0
    radius: 0

    function accept(raw) {
        try {
            var value = typeof raw === "string" ? JSON.parse(raw) : raw
            if (!value || typeof value !== "object" || !value.status)
                throw new Error("Ogiltigt svar från logiklabbet")
            state = value
        } catch (error) {
            state = {status: "ERROR", error: String(error.message || error)}
        }
    }
    function refresh() {
        if (!paneLive || !visible || experiment === "cloud") return
        if (!bridgeReady) {
            state = {status: "UNAVAILABLE", error: "Logiklabbet kräver en omstart av programmet."}
            return
        }
        try { accept(surfaceHost.gameEngineLogicLabStatus()) }
        catch (error) { state = {status: "ERROR", error: String(error.message || error)} }
    }
    function start() {
        if (experiment === "cloud" || !bridgeReady || running || !paneLive) return
        try { accept(experiment === "relations" ? surfaceHost.gameEngineRelationsLabStart()
            : surfaceHost.gameEngineLogicLabStart()) }
        catch (error) { state = {status: "ERROR", error: String(error.message || error)} }
    }
    function milliseconds(stats) {
        if (!stats || typeof stats.median !== "number" || !isFinite(stats.median))
            return "Ej tillgänglig"
        return stats.median.toFixed(3) + " ms  (" + Number(stats.min).toFixed(3)
            + "–" + Number(stats.max).toFixed(3) + ")"
    }
    function rowFor(key) { return hasResults ? result.results[key] || ({}) : ({}) }
    function bytes(value) {
        if (typeof value !== "number") return "Ej tillgängligt"
        if (value >= 1048576) return (value / 1048576).toFixed(2) + " MiB"
        if (value >= 1024) return (value / 1024).toFixed(1) + " KiB"
        return value + " B"
    }
    function caseTitle(row) {
        if (row.noise_fraction === 0) return "ÅTERKOMMANDE MÖNSTER"
        if (row.noise_fraction === 1) return "OBEROENDE SLUMPDATA"
        return (row.noise_fraction * 100).toLocaleString(Qt.locale("sv_SE"), "f", 1) + " % AVVIKELSER"
    }
    function oneTime(value) { return typeof value === "number" ? value.toFixed(3) + " ms" : "Ej tillgänglig" }
    function gpuTime(key) {
        var row = rowFor(key)
        return milliseconds(row.gpuMs) + (row.gpuMs && row.gpuTimingResolved === false
            ? " · för grov för jämförelse" : "")
    }
    function statusText() {
        if (running) return "Kör provet…"
        if (runStatus === "PASS") return "Klart · resultaten har kontrollerats exakt"
        if (runStatus === "PARTIAL") return "Delvis klart · se begränsningarna i resultatet"
        if (runStatus === "ERROR") return "Provet kunde inte slutföras"
        if (runStatus === "UNAVAILABLE") return "GPU-provet är inte tillgängligt"
        if (runStatus === "SOFTWARE_ONLY") return "Endast programvaruadapter · ingen GPU-mätning"
        return "Redo · välj och starta ett avgränsat prov"
    }
    Component.onCompleted: refresh()
    onPaneLiveChanged: if (paneLive) refresh()
    onVisibleChanged: if (visible) refresh()
    onBridgeReadyChanged: if (bridgeReady) refresh()

    Timer {
        objectName: "gameEngineLogicLabPoll"
        interval: 500
        repeat: true
        running: root.paneLive && root.visible && root.experiment !== "cloud" && root.running
        onTriggered: root.refresh()
    }

    Flow {
        id: labHeader
        objectName: "gameEngineLabNavigation"
        z: 2
        readonly property bool compact: root.width < 630
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: root.experiment === "cloud" ? 7 : 0
        spacing: 4

        GgButton {
            objectName: "gameEngineLabBack"
            textOnly: root.experiment === "cloud"
            property string uiColorScope: "ui.control.GameEngineLogicLab.back"
            text: "‹ VAL"
            visible: root.workspaceNavigation
            width: labHeader.compact ? 48 : 66
            implicitHeight: 28
            onClicked: root.backRequested()
        }
        Repeater {
                model: [{key: "cloud", label: "3D RELATIONSMOLN"},
                    {key: "relations", label: "RELATIONSLAGER"},
                    {key: "addition", label: "ADDITIONSKRETSAR"}]
                delegate: GgButton {
                    required property var modelData
                    textOnly: root.experiment === "cloud"
                    property string uiColorScope: "ui.control.GameEngineLogicLab.experiment"
                    text: !labHeader.compact ? modelData.label
                          : modelData.key === "cloud" ? "3D" : modelData.key === "relations" ? "LAGER" : "ADDITION"
                    Accessible.name: modelData.label
                    implicitHeight: 28
                    checked: root.experiment === modelData.key
                    enabled: !root.running
                    onClicked: root.experiment = modelData.key
                }
        }
        GgButton {
            objectName: "gameEngineFloatModel"
            textOnly: true
            visible: root.experiment === "cloud"
            enabled: !!cloudLoader.item && cloudLoader.item.ready && !cloudLoader.item.failed
            text: cloudLoader.item && cloudLoader.item.modelFloating ? (labHeader.compact ? "VISA" : "VISA MODELLFÖNSTRET")
                  : (labHeader.compact ? "↗ UT" : "↗ POPPA UT MODELLEN")
            Accessible.name: "Poppa ut eller visa modellen"
            onClicked: cloudLoader.item.floatModel()
        }
    }

    Loader {
        id: cloudLoader
        objectName: "gameEngineCloudLoader"
        anchors.top: parent.top
        anchors.topMargin: 0
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: 0
        anchors.rightMargin: 0
        anchors.bottomMargin: 0
        active: root.experiment === "cloud" || root.panelsOpen
        visible: root.experiment === "cloud"
        asynchronous: true
        source: active ? Qt.resolvedUrl("GameEngineCloudLab.qml") : ""
        onLoaded: {
            item.navigationHeight = Qt.binding(function() { return labHeader.y + labHeader.height })
            item.paneLive = Qt.binding(function() { return root.paneLive && root.visible && root.experiment === "cloud" })
            item.surfaceHost = Qt.binding(function() { return root.surfaceHost })
        }
    }
    Connections {
        target: cloudLoader.item
        function onPanelsOpenChanged() {
            // Allow the panel's dismiss handler to finish before unload.
            if (cloudLoader.item.panelsOpen) root.panelsOpen = true
            else Qt.callLater(root.syncPanels)
        }
    }
    function syncPanels() { panelsOpen = !!cloudLoader.item && cloudLoader.item.panelsOpen }

    GGText {
        objectName: "gameEngineCloudLoaderNotice"
        colorKey: "ui.GameEngineLogicLab.cloudLoading"
        anchors.centerIn: cloudLoader
        width: Math.max(0, cloudLoader.width - 32)
        visible: root.experiment === "cloud" && !cloudLoader.item
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        text: cloudLoader.status === Loader.Error
            ? "3D-vyn kunde inte öppnas. Du kan välja ett annat prov ovan."
            : "Öppnar 3D-relationsmolnet…"
        color: cloudLoader.status === Loader.Error ? RuntimeTheme.GGTheme.warning : RuntimeTheme.GGTheme.text
        font.pixelSize: 13
    }

    ScrollView {
        id: scroll
        objectName: "gameEngineBenchmarkScroll"
        anchors.top: labHeader.bottom
        anchors.topMargin: 12
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: 16
        anchors.rightMargin: 16
        anchors.bottomMargin: 16
        visible: root.experiment !== "cloud"
        clip: true
        contentWidth: availableWidth
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

        Column {
            width: scroll.availableWidth
            spacing: 12

            GGText {
                colorKey: "ui.GameEngineLogicLab.description"
                width: parent.width
                text: root.experiment === "relations"
                    ? "Två voxel-lager byggs av delade mönster i flera nivåer. Vi kombinerar lagren, "
                      + "läser värden och ändrar enskilda positioner. Samma svar jämförs med bitpackad lagring, "
                      + "både med återkommande mönster och oberoende brus."
                    : "Samma 32-bitars addition, tre sätt att beräkna den på din GPU: "
                    + "en kedja av logiska grindar, relationer som förmedlar carry i ett prefixnät och vanlig heltalsaddition. "
                    + "Välj Kör GPU-prov för att starta en mätning."
                color: RuntimeTheme.GGTheme.text
                font.pixelSize: 13
                wrapMode: Text.Wrap
            }
            GgButton {
                objectName: "gameEngineLogicLabStart"
                property string uiColorScope: "ui.control.GameEngineLogicLab.start"
                text: root.running ? "KÖR…" : root.experiment === "relations" ? "KÖR RELATIONSPROV" : "KÖR GPU-PROV"
                width: Math.min(parent.width, 200)
                enabled: root.bridgeReady && !root.running && root.paneLive
                onClicked: root.start()
            }
            GGText {
                colorKey: "ui.GameEngineLogicLab.relationsScope"
                width: parent.width
                visible: root.hasRelations
                text: String(root.result.side || 0) + "³ positioner per lager · AND/XOR och lokala ändringar"
                    + "\nCPU: delad struktur i Python och bitpackade NumPy-arrayer. Minnet inkluderar strukturens index och cacher."
                color: RuntimeTheme.GGTheme.dim
                font.pixelSize: 12
                wrapMode: Text.Wrap
            }
            Repeater {
                model: root.hasRelations ? root.result.cases : []
                delegate: Rectangle {
                    id: relationCard
                    required property var modelData
                    width: parent.width
                    height: relationContent.height + 24
                    color: RuntimeTheme.GGTheme.raised
                    border.color: RuntimeTheme.GGTheme.edge
                    radius: 2
                    Column {
                        id: relationContent
                        x: 12; y: 12
                        width: parent.width - 24
                        spacing: 6
                        GGText {
                            colorKey: "ui.GameEngineLogicLab.caseTitle"
                            width: parent.width
                            text: root.caseTitle(relationCard.modelData)
                            color: RuntimeTheme.GGTheme.bright
                            font.family: "monospace"
                            font.bold: true
                            font.pixelSize: 12
                            wrapMode: Text.Wrap
                        }
                        GGText {
                            colorKey: "ui.GameEngineLogicLab.caseResult"
                            width: parent.width
                            text: relationCard.modelData.status !== "PASS"
                                ? String(relationCard.modelData.error || relationCard.modelData.status)
                                : "Delad struktur: " + root.bytes((relationCard.modelData.storage || {}).retained_bytes)
                                  + "\nBitpackad jämförelse: " + root.bytes(relationCard.modelData.bitpacked_retained_bytes)
                                  + "\nUnika noder: " + String((relationCard.modelData.storage || {}).nodes || 0)
                                  + "\nSkapa strukturen: " + root.oneTime(relationCard.modelData.construction_ms)
                                  + "\nAND + XOR, första beräkningen: "
                                  + root.oneTime((relationCard.modelData.cold_boolean_ms || {}).dag)
                                  + " / bitpackat " + root.oneTime((relationCard.modelData.cold_boolean_ms || {}).bitpacked)
                                  + "\nKontroll: " + String(relationCard.modelData.mismatches) + " avvikelser · "
                                  + String(relationCard.modelData.edits) + " lokala ändringar, originalet bevarat"
                            color: RuntimeTheme.GGTheme.text
                            font.pixelSize: 12
                            wrapMode: Text.Wrap
                        }
                    }
                }
            }
            GGText {
                colorKey: "ui.GameEngineLogicLab.queryResult"
                width: parent.width
                visible: root.hasRelations
                text: {
                    var gpu = root.result.gpu_queries || ({})
                    if (!gpu.results) return "GPU-uppslagning: " + String(gpu.error || gpu.status || "Ej körd")
                    var a = gpu.results.dag, b = gpu.results.bitpacked, c = gpu.results.procedural || ({})
                    return "GPU-UPPSLAGNING · " + String((gpu.adapter || {}).vendor || "okänd")
                        + "\nSamma " + String(gpu.count) + " koordinater · " + String(gpu.rounds) + " körningar per mätning"
                        + "\nDelade lager, GPU: " + root.milliseconds(a.gpuMs)
                        + "\nBitpackat, GPU: " + root.milliseconds(b.gpuMs)
                        + "\nDirekt från mönstrets regler, GPU: " + root.milliseconds(c.gpuMs)
                        + "\nDelade lager, totalt: " + root.milliseconds(a.wallMs)
                        + "\nBitpackat, totalt: " + root.milliseconds(b.wallMs)
                        + "\nDirekta regler, totalt: " + root.milliseconds(c.wallMs)
                        + ((!a.gpuTimingResolved || !b.gpuTimingResolved || !c.gpuTimingResolved) ? "\nGPU-tiderna är för grova för en hastighetskvot." : "")
                }
                color: RuntimeTheme.GGTheme.text
                font.pixelSize: 12
                wrapMode: Text.Wrap
            }
            GGText {
                colorKey: "ui.GameEngineLogicLab.status"
                objectName: "gameEngineLogicLabStatus"
                width: parent.width
                text: root.statusText()
                color: root.runStatus === "PASS" ? RuntimeTheme.GGTheme.positive
                    : root.runStatus === "ERROR" ? RuntimeTheme.GGTheme.negative
                    : RuntimeTheme.GGTheme.text
                font.pixelSize: 13
                wrapMode: Text.Wrap
            }
            GGText {
                colorKey: "ui.GameEngineLogicLab.error"
                width: parent.width
                visible: !!root.state.error && root.runStatus !== "IDLE"
                text: String(root.state.error || "")
                color: RuntimeTheme.GGTheme.warning
                font.pixelSize: 12
                wrapMode: Text.Wrap
            }
            GGText {
                colorKey: "ui.GameEngineLogicLab.scope"
                width: parent.width
                visible: root.hasResults
                text: "GPU: " + String((root.result.adapter || {}).vendor || "okänd")
                    + " " + String((root.result.adapter || {}).architecture || "")
                    + "\n" + String(root.result.count || 0) + " additionspar · "
                    + String(root.result.rounds || 0) + " steg · "
                    + String(root.result.trials || 0) + " mätningar per variant"
                    + "\nKompilering: " + (typeof root.result.compileMs === "number"
                        ? root.result.compileMs.toFixed(1) + " ms" : "ej tillgänglig")
                color: RuntimeTheme.GGTheme.dim
                font.pixelSize: 12
                wrapMode: Text.Wrap
            }
            Repeater {
                model: root.hasResults ? [
                    {key: "ripple", title: "GRINDKEDJA", detail: "Carry förs vidare bit för bit."},
                    {key: "prefix", title: "RELATIONSPREFIX", detail: "Carry-relationer kombineras över 1, 2, 4, 8 och 16 bitar."},
                    {key: "native", title: "VANLIG GPU-ADDITION", detail: "Direkt heltalsaddition som jämförelse."},
                    {key: "copy", title: "KOPIERING", detail: "Kontroll för minnestrafik och körningskostnad."}
                ] : []
                delegate: Rectangle {
                    id: card
                    required property var modelData
                    width: parent.width
                    height: cardContents.height + 24
                    color: RuntimeTheme.GGTheme.raised
                    border.color: RuntimeTheme.GGTheme.edge
                    radius: 2
                    Column {
                        id: cardContents
                        x: 12
                        y: 12
                        width: parent.width - 24
                        spacing: 5
                        GGText {
                            colorKey: "ui.GameEngineLogicLab.variant"
                            width: parent.width
                            text: card.modelData.title
                            color: RuntimeTheme.GGTheme.bright
                            font.family: "monospace"
                            font.pixelSize: 12
                            font.bold: true
                            wrapMode: Text.Wrap
                        }
                        GGText {
                            colorKey: "ui.GameEngineLogicLab.variantDescription"
                            width: parent.width
                            text: card.modelData.detail
                            color: RuntimeTheme.GGTheme.text
                            font.pixelSize: 12
                            wrapMode: Text.Wrap
                        }
                        GGText {
                            colorKey: "ui.GameEngineLogicLab.timing"
                            width: parent.width
                            text: "Totaltid: " + root.milliseconds(root.rowFor(card.modelData.key).wallMs)
                                + "\nGPU-tid: " + root.gpuTime(card.modelData.key)
                            color: RuntimeTheme.GGTheme.text
                            font.family: "monospace"
                            font.pixelSize: 12
                            wrapMode: Text.Wrap
                        }
                    }
                }
            }
            GGText {
                colorKey: "ui.GameEngineLogicLab.measurement"
                width: parent.width
                text: root.experiment === "relations"
                    ? "Minnet jämför två indata, AND, XOR och en ändrad version. Delad strukturs Python-minne "
                      + "inkluderar index och cacher, men är inte processens högsta RAM-användning. "
                      + "Första CPU-beräkningen är ett enskilt prov; GPU-tider visas som median (min–max). "
                      + "GPU-provet gör enbart koordinatuppslagning i det regelbundna XOR-lagret. "
                      + "GPU-tid mäter beräkningen; totaltid lägger till synkronisering och återläsning. Uppladdning och kompilering sker före mätningen."
                    : "Tiderna visas som median (min–max). Totaltiden omfattar uppladdning, "
                    + "körning och återläsning. GPU-tiden mäter beräkningspasset när tidsstämplar stöds. "
                    + "Kompilering mäts separat. Resultatet kontrolleras exakt modulo 2³²."
                color: RuntimeTheme.GGTheme.dim
                font.pixelSize: 12
                wrapMode: Text.Wrap
            }
            GGText {
                colorKey: "ui.GameEngineLogicLab.limits"
                width: parent.width
                text: root.experiment === "relations"
                    ? "Delning kan spara lagring och arbete när strukturer återkommer. Oberoende information kräver mer lagring. "
                      + "Detta prov visar ingen generell AI-acceleration och mäter ingen energiförbrukning."
                    : "Det här provet jämför virtuella additionskretsar. GPU-kompilatorn kan förenkla grindarna. "
                    + "Ingen energiförbrukning har mätts; resultatet visar inte prestanda för andra arbetsuppgifter."
                color: RuntimeTheme.GGTheme.dim
                font.pixelSize: 12
                wrapMode: Text.Wrap
            }
        }
    }
}
