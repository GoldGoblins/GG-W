pragma ComponentBehavior: Bound


import "components/GGPalette.js" as BasePalette
import "components" as RuntimeTheme
import QtQuick
import QtQuick.Controls
import QtQuick.Window
import "components"
import "components/LiveEyesStatus.js" as EyesStatus

ApplicationWindow {
    id: root

    property string workbenchVersion: "1.1"
    readonly property int loadedPatchNumber:
        typeof loadedAppPatchNumber === "number" && loadedAppPatchNumber > 0
        && Math.floor(loadedAppPatchNumber) === loadedAppPatchNumber ? loadedAppPatchNumber : 0
    readonly property string loadedPatchLabel:
        root.loadedPatchNumber > 0 ? String(root.loadedPatchNumber).padStart(3, "0") : "?"
    readonly property string loadedPatchSummary:
        typeof loadedAppPatchSummary === "string" ? loadedAppPatchSummary
        : "Patchinformation saknas. Starta om programmet."
    property string dataMode: "LOCAL_UI_ONLY"
    property string interactionModel: "GG_INTENT_NATIVE_DESKTOP"
    property string visualChangePolicy: "PROPOSE_PREVIEW_DISCUSS_APPROVE_APPLY"
    property string operatorTerminalPolicy: "FORBIDDEN"
    property string reasoningEvidencePolicy: "REQUIRED"
    property string liveAidDraftBlocking: "NO"
    property string shadowVerificationMode: "NOT_CONNECTED"

    property string narrowPane: "CHAT"
    property bool bridgeBusy: false
    property bool followChatTail: true
    property string activeTaskId: ""
    property string engineTarget: "GROK_TUI"

    property string permissionStatusJson: "{}"
    Connections {
        target: root.workspace
        ignoreUnknownSignals: true
        function onCurrentContextReferenceChanged() { root.refreshSettingsPermissionStatus() }
        function onCurrentObjectIdChanged() { root.refreshSettingsPermissionStatus() }
    }
    function settingsPermissionVisible() {
        return root.settingsOpen || (root.workspace && root.workspace.settingsOpen)
    }
    function pullSettingsPermissionStatus() {
        root.permissionStatusJson = "{}"
        if (root.settingsPermissionVisible() && root.surfaceHost && root.surfaceHost.settingsPermissionStatus)
            root.permissionStatusJson = root.surfaceHost.settingsPermissionStatus(root.engineTarget)
    }
    function refreshSettingsPermissionStatus() {
        root.permissionStatusJson = "{}"
        if (root.settingsPermissionVisible() && root.surfaceHost && root.surfaceHost.requestSettingsPermissionStatus) {
            try { root.surfaceHost.requestSettingsPermissionStatus(root.engineTarget); root.pullSettingsPermissionStatus() }
            catch (err) { root.permissionStatusJson = "{}" }
        } else if (root.surfaceHost && root.surfaceHost.cancelSettingsPermissionStatus) {
            root.surfaceHost.cancelSettingsPermissionStatus()
        }
    }
    onSettingsOpenChanged: root.refreshSettingsPermissionStatus()
    onActiveTaskIdChanged: root.refreshSettingsPermissionStatus()

    property string lastSelectedObjectId: ""
    property real alphaChatWidthRatio: 0.31
    property int alphaTelemetryWidth: 168
    property int alphaUtilityHeight: 112
    property bool alphaShowDemoFixtures: false
    property bool showProductSourceTabs: false
    property var surfaceHost: null
    property var paletteRoles: ({})
    onPaletteRolesChanged: RuntimeTheme.GGTheme.setOverrides(root.paletteRoles)
    property var uiColorHost: null
    onUiColorHostChanged: {
        RuntimeTheme.GGColorContext.backend = root.uiColorHost
        RuntimeTheme.GGColorContext.hostOverlay = Overlay.overlay
    }
    Binding {
        target: RuntimeTheme.GGColorContext
        property: "applicationVisible"
        value: root.visible && root.visibility !== Window.Minimized
    }
    property var liveAidBackend: null
    readonly property var workspace: workspaceLoader.item
    property string grokWalletJson: "{}"
    property string gptWalletJson: "{}"
    readonly property string liveVisionStatusJson: root.surfaceHost && root.surfaceHost.liveVisionStatus !== undefined
                                                 ? root.surfaceHost.liveVisionStatus : '{"state":"off"}'
    readonly property var liveEyes: {
        try { return JSON.parse(root.liveVisionStatusJson) } catch (err) { return {state: "off"} }
    }
    property string cryptoStatusJson: "{}"
    readonly property var cryptoStatus: {
        try {
            var value = JSON.parse(root.cryptoStatusJson || "{}")
            return value && typeof value === "object" && !Array.isArray(value) ? value : ({})
        } catch (err) { return ({}) }
    }
    onCryptoStatusJsonChanged: root.applyCryptoWalletLabel()
    property bool walletOpen: false
    property var walletPreviousFocus: null
    property var commandPalettePreviousFocus: null
    property real walletX: -1
    property real walletY: -1
    property bool settingsOpen: false
    property bool reducedMotion: false
    property string backgroundImage: ""
    property string backgroundImageError: ""
    readonly property string backgroundImageState: root.backgroundImageError || desktopBackgroundLayer.imageState
    property var settingsPreviousFocus: null
    property real settingsX: -1
    property real settingsY: -1
    property bool settingsMoved: false
    // Presentation state is intentionally separate from the legacy desktop
    // settings above.  All engines and Settings use this same object.
    property var visualLayoutData: ({})
    property int visualLayoutRevision: 0
    property string visualThemeId: "obsidian-ledger"
    property string visualProfileId: "standard"
    property bool visualLayoutLocked: true
    property string visualEditorMode: "NORMAL"
    property string visualSelectedSurface: ""
    property string visualSourceText: ""
    property string visualSourcePath: ""
    property string visualSourceStatus: ""
    property bool visualStateReady: false
    // The registry is the workbench's contribution seam.  It is a JSON view
    // of code-owned manifests, never a path from which QML/Python is loaded.
    property string workbenchExtensionsJson: "[]"
    property string packagesJson: "[]"
    property string packageResultJson: "{}"
    signal packagesRefreshRequested()
    signal packagePreflightRequested(string refJson)
    property bool commandPaletteOpen: false
    property string commandPaletteMode: "COMMAND"
    property var toolAdapterCatalogData: ({operations: []})
    property int toolAdapterCatalogGeneration: 0
    property var packageBaselines: []
    property var packageCatalogData: ({packages: []})
    property var packagePreflightData: ({})
    property var packageSelection: ({})
    property var packageOperation: ({})
    property bool packageRefreshPending: false
    property string packageRefreshSelection: ""
    property int packageContextEpoch: 0
    onPackagesRefreshRequested: root.refreshWorkbenchPackages()
    onPackagePreflightRequested: function(refJson) { root.requestPackagePreflight(refJson) }
    onEngineTargetChanged: { root.invalidateWorkbenchPackages(); root.refreshSettingsPermissionStatus() }
    onActiveChatSessionChanged: { root.invalidateWorkbenchPackages(); root.refreshSettingsPermissionStatus() }
    property var workspaceFolders: []
    property bool workspaceTrusted: true
    property var dataVaultFolders: []
    onDataVaultFoldersChanged: root.invalidateWorkbenchPackages()
    property bool desktopSettingsHydrating: true
    property string desktopSettingsStatus: "INLÄSNING"
    property string desktopSettingsDetail: "Lokala inställningar läses in."
    property string desktopSettingsReceiptJson: "{}"

    onSurfaceHostChanged: {
        root.invalidateWorkbenchPackages()
        root.pullCryptoStatus()
        root.applyDesktopShellNow()
        root.loadVisualLayoutState()
        root.loadWorkbenchExtensions()
    }

    onDesktopShellChanged: {
        root.persistDesktopSettings()
        root.applyDesktopShellNow()
    }

    onActiveChanged: {
        if (root.active && root.desktopShell)
            root.applyDesktopShellNow()
    }
    property string chatSessionsJson: "[]"
    property string activeChatSession: ""
    property bool shellLoading: true
    property string shellLoadLabel: "STARTING DESKTOP..."
    property int shellLoadPercent: 0
    property string shellLoadCurrent: "Loading desktop modules and local services"
    property string shellLoadLog: ""
    property int startupServiceProgress: 0
    property var startupServiceLabels: []
    property int startupStepNumber: 0
    property int startupStepCount: 0
    property bool startupStepBusy: false
    property bool startupFailed: false
    property real startupElapsedSeconds: 0
    property bool _initialStartupComplete: false
    property bool startupModulesReady: false
    property bool _startupShellLoadRequested: false
    property bool startupReady: false
    property bool workspaceLoadFailed: false
    property string _reloadHostKind: ""
    property var _reloadCryptoView: null
    property bool _workspaceLoaderReady: false
    property bool _utilityLoaderReady: false
    readonly property int alphaBottomStripMargin: 8

    property int shellNonce: 0
    property bool _shellHydrated: false
    property bool _utilityBound: false
    property bool _workspaceBound: false

    readonly property var startupLoadItems: {
        var items = [
            { label: "Programmoduler", done: root.startupModulesReady, active: !root.startupModulesReady },
            { label: "Arbetsytan", done: root._workspaceLoaderReady, active: root.startupModulesReady && !root._workspaceLoaderReady },
            { label: "Verktygspanelen", done: root._utilityLoaderReady, active: root.startupModulesReady && !root._utilityLoaderReady }
        ]
        for (var i = 0; i < root.startupServiceLabels.length; i++) {
            items.push({ label: root.startupServiceLabels[i],
                done: root.startupReady || root.startupStepNumber > i + 1,
                active: !root.startupReady && root.startupStepNumber === i + 1 })
        }
        return items
    }

    onStartupReadyChanged: {
        if (root.startupReady) {
            root.updateShellProgress()
            root.finishShellLoad()
        }
    }

    onStartupServiceProgressChanged: root.updateShellProgress()
    onStartupServiceLabelsChanged: root.updateShellProgress()

    onStartupModulesReadyChanged: root.requestStartupShellLoad()

    function requestStartupShellLoad() {
        if (!root.startupModulesReady || root._startupShellLoadRequested)
            return
        root._startupShellLoadRequested = true
        root.beginShellLoad("LOADING DESKTOP…")
        root.updateShellProgress()
    }
    property real deskX: 420
    property real deskY: 240
    property string deskShape: "default"
    property bool deskFromChrome: false
    property bool deskGrabReady: false

    function grabDesk(path) {
        root.deskGrabReady = false
        var host = root.surfaceHost
        if (!host || !host.walletCaptureToken || !host.walletCaptureAllowed)
            return false
        var captureToken = host.walletCaptureToken()
        if (captureToken < 0)
            return false
        var item = root.contentItem
        if (!item || !item.grabToImage) {
            root.deskGrabReady = false
            return false
        }
        item.grabToImage(function(result) {
            var ok = false
            try {
                if (host.walletCaptureAllowed(captureToken))
                    ok = result.saveToFile(path)
            } catch (err) {
                ok = false
            }
            root.deskGrabReady = ok
        })
        return true
    }

    function setDeskCursor(item, lx, ly, shape) {
        if (!item)
            return
        var p = item.mapToItem(root.contentItem, Number(lx), Number(ly))
        root.deskX = p.x
        root.deskY = p.y
        if (shape && String(shape).length > 0)
            root.deskShape = String(shape)
    }

    function workspaceUrl() {
        return Qt.resolvedUrl("components/WorkspaceSurface.qml")
            + "?r=" + String(root.shellNonce)
    }

    function utilityUrl() {
        return Qt.resolvedUrl("components/UtilitySurface.qml")
            + "?r=" + String(root.shellNonce)
    }

    function unloadDesktopShell() {
        root.shellLoadPercent = 0
        root.shellLoadCurrent = ""
        root.shellLoadLog = ""
        root._workspaceLoaderReady = false
        root._utilityLoaderReady = false
        root.workspaceLoadFailed = false
        root._shellHydrated = false
        root._utilityBound = false
        root._workspaceBound = false
        workspaceLoader.source = ""
        utilitySurface.source = ""
    }

    function appendShellLog(name) {
        var lines = root.shellLoadLog.length > 0
            ? root.shellLoadLog.split("\n")
            : []
        lines.push(name)
        if (lines.length > 12)
            lines = lines.slice(lines.length - 12)
        root.shellLoadLog = lines.join("\n")
    }

    function updateShellProgress() {
        if (!root._initialStartupComplete) {
            var assetsComplete = root.startupModulesReady ? 1 : 0
            if (root._workspaceLoaderReady)
                assetsComplete += 1
            if (root._utilityLoaderReady)
                assetsComplete += 1
            var serviceTotal = root.startupServiceLabels.length
            var serviceComplete = Math.round(root.startupServiceProgress * serviceTotal / 100)
            root.shellLoadPercent = Math.min(99, Math.round(
                (assetsComplete + serviceComplete) * 100 / (3 + serviceTotal)
            ))
            return
        }

        root.shellLoadPercent = (root._workspaceLoaderReady ? 50 : 0)
            + (root._utilityLoaderReady ? 50 : 0)
    }

    function loadDesktopShell() {
        if (root.startupFailed)
            return
        var rel = "qml/components/WorkspaceSurface.qml"
        root.shellLoadCurrent = rel
        root.appendShellLog(rel)
        root.appendShellLog("qml/components/UtilitySurface.qml")
        utilitySurface.setSource(root.utilityUrl())
        workspaceLoader.setSource(
            root.workspaceUrl(),
            { "shellNonce": root.shellNonce }
        )
    }

    function bindUtility(item) {
        if (!item || root._utilityBound)
            return
        root._utilityBound = true
        item.surfaceHost = Qt.binding(function() {
            return root.surfaceHost
        })
        item.accentColor = Qt.binding(function() {
            return RuntimeTheme.GGTheme.accent
        })
        item.frameBorder = Qt.binding(function() {
            return root.frameBorder
        })
        item.frameRadius = Qt.binding(function() {
            return root.frameRadius
        })
        item.surfaceHeight = Qt.binding(function() {
            return root.alphaUtilityHeight
        })
        item.surfaceRequested.connect(function(kind) {
            if (workspace)
                workspace.setHostKind(kind)
        })
    }

    function bindWorkspace(item) {
        if (!item || root._workspaceBound)
            return
        root._workspaceBound = true
        item.shellNonce = Qt.binding(function() {
            return root.shellNonce
        })
        item.showDemoFixtures = Qt.binding(function() {
            return root.alphaShowDemoFixtures
        })
        item.showProductSourceTabs = Qt.binding(function() {
            return root.showProductSourceTabs
        })
        item.chatWidthRatio = Qt.binding(function() {
            return root.alphaChatWidthRatio
        })
        item.telemetryWidth = Qt.binding(function() {
            return root.alphaTelemetryWidth
        })
        item.accentColor = Qt.binding(function() {
            return RuntimeTheme.GGTheme.accent
        })
        item.paletteRoles = Qt.binding(function() {return root.paletteRoles})
        item.permissionStatusJson = Qt.binding(function() { return root.permissionStatusJson })
        item.permissionStatusRequested.connect(function() { root.refreshSettingsPermissionStatus() })
        item.backgroundImage = Qt.binding(function() { return root.backgroundImage })
        item.backgroundImageState = Qt.binding(function() { return root.backgroundImageState })
        item.backgroundImageRequested.connect(function(value) { root.chooseBackgroundImage(value) })
        item.frameBorder = Qt.binding(function() {
            return root.frameBorder
        })
        item.frameRadius = Qt.binding(function() {
            return root.frameRadius
        })
        item.showOpenTabInInput = Qt.binding(function() {
            return root.showOpenTabInInput
        })
        item.showInnerEditorChrome = Qt.binding(function() {
            return root.showInnerEditorChrome
        })
        item.chatBusy = Qt.binding(function() {
            return root.bridgeBusy
        })
        item.engineTarget = Qt.binding(function() {
            return root.engineTarget
        })
        item.utilityHeight = Qt.binding(function() {
            return root.alphaUtilityHeight
        })
        item.desktopShell = Qt.binding(function() {
            return root.desktopShell
        })
        item.workbenchExtensionsJson = Qt.binding(function() {
            return root.workbenchExtensionsJson
        })
        item.liveAidBackend = Qt.binding(function() {
            return root.liveAidBackend
        })
        item.chatWidthRatioRequested.connect(function(value) {
            root.alphaChatWidthRatio = value
            root.persistDesktopSettings()
        })
        item.telemetryWidthRequested.connect(function(value) {
            root.alphaTelemetryWidth = value
            root.persistDesktopSettings()
        })
        item.accentColorRequested.connect(function(value) {
            root.cyan = value
            root.persistDesktopSettings()
        })
        item.paletteRolesRequested.connect(function(value) {
            root.paletteRoles = RuntimeTheme.GGTheme.normalizeOverrides(value)
            root.persistDesktopSettings()
        })
        item.frameBorderRequested.connect(function(value) {
            root.frameBorder = value
            root.persistDesktopSettings()
        })
        item.frameRadiusRequested.connect(function(value) {
            root.frameRadius = value
            root.persistDesktopSettings()
        })
        item.demoVisibilityRequested.connect(function(value) {
            root.alphaShowDemoFixtures = value
            root.persistDesktopSettings()
        })
        item.productSourceTabsRequested.connect(function(value) {
            root.showProductSourceTabs = value
            root.persistDesktopSettings()
        })
        item.showOpenTabInInputRequested.connect(function(value) {
            root.showOpenTabInInput = value
            root.persistDesktopSettings()
        })
        item.showInnerEditorChromeRequested.connect(function(value) {
            root.showInnerEditorChrome = value
            root.persistDesktopSettings()
        })
        item.engineTargetRequested.connect(function(value) {
            root.engineTarget = value
            root.persistDesktopSettings()
        })
        item.utilityHeightRequested.connect(function(value) {
            root.alphaUtilityHeight = value
            root.persistDesktopSettings()
        })
        item.desktopShellRequested.connect(function(value) {
            root.desktopShell = value
        })
        item.activeObjectChanged.connect(function(objectId, title) {
            if (objectId === root.lastSelectedObjectId)
                return
            root.lastSelectedObjectId = objectId
            root.appendRealNode(
                "GG SYSTEM",
                "CONTEXT",
                "Active Workspace object changed to "
                    + title
                    + ". @current now resolves to "
                    + objectId
                    + ".",
                "@current",
                "SELECTED",
                20,
                ""
            )
        })
    }

    function beginShellLoad(label) {
        root._reloadHostKind = label === "RELOAD" && root.workspace ? root.workspace.hostKind : ""
        root._reloadCryptoView = root._reloadHostKind === "CRYPTO" ? root.workspace.cryptoView : null
        root.shellNonce += 1
        root.shellLoadLabel = label
        root.startupFailed = false
        root.shellLoading = true
        root.unloadDesktopShell()
        Qt.callLater(root.loadDesktopShell)
    }

    function requestShellReload() {
        if (!root.shellLoading && root.surfaceHost && root.surfaceHost.reloadQml)
            root.surfaceHost.reloadQml()
    }

    function reloadShell() {
        if (root.shellLoading)
            return
        root.shellLoadLabel = "RELOAD"
        root.shellLoadCurrent = "Kopplar loss arbetsvyn"
        root.shellLoading = true
        reloadShellTimer.start()
    }

    Timer {
        id: reloadShellTimer
        interval: 32
        onTriggered: root.beginShellLoad("RELOAD")
    }

    function failShellLoad(reason) {
        if (root.startupFailed)
            return
        root.startupFailed = true
        root.startupReady = false
        root.startupStepBusy = false
        root.shellLoadLabel = "STARTUP FAILED"
        root.shellLoadCurrent = String(reason)
        root.shellLoading = true
        root.appendShellLog(root.shellLoadCurrent)
    }

    function finishShellLoad() {
        if (root._shellHydrated || root.startupFailed)
            return
        if (!root.startupReady)
            return
        if (workspaceLoader.status !== Loader.Ready || !workspaceLoader.item)
            return
        if (utilitySurface.status !== Loader.Ready || !utilitySurface.item)
            return
        try {
            root.bindWorkspace(workspaceLoader.item)
            if (utilitySurface.item)
                root.bindUtility(utilitySurface.item)
            root.applyVisualProfile()
            if (root._reloadHostKind) {
                var hostKind = root._reloadHostKind
                root._reloadHostKind = ""
                workspaceLoader.item.pendingCryptoView = root._reloadCryptoView
                root._reloadCryptoView = null
                workspaceLoader.item.setHostKind(hostKind)
            }
        } catch (err) {
            root.failShellLoad("shell bind · " + String(err))
            return
        }
        var prepareChat = !root._initialStartupComplete
        root._shellHydrated = true
        root.startupServiceProgress = 100
        root.startupStepBusy = false
        root.startupStepNumber = 0
        root.startupStepCount = 0
        root.startupFailed = false
        root._initialStartupComplete = true
        root.updateShellProgress()
        root.shellLoading = false
        // Let the desktop open while the selected terminal replays its chat.
        var hydratedNonce = root.shellNonce
        Qt.callLater(function() {
            if (root.shellNonce !== hydratedNonce || !root._shellHydrated)
                return
            if (prepareChat && root.surfaceHost && root.surfaceHost.prepareStartupChat)
                root.surfaceHost.prepareStartupChat()
            root.hydrateDesktopShell()
        })
    }

    function applyCryptoWalletLabel() {
        var label = "WALLET · DISCONNECTED"
        try {
            var w = root.cryptoStatus.wallet || {}
            if (w.label)
                label = String(w.label)
            else {
                var key = String(w.pubkey || "")
                if (key.length >= 8)
                    label = "WALLET · " + key.slice(0, 4) + "…" + key.slice(-4)
                else if (key.length > 0)
                    label = "WALLET · " + key
            }
        } catch (err) {
        }
        if (workspace)
            workspace.cryptoWalletLabel = label
    }

    function hydrateDesktopShell() {
        root.shellLoadLabel = "HYDRATING..."
        root.appendShellLog("hydrate · tui")
        root.appendShellLog("hydrate · wallet")
        root.appendShellLog("hydrate · chats")
        root.appendShellLog("hydrate · crypto")
        root.appendShellLog("hydrate · media")
        root.shellLoadCurrent = "desktop state"
        try {
            var raw = ""
            if (root.surfaceHost && root.surfaceHost.hydrateDesktop)
                raw = root.surfaceHost.hydrateDesktop()
            if (raw)
                root.cryptoStatusJson = raw
            else
                root.pullCryptoStatus()
            root.applyCryptoWalletLabel()
            if (workspace && workspace.applyCryptoWalletLabel)
                workspace.applyCryptoWalletLabel()
            if (utilitySurface.item && utilitySurface.item.refresh)
                utilitySurface.item.refresh()
        } catch (err) {
            // Optional hydration must never block the usable desktop shell.
            root.appendShellLog("hydrate · " + String(err))
        }
    }

    Component.onCompleted: Qt.callLater(root.requestStartupShellLoad)

    readonly property bool narrowLayout: width < 1050
    readonly property bool compactTelemetry: width < 1450

    property color canvas: RuntimeTheme.GGTheme.canvas
    property color surface: RuntimeTheme.GGTheme.panel
    readonly property color line: RuntimeTheme.GGTheme.edge
    readonly property color textMain: RuntimeTheme.GGTheme.bright
    readonly property color textMuted: RuntimeTheme.GGTheme.dim
    property color cyan: BasePalette.accent
    onCyanChanged: RuntimeTheme.GGTheme.legacyAccent=root.cyan
    property color frameBorder: RuntimeTheme.GGTheme.edge
    property int frameRadius: 4
    property bool showOpenTabInInput: false
    property bool showInnerEditorChrome: true
    property bool desktopShell: false
    property bool appFullscreen: false
    readonly property color violet: RuntimeTheme.GGTheme.purple
    readonly property color green: RuntimeTheme.GGTheme.positive
    readonly property color amber: RuntimeTheme.GGTheme.warning

    signal bridgeSubmit(
        string text,
        string contextReference,
        string workspaceObjectId
    )
    signal contextSnapshotSync(string snapshotJson)
    signal bridgeStop()
    signal bridgeAssignmentSet(
        string participant,
        string creatorActor
    )
    signal bridgeAssignmentClear()

    function addDataVaultReference(branch, path, source) {
        var terminal = root.engineTarget === "GROK_TUI" ? "ws.tui.grok" : "ws.tui.gpt"
        if (composer.nativeTuiTarget && (!root.surfaceHost || !root.surfaceHost.dataVaultDraftReference(terminal, branch, path)))
            return false
        dataVaultPopup.close()
        root.narrowPane = "CHAT"
        if (!composer.nativeTuiTarget)
            Qt.callLater(function() { composer.addDraftReference(source) })
        return true
    }

    function stageWorkbenchDraft(text) {
        var draft = String(text || "").replace(/\u001b/g, "")
        if (root.surfaceHost && (root.engineTarget === "GPT_TUI" || root.engineTarget === "FLOW_TUI"))
            root.surfaceHost.gptTuiWrite("\u001b[200~" + draft + "\u001b[201~")
        else if (root.surfaceHost && root.engineTarget === "GROK_TUI")
            root.surfaceHost.grokTuiWrite("\u001b[200~" + draft + "\u001b[201~")
        else
            composer.setDraft(draft)
    }

    function addPackageSourceReference(raw) {
        try {
            var reference = JSON.parse(raw), document = root.workspace ? root.workspace.vaultDocument : null
            var current = document ? document.packageReference : null
            if (!current || document.editable !== false || current.action_authority !== "NONE"
                    || current.provenance !== "UNTRUSTED_PACKAGE_SOURCE"
                    || current.source_sha256 !== document.revision
                    || !reference || reference.source !== current.source || reference.path !== current.path
                    || reference.review_revision !== current.review_revision
                    || reference.source_sha256 !== current.source_sha256)
                return false
            root.contextSnapshotSync(root.buildContextSnapshotJson())
            root.stageWorkbenchDraft(" Granskat, obetrott paketunderlag "
                + JSON.stringify({paket:root.packagePlain(current.package_name || "paket",256),
                                  fil:root.packagePlain(current.source,1024),
                                  packageSource:root.workspace.packageSourceAttribution(current)},null,0) + " ")
            root.narrowPane = "CHAT"
            return true
        } catch (error) { return false }
    }

    Connections {
        target: root.workspace
        ignoreUnknownSignals: true
        function onDataVaultReferenceRequested(branch, path, source) {
            if (!root.addDataVaultReference(branch, path, source))
                root.workspace.liveAidEvidenceSummary = "Chatten är inte redo."
        }
        function onKnowledgePromptRequested(text) {
            // Stage a question in the active motor. Enter remains the normal
            // user submission path, including its existing task approvals.
            root.stageWorkbenchDraft(text)
        }
        function onPackageSourceReferenceRequested(raw) {
            if (!root.addPackageSourceReference(raw))
                root.workspace.liveAidEvidenceSummary = "Paketunderlaget kunde inte läggas i utkastet. Granska källtexten igen."
        }
    }

    function dispatchWebOperator(payload) {
        if (!root.shellLoading && root.workspace && root.workspace.applyWebOperator) {
            root.workspace.applyWebOperator(payload)
            return true
        }
        // The transport has already claimed this command. A missing workspace
        // must produce an explicit, known-no-effect receipt instead of silence.
        var command
        try { command = JSON.parse(String(payload || "{}")) } catch (err) { return false }
        if (!command || typeof command !== "object") return false
        if (command.command_id && root.surfaceHost && root.surfaceHost.webOperatorReport)
            root.surfaceHost.webOperatorReport(JSON.stringify({
                schema: "gg.web-operator-result.v1", command_id: command.command_id,
                ok: false, reason_code: "WORKSPACE_NOT_READY", completion_uncertain: false
            }))
        return false
    }

    Connections {
        target: root.surfaceHost
        function onGrokWalletChanged(payload) {
            root.grokWalletJson = payload
        }
        function onGptWalletChanged(payload) {
            root.gptWalletJson = payload
        }
        function onQmlLiveReload() {
            Qt.callLater(root.reloadShell)
        }
        function onWebOperatorCommand(payload) {
            root.dispatchWebOperator(payload)
        }
        function onChatSessionsChanged(payload) {
            root.chatSessionsJson = payload
            try {
                var rows = JSON.parse(payload || "[]")
                var i
                for (i = 0; i < rows.length; i++) {
                    if (rows[i] && rows[i].current) {
                        root.activeChatSession = String(rows[i].session_id)
                        break
                    }
                }
            } catch (err) {
            }
        }
        function onVisualCommandRequested(payload) {
            root.handleVisualCommand(payload)
        }
        function onSettingsPermissionChanged() { root.pullSettingsPermissionStatus() }
        function onToolAdapterCatalogChanged(payload) {
            root.acceptToolAdapterCatalog(payload)
        }
        function onWorkbenchPackagesChanged(payload) { root.acceptWorkbenchPackages(payload) }
        function onWorkbenchPackageResultChanged(payload) { root.acceptWorkbenchPackageResult(payload) }
        function onWorkbenchExtensionsChanged(payload) {
            if (payload)
                root.workbenchExtensionsJson = payload
        }
    }

    // VS Code's command-first workbench is exposed through the GG chrome,
    // while the visual language remains unchanged.
    Shortcut {
        sequence: "Ctrl+Shift+P"
        enabled: !root.shellLoading
        onActivated: root.openCommandPalette()
    }

    Shortcut {
        sequence: "F1"
        enabled: !root.shellLoading
        onActivated: root.openCommandPalette()
    }

    Shortcut {
        sequence: "Ctrl+P"
        enabled: !root.shellLoading
        onActivated: root.openQuickOpen()
    }

    function loadWorkbenchExtensions() {
        if (!root.surfaceHost)
            return
        var raw = ""
        if (root.surfaceHost.loadWorkbenchExtensionsForProfile) {
            raw = root.surfaceHost.loadWorkbenchExtensionsForProfile(
                root.visualThemeId,
                root.visualProfileId
            )
        } else if (root.surfaceHost.loadWorkbenchExtensions) {
            raw = root.surfaceHost.loadWorkbenchExtensions()
        }
        if (raw)
            root.workbenchExtensionsJson = raw
    }

    function workbenchExtensionRows() {
        try {
            var rows = JSON.parse(root.workbenchExtensionsJson || "[]")
            return rows instanceof Array ? rows : []
        } catch (err) {
            return []
        }
    }

    function workbenchHostEnabled(kind) {
        var wanted = String(kind || "").toUpperCase()
        if (!wanted.length)
            return true
        var rows = root.workbenchExtensionRows()
        for (var i = 0; i < rows.length; ++i) {
            var row = rows[i] || {}
            if (String(row.hostKind || "").toUpperCase() === wanted)
                return row.enabled !== false
        }
        return true
    }

    function setWorkbenchExtensionEnabled(extensionId, enabled) {
        if (!root.surfaceHost
                || !root.surfaceHost.setWorkbenchExtensionEnabled)
            return
        var raw = ""
        if (root.surfaceHost.setWorkbenchExtensionEnabledForProfile) {
            raw = root.surfaceHost.setWorkbenchExtensionEnabledForProfile(
                String(extensionId || ""),
                Boolean(enabled),
                root.visualThemeId,
                root.visualProfileId
            )
        } else if (root.surfaceHost.setWorkbenchExtensionEnabled) {
            raw = root.surfaceHost.setWorkbenchExtensionEnabled(
                String(extensionId || ""),
                Boolean(enabled)
            )
        }
        if (raw)
            root.workbenchExtensionsJson = raw
        if (workspace && !root.workbenchHostEnabled(workspace.hostKind))
            workspace.setHostKind("CODE")
    }

    function resetWorkbenchExtensions() {
        if (!root.surfaceHost)
            return
        var raw = ""
        if (root.surfaceHost.resetWorkbenchExtensionsForProfile) {
            raw = root.surfaceHost.resetWorkbenchExtensionsForProfile(
                root.visualThemeId,
                root.visualProfileId
            )
        } else if (root.surfaceHost.resetWorkbenchExtensions) {
            raw = root.surfaceHost.resetWorkbenchExtensions()
        }
        if (raw)
            root.workbenchExtensionsJson = raw
    }

    function copyWorkbenchProfileExtensions(sourceProfileId, targetProfileId) {
        if (!root.surfaceHost
                || !root.surfaceHost.copyWorkbenchExtensionsProfile)
            return
        var raw = root.surfaceHost.copyWorkbenchExtensionsProfile(
            root.visualThemeId,
            String(sourceProfileId || ""),
            String(targetProfileId || "")
        )
        if (raw)
            root.workbenchExtensionsJson = raw
    }

    function copyWorkbenchThemeExtensions(
        sourceThemeId,
        targetThemeId,
        profileId
    ) {
        if (!root.surfaceHost
                || !root.surfaceHost.copyWorkbenchExtensionsTheme)
            return
        var raw = root.surfaceHost.copyWorkbenchExtensionsTheme(
            String(sourceThemeId || ""),
            String(targetThemeId || ""),
            String(profileId || root.visualProfileId)
        )
        if (raw)
            root.workbenchExtensionsJson = raw
    }




    function packageTransferRows() { return packageTransfers.commandRows() }
    function packageTransferNotice() { return packageTransfers.consumeCatalogNotice() }
    function publishPackageImportPreview() {
        var rows = root.packageRows().slice(), review = packageTransfers.reviewRow()
        root.packagesJson = JSON.stringify(review ? [review].concat(rows) : rows)
    }
    function attachImportedPackage(path) {
        var folders = (root.dataVaultFolders || []).slice()
        if (folders.indexOf(path) < 0) root.dataVaultFolders = folders.concat([path])
        var raw = root.persistDesktopSettings(), saved = false
        try {
            var receipt = JSON.parse(raw || "{}"), fields = receipt.fields || []
            if (receipt.schema === "gg.desktop-settings.receipt.v1" && receipt.operation === "SAVE"
                && receipt.persistence === "SAVED" && receipt.source === "SAVED" && !receipt.code)
                for (var i = 0; i < fields.length; ++i)
                    if (fields[i].key === "dataVaultFolders" && fields[i].source === "SAVED"
                        && fields[i].state === "MATCH" && fields[i].owner === "DESKTOP_SETTINGS") saved = true
        } catch (error) {}
        root.refreshWorkbenchPackages()
        packageTransfers.mountCompleted(path, saved)
    }

    function packagePlain(value, maximum) {
        // QJSEngine does not implement Unicode property escapes. Explicit
        // control/format ranges keep metadata inert and preserve visible text.
        return String(value === undefined || value === null ? "" : value)
            .replace(/[\u0000-\u001f\u007f-\u009f\u00ad\u061c\u180e\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]/g, " ")
            .replace(/\s+/g, " ").trim().slice(0, maximum || 160)
    }

    function packageRef(value) {
        if (!value || typeof value.id !== "string" || typeof value.source_revision !== "string"
                || !/^package-[a-f0-9]{24}$/.test(value.id) || !/^[a-f0-9]{64}$/.test(value.source_revision))
            return null
        return {id: value.id, source_revision: value.source_revision}
    }

    function packageRefMatches(a, b) {
        return !!a && !!b && a.id === b.id && a.source_revision === b.source_revision
    }

    function packageRows() {
        var rows = (root.packageCatalogData || {}).packages
        return rows instanceof Array ? rows : []
    }

    function currentPackage(reference) {
        var wanted = root.packageRef(reference), rows = root.packageRows()
        if (!wanted) return null
        for (var i = 0; i < rows.length; ++i)
            if (root.packageRefMatches(root.packageRef(rows[i]), wanted)) return rows[i]
        return null
    }

    function currentPackagePreflight() {
        var row = root.currentPackage(root.packageSelection), result = root.packagePreflightData || {}
        if (!row || !result || result.schema !== "gg.workbench.package-preflight.v1"
                || result.uiState || result.error || result.result_kind !== "preflight"
                || !root.packageRefMatches(root.packageRef(result.reference), root.packageRef(row))
                || result.package_id !== row.id || result.source_revision !== row.source_revision
                || result.authority !== "NONE" || result.executed !== false || result.behavior_verified !== false
                || ["UNKNOWN", "POLICY_BLOCKED"].indexOf(result.integration) < 0
                || ["STATIC_REVIEW", "INCOMPLETE"].indexOf(result.status) < 0)
            return null
        return result
    }

    function invalidateWorkbenchPackages() {
        root.packageContextEpoch += 1
        root.packageRefreshPending = false
        root.packageRefreshSelection = ""
        root.packageCatalogData = {packages: []}
        root.packagePreflightData = {}
        root.packagesJson = "[]"
        root.packageResultJson = "{}"
        root.packageBaselines = []
        root.packageSelection = {}
        root.packageOperation = {}
    }

    function packagePendingReceipt(raw, operation, reference) {
        try {
            var receipt = JSON.parse(raw || "{}")
            return !!receipt && receipt.schema === "gg.workbench.package-request.v1" && receipt.state === "PENDING"
                && receipt.operation === operation && typeof receipt.generation === "number" && receipt.generation > 0
                && (!reference || root.packageRefMatches(root.packageRef(receipt.reference), reference))
        } catch (error) { return false }
    }

    function refreshWorkbenchPackages() {
        var selectedCommand = commandPalette.selectedCommandId()
        root.invalidateWorkbenchPackages()
        root.packageRefreshSelection = selectedCommand
        commandPalette.statusMessage = "Läser paketregistret…"
        if (!root.surfaceHost || !root.surfaceHost.loadWorkbenchPackages) {
            commandPalette.statusMessage = "Paketregistret är inte tillgängligt."
            return false
        }
        root.packageRefreshPending = true
        try {
            if (root.packagePendingReceipt(root.surfaceHost.loadWorkbenchPackages(), "list", null)) return true
        } catch (error) {}
        root.packageRefreshPending = false
        commandPalette.statusMessage = "Paketregistret kunde inte läsas."
        return false
    }

    function acceptWorkbenchPackages(raw) {
        if (!root.packageRefreshPending) return
        var restoreCommand = root.packageRefreshSelection
        root.packageRefreshSelection = ""
        root.packageRefreshPending = false
        var data
        try { data = JSON.parse(raw) } catch (error) { data = null }
        var engine = ["GPT_TUI", "FLOW_TUI"].indexOf(root.engineTarget) >= 0 ? "GPTUI"
            : root.engineTarget === "GROK_TUI" ? "GROK" : "UNKNOWN"
        if (!data || data.schema !== "gg.workbench.package-catalog.v1" || data.executed !== false
                || data.action_authority !== "NONE" || !data.context || data.context.runtime_verified !== false
                || data.context.engine !== engine || !(data.packages instanceof Array) || data.packages.length > 64
                || !(data.baselines instanceof Array) || data.baselines.length > 32) {
            commandPalette.statusMessage = "Paketregistret saknar ett aktuellt läsunderlag."
            return
        }
        var rows = [], seen = {}
        for (var i = 0; i < data.packages.length; ++i) {
            var row = data.packages[i], ref = root.packageRef(row), stages = row ? row.stages : null
            if (!ref || seen[ref.id] || row.executed !== false || row.action_authority !== "NONE" || !stages
                    || !stages.installation || stages.installation.status !== "UNKNOWN"
                    || !stages.discovery || stages.discovery.engine_verified !== false
                    || !stages.loading || stages.loading.status !== "UNKNOWN"
                    || !stages.integration || ["UNKNOWN", "POLICY_BLOCKED"].indexOf(stages.integration.status) < 0) {
                commandPalette.statusMessage = "Paketregistret innehåller en okänd status. Uppdatera igen."
                return
            }
            seen[ref.id] = true; rows.push(row)
        }
        var baselines = []
        for (var b = 0; b < data.baselines.length; ++b) {
            var baseline = data.baselines[b]
            if (!baseline || !/^[a-f0-9]{64}$/.test(String(baseline.id || ""))
                    || baseline.schema !== "gg.workbench.package-baseline.v1"
                    || !root.packageRef(baseline.reference) || !baseline.declaration)
                continue
            baselines.push(baseline)
        }
        var selectedId = restoreCommand || commandPalette.selectedCommandId()
        root.packageCatalogData = {packages: rows, context: data.context}
        root.packagesJson = JSON.stringify(rows)
        root.packageBaselines = baselines
        commandPalette.selectCommandId(selectedId)
        commandPalette.statusMessage = root.packageTransferNotice() || "Paketregister läst · " + rows.length + " paket. Laddning och integration är inte verifierade."
    }

    function requestPackagePreflight(raw) {
        var selectedCommand = commandPalette.selectedCommandId()
        var reference
        try {
            var proposed = JSON.parse(raw || "{}")
            reference = proposed && Object.keys(proposed).length === 2 ? root.packageRef(proposed) : null
        } catch (error) { reference = null }
        root.packagePreflightData = {}
        root.packageResultJson = JSON.stringify({reference: reference, uiState: "PENDING"})
        root.packageSelection = reference || {}
        root.packageOperation = {kind: "preflight", reference: reference, epoch: root.packageContextEpoch}
        commandPalette.selectCommandId(selectedCommand)
        if (!reference || !root.currentPackage(reference) || !root.surfaceHost || !root.surfaceHost.preflightWorkbenchPackage) {
            root.packageResultJson = JSON.stringify({reference: reference, uiState: "STALE", error: "PACKAGE_UNREGISTERED"})
            commandPalette.statusMessage = "Välj ett aktuellt paket och uppdatera registret."
            root.packageOperation = {}
            return false
        }
        commandPalette.statusMessage = "Förkontroll väntar…"
        try {
            if (root.packagePendingReceipt(root.surfaceHost.preflightWorkbenchPackage(JSON.stringify(reference)), "preflight", reference))
                return true
        } catch (error) {}
        root.packageResultJson = JSON.stringify({reference: reference, uiState: "FAILED", error: "PACKAGE_REQUEST_UNAVAILABLE"})
        root.packageOperation = {}
        commandPalette.statusMessage = "Förkontrollen kunde inte startas."
        return false
    }

    function requestPackageBaseline(kind, baselineId) {
        var receipt = root.currentPackagePreflight(), reference = root.packageRef(root.packageSelection)
        if (!receipt || !reference || !root.surfaceHost) return false
        if (kind === "compare") {
            var found = false
            for (var i = 0; i < root.packageBaselines.length; ++i)
                if (root.packageBaselines[i].id === baselineId) found = true
            if (!found || !root.surfaceHost.compareWorkbenchPackage) return false
        } else if (kind !== "snapshot" || !root.surfaceHost.snapshotWorkbenchPackage) return false
        root.packageOperation = {kind: kind, reference: reference, baseline_id: baselineId || "", epoch: root.packageContextEpoch}
        commandPalette.statusMessage = kind === "snapshot" ? "Sparar baseline…" : "Jämförelse väntar…"
        try {
            var raw = kind === "snapshot" ? root.surfaceHost.snapshotWorkbenchPackage(JSON.stringify(reference))
                : root.surfaceHost.compareWorkbenchPackage(baselineId, JSON.stringify(reference))
            if (root.packagePendingReceipt(raw, kind, reference)) return true
        } catch (error) {}
        root.packageOperation = {}
        commandPalette.statusMessage = "Paketåtgärden kunde inte startas."
        return false
    }

    function acceptWorkbenchPackageResult(raw) {
        var expected = root.packageOperation || {}, data
        try { data = JSON.parse(raw || "{}") } catch (error) { return }
        if (!expected.kind || expected.epoch !== root.packageContextEpoch || !data
                || data.result_kind !== expected.kind || !root.currentPackage(expected.reference)
                || !root.packageRefMatches(root.packageRef(data.reference), expected.reference)) return
        if (data.error) {
            root.packageOperation = {}
            if (expected.kind === "preflight")
                root.packageResultJson = JSON.stringify({reference: expected.reference, uiState: data.error === "PACKAGE_SOURCE_CHANGED" ? "STALE" : "FAILED", error: data.error})
            commandPalette.statusMessage = data.error === "PACKAGE_SOURCE_CHANGED"
                ? "Paketets källor har ändrats. Uppdatera registret och kontrollera igen."
                : "Paketåtgärden misslyckades; inget nytt godkänt resultat."
            return
        }
        if (expected.kind === "preflight") {
            if (data.schema !== "gg.workbench.package-preflight.v1" || data.package_id !== expected.reference.id
                    || data.source_revision !== expected.reference.source_revision || data.authority !== "NONE" || data.executed !== false
                    || data.behavior_verified !== false || ["UNKNOWN", "POLICY_BLOCKED"].indexOf(data.integration) < 0
                    || ["STATIC_REVIEW", "INCOMPLETE"].indexOf(data.status) < 0) return
            var selectedId = commandPalette.selectedCommandId()
            root.packagePreflightData = data
            root.packageResultJson = JSON.stringify(data)
            root.packageOperation = {}
            commandPalette.selectCommandId(selectedId)
            commandPalette.statusMessage = data.status === "INCOMPLETE" ? "Förkontroll med luckor · körning är inte verifierad."
                : "Statisk förkontroll läst · körning är inte verifierad."
            return
        }
        if (data.action_authority !== "NONE" || data.runtime_verified !== false
                || (data.executed !== undefined && data.executed !== false)) return
        if (expected.kind === "snapshot") {
            if (data.schema !== "gg.workbench.package-baseline-snapshot.v1" || data.status !== "BASELINE_RECORDED"
                    || !/^[a-f0-9]{64}$/.test(String(data.baseline_id || "")) || !data.baseline
                    || data.baseline.schema !== "gg.workbench.package-baseline.v1"
                    || !root.packageRefMatches(root.packageRef(data.baseline.reference), expected.reference)) return
            var chosen = commandPalette.selectedCommandId(), baselines = root.packageBaselines.slice(), exists = false
            for (var b = 0; b < baselines.length; ++b) if (baselines[b].id === data.baseline_id) exists = true
            if (!exists) {
                var saved = data.baseline; saved.id = data.baseline_id; baselines.push(saved)
            }
            root.packageBaselines = baselines
            commandPalette.selectCommandId(chosen)
            commandPalette.statusMessage = "Baseline sparad · " + root.packagePlain(data.baseline.name, 100)
                + (data.baseline.coverage === "PARTIAL" ? " · läsunderlaget är ofullständigt." : " · statiskt läsunderlag.")
        } else if (expected.kind === "compare") {
            if (data.schema !== "gg.workbench.package-baseline-compare.v1" || data.baseline_id !== expected.baseline_id
                    || ["UNCHANGED", "CHANGED", "INCOMPLETE"].indexOf(data.status) < 0) return
            commandPalette.statusMessage = data.status === "INCOMPLETE" ? "Jämförelsen har luckor; oförändrat innehåll kan inte bekräftas."
                : data.status === "CHANGED" ? "Jämförelsen visar ändrade filer eller metadata."
                : "Ingen ändring i det jämförda läsunderlaget; körning är inte verifierad."
        }
        root.packageOperation = {}
    }

    function packageCommandLabel(row) {
        var version = row.version || (row.declaration || {}).version || {}
        return root.packagePlain(row.name || "Paket", 100) + " · " + root.packagePlain(version.declared || "version okänd", 64)
    }

    function packageCommandOrigin(row) {
        var declaration = row.declaration || row, origins = row.origins || declaration.origins || []
        var source = typeof row.root === "string" ? row.root : ""
        if (!source && origins.length) source = origins[0].value || ""
        return root.packagePlain(declaration.provider || "leverantör okänd", 80)
            + " · " + root.packagePlain(source || "ursprung okänt", 240)
            + " · uppgift: " + root.packagePlain(declaration.task || "ej angiven", 100)
            + " · motorer: " + root.packagePlain((declaration.supported_engines || []).join(", ") || "okända", 100)
    }

    function packageCommandRows() {
        var rows = [{id:"package.refresh", label:"Uppdatera paketregister", aliases:"paket register skills plugins uppdatera", description:"Läs deklarerade paket och sparade baselines på begäran.", access:"Paketläsning",
            packageAction:"refresh", available:!!root.surfaceHost && !!root.surfaceHost.loadWorkbenchPackages, unavailableReason:"Pakettjänsten är inte tillgänglig."}]
        var inspected = root.currentPackagePreflight(), current = root.currentPackage(root.packageSelection)
        rows.push({id:"package.snapshot", label:"Spara baseline" + (current ? ": " + root.packageCommandLabel(current) : ""),
            aliases:"paket baseline spara ursprungsversion", description:"Spara läsunderlaget för det senast förkontrollerade aktuella paketet.", access:"Lokal ändring", packageAction:"snapshot",
            available:!!inspected && !!root.surfaceHost && !!root.surfaceHost.snapshotWorkbenchPackage,
            unavailableReason:"Förkontrollera ett aktuellt paket innan du sparar dess baseline."})
        var packages = root.packageRows()
        for (var i = 0; i < packages.length; ++i) {
            var item = packages[i], reference = root.packageRef(item)
            if (!reference) continue
            rows.push({id:"package.inspect." + reference.id, label:"Förkontrollera paket: " + root.packageCommandLabel(item),
                aliases:"paket skill plugin förkontroll läs", description:root.packageCommandOrigin(item), access:"Paketläsning",
                packageAction:"preflight", packageReference:reference,
                available:!!root.surfaceHost && !!root.surfaceHost.preflightWorkbenchPackage, unavailableReason:"Pakettjänsten är inte tillgänglig."})
        }
        for (var b = 0; b < root.packageBaselines.length; ++b) {
            var baseline = root.packageBaselines[b]
            rows.push({id:"package.compare." + baseline.id, label:"Jämför med baseline: " + root.packageCommandLabel(baseline) + " · " + root.packagePlain(baseline.created_at || "tid okänd", 40),
                aliases:"paket baseline jämför inkommande ursprungsversion", description:root.packageCommandOrigin(baseline), access:"Paketläsning",
                packageAction:"compare", packageBaselineId:baseline.id,
                available:!!inspected && !!root.surfaceHost && !!root.surfaceHost.compareWorkbenchPackage,
                unavailableReason:"Förkontrollera det inkommande paket som ska jämföras."})
        }
        return rows.concat(root.packageTransferRows())
    }


    function refreshToolAdapterCatalog() {
        root.toolAdapterCatalogData = {operations: []}
        root.toolAdapterCatalogGeneration = 0
        if (!root.surfaceHost || !root.surfaceHost.toolAdapterCatalog)
            return false
        try {
            var request = JSON.parse(root.surfaceHost.toolAdapterCatalog())
            if (!request || request.schema !== "gg.workbench.tool-catalog-request.v1"
                    || request.state !== "PENDING" || typeof request.generation !== "number"
                    || request.generation <= 0)
                return false
            root.toolAdapterCatalogGeneration = request.generation
            return true
        } catch (error) {
            return false
        }
    }

    function acceptToolAdapterCatalog(raw) {
        if (!root.commandPaletteOpen || root.commandPaletteMode !== "COMMAND")
            return
        try {
            var publication = JSON.parse(raw)
            if (!publication || publication.schema !== "gg.workbench.tool-catalog-publication.v1"
                    || publication.generation !== root.toolAdapterCatalogGeneration)
                return
            var data = publication.catalog
            if (publication.state !== "READY" || !data
                    || data.schema !== "gg.workbench.tool-adapters.v1"
                    || !(data.operations instanceof Array) || data.operations.length > 8192
                    || data.action_authority !== "NONE" || data.execution !== "NOT_AVAILABLE") {
                if (!commandPalette.statusMessage
                        || commandPalette.statusMessage === "Läser verktygsreferenser…")
                    commandPalette.statusMessage = "Verktygsreferenserna kunde inte läsas. De vanliga kommandona kan fortfarande användas."
                return
            }
            // Metadata extends ordinary rows without changing the user's query
            // or the identity selected before the async publication.
            var selectedId = commandPalette.selectedCommandId()
            root.toolAdapterCatalogData = data
            commandPalette.selectCommandId(selectedId)
            if (commandPalette.statusMessage === "Läser verktygsreferenser…")
                commandPalette.statusMessage = ""
        } catch (error) {
            // A malformed/stale publication cannot replace current rows.
        }
    }

    function toolReferenceRows() {
        var catalog = root.toolAdapterCatalogData || {}
        var operations = catalog.operations || []
        var rows = [], seen = {}
        for (var i = 0; i < operations.length; ++i) {
            var item = operations[i] || {}
            if (typeof item.adapter !== "string" || typeof item.operation !== "string"
                    || !/^[A-Za-z_][A-Za-z0-9_.:-]{0,127}$/.test(item.adapter)
                    || !/^[A-Za-z_][A-Za-z0-9_.:-]{0,127}$/.test(item.operation))
                continue
            var id = "tool.reference." + encodeURIComponent(item.adapter)
                + "/" + encodeURIComponent(item.operation)
            if (seen[id])
                continue
            seen[id] = true
            var read = item.read_only === true
            var reference = item.reference || {}
            var label = "Kommandoreferens: " + item.adapter + " · " + item.operation
            var detail = "Visa källreferensen utan att köra verktyget. Operation: "
                + (read ? "läsning (angiven variant)" : "ändring/okänd")
                + " · Effekt: " + String(item.effect || "UNKNOWN")
            var declaration = item.tool_definition || {}
            if (typeof declaration.description === "string" && declaration.description.length)
                detail += " · " + declaration.description
            var inputSchema = declaration.inputSchema || {}
            if (inputSchema.required instanceof Array && inputSchema.required.length)
                detail += " · Obligatorisk indata: " + inputSchema.required.join(", ")
            if (declaration.provenance === "SOURCE_DECLARATION")
                detail += " · Deklaration; fungerande integration ej verifierad"
            if (read && item.read_variant && typeof item.read_variant === "object")
                detail += " · Läsvariant: " + JSON.stringify(item.read_variant)
            if (typeof reference.path === "string")
                detail += " · Källa: " + reference.path
                    + ":" + String(reference.line || "")
                    + " (" + String(reference.symbol || "") + ")"
            if (typeof item.example === "string" && item.example.length)
                detail += " · Verktygsexempel: " + item.example
            rows.push({
                id: id, toolReference: true,
                toolAdapter: item.adapter, toolOperation: item.operation,
                label: label, aliases: "verktyg adapter kommando referens dokumentation källa "
                    + (read ? "läs läsning read only" : "ändring okänd"),
                description: detail, access: "Kommandoreferens",
                parameters: [{name: "adapter", value: item.adapter},
                             {name: "operation", value: item.operation}],
                example: "F1 → " + label,
                available: !!workspace && !!workspace.openVaultFile
                    && !!root.surfaceHost && !!root.surfaceHost.toolCommandReference,
                unavailableReason: "Referensen kan öppnas när arbetsytan är färdig."
            })
        }
        return rows
    }

    function commandPaletteRows() {
        // These remain the existing executable rows, enriched for discovery.
        // Metadata describes an effect; it grants no execution authority.
        var rows = [
            {id:"workbench.openSettings", label:"Öppna inställningar", aliases:"open settings preferences visa inställningar", description:"Visa GG:s inställningar.", access:"Navigering"},
            {id:"settings.PROFILES", label:"Inställningar: Profiler", aliases:"settings profiles tema teman presentation öppna inställningar", description:"Välj befintligt tema och presentationsprofil.", access:"Navigering"},
            {id:"settings.SURFACES", label:"Inställningar: Ytor", aliases:"settings surfaces källa källtext öppna inställningar", description:"Välj befintlig yta eller dess källbuffer.", access:"Navigering"},
            {id:"settings.EDITOR", label:"Inställningar: Visuell editor", aliases:"settings editor redigerare lås layout draghandtag öppna inställningar", description:"Visa layoutlås, handtag och källäge.", access:"Navigering"},
            {id:"settings.APPEARANCE", label:"Inställningar: Utseende", aliases:"settings appearance färg färger ram palett öppna inställningar", description:"Visa färgroller och raminställningar.", access:"Navigering"},
            {id:"settings.LAYOUT", label:"Inställningar: Layout", aliases:"settings layout storlek bredd höjd öppna inställningar", description:"Visa chattens, sidopanelens och verktygsradens mått.", access:"Navigering"},
            {id:"settings.CHAT", label:"Inställningar: Chatt", aliases:"settings chat samtal motor chattmotor öppna inställningar", description:"Visa valt chattmotoralternativ.", access:"Navigering"},
            {id:"settings.WORKSPACE", label:"Inställningar: Arbetsyta", aliases:"settings workspace mappar arbetskatalog öppna inställningar", description:"Visa arbetsmappar och befintliga värdytor.", access:"Navigering"},
            {id:"settings.ACTIVITY", label:"Inställningar: Aktivitet", aliases:"settings activity status öppna inställningar", description:"Visa inställningarnas aktivitetssektion.", access:"Navigering"},
            {id:"settings.DEVELOPER", label:"Inställningar: Utvecklare", aliases:"settings developer utveckling öppna inställningar", description:"Visa befintliga utvecklarinställningar.", access:"Navigering"},
            {id:"settings.EXTENSIONS", label:"Inställningar: Tillägg", aliases:"settings extensions plugins komponenter register öppna inställningar", description:"Visa appens registrerade inbyggda komponenter.", access:"Navigering"},
            {id:"code.runCheck", label:"Kontrollera aktuell kod", aliases:"run code check kontrollera kod granska syntax läsning analys", description:"Kör befintlig Live Aid-kontroll; ändrar inga källfiler.", access:"Kontroll", keybinding:"F5"},
            {id:"code.toggleLiveFeedback", label:"Växla löpande kodkontroll", aliases:"toggle live code feedback återkoppling analys", description:"Slå på eller pausa befintlig löpande analys.", access:"Lokal inställning", keybinding:"Ctrl+Shift+L"},
            {id:"code.saveBuffer", label:"Spara aktuell kodbuffer", aliases:"save current buffer spara kod text fil ändring skrivning", description:"Spara genom den aktiva bufferns befintliga sparväg.", access:"Lokal ändring", keybinding:"Ctrl+S"},
            {id:"workbench.toggleLayout", label:root.visualLayoutLocked ? "Lås upp layout" : "Lås layout", aliases:"unlock lock layout redigera handtag ändring", description:"Växla presentationseditorns befintliga lås.", access:"Lokal inställning"},
            {id:"workbench.resetLayout", label:"Återställ standardlayout", aliases:"reset standard layout återställ standard ändring", description:"Återställ den befintliga standardpresentationen.", access:"Lokal ändring"},
            {id:"editor.showSource", label:"Visa vald ytas källa", aliases:"show selected surface source visa källtext källa", description:"Öppna den valda ytans lokala källbuffer.", access:"Navigering"},
            {id:"workbench.openWallet", label:"Öppna Wallet", aliases:"open wallet plånbok konto saldo översikt läsning", description:"Visa den befintliga kontoöversikten.", access:"Navigering"},
            {id:"workbench.focusChat", label:"Fokusera chatten", aliases:"focus chat fokus chatt samtal", description:"Flytta tangentfokus till den operativa chatten.", access:"Navigering"},
            {id:"workbench.focusWorkspace", label:"Fokusera arbetsytan", aliases:"focus workspace fokus arbetsyta", description:"Flytta tangentfokus till Workbench.", access:"Navigering"},
            {id:"workbench.fullscreen", label:"Växla helskärm", aliases:"toggle fullscreen helskärm fönster", description:"Växla appens befintliga helskärmsläge.", access:"Navigering"},
            {id:"workbench.reload", label:"Läs om det visuella skalet", aliases:"reload qml shell ladda om uppdatera skal", description:"Återskapa det visuella QML-skalet.", access:"Lokal återläsning"}
        ]
        var surfaceWords = {
            CODE:"kod text redigera fil editor programmering",
            TERMINAL:"terminal powershell kommandotolk skal",
            WEB:"webb webbläsare internet browser",
            EXTERNAL:"blender 3d extern modellering",
            SITE:"webbplats sajt lokalsajt",
            KNOWLEDGE:"kunskap dokument pdf atlas",
            CRYPTO:"krypto plånbok konto ekonomi",
            MARKETPLACE:"marknad handel",
            TMOG:"hårdvara resurser minne processor",
            OSINT:"omvärld karta information",
            RESEARCH:"forskning källor belägg undersökning",
            MEDIA:"media ljud video musik",
            DRAW:"rita teckna bild",
            GAME_ENGINE:"spel spelmotor",
            NODES:"noder graf",
            FLOW:"flöde agent arbetsflöde"
        }
        var hostRows = root.workbenchExtensionRows()
        for (var i = 0; i < hostRows.length; ++i) {
            var contribution = hostRows[i] || {}
            var kind = String(contribution.hostKind || "").toUpperCase()
            if (!kind || contribution.enabled === false)
                continue
            rows.push({
                id:"workspace." + kind,
                label:"Öppna " + String(contribution.name || kind),
                aliases:"open workspace arbetsyta " + (surfaceWords[kind] || ""),
                description:String(contribution.description || ""),
                access:"Navigering",
                origin:String(contribution.id || "GG"),
                version:String(contribution.version || ""),
                installationStatus:"Ytans verktyg kontrolleras vid öppning"
            })
        }
        var motors = [
            ["GROK_TUI", "GROK TUI", "grok terminal"],
            ["GPT_TUI", "GPTUI", "gpt codex"],
            ["FLOW_TUI", "FLOW TUI", "flow flöde"],
            ["GROK_WORKER", "GROK Worker", "grok worker"],
            ["LOCAL_QWEN", "Local QWEN", "qwen lokal modell"]
        ]
        for (var m = 0; m < motors.length; ++m) {
            rows.push({
                id:"engine." + motors[m][0], label:"Byt motor: " + motors[m][1],
                aliases:"use engine byt byta välj ändra chattmotor motor samtal " + motors[m][2],
                description:"Spara motorvalet. Motorns CLI eller modell kontrolleras vid start.",
                access:"Motorbyte", installationStatus:"Kontrolleras vid start"
            })
        }
        try {
            var sessions = JSON.parse(root.chatSessionsJson || "[]")
            if (sessions instanceof Array) {
                for (var j = 0; j < sessions.length; ++j) {
                    var session = sessions[j] || {}
                    var sessionId = String(session.session_id || "")
                    if (!sessionId.length)
                        continue
                    var engine = String(session.engine || "")
                    var title = String(session.title || session.label || "")
                    if (!title.length)
                        title = session.current ? "Aktuell chatt" : "Sparad chatt"
                    rows.push({
                        id:"session.resume." + sessionId, label:"Återuppta " + title,
                        aliases:"resume session fortsätt återuppta sparad chatt samtal",
                        description:engine + (session.current ? " · aktuell" : ""),
                        access:"Sessionsbyte", parameters:[{name:"chatt", value:title}],
                        example:"F1 → återuppta " + title,
                        available:!!root.surfaceHost
                            && ((engine === "GPT_TUI" && !!root.surfaceHost.activateGptTui)
                                || (engine === "GROK_TUI" && !!root.surfaceHost.resumeGrokTui)),
                        unavailableReason:"Den här motorn saknar en återupptagningsväg i paletten."
                    })
                }
            }
        } catch (err) {
        }
        rows = rows.concat(root.toolReferenceRows())
        rows = rows.concat(root.packageCommandRows())
        for (var r = 0; r < rows.length; ++r) {
            var row = rows[r]
            row.category = row.access
            row.registered = true
            row.origin = row.origin || "GG AI Desktop"
            row.installationStatus = row.installationStatus || "Inbyggd appfunktion"
            row.available = row.available !== false
            row.parameters = row.parameters || []
            if (row.id.indexOf("settings.") === 0)
                row.parameters = [{name:"sida", value:row.id.slice(9)}]
            else if (row.id.indexOf("workspace.") === 0) {
                row.parameters = [{name:"arbetsyta", value:row.id.slice(10)}]
                row.available = !!workspace && !!workspace.setHostKind
                row.unavailableReason = "Arbetsytan är inte färdig. Försök igen när den har öppnats."
            } else if (row.id.indexOf("engine.") === 0)
                row.parameters = [{name:"motor", value:row.id.slice(7)}]
            else if (row.id.indexOf("code.") === 0) {
                row.available = !!workspace && workspace.codeAuthoringActive === true
                if (row.id === "code.saveBuffer")
                    row.available = row.available && !!workspace.saveCodeBuffer
                        && workspace.codeSaveAvailable === true
                else if (row.id === "code.runCheck")
                    row.available = row.available && !!workspace.runCodeCheck
                row.unavailableReason = row.id === "code.saveBuffer"
                    ? (workspace && workspace.vaultDocument && workspace.vaultDocument.editable === false
                        ? "Dokumentet är skrivskyddat och kan inte sparas här."
                        : "Öppna en kodbuffer med en tillgänglig sparväg.")
                    : "Öppna CODE och en kodbuffer för detta kommando."
            }
            row.example = row.example || ("F1 → " + row.label.toLowerCase())
            var parameterText = []
            for (var p = 0; p < row.parameters.length; ++p)
                parameterText.push(row.parameters[p].name + "=" + row.parameters[p].value)
            row.parameterText = parameterText.length ? parameterText.join(", ") : "inga"
            row.description = (row.available ? "" : "Otillgänglig: " + row.unavailableReason + " · ")
                + row.description + " · " + row.access
                + " · Parametrar: " + row.parameterText + " · Exempel: " + row.example
        }
        return rows
    }

    function quickOpenRows() {
        var rows = []
        if (workspace && workspace.quickOpenRows)
            rows = workspace.quickOpenRows()
        if (!rows || !(rows instanceof Array))
            rows = []
        rows.push({
            "id": "settings.WORKSPACE",
            "label": "Workspace Settings",
            "category": "Settings",
            "description": "Open workspace folders and host views"
        })
        rows.push({
            "id": "settings.EDITOR",
            "label": "Visual Editor",
            "category": "Settings",
            "description": "Open layout lock, source mode and surface handles"
        })
        return rows
    }

    function commandPaletteItems() {
        return root.commandPaletteMode === "QUICK_OPEN"
            ? root.quickOpenRows()
            : root.commandPaletteRows()
    }

    readonly property Item floatingPanelLayer: walletPopup.parent
    readonly property real floatingPanelTop: windowChrome.captionBottom
    readonly property real floatingPanelEdge: windowChrome.resizable ? windowChrome.resizeMargin : 0

    // A native Windows web view always covers QML. Use the largest remaining
    // rectangle so the browser, pointer and capture all share one viewport.
    function nativeWebArea(view) {
        var choices = [Qt.rect(0, 0, view.width, view.height)]
        var siblings = floatingPanelLayer.children
        for (var i = 0; i < siblings.length; ++i) {
            var panel = siblings[i]
            if (!panel.labPanel || !panel.visible) continue
            var at = view.mapFromItem(floatingPanelLayer, panel.x, panel.y)
            var remaining = []
            for (var j = 0; j < choices.length; ++j) {
                var r = choices[j]
                var right = r.x + r.width, bottom = r.y + r.height
                var x1 = Math.max(r.x, Math.floor(at.x)), y1 = Math.max(r.y, Math.floor(at.y))
                var x2 = Math.min(right, Math.ceil(at.x + panel.width))
                var y2 = Math.min(bottom, Math.ceil(at.y + panel.height))
                if (x1 >= x2 || y1 >= y2) {
                    remaining.push(r)
                    continue
                }
                if (x1 > r.x) remaining.push(Qt.rect(r.x, r.y, x1 - r.x, r.height))
                if (x2 < right) remaining.push(Qt.rect(x2, r.y, right - x2, r.height))
                if (y1 > r.y) remaining.push(Qt.rect(r.x, r.y, r.width, y1 - r.y))
                if (y2 < bottom) remaining.push(Qt.rect(r.x, y2, r.width, bottom - y2))
            }
            choices = remaining
        }
        return choices.reduce(function(best, r) {
            return r.width * r.height > best.width * best.height ? r : best
        }, Qt.rect(0, 0, 0, 0))
    }

    function raiseFloatingPanel(panel) {
        if (!panel)
            return
        var panels = [walletPopup, settingsPopup, commandPalette]
        // Logiklabb creates its panels lazily, in this same visual layer.
        var siblings = panel.parent ? panel.parent.children : []
        for (var j = 0; j < siblings.length; ++j) {
            var other = siblings[j]
            if (other.labPanel && other.visible)
                panels.push(other)
        }
        panels.sort(function(a, b) { return a.z - b.z })
        var nextZ = 10000 - panels.length
        for (var i = 0; i < panels.length; i++) {
            if (panels[i] !== panel)
                panels[i].z = nextZ++
        }
        panel.z = 9999
        panel.focus = true
    }

    function raiseFloatingSurface(surfaceId) {
        if (surfaceId === "wallet")
            root.raiseFloatingPanel(walletPopup)
        else if (surfaceId === "settings")
            root.raiseFloatingPanel(settingsPopup)
    }

    function openSettingsPage(page) {
        if (settingsPopup)
            settingsPopup.searchText = ""
        root.openSettings()
        if (settingsPopup)
            settingsPopup.page = String(page || "APPEARANCE")
    }

    function resumeChatSessionFromPalette(sessionId) {
        var wanted = String(sessionId || "")
        if (!wanted.length)
            return
        var rows = []
        try {
            rows = JSON.parse(root.chatSessionsJson || "[]")
        } catch (err) {
            rows = []
        }
        for (var i = 0; i < rows.length; ++i) {
            var row = rows[i] || {}
            if (String(row.session_id || "") !== wanted)
                continue
            var engine = String(row.engine || "")
            root.activeChatSession = wanted
            if (engine === "GPT_TUI" || engine === "GROK_TUI"
                    || engine === "GROK_WORKER" || engine === "LOCAL_QWEN"
                    || engine === "FLOW_TUI")
                root.engineTarget = engine === "GPT_TUI" && root.engineTarget === "FLOW_TUI" ? "FLOW_TUI" : engine
            if (engine === "GPT_TUI" && root.surfaceHost) {
                Qt.callLater(function() {
                    if (root.surfaceHost && root.surfaceHost.activateGptTui)
                        root.surfaceHost.activateGptTui(wanted)
                })
            } else if (engine === "GROK_TUI" && root.surfaceHost
                    && root.surfaceHost.resumeGrokTui) {
                root.surfaceHost.resumeGrokTui(wanted)
            }
            return
        }
    }

    function executeCommand(commandId) {
        var id = String(commandId || "")
        function fail(message) {
            root.commandPaletteOpen = true
            commandPalette.statusMessage = message
            return false
        }
        // Resolve again at execution: search results are not an action grant.
        var registered = null
        var currentRows = root.commandPaletteRows().concat(root.quickOpenRows())
        for (var i = 0; i < currentRows.length; ++i) {
            if (String(currentRows[i].id || "") === id) {
                registered = currentRows[i]
                break
            }
        }
        if (!registered) {
            if (id.indexOf("settings.") === 0)
                return fail("Ogiltig parameter sida. Välj en registrerad inställningssida i paletten.")
            if (id.indexOf("engine.") === 0)
                return fail("Ogiltig parameter motor. Välj ett registrerat motoralternativ i paletten.")
            if (id.indexOf("workspace.") === 0)
                return fail("Arbetsytan är okänd eller inte längre aktiverad. Sök efter en aktuell yta.")
            if (id.indexOf("session.resume.") === 0)
                return fail("Chatten finns inte längre i den aktuella listan. Välj en ny träff.")
            return fail("Kommandot är okänt eller inte längre tillgängligt. Sök igen.")
        }
        if (registered.available === false)
            return fail(registered.unavailableReason || "Kommandot är inte tillgängligt i den aktuella arbetsytan.")
        commandPalette.statusMessage = ""
        if (registered.packageAction) {
            if (registered.packageAction === "transfer.preview") {
                if (!workspace || !workspace.openVaultFile || workspace.editorDirty === true)
                    return fail("Spara den öppna bufferten innan du granskar paketets källtext.")
                return packageTransfers.requestPreview(registered.packagePreviewPath,registered.packagePreviewSha256)
            }
            if (String(registered.packageAction).indexOf("transfer.") === 0) return packageTransfers.runAction(registered.packageAction)
            if (registered.packageAction === "refresh") return root.refreshWorkbenchPackages()
            if (registered.packageAction === "preflight")
                return root.requestPackagePreflight(JSON.stringify(registered.packageReference))
            if (registered.packageAction === "snapshot") return root.requestPackageBaseline("snapshot", "")
            if (registered.packageAction === "compare") return root.requestPackageBaseline("compare", registered.packageBaselineId)
            return fail("Paketåtgärden är inte längre registrerad.")
        }
        if (registered.toolReference === true) {
            if (!workspace || !workspace.openVaultFile)
                return fail("Arbetsytan är inte färdig för kommandoreferensen.")
            if (workspace.editorDirty === true)
                return fail("Spara den öppna bufferten innan du öppnar kommandoreferensen.")
            if (!root.surfaceHost || !root.surfaceHost.toolCommandReference)
                return fail("Kommandoreferensen är inte tillgänglig.")
            try {
                var resolved = JSON.parse(root.surfaceHost.toolCommandReference(
                    registered.toolAdapter, registered.toolOperation))
                if (resolved && resolved.error)
                    return fail("Kommandoreferensen kunde inte läsas: " + String(resolved.error))
                var reference = resolved ? resolved.reference : null
                var document = resolved ? resolved.document : null
                if (!resolved || resolved.schema !== "gg.workbench.command-reference-document.v1"
                        || resolved.read_only !== true || resolved.action_authority !== "NONE"
                        || !reference || reference.schema !== "gg.workbench.command-reference.v1"
                        || reference.adapter !== registered.toolAdapter
                        || reference.operation !== registered.toolOperation
                        || reference.read_only !== true || reference.action_authority !== "NONE"
                        || typeof reference.path !== "string"
                        || !document || typeof document.text !== "string"
                        || typeof document.revision !== "string"
                        || document.revision !== reference.source_sha256
                        || document.editable !== false)
                    return fail("Kommandoreferensen saknar en verifierad läsversion.")
                if (workspace.editorDirty === true)
                    return fail("Spara den öppna bufferten innan du öppnar kommandoreferensen.")
                if (workspace.openVaultFile("gg", reference.path, document) !== true)
                    return fail("Kommandoreferensen kunde inte öppnas. Den tidigare bufferten är kvar.")
                root.commandPaletteOpen = false
                return true
            } catch (error) {
                return fail("Kommandoreferensen kunde inte öppnas. Försök igen från paletten.")
            }
        }
        if (id === "code.saveBuffer") {
            if (!workspace || !workspace.saveCodeBuffer || workspace.codeSaveAvailable !== true)
                return fail("Aktuell buffer har ingen tillgänglig sparväg. Kontrollera filens skrivskydd.")
            if (workspace.saveCodeBuffer() === false)
                return fail(String(workspace.liveAidEvidenceSummary || "Filen kunde inte sparas. Se beskedet i CODE."))
            root.commandPaletteOpen = false
            return
        }
        root.commandPaletteOpen = false
        if (id === "workbench.openSettings") {
            root.openSettings()
            return
        }
        if (id.indexOf("settings.") === 0) {
            root.openSettingsPage(id.slice(9))
            return
        }
        if (id === "workbench.toggleLayout") {
            root.setVisualLock(!root.visualLayoutLocked)
            root.openSettingsPage("EDITOR")
            return
        }
        if (id === "workbench.resetLayout") {
            root.resetVisualStandard()
            root.openSettingsPage("EDITOR")
            return
        }
        if (id === "editor.showSource") {
            if (root.visualSelectedSurface.length > 0)
                root.openVisualSource(root.visualSelectedSurface)
            else
                root.openSettingsPage("EDITOR")
            return
        }
        if (id === "code.runCheck") {
            if (workspace && workspace.runCodeCheck)
                workspace.runCodeCheck()
            return
        }
        if (id === "code.toggleLiveFeedback") {
            if (workspace && workspace.liveFeedbackEnabled !== undefined) {
                workspace.liveFeedbackEnabled = !workspace.liveFeedbackEnabled
                if (workspace.liveFeedbackEnabled && workspace.scheduleLiveAidAnalysis)
                    workspace.scheduleLiveAidAnalysis()
            }
            return
        }
        if (id === "workbench.openWallet") {
            root.openWallet()
            root.raiseFloatingPanel(walletPopup)
            if (root.walletX < 0) {
                root.walletX = Math.max(12, root.width - 346)
                root.walletY = 44
            }
            root.pullCryptoStatus()
            return
        }
        if (id.indexOf("quick.object.") === 0) {
            if (workspace && workspace.focusObject)
                workspace.focusObject(id.slice(13))
            return
        }
        if (id === "workbench.focusChat") {
            if (composer)
                composer.forceActiveFocus()
            return
        }
        if (id === "workbench.focusWorkspace") {
            if (workspace && workspace.forceActiveFocus)
                workspace.forceActiveFocus()
            return
        }
        if (id === "workbench.fullscreen") {
            root.toggleAppFullscreen()
            return
        }
        if (id === "workbench.reload") {
            root.requestShellReload()
            return
        }
        if (id.indexOf("workspace.") === 0) {
            var kind = id.slice(10)
            if (workspace && workspace.setHostKind
                    && root.workbenchHostEnabled(kind))
                workspace.setHostKind(kind)
            return
        }
        if (id.indexOf("engine.") === 0) {
            root.engineTarget = id.slice(7)
            root.persistDesktopSettings()
            return
        }
        if (id.indexOf("session.resume.") === 0) {
            root.resumeChatSessionFromPalette(id.slice(15))
        }
    }

    function floatingFocusCandidate(panel) {
        var target = root.activeFocusItem
        try {
            if (target && target.visible && target.enabled
                    && root.settingsContainsItem(root.contentItem, target)
                    && !root.settingsContainsItem(panel, target)) return target
        } catch (err) {}
        return null
    }

    function restoreFloatingFocus(panel, target, ownedFocus) {
        // Only logical focus in this exact scene; do not activate any window.
        if (!root.active || !ownedFocus || !target) return
        try {
            if (target.visible && target.enabled
                    && root.settingsContainsItem(root.contentItem, target)
                    && !root.settingsContainsItem(panel, target))
                target.forceActiveFocus(Qt.OtherFocusReason)
        } catch (err) {}
    }

    function openWallet() {
        if (!root.walletOpen)
            root.walletPreviousFocus = root.floatingFocusCandidate(walletPopup)
        root.walletOpen = true
    }

    function closeWallet() {
        var owned = root.settingsContainsItem(walletPopup, root.activeFocusItem)
        var target = root.walletPreviousFocus
        root.walletPreviousFocus = null
        root.walletOpen = false
        root.restoreFloatingFocus(walletPopup, target, owned)
    }

    function closeCommandPalette() {
        var owned = root.settingsContainsItem(commandPalette, root.activeFocusItem)
        var target = root.commandPalettePreviousFocus
        root.commandPalettePreviousFocus = null
        root.commandPaletteOpen = false
        root.restoreFloatingFocus(commandPalette, target, owned)
    }

    function openCommandPalette() {
        if (!root.commandPaletteOpen)
            root.commandPalettePreviousFocus = root.floatingFocusCandidate(commandPalette)
        commandPalette.statusMessage = ""
        root.commandPaletteMode = "COMMAND"
        root.commandPaletteOpen = false
        var catalogReady = root.refreshToolAdapterCatalog()
        root.commandPaletteOpen = true
        if (!catalogReady)
            commandPalette.statusMessage = "Verktygsreferenserna kunde inte läsas. De vanliga kommandona kan fortfarande användas."
        else
            commandPalette.statusMessage = "Läser verktygsreferenser…"
    }

    function openQuickOpen() {
        if (!root.commandPaletteOpen)
            root.commandPalettePreviousFocus = root.floatingFocusCandidate(commandPalette)
        commandPalette.statusMessage = ""
        root.commandPaletteMode = "QUICK_OPEN"
        root.commandPaletteOpen = false
        root.commandPaletteOpen = true
    }

    function colorHex(value) {
        var text = String(value || "")
        if (text.length === 9 && text.indexOf("#ff") === 0)
            return "#" + text.slice(3)
        if (text.length === 9 && text.indexOf("#FF") === 0)
            return "#" + text.slice(3)
        if (text.length >= 7 && text.charAt(0) === "#")
            return text.slice(0, 7)
        return text
    }

    function pullCryptoStatus() {
        if (!root.surfaceHost)
            return
        var raw = ""
        if (root.surfaceHost.cryptoRailStatus)
            raw = root.surfaceHost.cryptoRailStatus()
        else if (root.surfaceHost.cryptoStatus)
            raw = root.surfaceHost.cryptoStatus()
        else
            return
        if (raw === root.cryptoStatusJson)
            return
        root.cryptoStatusJson = raw
        root.applyCryptoWalletLabel()
    }

    function settingsContainsItem(container, item) {
        try {
            for (var depth = 0; item && depth < 128; ++depth) {
                if (item === container) return true
                item = item.parent
            }
        } catch (err) {}
        return false
    }

    function settingsReturnTarget() {
        var target = root.settingsPreviousFocus
        try {
            if (target && target.visible && target.enabled
                    && root.settingsContainsItem(root.contentItem, target)
                    && !root.settingsContainsItem(settingsPopup, target)) return target
        } catch (err) {}
        return null
    }

    function openSettings() {
        if (!root.settingsOpen) {
            var candidate = root.activeFocusItem
            root.settingsPreviousFocus = root.settingsContainsItem(root.contentItem, candidate)
                && !root.settingsContainsItem(settingsPopup, candidate) ? candidate : null
        }
        // Keep the legacy workspace state closed while Settings is a top-level
        // window. This also makes an in-flight QML reload harmless.
        if (workspace && workspace.closeSettings)
            workspace.closeSettings()
        if (!root.settingsMoved || root.settingsX < 0)
            root.positionSettingsPopup()
        root.settingsOpen = true
        root.raiseFloatingPanel(settingsPopup)
    }

    function closeSettings() {
        // Logical focus only, in this GG scene. An inactive/background window
        // and a subsequently focused sibling panel never trigger restoration.
        var ownedFocus = root.settingsContainsItem(settingsPopup, root.activeFocusItem)
        var target = root.settingsReturnTarget()
        root.settingsPreviousFocus = null
        root.settingsOpen = false
        if (workspace && workspace.closeSettings)
            workspace.closeSettings()
        if (root.active && ownedFocus && target) {
            try {
                if (target.visible && target.enabled
                        && root.settingsContainsItem(root.contentItem, target))
                    target.forceActiveFocus(Qt.OtherFocusReason)
            } catch (err) {}
        }
    }

    function toggleSettings() {
        root.settingsOpen ? root.closeSettings() : root.openSettings()
    }

    function positionSettingsPopup() {
        if (!settingsButton)
            return
        var anchor = settingsButton.mapToItem(
            root.contentItem,
            0,
            settingsButton.height
        )
        var popupWidth = settingsPopup ? settingsPopup.width : 760
        var popupHeight = settingsPopup ? settingsPopup.height : 700
        root.settingsX = Math.max(
            12,
            Math.min(root.width - popupWidth - 12, anchor.x - 12)
        )
        root.settingsY = Math.max(
            12,
            Math.min(root.height - popupHeight - 12, anchor.y + 8)
        )
    }

    Timer {
        objectName: "cryptoShellRefreshTimer"
        interval: root.cryptoStatus.refreshing === true
            || (root.cryptoStatus.wallet || {}).rpc_loading === true
            || String((root.cryptoStatus.ui_operation || {}).state || "") === "running" ? 1000 : 30000
        running: root.visible && root.visibility !== Window.Minimized
        repeat: true
        onTriggered: root.pullCryptoStatus()
    }

    Connections {
        target: root.surfaceHost
        ignoreUnknownSignals: true
        function onCryptoStatusUpdated(raw) {
            if (raw && raw !== root.cryptoStatusJson)
                root.cryptoStatusJson = raw
        }
    }

    function acceptDesktopSettingsReceipt(raw) {
        try {
            var receipt = JSON.parse(raw || "{}")
            if (receipt.schema !== "gg.desktop-settings.receipt.v1")
                throw new Error("INVALID_RECEIPT")
            root.desktopSettingsReceiptJson = raw
            root.desktopSettingsStatus = String(receipt.label || "OKÄND STATUS")
            root.desktopSettingsDetail = String(receipt.detail || "")
        } catch (err) {
            root.desktopSettingsStatus = "STATUSFEL"
            root.desktopSettingsDetail = "SETTINGS_RECEIPT_INVALID"
        }
    }

    function chooseBackgroundImage(value) {
        try {
            var result = JSON.parse(root.surfaceHost.desktopBackgroundSource(String(value || "")))
            if (!result.ok) {
                root.backgroundImageError = "Välj en lokal PNG, JPEG, WebP eller BMP. Den tidigare bilden är kvar."
                return false
            }
            root.backgroundImageError = ""
            root.backgroundImage = String(result.source || "")
            root.persistDesktopSettings()
            return true
        } catch (error) {
            root.backgroundImageError = "Bildvalet kunde inte kontrolleras. Den tidigare bilden är kvar."
            return false
        }
    }

    function persistDesktopSettings() {
        if (!root.surfaceHost || root.desktopSettingsHydrating)
            return ""
        try {
        var receipt = root.surfaceHost.saveDesktopSettingsWithStatus(JSON.stringify({
            "engineTarget": root.engineTarget,
            "reducedMotion": root.reducedMotion,
            "chatWidthRatio": root.alphaChatWidthRatio,
            "telemetryWidth": root.alphaTelemetryWidth,
            "utilityHeight": root.alphaUtilityHeight,
            "accentColor": root.colorHex(root.cyan),
            "paletteRoles": RuntimeTheme.GGTheme.normalizeOverrides(root.paletteRoles),
            "frameBorder": root.colorHex(root.frameBorder),
            "frameRadius": root.frameRadius,
            "showOpenTabInInput": root.showOpenTabInInput,
            "showInnerEditorChrome": root.showInnerEditorChrome,
            "showProductSourceTabs": root.showProductSourceTabs,
            "showDemoFixtures": root.alphaShowDemoFixtures,
            "desktopShell": root.desktopShell,
            "workspaceFolders": root.workspaceFolders || [],
            "workspaceTrusted": root.workspaceTrusted,
            "dataVaultFolders": root.dataVaultFolders,
            "backgroundImage": root.backgroundImage
        }))
        root.acceptDesktopSettingsReceipt(receipt)
        return receipt
        } catch (err) {
            root.desktopSettingsStatus = "SPARFEL"
            root.desktopSettingsDetail = "SETTINGS_SAVE_UNAVAILABLE"
            return ""
        }
    }

    function visualClone() {
        try {
            return JSON.parse(JSON.stringify(root.visualLayoutData || {}))
        } catch (err) {
            return {}
        }
    }

    function visualThemeObject(data, themeId) {
        var themes = data && data.themes ? data.themes : {}
        var id = String(themeId || (data ? data.activeTheme : ""))
        return themes[id] || null
    }

    function visualProfileObject(data, themeId, profileId) {
        var theme = root.visualThemeObject(data, themeId)
        if (!theme || !theme.profiles)
            return null
        var id = String(profileId || (data ? data.activeProfile : ""))
        return theme.profiles[id] || null
    }

    function visualProfileRows() {
        var revision = root.visualLayoutRevision
        var data = root.visualLayoutData || {}
        var theme = root.visualThemeObject(data, root.visualThemeId)
        var profiles = theme && theme.profiles ? theme.profiles : {}
        var rows = []
        for (var id in profiles) {
            var profile = profiles[id] || {}
            rows.push({
                "id": id,
                "name": String(profile.name || id),
                "locked": profile.locked !== false,
                "theme": root.visualThemeId
            })
        }
        return rows
    }

    function visualThemeRows() {
        var revision = root.visualLayoutRevision
        var data = root.visualLayoutData || {}
        var themes = data.themes || {}
        var rows = []
        for (var id in themes) {
            var theme = themes[id] || {}
            rows.push({
                "id": id,
                "name": String(theme.name || id),
                "profiles": theme.profiles
                    ? Object.keys(theme.profiles).length
                    : 0
            })
        }
        return rows
    }

    readonly property string visualProfilesJson: JSON.stringify(
        root.visualProfileRows()
    )
    readonly property string visualThemesJson: JSON.stringify(
        root.visualThemeRows()
    )
    readonly property string visualSurfaceRegistryJson: JSON.stringify(
        (root.visualLayoutData && root.visualLayoutData.surfaceRegistry)
            ? root.visualLayoutData.surfaceRegistry
            : []
    )

    function visualSurfaceEntry(surfaceId) {
        var revision = root.visualLayoutRevision
        var profile = root.visualProfileObject(
            root.visualLayoutData || {},
            root.visualThemeId,
            root.visualProfileId
        )
        var surfaces = profile && profile.surfaces ? profile.surfaces : {}
        return surfaces[String(surfaceId || "")] || {}
    }

    function visualSurfaceMetric(surfaceId, key, fallback) {
        var entry = root.visualSurfaceEntry(surfaceId)
        var value = entry[key]
        if (value === undefined || value === null)
            return fallback
        var number = Number(value)
        return isNaN(number) ? fallback : number
    }

    function visualSurfaceModel() {
        // The target references are live QML objects.  The registry metadata
        // remains in the backend state; this list only joins metadata to the
        // objects that are already rendered by Main.qml.
        return [
            { "surfaceId": "chat", "title": "Chat", "target": chatSurface },
            { "surfaceId": "workspace", "title": "Workspace", "target": workspaceLoader },
            { "surfaceId": "utility", "title": "Media / Utilities", "target": utilitySurface },
            { "surfaceId": "telemetry", "title": "Telemetry", "target": telemetry },
            { "surfaceId": "wallet", "title": "Wallet", "target": walletPopup },
            { "surfaceId": "settings", "title": "Settings", "target": settingsPopup }
        ]
    }

    function applyVisualThemeTokens(data) {
        var theme = root.visualThemeObject(data, root.visualThemeId)
        var tokens = theme && theme.tokens ? theme.tokens : {}
        if (tokens.canvas)
            root.canvas = String(tokens.canvas)
        if (tokens.surface)
            root.surface = String(tokens.surface)
        if (tokens.accent)
            root.cyan = String(tokens.accent)
        if (tokens.frameBorder)
            root.frameBorder = String(tokens.frameBorder)
        if (tokens.frameRadius !== undefined)
            root.frameRadius = Number(tokens.frameRadius)
    }

    function applyVisualTarget(surfaceId, target, entry) {
        if (!target || !entry)
            return
        if (target.visualOffsetX !== undefined) {
            target.visualOffsetX = Number(entry.offsetX || 0)
            target.visualOffsetY = Number(entry.offsetY || 0)
            target.visualScale = Number(entry.scale || 1)
        }
        // Popup width/height are bound to visualSurfaceMetric in their Main
        // instances.  Keep those bindings intact; changing the profile below
        // is enough to update them.
        if (surfaceId === "wallet") {
            root.walletX = Number(entry.x === undefined ? -1 : entry.x)
            root.walletY = Number(entry.y === undefined ? -1 : entry.y)
        } else if (surfaceId === "settings") {
            root.settingsX = Number(entry.x === undefined ? -1 : entry.x)
            root.settingsY = Number(entry.y === undefined ? -1 : entry.y)
            root.settingsMoved = root.settingsX >= 0 || root.settingsY >= 0
        }
    }

    function applyVisualProfile() {
        var data = root.visualLayoutData || {}
        var profile = root.visualProfileObject(
            data,
            root.visualThemeId,
            root.visualProfileId
        )
        if (!profile)
            return
        root.visualLayoutLocked = profile.locked !== false
        root.visualEditorMode = String(profile.editorMode || "NORMAL")
        root.visualSelectedSurface = String(profile.sourceSurface || "")
        var surfaces = profile.surfaces || {}
        root.applyVisualTarget("chat", chatSurface, surfaces.chat || {})
        root.applyVisualTarget("workspace", workspaceLoader, surfaces.workspace || {})
        root.applyVisualTarget("utility", utilitySurface, surfaces.utility || {})
        root.applyVisualTarget("telemetry", telemetry, surfaces.telemetry || {})
        root.applyVisualTarget("wallet", walletPopup, surfaces.wallet || {})
        root.applyVisualTarget("settings", settingsPopup, surfaces.settings || {})
    }

    function commitVisualState(data, persistDesktop) {
        if (!data || !data.themes)
            return
        root.visualLayoutData = data
        root.visualThemeId = String(data.activeTheme || root.visualThemeId)
        root.visualProfileId = String(data.activeProfile || root.visualProfileId)
        root.visualLayoutRevision += 1
        root.applyVisualThemeTokens(data)
        root.applyVisualProfile()
        root.loadWorkbenchExtensions()
        if (!root.desktopSettingsHydrating && root.surfaceHost
                && root.surfaceHost.desktopSettingsStatus)
            root.acceptDesktopSettingsReceipt(root.surfaceHost.desktopSettingsStatus())
        if (persistDesktop)
            root.persistDesktopSettings()
        root.scheduleVisualLayoutSave()
    }

    function loadVisualLayoutState() {
        if (!root.surfaceHost || !root.surfaceHost.loadVisualLayoutState)
            return
        var raw = root.surfaceHost.loadVisualLayoutState()
        try {
            var data = JSON.parse(raw || "{}")
            if (data && data.themes) {
                root.visualStateReady = true
                root.commitVisualState(data, false)
                if (root.visualEditorMode === "SOURCE"
                        && root.visualSelectedSurface.length > 0) {
                    var sourceId = root.visualSelectedSurface
                    Qt.callLater(function() {
                        root.openVisualSource(sourceId)
                    })
                }
            }
        } catch (err) {
            root.visualStateReady = false
        }
    }

    function flushVisualLayoutSave() {
        if (!root.surfaceHost || !root.surfaceHost.saveVisualLayoutState)
            return
        var raw = root.surfaceHost.saveVisualLayoutState(
            JSON.stringify(root.visualLayoutData || {})
        )
        if (!raw)
            return
        try {
            var data = JSON.parse(raw)
            if (data && data.themes) {
                root.visualLayoutData = data
                root.visualThemeId = String(data.activeTheme || root.visualThemeId)
                root.visualProfileId = String(data.activeProfile || root.visualProfileId)
                root.visualLayoutRevision += 1
            }
        } catch (err) {
        }
    }

    function scheduleVisualLayoutSave() {
        if (visualSaveTimer)
            visualSaveTimer.restart()
    }

    function updateVisualProfile(mutator) {
        var data = root.visualClone()
        var profile = root.visualProfileObject(
            data,
            root.visualThemeId,
            root.visualProfileId
        )
        if (!profile || !mutator)
            return
        mutator(profile)
        root.commitVisualState(data, false)
    }

    function setVisualTheme(themeId) {
        var data = root.visualClone()
        var id = String(themeId || "").trim().toLowerCase()
        if (!data.themes || !data.themes[id])
            return
        var theme = data.themes[id]
        var profiles = theme.profiles || {}
        var nextProfile = profiles[root.visualProfileId]
            ? root.visualProfileId
            : (profiles.standard ? "standard" : Object.keys(profiles)[0])
        data.activeTheme = id
        data.activeProfile = nextProfile
        root.commitVisualState(data, true)
        root.flushVisualLayoutSave()
    }

    function saveVisualThemeAs(themeId) {
        var id = String(themeId || "").trim().toLowerCase()
            .replace(/\s+/g, "-")
        if (!/^[a-z][a-z0-9._-]{0,47}$/.test(id))
            return
        var data = root.visualClone()
        var source = root.visualThemeObject(data, root.visualThemeId)
        var sourceThemeId = root.visualThemeId
        if (!source || !data.themes)
            return
        data.themes[id] = root.visualCloneObject(source)
        data.themes[id].name = id
        data.activeTheme = id
        data.activeProfile = root.visualProfileId
        if (!data.themes[id].profiles[data.activeProfile])
            data.activeProfile = "standard"
        root.commitVisualState(data, true)
        root.flushVisualLayoutSave()
        root.copyWorkbenchThemeExtensions(
            sourceThemeId,
            id,
            root.visualProfileId
        )
    }

    function setVisualProfile(profileId) {
        var data = root.visualClone()
        var theme = root.visualThemeObject(data, root.visualThemeId)
        var id = String(profileId || "").trim().toLowerCase()
        if (!theme || !theme.profiles || !theme.profiles[id])
            return
        data.activeProfile = id
        root.commitVisualState(data, false)
        root.flushVisualLayoutSave()
    }

    function saveVisualProfileAs(profileId) {
        var id = String(profileId || "").trim().toLowerCase()
            .replace(/\s+/g, "-")
        if (!/^[a-z][a-z0-9._-]{0,47}$/.test(id))
            return
        var data = root.visualClone()
        var theme = root.visualThemeObject(data, root.visualThemeId)
        var source = root.visualProfileObject(
            data,
            root.visualThemeId,
            root.visualProfileId
        )
        if (!theme || !source)
            return
        var sourceProfileId = root.visualProfileId
        theme.profiles = theme.profiles || {}
        theme.profiles[id] = root.visualCloneObject(source)
        theme.profiles[id].name = id
        data.activeProfile = id
        root.commitVisualState(data, false)
        root.flushVisualLayoutSave()
        root.copyWorkbenchProfileExtensions(sourceProfileId, id)
    }

    function visualCloneObject(value) {
        try {
            return JSON.parse(JSON.stringify(value || {}))
        } catch (err) {
            return {}
        }
    }

    function resetVisualProfile() {
        var data = root.visualClone()
        var theme = root.visualThemeObject(data, root.visualThemeId)
        if (!theme || !theme.profiles || !theme.profiles.standard)
            return
        var profileName = String(
            (theme.profiles[root.visualProfileId] || {}).name
                || root.visualProfileId
        )
        theme.profiles[root.visualProfileId] = root.visualCloneObject(
            theme.profiles.standard
        )
        theme.profiles[root.visualProfileId].name = profileName
        data.activeProfile = root.visualProfileId
        root.commitVisualState(data, false)
        root.flushVisualLayoutSave()
        root.resetWorkbenchExtensions()
        if (root.settingsOpen)
            Qt.callLater(root.positionSettingsPopup)
    }

    function resetVisualStandard() {
        if (root.surfaceHost && root.surfaceHost.resetVisualLayoutState) {
            var raw = root.surfaceHost.resetVisualLayoutState()
            try {
                var data = JSON.parse(raw || "{}")
                root.walletX = -1
                root.walletY = -1
                root.settingsX = -1
                root.settingsY = -1
                root.settingsMoved = false
                root.commitVisualState(data, true)
                root.resetWorkbenchExtensions()
                if (root.settingsOpen)
                    Qt.callLater(root.positionSettingsPopup)
                return
            } catch (err) {
            }
        }
    }

    function selectVisualSurface(surfaceId) {
        var id = String(surfaceId || "")
        var registry = root.visualLayoutData
            ? root.visualLayoutData.surfaceRegistry || []
            : []
        var found = false
        for (var i = 0; i < registry.length; i++) {
            if (String(registry[i].id || "") === id) {
                found = true
                break
            }
        }
        if (!found)
            return
        var entry = root.visualSurfaceEntry(id)
        if (!entry || !root.visualLayoutData)
            return
        root.visualSelectedSurface = id
        root.updateVisualProfile(function(profile) {
            profile.sourceSurface = id
        })
    }

    function openVisualSource(surfaceId) {
        var id = String(surfaceId || "").trim()
        if (!id)
            return
        root.selectVisualSurface(id)
        if (root.visualSelectedSurface !== id)
            return
        if (id === "wallet") {
            root.openWallet()
            root.raiseFloatingPanel(walletPopup)
        } else if (id === "settings") {
            root.openSettings()
            root.raiseFloatingPanel(settingsPopup)
        }
        root.visualEditorMode = "SOURCE"
        root.updateVisualProfile(function(profile) {
            profile.editorMode = "SOURCE"
            profile.sourceSurface = id
        })
        if (settingsPopup && root.settingsOpen)
            settingsPopup.page = "EDITOR"
        if (!root.surfaceHost || !root.surfaceHost.loadVisualSource)
            return
        // Profile/theme selection may still be in the short debounce window.
        // Flush it before reading a profile-local source buffer.
        root.flushVisualLayoutSave()
        var raw = root.surfaceHost.loadVisualSource(
            id,
            root.visualThemeId,
            root.visualProfileId
        )
        try {
            var payload = JSON.parse(raw || "{}")
            root.visualSourceText = String(payload.source || "")
            root.visualSourcePath = String(payload.relativePath || "")
            root.visualSourceStatus = payload.status === "PASS"
                ? (payload.isBuffer ? "BUFFER" : "DISK")
                : String(payload.status || "FAIL")
        } catch (err) {
            root.visualSourceStatus = "FAIL"
        }
    }

    function closeVisualSource() {
        root.visualEditorMode = "NORMAL"
        root.updateVisualProfile(function(profile) {
            profile.editorMode = "NORMAL"
        })
        root.flushVisualLayoutSave()
    }

    function saveVisualSource(source) {
        var id = root.visualSelectedSurface
        if (!id || !root.surfaceHost || !root.surfaceHost.saveVisualSourceBuffer)
            return
        root.flushVisualLayoutSave()
        var raw = root.surfaceHost.saveVisualSourceBuffer(
            id,
            root.visualThemeId,
            root.visualProfileId,
            String(source || "")
        )
        try {
            var payload = JSON.parse(raw || "{}")
            root.visualSourceText = String(source || "")
            root.visualSourceStatus = String(payload.status || "FAIL")
            if (payload.status === "BUFFER_SAVED") {
                root.updateVisualProfile(function(profile) {
                    if (profile.surfaces && profile.surfaces[id])
                        profile.surfaces[id].sourceBuffer = String(source || "")
                })
                root.flushVisualLayoutSave()
            }
        } catch (err) {
            root.visualSourceStatus = "FAIL"
        }
    }

    function moveVisualSurface(surfaceId, dx, dy) {
        var id = String(surfaceId || "")
        var target = null
        if (id === "chat") target = chatSurface
        else if (id === "workspace") target = workspaceLoader
        else if (id === "utility") target = utilitySurface
        else if (id === "telemetry") target = telemetry
        else if (id === "wallet") target = walletPopup
        else if (id === "settings") target = settingsPopup
        if (!target)
            return
        var entry = root.visualSurfaceEntry(id)
        root.updateVisualProfile(function(profile) {
            var surface = profile.surfaces[id]
            if (!surface)
                return
            if (id === "wallet" || id === "settings") {
                var x = Number(surface.x)
                var y = Number(surface.y)
                if (x < 0) {
                    var point = target.mapToItem(root.contentItem, 0, 0)
                    x = point.x
                }
                if (y < 0) {
                    var pointY = target.mapToItem(root.contentItem, 0, 0)
                    y = pointY.y
                }
                surface.x = Math.max(0, x + Number(dx || 0))
                surface.y = Math.max(0, y + Number(dy || 0))
                if (id === "wallet") {
                    root.walletX = surface.x
                    root.walletY = surface.y
                } else {
                    root.settingsX = surface.x
                    root.settingsY = surface.y
                    root.settingsMoved = true
                }
            } else {
                surface.offsetX = Number(surface.offsetX || 0) + Number(dx || 0)
                surface.offsetY = Number(surface.offsetY || 0) + Number(dy || 0)
            }
        })
    }

    function resizeVisualSurface(surfaceId, corner, dx, dy) {
        var id = String(surfaceId || "")
        var amount = (Number(dx || 0) + Number(dy || 0)) / 2
        if (corner === "TOP_LEFT" || corner === "BOTTOM_LEFT")
            amount = -amount
        if (corner === "TOP_RIGHT" || corner === "BOTTOM_RIGHT")
            amount = amount
        root.updateVisualProfile(function(profile) {
            var surface = profile.surfaces[id]
            if (!surface)
                return
            if (id === "wallet" || id === "settings") {
                var currentWidth = Number(surface.width)
                if (currentWidth < 0)
                    currentWidth = id === "wallet" ? 328 : 760
                var currentHeight = Number(surface.height)
                if (currentHeight < 0)
                    currentHeight = id === "wallet" ? 360 : 620
                surface.width = Math.max(260, currentWidth + amount)
                surface.height = Math.max(260, currentHeight + amount)
            } else {
                surface.scale = Math.max(
                    0.45,
                    Math.min(2.5, Number(surface.scale || 1) + amount / 500)
                )
            }
        })
    }

    function handleVisualCommand(payload) {
        var parsed = {}
        try {
            parsed = JSON.parse(payload || "{}")
        } catch (err) {
            return
        }
        if (!parsed.valid) {
            root.openSettings()
            if (settingsPopup)
                settingsPopup.page = "EDITOR"
            return
        }
        var command = String(parsed.command || "")
        var action = String(parsed.action || "")
        if (command === "/theme") {
            if (action === "use")
                root.setVisualTheme(parsed.id)
            else if (action === "save")
                root.saveVisualThemeAs(parsed.id)
            root.openSettings()
            if (settingsPopup)
                settingsPopup.page = "PROFILES"
        } else if (command === "/profile") {
            if (action === "use")
                root.setVisualProfile(parsed.id)
            else if (action === "save")
                root.saveVisualProfileAs(parsed.id)
            else if (action === "reset")
                root.resetVisualProfile()
            root.openSettings()
            if (settingsPopup)
                settingsPopup.page = "PROFILES"
        } else if (command === "/layout") {
            if (action === "lock")
                root.setVisualLock(true)
            else if (action === "unlock")
                root.setVisualLock(false)
            else if (action === "reset")
                root.resetVisualStandard()
            root.openSettings()
            if (settingsPopup)
                settingsPopup.page = action === "surfaces"
                    ? "SURFACES"
                    : "EDITOR"
        } else if (command === "/source") {
            if (action === "close")
                root.closeVisualSource()
            else if (String(parsed.surface || "").length > 0)
                root.openVisualSource(parsed.surface)
            else {
                root.openSettings()
                if (settingsPopup)
                    settingsPopup.page = "EDITOR"
            }
        } else if (command === "/view") {
            if (action === "open" && workspace
                    && root.workbenchHostEnabled(parsed.kind)) {
                workspace.setHostKind(String(parsed.kind || "CODE"))
                root.closeSettings()
            } else {
                root.openSettingsPage("WORKSPACE")
            }
        } else if (command === "/engine") {
            if (action === "use") {
                root.engineTarget = String(parsed.target || root.engineTarget)
                root.persistDesktopSettings()
            } else {
                root.openSettingsPage("CHAT")
            }
        } else if (command === "/extension") {
            if (action === "enable" || action === "disable")
                root.setWorkbenchExtensionEnabled(
                    String(parsed.id || ""),
                    action === "enable"
                )
            root.openSettingsPage("EXTENSIONS")
        } else if (command === "/settings") {
            root.openSettingsPage(String(parsed.page || "APPEARANCE"))
        } else if (command === "/quickopen") {
            root.openQuickOpen()
        }
    }

    function setVisualLock(locked) {
        var value = Boolean(locked)
        root.visualLayoutLocked = value
        root.updateVisualProfile(function(profile) {
            profile.locked = value
        })
        root.flushVisualLayoutSave()
    }

    function setVisualEditorMode(mode) {
        var value = String(mode || "NORMAL").toUpperCase()
        if (value !== "SOURCE")
            value = "NORMAL"
        if (value === "SOURCE" && root.visualSelectedSurface.length > 0) {
            root.openVisualSource(root.visualSelectedSurface)
            return
        }
        root.visualEditorMode = value
        root.updateVisualProfile(function(profile) {
            profile.editorMode = value
        })
        root.flushVisualLayoutSave()
    }

    Timer {
        id: visualSaveTimer
        interval: 180
        repeat: false
        onTriggered: root.flushVisualLayoutSave()
    }

    function applyDesktopShellNow() {
        if (!root.surfaceHost || !root.surfaceHost.applyDesktopShell)
            return
        root.surfaceHost.applyDesktopShell(root.desktopShell)
    }

    function toggleAppFullscreen() {
        if (root.surfaceHost && root.surfaceHost.prepareWindowModeChange)
            root.surfaceHost.prepareWindowModeChange()
        root.appFullscreen = !root.appFullscreen
    }

    function toggleAppMaximized() {
        if (root.surfaceHost && root.surfaceHost.prepareWindowModeChange)
            root.surfaceHost.prepareWindowModeChange()
        if (root.appFullscreen) {
            root.appFullscreen = false
            return
        }
        if (root.desktopShell) {
            root.desktopShell = false
            return
        }
        if (root.visibility === Window.Maximized) {
            root.showNormal()
            // A window first shown maximized may have no saved normal size yet.
            if (root.width < root.minimumWidth)
                root.width = Math.max(root.minimumWidth, 1280)
            if (root.height < root.minimumHeight)
                root.height = Math.max(root.minimumHeight, 800)
        } else {
            root.showMaximized()
        }
    }

    title: "GG AI Desktop · Alpha"
    width: 1280
    height: 800
    minimumWidth: 820
    minimumHeight: 620
    // The frame's legend row supplies the window title and controls in all modes.
    flags: Qt.Window | Qt.FramelessWindowHint
        | (root.desktopShell && !root.appFullscreen
           ? Qt.WindowStaysOnBottomHint : 0)
    visibility: root.appFullscreen
        ? Window.FullScreen
        : (root.desktopShell ? Window.Windowed : Window.Maximized)
    color: root.canvas
    background: DesktopBackground {
        id: desktopBackgroundLayer
        imageSource: root.backgroundImage
        baseColor: root.canvas
    }
    font.family: "monospace"

    ListModel {
        id: chatModel

        ListElement {
            authorLabel: "GG SYSTEM"
            nodeKind: "BASELINE"
            bodyText: "Local alpha is ready. @current follows the active real Workspace object. Local Chat Bridge is connected."
            contextReference: "@workspace"
            provenanceClass: "REAL_UI_STATE"
            stateLabel: "READY"
            laneOffset: 0
            taskId: ""
            workStagesJson: ""
            workCardsJson: ""
        }
    }

    function upsertAutonomyNode(
        taskId,
        phase,
        stateLabel,
        stageText,
        contextReference
    ) {
        for (var i = chatModel.count - 1; i >= 0; --i) {
            var item = chatModel.get(i)

            if (item.nodeKind === "AUTONOMY" && item.taskId === taskId) {
                var current = {}

                if (item.workStagesJson && item.workStagesJson.length > 0)
                    current = JSON.parse(item.workStagesJson)

                current[phase] = {
                    "phase": phase,
                    "state": stateLabel,
                    "text": stageText
                }

                chatModel.setProperty(
                    i,
                    "workStagesJson",
                    JSON.stringify(current)
                )
                chatModel.setProperty(i, "stateLabel", stateLabel)
                return
            }
        }

        var first = {}

        first[phase] = {
            "phase": phase,
            "state": stateLabel,
            "text": stageText
        }

        chatModel.append({
            "authorLabel": "GG AI",
            "nodeKind": "AUTONOMY",
            "bodyText": "",
            "contextReference": contextReference,
            "provenanceClass": "REAL_UI_STATE",
            "stateLabel": stateLabel,
            "laneOffset": 28,
            "taskId": taskId,
            "workStagesJson": JSON.stringify(first)
        })

        root.scrollChatToLatest()
    }

    function boundedContextString(value, maximum) {
        if (value === undefined || value === null)
            return ""

        return String(value).slice(0, maximum)
    }

    function buildContextSnapshotJson() {
        var workspaceSnapshot = workspace
            ? workspace.contextSnapshot(32)
            : {}
        var recentChat = []
        var start = Math.max(
            0,
            chatModel.count - 12
        )

        for (var i = start; i < chatModel.count; ++i) {
            var item = chatModel.get(i)

            recentChat.push({
                "authorLabel": root.boundedContextString(
                    item.authorLabel,
                    1024
                ),
                "nodeKind": root.boundedContextString(
                    item.nodeKind,
                    1024
                ),
                "bodyText": root.boundedContextString(
                    item.bodyText,
                    2000
                ),
                "contextReference": root.boundedContextString(
                    item.contextReference,
                    1024
                ),
                "provenanceClass": root.boundedContextString(
                    item.provenanceClass,
                    1024
                )
            })
        }

        return JSON.stringify({
            "schema": "gg.workbench.context-snapshot.v1",
            "workspace": {currentIndex:workspaceSnapshot.currentIndex === undefined ? -1 : workspaceSnapshot.currentIndex,
                          currentObjectId:String(workspaceSnapshot.currentObjectId || ""),
                          objects:workspaceSnapshot.objects || []},
            "recentChat": recentChat
        })
    }

    function parseWorkCards(raw) {
        if (raw === undefined || raw === null || String(raw).length === 0)
            return []

        try {
            var parsed = JSON.parse(String(raw))
            if (parsed !== null && typeof parsed === "object" && parsed.length !== undefined)
                return parsed
        } catch (parseError) {
            return []
        }

        return []
    }

    function beginGrokWorkerStream(requestId, contextReference) {
        for (var i = chatModel.count - 1; i >= 0; --i) {
            var existing = chatModel.get(i)
            if (
                existing.nodeKind === "GROK_STREAM"
                && existing.taskId === requestId
            )
                return
        }

        var streamContext = contextReference
        if (workspace && workspace.currentObjectTitle.length > 0)
            streamContext = contextReference
                + " · "
                + workspace.currentObjectTitle

        chatModel.append({
            "authorLabel": "GG AI",
            "nodeKind": "GROK_STREAM",
            "bodyText": "",
            "contextReference": streamContext,
            "provenanceClass": "REAL_UI_STATE",
            "stateLabel": "STARTING",
            "laneOffset": 28,
            "taskId": requestId,
            "workStagesJson": "",
            "workCardsJson": "[]"
        })
        root.scrollChatToLatest()
    }

    function chatFenceLooksLikeShell(body) {
        var text = String(body || "").replace(/^\s+/, "")
        if (text.length === 0)
            return false
        if (text.indexOf("$ ") === 0)
            return true
        var first = text.split(" ")[0]
        return (
            first === "echo"
            || first === "pwd"
            || first === "date"
            || first === "ls"
            || first === "cat"
            || first === "cd"
        )
    }

    function chatFenceIsEditorCode(lang) {
        var name = String(lang || "").toLowerCase()
        return (
            name === "qml"
            || name === "javascript"
            || name === "js"
            || name === "typescript"
            || name === "ts"
            || name === "python"
            || name === "py"
            || name === "json"
            || name === "css"
            || name === "html"
            || name === "php"
            || name === "c"
            || name === "cpp"
            || name === "h"
            || name === "rs"
            || name === "rust"
            || name === "go"
            || name === "java"
            || name === "xml"
            || name === "yaml"
            || name === "yml"
            || name === "sql"
            || name === "lua"
            || name === "vue"
        )
    }

    function extractEditorCodeFence(kind, title, text) {
        var body = String(text || "")
        var label = String(title || "").toLowerCase()
        if (kind === "stdout" || kind === "thought" || kind === "error")
            return ""
        if (label === "diff")
            return root.diffAddedSource(body)
        if (
            label === "terminal"
            || label.indexOf("read") === 0
            || label.indexOf("grep") === 0
        )
            return ""
        var rest = body
        var last = ""
        while (rest.length > 0) {
            var start = rest.indexOf("```")
            if (start < 0)
                break
            var after = rest.slice(start + 3)
            var nl = after.indexOf("\n")
            if (nl < 0)
                break
            var lang = after.slice(0, nl).trim()
            var tail = after.slice(nl + 1)
            var closer = tail.indexOf("```")
            if (closer < 0)
                break
            var chunk = tail.slice(0, closer).replace(/\s+$/, "")
            if (lang.toLowerCase() === "diff") {
                var added = root.diffAddedSource(chunk)
                if (added.length > 0)
                    last = added
            } else if (
                chunk.length > 0
                && root.chatFenceIsEditorCode(lang)
                && !root.chatFenceLooksLikeShell(chunk)
            )
                last = chunk
            rest = tail.slice(closer + 3)
        }
        if (last.length > 0)
            return last
        if (
            kind === "code"
            && body.indexOf("function") >= 0
            && !root.chatFenceLooksLikeShell(body)
        )
            return body
        return ""
    }

    function diffAddedSource(body) {
        var lines = String(body || "").split("\n")
        var added = []
        for (var i = 0; i < lines.length; ++i) {
            var line = lines[i]
            if (
                line.indexOf("+++") === 0
                || line.indexOf("---") === 0
                || line.indexOf("@@") === 0
            )
                continue
            if (line.charAt(0) === "+")
                added.push(line.slice(1))
        }
        return added.join("\n").replace(/\s+$/, "")
    }

    function applyChatFenceToScratch(kind, title, text) {
        var source = root.extractEditorCodeFence(kind, title, text)
        if (source.length === 0)
            return false
        if (workspace && workspace.applyChatCodeToCurrent)
            return workspace.applyChatCodeToCurrent(source)
        return false
    }

    function upsertGrokWorkerCard(
        requestId,
        cardId,
        kind,
        title,
        text,
        state
    ) {
        for (var i = chatModel.count - 1; i >= 0; --i) {
            var item = chatModel.get(i)
            if (
                !root.isGrokStreamNode(item.nodeKind)
                || item.taskId !== requestId
            )
                continue

            var cards = root.parseWorkCards(item.workCardsJson)
            var found = false
            var card = {
                "id": cardId,
                "kind": kind,
                "title": title,
                "text": text,
                "state": state
            }

            for (var j = 0; j < cards.length; ++j) {
                if (String(cards[j].id) === String(cardId)) {
                    var previousTitle = String(cards[j].title || "")
                    if (
                        (
                            String(title || "") === "tool"
                            || String(title || "").length === 0
                        )
                        && previousTitle.length > 0
                        && previousTitle !== "tool"
                    )
                        card.title = previousTitle
                    cards[j] = card
                    found = true
                    break
                }
            }

            if (!found)
                cards.push(card)

            chatModel.setProperty(
                i,
                "workCardsJson",
                JSON.stringify(cards)
            )
            chatModel.setProperty(i, "stateLabel", state)
            root.applyChatFenceToScratch(kind, title, text)
            root.scrollChatToLatest()
            return true
        }

        return false
    }

    function updateGrokWorkerState(requestId, stateLabel) {
        for (var i = chatModel.count - 1; i >= 0; --i) {
            var item = chatModel.get(i)
            if (
                root.isGrokStreamNode(item.nodeKind)
                && item.taskId === requestId
            ) {
                chatModel.setProperty(i, "stateLabel", stateLabel)
                return true
            }
        }

        return false
    }

    function beginStreamingResponse(requestId, contextReference) {
        for (var i = chatModel.count - 1; i >= 0; --i) {
            var existing = chatModel.get(i)
            if (
                root.isGrokStreamNode(existing.nodeKind)
                && existing.taskId === requestId
            )
                return
        }

        var streamContext = contextReference
        if (workspace && workspace.currentObjectTitle.length > 0)
            streamContext = contextReference
                + " · "
                + workspace.currentObjectTitle

        chatModel.append({
            "authorLabel": "GG AI",
            "nodeKind": "STREAM",
            "bodyText": "",
            "contextReference": streamContext,
            "provenanceClass": "REAL_UI_STATE",
            "stateLabel": "STARTING",
            "laneOffset": 28,
            "taskId": requestId,
            "workStagesJson": "",
            "workCardsJson": "[]"
        })
        root.scrollChatToLatest()
    }

    function updateStreamingResponse(requestId, bodyText, stateLabel) {
        for (var i = chatModel.count - 1; i >= 0; --i) {
            var item = chatModel.get(i)
            if (
                item.taskId !== requestId
                || (
                    item.nodeKind !== "RESPONSE"
                    && !root.isGrokStreamNode(item.nodeKind)
                )
            )
                continue
            chatModel.setProperty(i, "bodyText", bodyText)
            chatModel.setProperty(i, "stateLabel", stateLabel)
            root.scrollChatToLatest()
            return true
        }
        return false
    }

  function appendRealNode(
        authorLabel,
        nodeKind,
        bodyText,
        contextReference,
        stateLabel,
        laneOffset,
        taskId
    ) {
        chatModel.append({
            "authorLabel": authorLabel,
            "nodeKind": nodeKind,
            "bodyText": bodyText,
            "contextReference": contextReference,
            "provenanceClass": "REAL_UI_STATE",
            "stateLabel": stateLabel,
            "laneOffset": laneOffset,
            "taskId": taskId || ""
        })
        root.scrollChatToLatest()
    }

    function isUserChatNode(kind) {
        return kind === "REQUEST"
    }

    function isAiSpeechNode(kind) {
        return kind === "RESPONSE"
    }

    function isActivityNode(kind) {
        return kind !== "REQUEST"
            && kind !== "RESPONSE"
            && kind !== "TOOL"
            && kind !== "GROK_STREAM"
            && kind !== "STREAM"
    }

    function isToolNode(kind) {
        return kind === "TOOL"
    }

    function isGrokStreamNode(kind) {
        return kind === "GROK_STREAM" || kind === "STREAM"
    }

    function countNodeKind(kind) {
        var total = 0
        for (var i = 0; i < chatModel.count; ++i) {
            if (chatModel.get(i).nodeKind === kind)
                total += 1
        }
        return total
    }

    function activeWorkState() {
        if (!root.bridgeBusy)
            return ""

        for (var i = chatModel.count - 1; i >= 0; --i) {
            var item = chatModel.get(i)
            if (
                item.taskId === root.activeTaskId
                && item.stateLabel
                && item.stateLabel.length > 0
            )
                return item.stateLabel
        }

        return "RUNNING"
    }

    function activeWorkLabel() {
        if (!root.bridgeBusy)
            return ""

        var state = root.activeWorkState()
        for (var i = chatModel.count - 1; i >= 0; --i) {
            var item = chatModel.get(i)
            if (item.taskId !== root.activeTaskId)
                continue

            if (root.isGrokStreamNode(item.nodeKind)) {
                var cards = root.parseWorkCards(item.workCardsJson)
                for (var j = cards.length - 1; j >= 0; --j) {
                    var card = cards[j]
                    var kind = String(card.kind || "")
                    if (kind === "end" || kind === "user")
                        continue
                    var title = String(card.title || "")
                    if (kind === "thought")
                        return "Thinking"
                    if (kind === "text")
                        return "Writing"
                    if (
                        kind === "tool_call"
                        || kind === "tool_call_update"
                    ) {
                        if (title.length > 0)
                            return title
                        return "Working"
                    }
                    if (kind === "stdout")
                        return "Terminal"
                }
            }

            if (item.nodeKind === "RESPONSE") {
                if (state === "STARTING")
                    return "Starting"
                if (state === "GENERATING")
                    return "Waiting for response"
                if (state === "STREAMING")
                    return "Writing"
                if (state === "RUNNING")
                    return "Working"
            }
            break
        }

        if (state === "STARTING")
            return "Starting"
        if (state === "GENERATING" || state === "WAITING")
            return "Waiting for response"
        if (state === "STREAMING")
            return "Writing"
        if (state === "STOPPING")
            return "Stopping"
        return state.length > 0 ? state : "Working"
    }

    function latestKindState(kind) {
        for (var i = chatModel.count - 1; i >= 0; --i) {
            var item = chatModel.get(i)
            if (item.nodeKind === kind)
                return item.stateLabel || kind
        }
        return "EMPTY"
    }

    function liveAidWorkVisible() {
        if (!workspace)
            return false
        if (
            !workspace.editorLoaded
            || workspace.editorLanguage !== "qml"
        )
            return false

        if (workspace.postDraftBusy)
            return true

        if (
            workspace.preflightState === "RUNNING"
            || workspace.preflightState === "FAIL"
            || workspace.preflightState === "PASS"
        )
            return true

        if (
            workspace.repairState === "RUNNING"
            || workspace.repairState === "READY"
        )
            return true

        return false
    }

    function stickChatToLatest() {
        if (chatFlick.height <= 0)
            return
        chatFlick.contentY = Math.max(
            0,
            chatFlick.contentHeight - chatFlick.height
        )
    }

    function scrollChatToLatest() {
        // Keep a reader's manual position.  New streamed nodes may request a
        // tail update, but they must not silently yank the viewport back down
        // after the user has scrolled up to inspect an earlier message.
        if (!root.followChatTail)
            return
        root.stickChatToLatest()
        Qt.callLater(function() {
            if (root.followChatTail)
                root.stickChatToLatest()
        })
    }

    function setBridgeActivity(busy, taskId) {
        root.bridgeBusy = busy
        root.activeTaskId = busy ? taskId : ""
        if (busy) {
            root.followChatTail = true
            root.scrollChatToLatest()
        }
    }

    GgFrame { property string uiColorScope: "ui.widget.Main.GgFrame.1";
        id: topBar
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.leftMargin: 12
        anchors.rightMargin: 12
        anchors.topMargin: 12
        height: root.narrowLayout ? 82 : 54
        leftLegend: "GG AI DESKTOP · ALPHA"
        leftLegendSuffix: "· " + root.loadedPatchLabel
        leftLegendSuffixToolTip: root.loadedPatchSummary
        topGaps: [{start: windowChrome.controlsStart,
                   end: windowChrome.controlsStart + windowChrome.controlsWidth}]
        topRightReserved: width - windowChrome.controlsStart
        backgroundColor: root.surface
        borderColor: root.frameBorder
        radius: root.frameRadius
        padding: 12
        leftLegendColor: RuntimeTheme.GGTheme.bright

        Item {
            width: parent.width
            height: root.narrowLayout ? 54 : 22

            Row {
                id: topBarActions
                objectName: "topBarActionsRow"
                anchors.left: parent.left
                anchors.top: root.narrowLayout ? parent.top : undefined
                anchors.verticalCenter: root.narrowLayout ? undefined : parent.verticalCenter
                spacing: 14

                GGText { colorKey: "ui.Main.1";
                    text: "OBSIDIAN / LEDGER"
                    color: RuntimeTheme.GGTheme.text
                    font.family: "monospace"
                    font.pixelSize: 13
                }

                GGText { colorKey: "ui.Main.2";
                    text: "·"
                    color: RuntimeTheme.GGTheme.muted
                    font.family: "monospace"
                    font.pixelSize: 13
                }

                GGText { colorKey: "ui.Main.3";
                    visible: root.desktopShell
                    text: "DESKTOP"
                    color: RuntimeTheme.GGTheme.accent
                    font.family: "monospace"
                    font.pixelSize: 13
                    font.bold: true
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.desktopShell = false
                    }
                }

                GGText { colorKey: "ui.Main.4";
                    visible: root.desktopShell
                    text: "·"
                    color: RuntimeTheme.GGTheme.muted
                    font.family: "monospace"
                    font.pixelSize: 13
                }

                GGText { colorKey: "ui.Main.5";
                    id: settingsButton
                    objectName: "topBarSettingsButton"
                    text: "SETTINGS"
                    color: root.settingsOpen ? RuntimeTheme.GGTheme.bright : RuntimeTheme.GGTheme.text
                    font.family: "monospace"
                    font.pixelSize: 13
                    font.bold: root.settingsOpen

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.toggleSettings()
                    }
                }

                GGText { colorKey: "ui.Main.6";
                    text: "·"
                    color: RuntimeTheme.GGTheme.muted
                    font.family: "monospace"
                    font.pixelSize: 13
                }

                GGText { colorKey: "ui.Main.7";
                    id: commandPaletteButton
                    objectName: "topBarCommandPaletteButton"
                    text: "COMMANDS"
                    color: root.commandPaletteOpen ? RuntimeTheme.GGTheme.bright : RuntimeTheme.GGTheme.text
                    font.family: "monospace"
                    font.pixelSize: 13
                    font.bold: root.commandPaletteOpen

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.openCommandPalette()
                    }
                }

                GGText { colorKey: "ui.Main.8";
                    text: "·"
                    color: RuntimeTheme.GGTheme.muted
                    font.family: "monospace"
                    font.pixelSize: 13
                }

                GGText { colorKey: "ui.Main.9";
                    id: reloadButton
                    objectName: "topBarReloadButton"
                    text: "RELOAD"
                    color: RuntimeTheme.GGTheme.text
                    font.family: "monospace"
                    font.pixelSize: 13

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.requestShellReload()
                    }
                }

                GGText { colorKey: "ui.Main.10";
                    text: "·"
                    color: RuntimeTheme.GGTheme.muted
                    font.family: "monospace"
                    font.pixelSize: 13
                }

                GGText { colorKey: "ui.Main.11";
                    id: fullscreenButton
                    objectName: "topBarFullscreenButton"
                    text: root.appFullscreen ? "EXIT FULLSCREEN" : "FULLSCREEN"
                    color: root.appFullscreen ? root.amber : RuntimeTheme.GGTheme.text
                    font.family: "monospace"
                    font.pixelSize: 13
                    font.bold: root.appFullscreen

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.toggleAppFullscreen()
                    }
                }
            }

            Row {
                objectName: "topBarPaneRow"
                visible: root.narrowLayout
                anchors.left: parent.left
                anchors.bottom: parent.bottom
                spacing: 6

                GgButton { property string uiColorScope: "ui.control.Main.1";
                    text: "CHAT"
                    checkable: true
                    checked: root.narrowPane === "CHAT"
                    onClicked: root.narrowPane = "CHAT"
                }

                GgButton { property string uiColorScope: "ui.control.Main.2";
                    text: "WORKSPACE"
                    checkable: true
                    checked: root.narrowPane === "WORKSPACE"
                    onClicked: root.narrowPane = "WORKSPACE"
                }

                GgButton {
                    objectName: "narrowDataVaultButton"
                    text: "DATAVALV"
                    onClicked: dataVaultPopup.open()
                }
            }

            GgButton {
                objectName: "compactDataVaultButton"
                visible: root.compactTelemetry && !root.narrowLayout
                anchors.left: topBarActions.right
                anchors.leftMargin: 14
                anchors.verticalCenter: parent.verticalCenter
                height: 22
                text: "DATAVALV"
                onClicked: dataVaultPopup.open()
            }

            Row {
                objectName: "topBarStatusRow"
                anchors.right: parent.right
                anchors.bottom: root.narrowLayout ? parent.bottom : undefined
                anchors.verticalCenter: root.narrowLayout ? undefined : parent.verticalCenter
                spacing: 16

                GGText { colorKey: "ui.Main.12";
                    objectName: "liveEyesIndicator"
                    visible: root.liveEyes.state !== "off"
                    text: EyesStatus.title(root.liveEyes)
                    textFormat: Text.PlainText
                    color: EyesStatus.fresh(root.liveEyes) ? root.green : root.amber
                    font.family: "monospace"
                    font.pixelSize: 13
                    ToolTip.visible: eyesStopArea.containsMouse
                    ToolTip.text: EyesStatus.tooltip(root.liveEyes)
                    MouseArea {
                        id: eyesStopArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if (root.surfaceHost && root.surfaceHost.liveVisionStop)
                                root.surfaceHost.liveVisionStop()
                        }
                    }
                }

                GGText { colorKey: "ui.Main.13";
                    text: "LOCAL · ALPHA"
                    color: RuntimeTheme.GGTheme.accent
                    font.family: "monospace"
                    font.pixelSize: 13
                }

                Item {
                    objectName: "topBarWalletChip"
                    width: walletChipRow.width
                    height: walletChipRow.height
                    readonly property string walletShort: {
                        try {
                            var w = root.cryptoStatus.wallet || {}
                            var key = String(w.pubkey || "")
                            if (key.length >= 8)
                                return key.slice(0, 4) + "…" + key.slice(-4)
                            if (key.length > 0)
                                return key
                        } catch (err) {
                        }
                        return ""
                    }
                    readonly property bool walletOn: walletShort.length > 0

                    Row {
                        id: walletChipRow
                        spacing: 0
                        GGText { colorKey: "ui.Main.14";
                            text: "WALLET"
                            color: walletChipRow.parent.walletOn ? root.green : RuntimeTheme.GGTheme.text
                            font.family: "monospace"
                            font.pixelSize: 13
                            font.bold: walletChipRow.parent.walletOn
                        }
                        GGText { colorKey: "ui.Main.15";
                            text: walletChipRow.parent.walletOn
                                ? (" · " + walletChipRow.parent.walletShort)
                                : " · DISCONNECTED"
                            color: walletChipRow.parent.walletOn ? RuntimeTheme.GGTheme.bright : RuntimeTheme.GGTheme.text
                            font.family: "monospace"
                            font.pixelSize: 13
                        }
                        GGText { colorKey: "ui.Main.16";
                            text: root.walletOpen ? "  ▴" : "  ▾"
                            color: walletChipRow.parent.walletOn ? root.green : RuntimeTheme.GGTheme.text
                            font.family: "monospace"
                            font.pixelSize: 13
                        }
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if (root.walletOpen) {
                                root.closeWallet()
                                return
                            }
                            root.openWallet()
                            root.raiseFloatingPanel(walletPopup)
                            if (root.walletOpen) {
                                if (root.walletX < 0) {
                                    root.walletX = Math.max(12, root.width - 346)
                                    root.walletY = 44
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    GgWindowChrome { property string uiColorScope: "ui.widget.Main.GgWindowChrome.4";
        id: windowChrome
        anchors.fill: parent
        z: 20000
        targetWindow: root
        titleFrame: topBar
        backgroundColor: root.surface
        foregroundColor: topBar.leftLegendColor
        desktopShell: root.desktopShell
        fullscreen: root.appFullscreen
        onWindowModeChangeRequested: {
            if (root.surfaceHost && root.surfaceHost.prepareWindowModeChange)
                root.surfaceHost.prepareWindowModeChange()
        }
        onMaximizeRequested: root.toggleAppMaximized()
    }

    Item {
        id: body
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: topBar.bottom
        anchors.bottom: parent.bottom
        anchors.leftMargin: 12
        anchors.rightMargin: 12
        anchors.bottomMargin: 12
        anchors.topMargin: 10

        Row {
            anchors.fill: parent
            spacing: 10

            Item {
                id: chatSurface
                objectName: "chatSurface"
                property real visualOffsetX: 0
                property real visualOffsetY: 0
                property real visualScale: 1
                transform: [
                    Translate {
                        x: chatSurface.visualOffsetX
                        y: chatSurface.visualOffsetY
                    },
                    Scale {
                        xScale: chatSurface.visualScale
                        yScale: chatSurface.visualScale
                    }
                ]
                visible: !root.narrowLayout || root.narrowPane === "CHAT"
                width: root.narrowLayout
                    ? body.width
                      : Math.max(
                          420,
                          body.width * root.alphaChatWidthRatio
                      )
                height: body.height
                // A1.2.1.1: GgFrame is visual chrome only.
                GgFrame { property string uiColorScope: "ui.widget.Main.GgFrame.5";
                    id: chatChrome
                    anchors.fill: parent
                    leftLegend: "CHAT · UNIVERSAL OPERATIONAL STREAM"
                    rightLegend: "BRIDGE · CONNECTED"
                    busy: root.bridgeBusy
                    backgroundColor: root.surface
                    borderColor: root.frameBorder
                    radius: root.frameRadius
                }

                GrokTuiHole { property string uiColorScope: "ui.widget.Main.GrokTuiHole.6";
                    id: grokTuiHost
                    objectName: "grokTuiHost"
                    terminalId: "ws.tui.grok"
                    visible: root.engineTarget === "GROK_TUI"
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.bottom: composer.top
                    anchors.leftMargin: chatChrome.padding
                    anchors.rightMargin: chatChrome.padding
                    anchors.topMargin: chatChrome.topChrome
                    anchors.bottomMargin: 0
                    surfaceHost: root.surfaceHost
                }

                GrokTuiHole { property string uiColorScope: "ui.widget.Main.GrokTuiHole.7";
                    id: gptTuiHost
                    objectName: "gptTuiHost"
                    terminalId: "ws.tui.gpt"
                    visible: root.engineTarget === "GPT_TUI" || root.engineTarget === "FLOW_TUI"
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.bottom: flowTuiHost.visible ? flowTuiHost.top : composer.top
                    anchors.leftMargin: chatChrome.padding
                    anchors.rightMargin: chatChrome.padding
                    anchors.topMargin: chatChrome.topChrome
                    anchors.bottomMargin: 0
                    surfaceHost: root.surfaceHost
                }

                FlowAssistantDock { property string uiColorScope: "ui.widget.Main.FlowTuiHole.8";
                    id: flowTuiHost
                    objectName: "flowTuiHost"
                    visible: root.engineTarget === "FLOW_TUI"
                        || (root.engineTarget === "GPT_TUI" && flowTuiHost.hasActivity)
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: composer.top
                    height: implicitHeight
                    anchors.leftMargin: chatChrome.padding
                    anchors.rightMargin: chatChrome.padding
                    anchors.topMargin: chatChrome.topChrome
                    anchors.bottomMargin: 0
                    surfaceHost: root.surfaceHost
                    onDetailsRequested: {
                        if (workspace && workspace.setHostKind)
                            workspace.setHostKind("FLOW")
                    }
                }

                Flickable {
                    id: chatFlick
                    objectName: "chatCockpit"
                    visible: root.engineTarget !== "GROK_TUI" && root.engineTarget !== "GPT_TUI" && root.engineTarget !== "FLOW_TUI"
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.bottom: chatStatusDock.top
                    anchors.leftMargin: 10
                    anchors.rightMargin: 10
                    anchors.topMargin: 14
                    anchors.bottomMargin: 8
                    clip: true
                    contentWidth: width
                    contentHeight: Math.max(
                        height,
                        streamWrap.height
                    )
                    enabled: visible
                    flickableDirection: Flickable.VerticalFlick
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.Main.GgScrollBar.9";
                        objectName: "chatScrollBar"
                        keepVisible: true
                        policy: chatFlick.visible
                            ? ScrollBar.AsNeeded
                            : ScrollBar.AlwaysOff
                    }
                    onContentHeightChanged: {
                        if (root.followChatTail)
                            root.stickChatToLatest()
                    }
                    onHeightChanged: {
                        if (root.followChatTail)
                            root.stickChatToLatest()
                    }
                    onContentYChanged: {
                        // Drop tail-follow as soon as a real drag moves the
                        // viewport away from the newest line.  This happens
                        // before the next streamed update can snap it back.
                        if (
                            chatFlick.moving
                            && chatFlick.contentY
                                + chatFlick.height
                                < chatFlick.contentHeight - 32
                        )
                            root.followChatTail = false
                    }
                    onMovementStarted: {
                        root.followChatTail = (
                            chatFlick.contentY
                            + chatFlick.height
                            >= chatFlick.contentHeight - 32
                        )
                    }
                    onMovementEnded: {
                        root.followChatTail = (
                            chatFlick.contentY
                            + chatFlick.height
                            >= chatFlick.contentHeight - 32
                        )
                    }

                    Item {
                        id: streamWrap
                        width: chatFlick.width
                        height: Math.max(
                            chatFlick.height,
                            streamColumn.implicitHeight + 16
                        )

                    Column {
                        id: streamColumn
                        objectName: "chatActivityStream"
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.bottom: parent.bottom
                        spacing: 8
                        onImplicitHeightChanged: {
                            if (root.followChatTail)
                                root.stickChatToLatest()
                        }

                        Repeater {
                            model: chatModel

                            delegate: Item {
                                id: streamDelegate
                                required property var model

                                width: streamColumn.width
                                height: Math.max(
                                    grokLoader.height,
                                    activityLoader.height,
                                    toolLoader.height,
                                    speechLoader.height
                                )

                                Loader {
                                    id: grokLoader
                                    width: Math.min(
                                        parent.width,
                                        parent.width * 0.92
                                    )
                                    height: item ? item.implicitHeight : 0
                                    active: root.isGrokStreamNode(
                                        streamDelegate.model.nodeKind
                                    )
                                    sourceComponent: Component {
                                        GrokWorkStream { property string uiColorScope: "ui.widget.Main.GrokWorkStream.10";
                                            width: grokLoader.width
                                            authorLabel: streamDelegate.model.authorLabel
                                            nodeKind: streamDelegate.model.nodeKind
                                            stateLabel: streamDelegate.model.stateLabel
                                            contextReference: streamDelegate.model.contextReference
                                            taskId: streamDelegate.model.taskId || ""
                                            workCardsJson: streamDelegate.model.workCardsJson || "[]"
                                            livePulse: root.bridgeBusy
                                                && streamDelegate.model.taskId === root.activeTaskId
                                            onImplicitHeightChanged: {
                                                if (root.followChatTail)
                                                    root.stickChatToLatest()
                                            }
                                        }
                                    }
                                }

                                Loader {
                                    id: activityLoader
                                    width: Math.min(
                                        parent.width,
                                        parent.width * 0.92
                                    )
                                    height: item ? item.implicitHeight : 0
                                    active: root.isActivityNode(
                                        streamDelegate.model.nodeKind
                                    )
                                    sourceComponent: Component {
                                        ChatActivityEvent { property string uiColorScope: "ui.widget.Main.ChatActivityEvent.11";
                                            width: activityLoader.width
                                            authorLabel: streamDelegate.model.authorLabel
                                            nodeKind: streamDelegate.model.nodeKind
                                            bodyText: streamDelegate.model.bodyText
                                            stateLabel: streamDelegate.model.stateLabel
                                            contextReference: streamDelegate.model.contextReference
                                            taskId: streamDelegate.model.taskId || ""
                                            workStagesJson: streamDelegate.model.workStagesJson || ""
                                            livePulse: root.bridgeBusy
                                                && streamDelegate.model.taskId === root.activeTaskId
                                        }
                                    }
                                }

                                Loader {
                                    id: toolLoader
                                    width: Math.min(
                                        parent.width,
                                        parent.width * 0.92
                                    )
                                    height: item ? item.implicitHeight : 0
                                    active: root.isToolNode(
                                        streamDelegate.model.nodeKind
                                    )
                                    sourceComponent: Component {
                                        WorkObject { property string uiColorScope: "ui.widget.Main.WorkObject.12";
                                            width: toolLoader.width
                                            objectType: {
                                                var body = String(
                                                    streamDelegate.model.bodyText || ""
                                                )
                                                if (body.indexOf("READ ") === 0)
                                                    return "CODE"
                                                return "TERMINAL"
                                            }
                                            title: {
                                                var body = String(
                                                    streamDelegate.model.bodyText || ""
                                                )
                                                if (body.indexOf("READ ") === 0)
                                                    return "read"
                                                if (body.indexOf("SEARCH ") === 0)
                                                    return "search"
                                                if (
                                                    body.indexOf("TEST ") === 0
                                                    || body.indexOf("RUN ") === 0
                                                )
                                                    return "terminal"
                                                return streamDelegate.model.taskId || "tool"
                                            }
                                            bodyText: streamDelegate.model.bodyText
                                            provenanceClass: "REAL_UI_STATE"
                                            activityState: streamDelegate.model.stateLabel
                                            realPercentage: -1
                                            contextReference: streamDelegate.model.contextReference
                                        }
                                    }
                                }

                                Loader {
                                    id: speechLoader
                                    width: parent.width
                                    height: item ? item.implicitHeight : 0
                                    active: root.isUserChatNode(
                                        streamDelegate.model.nodeKind
                                    )
                                        || root.isAiSpeechNode(
                                            streamDelegate.model.nodeKind
                                        )
                                    sourceComponent: Component {
                                        ChatNode { property string uiColorScope: "ui.widget.Main.ChatNode.13";
                                            authorLabel: streamDelegate.model.authorLabel
                                            nodeKind: streamDelegate.model.nodeKind
                                            bodyText: streamDelegate.model.bodyText
                                            contextReference: streamDelegate.model.contextReference
                                            provenanceClass: streamDelegate.model.provenanceClass
                                            stateLabel: streamDelegate.model.stateLabel
                                            laneOffset: 0
                                            taskId: streamDelegate.model.taskId || ""
                                            workStagesJson: streamDelegate.model.workStagesJson || ""
                                            maxBubbleWidth: Math.floor(
                                                streamDelegate.width * (
                                                    root.isUserChatNode(
                                                        streamDelegate.model.nodeKind
                                                    ) ? 0.78 : 0.92
                                                )
                                            )
                                            x: root.isUserChatNode(
                                                streamDelegate.model.nodeKind
                                            )
                                                ? streamDelegate.width - width
                                                : 0
                                            onImplicitHeightChanged: {
                                                if (root.followChatTail)
                                                    root.stickChatToLatest()
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        Item {
                            id: artifactRow
                            objectName: "chatArtifactPane"
                            width: parent.width
                            visible: root.liveAidWorkVisible()
                            height: visible
                                ? Math.max(
                                    180,
                                    chatLiveAidWork.implicitHeight
                                )
                                : 0

                            Row {
                                anchors.fill: parent
                                anchors.leftMargin: 16
                                spacing: 6

                                GgFrame { property string uiColorScope: "ui.widget.Main.GgFrame.14";
                                    id: chatCodeblock
                                    width: parent.width
                                        - liveAidColumn.width
                                        - parent.spacing
                                    height: parent.height
                                    leftLegend: "CODEBLOCK · "
                                        + (
                                            workspace
                                            && workspace.currentObjectTitle.length > 0
                                                ? workspace.currentObjectTitle
                                                : "FILE"
                                        )
                                    rightLegend: workspace && workspace.editorDirty
                                        ? "BUFFER · UNSAVED"
                                        : "BUFFER · DISK BASE"
                                    backgroundColor: RuntimeTheme.GGTheme.canvas
                                    borderColor: RuntimeTheme.GGTheme.edge

                                    Flickable {
                                        id: codeblockFlick
                                        width: parent.width
                                        height: Math.max(
                                            1,
                                            chatCodeblock.height - 36
                                        )
                                        clip: true
                                        boundsBehavior: Flickable.StopAtBounds
                                        contentWidth: Math.max(
                                            width,
                                            codeblockView.contentWidth
                                        )
                                        contentHeight: Math.max(
                                            height,
                                            codeblockView.contentHeight
                                        )
                                        interactive: contentHeight > height
                                            || contentWidth > width
                                        visible: !root.alphaShowDemoFixtures

                                        TextEdit {
                                            id: codeblockView
                                            text: workspace && workspace.editorLoaded
                                                ? workspace.editorText
                                                : ""
                                            color: RuntimeTheme.GGTheme.text
                                            readOnly: true
                                            selectByMouse: true
                                            selectByKeyboard: true
                                            persistentSelection: true
                                            textFormat: TextEdit.PlainText
                                            wrapMode: TextEdit.NoWrap
                                            font.family: "monospace"
                                            font.pixelSize: 12
                                            selectionColor: RuntimeTheme.GGTheme.selected
                                            selectedTextColor: RuntimeTheme.GGTheme.bright

                                            SelectionGuard { property string uiColorScope: "ui.widget.Main.SelectionGuard.15";
                                                editor: codeblockView
                                            }
                                        }

                                        ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.Main.GgScrollBar.16";}
                                        ScrollBar.horizontal: GgScrollBar { property string uiColorScope: "ui.widget.Main.GgScrollBar.17";}
                                    }
                                }

                                Item {
                                    id: liveAidColumn
                                    width: Math.max(
                                        168,
                                        Math.min(214, parent.width * 0.38)
                                    )
                                    height: parent.height

                                    ChatLiveAidWork { property string uiColorScope: "ui.widget.Main.ChatLiveAidWork.18";
                                        id: chatLiveAidWork
                                        width: parent.width
                                        height: parent.height
                                        objectTitle: workspace
                                            ? workspace.currentObjectTitle
                                            : ""
                                        editorLoaded: workspace
                                            ? workspace.editorLoaded
                                            : false
                                        editorLanguage: workspace
                                            ? workspace.editorLanguage
                                            : ""
                                        liveAidState: workspace
                                            ? workspace.liveAidState
                                            : "IDLE"
                                        diagnostics: workspace
                                            ? workspace.liveAidDiagnostics
                                            : []
                                        evidenceSummary: workspace
                                            ? workspace.liveAidEvidenceSummary
                                            : ""
                                        preflightState: workspace
                                            ? workspace.preflightState
                                            : "NOT RUN"
                                        repairState: workspace
                                            ? workspace.repairState
                                            : ""
                                        repairProposalId: workspace
                                            ? workspace.repairProposalId
                                            : ""
                                        postDraftBusy: workspace
                                            ? workspace.postDraftBusy
                                            : false
                                        postDraftState: workspace
                                            ? workspace.postDraftState
                                            : ""

                                        onPostDraftRequested: {
                                            if (workspace)
                                                workspace.requestPostDraftAutomaticRepair()
                                        }
                                        onPreflightRequested: {
                                            if (workspace)
                                                workspace.requestLiveAidPreflight()
                                        }
                                        onRepairRequested: {
                                            if (workspace)
                                                workspace.requestLiveAidRepair()
                                        }
                                        onApplyRequested: {
                                            if (workspace)
                                                workspace.requestApplyRepair()
                                        }
                                    }
                                }
                            }
                        }

                        WorkObject { property string uiColorScope: "ui.widget.Main.WorkObject.19";
                            visible: root.alphaShowDemoFixtures
                            width: parent.width
                            objectType: "TERMINAL"
                            title: "tool stream"
                            provenanceClass: "SYNTHETIC_UI_FIXTURE"
                            activityState: "IDLE"
                            realPercentage: -1
                            bodyText: "$ sample only\n"
                                + "No process started.\n"
                                + "No exit status claimed."
                        }

                        WorkObject { property string uiColorScope: "ui.widget.Main.WorkObject.20";
                            visible: root.alphaShowDemoFixtures
                            width: parent.width
                            objectType: "CODE"
                            title: "header.css"
                            provenanceClass: "SYNTHETIC_UI_FIXTURE"
                            activityState: "IDLE"
                            realPercentage: -1
                            bodyText: "/* DEMO / SAMPLE — not a real edit */\n"
                                + ".hero {\n"
                                + "    padding-block: var(--space-xl);\n"
                                + "}"
                        }
                    }
                    }
                }

                Item {
                    id: chatStatusDock
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: composer.top
                    anchors.leftMargin: 10
                    anchors.rightMargin: 10
                    height: root.bridgeBusy ? chatStatusStrip.implicitHeight : 0

                    ActivityStrip { property string uiColorScope: "ui.widget.Main.ActivityStrip.21";
                        id: chatStatusStrip
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.bottom: parent.bottom
                        width: parent.width
                        visible: root.bridgeBusy
                        activityState: root.activeWorkState()
                        headline: root.activeWorkLabel()
                        percentage: -1
                    }
                }

                // A1.2.1.1: ordinary chatSurface owns composer geometry.
                ContextComposer { property string uiColorScope: "ui.widget.Main.ContextComposer.22";
                    id: composer
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    anchors.leftMargin: 8
                    anchors.rightMargin: 8
                    anchors.bottomMargin: 0
                    height: composer.implicitHeight
                    contextReference: workspace
                        ? workspace.currentContextReference
                        : "@current"
                    workspaceObjectId: (
                        workspace
                        && workspace.currentObjectType === "SITE_PROJECT"
                        && workspace.siteRelativePath.length > 0
                    )
                        ? workspace.siteFileObjectId(
                            workspace.siteRelativePath
                        )
                        : (workspace ? workspace.currentObjectId : "")
                    workspaceObjectTitle: workspace
                        ? workspace.currentObjectTitle
                        : ""
                    bridgeState: "CONNECTED"
                    busy: root.bridgeBusy
                    activeTaskId: root.activeTaskId
                    engineTarget: root.engineTarget
                    frameBorder: root.frameBorder
                    frameRadius: root.frameRadius
                    showOpenTab: root.showOpenTabInInput
                    surfaceHost: root.surfaceHost
                    onEngineTargetRequested: function(value) {
                        if (
                            value === "LOCAL_QWEN"
                            || value === "GROK_WORKER"
                            || value === "GROK_TUI"
                            || value === "GPT_TUI"
                            || value === "FLOW_TUI"
                        ) {
                            root.engineTarget = value
                            root.persistDesktopSettings()
                        }
                    }

                    onAssignmentSetRequested: function(participant, creatorActor) {
                        root.bridgeAssignmentSet(
                            participant,
                            creatorActor
                        )
                    }

                    onAssignmentClearRequested: function() {
                        root.bridgeAssignmentClear()
                    }

                    onSubmitRequested: function(text, contextReference, workspaceObjectId) {
                        if (root.surfaceHost) {
                            var kind = root.surfaceHost.parseSurfaceIntent(text)
                            if (kind && kind.length > 0) {
                                if (workspace)
                                    workspace.setHostKind(kind)
                                return
                            }
                        }
                        root.contextSnapshotSync(root.buildContextSnapshotJson())
                        if (
                            !(
                                root.bridgeBusy
                                && root.engineTarget === "GROK_WORKER"
                            )
                        ) {
                            root.appendRealNode(
                                "YOU",
                                "REQUEST",
                                text,
                                contextReference
                                    + " · "
                                    + (
                                        workspace
                                        && workspace.currentObjectTitle.length > 0
                                            ? workspace.currentObjectTitle
                                            : workspaceObjectId
                                    ),
                                "SUBMITTED",
                                0,
                                ""
                            )
                        }

                        root.bridgeSubmit(
                            text,
                            contextReference,
                            workspaceObjectId
                        )
                    }

                    onStopRequested: root.bridgeStop()
                }
}

            Item {
                id: centerColumn
                objectName: "centerColumn"
                visible: !root.narrowLayout || root.narrowPane === "WORKSPACE"
                width: root.narrowLayout
                    ? body.width
                    : Math.max(
                        380,
                        body.width
                            - chatSurface.width
                            - (telemetry.visible ? telemetry.width : 0)
                            - (telemetry.visible ? 20 : 10)
                    )
                height: body.height

                Loader {
                    id: workspaceLoader
                    objectName: "workspaceLoader"
                    property real visualOffsetX: 0
                    property real visualOffsetY: 0
                    property real visualScale: 1
                    transform: [
                        Translate {
                            x: workspaceLoader.visualOffsetX
                            y: workspaceLoader.visualOffsetY
                        },
                        Scale {
                            xScale: workspaceLoader.visualScale
                            yScale: workspaceLoader.visualScale
                        }
                    ]
                    asynchronous: true
                    visible: !root.shellLoading && (!root.narrowLayout || root.narrowPane === "WORKSPACE")
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.bottom: utilitySurface.top
                    anchors.bottomMargin: 8
                    onLoaded: {
                        root._workspaceLoaderReady = true
                        root.updateShellProgress()
                        root.finishShellLoad()
                    }
                    onStatusChanged: {
                        if (status === Loader.Ready) {
                            root._workspaceLoaderReady = true
                            root.updateShellProgress()
                            root.finishShellLoad()
                        }
                        if (status === Loader.Error) {
                            root.workspaceLoadFailed = true
                            root.failShellLoad("WorkspaceSurface.qml · LADDNINGSFEL")
                        }
                    }
                }

                Loader {
                    id: utilitySurface
                    property real visualOffsetX: 0
                    property real visualOffsetY: 0
                    property real visualScale: 1
                    transform: [
                        Translate {
                            x: utilitySurface.visualOffsetX
                            y: utilitySurface.visualOffsetY
                        },
                        Scale {
                            xScale: utilitySurface.visualScale
                            yScale: utilitySurface.visualScale
                        }
                    ]
                    anchors.bottomMargin: 0
                    objectName: "utilitySurfaceLoader"
                    asynchronous: true
                    visible: !root.shellLoading
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: utilitySurface.implicitHeight
                    onLoaded: {
                        root._utilityLoaderReady = true
                        root.updateShellProgress()
                        root.finishShellLoad()
                    }
                    onStatusChanged: {
                        if (status === Loader.Ready) {
                            root._utilityLoaderReady = true
                            root.updateShellProgress()
                            root.finishShellLoad()
                        } else if (status === Loader.Error) {
                            root._utilityLoaderReady = false
                            root.failShellLoad("UtilitySurface.qml · LADDNINGSFEL")
                        }
                    }
                }
            }

            TelemetryRail { property string uiColorScope: "ui.widget.Main.TelemetryRail.23";
                id: telemetry
                property real visualOffsetX: 0
                property real visualOffsetY: 0
                property real visualScale: 1
                transform: [
                    Translate {
                        x: telemetry.visualOffsetX
                        y: telemetry.visualOffsetY
                    },
                    Scale {
                        xScale: telemetry.visualScale
                        yScale: telemetry.visualScale
                    }
                ]
                visible: !root.compactTelemetry && !root.narrowLayout
                width: root.alphaTelemetryWidth
                height: body.height
                compactMode: true
                modelState: root.bridgeBusy ? "BUSY" : "READY"
                onModelDetailsRequested: root.openSettingsPage("ACTIVITY")
                engineTarget: root.engineTarget
                grokWalletJson: root.grokWalletJson
                gptWalletJson: root.gptWalletJson
                liveVisionStatusJson: root.liveVisionStatusJson
                bridgeState: root.bridgeBusy ? "BUSY" : "CONNECTED"
                frameBorder: root.frameBorder
                frameRadius: root.frameRadius
                chatSessionsJson: root.chatSessionsJson
                activeChatSession: root.activeChatSession
                cryptoStatusJson: root.cryptoStatusJson
                cryptoSnapshot: root.cryptoStatus
                onCryptoAccountChosen: function(pubkey) {
                    if (!root.surfaceHost || !root.surfaceHost.cryptoSelectAccount)
                        return
                    var raw = root.surfaceHost.cryptoSelectAccount(pubkey)
                    if (raw)
                        root.cryptoStatusJson = raw
                    root.applyCryptoWalletLabel()
                }
                onChatSessionChosen: function(sessionId, engine) {
                    root.activeChatSession = sessionId
                    if (engine === "GPT_TUI" || engine === "GROK_TUI" || engine === "GROK_WORKER" || engine === "LOCAL_QWEN")
                        root.engineTarget = engine === "GPT_TUI" && root.engineTarget === "FLOW_TUI" ? "FLOW_TUI" : engine
                    if (engine === "GPT_TUI" && root.surfaceHost) {
                        // Let the visibility binding commit before the host
                        // validates/resumes the selected PTY.
                        Qt.callLater(function() {
                            if (root.surfaceHost)
                                root.surfaceHost.activateGptTui(sessionId)
                        })
                    }
                    if (engine === "GROK_TUI" && root.surfaceHost)
                        root.surfaceHost.resumeGrokTui(sessionId)
                }
            }
        }
    }

    Rectangle {
        id: shellLoadOverlay
        objectName: "shellLoadOverlay"
        readonly property color activeColor: BasePalette.color(26) // #af87ff
        z: 10000
        anchors.fill: parent
        visible: root.shellLoading
        color: BasePalette.canvas

        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.AllButtons
            onWheel: function(wheel) { wheel.accepted = true }
        }

        Column {
            id: shellLoadSteps
            objectName: "shellLoadSteps"
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.margins: 18
            width: Math.min(480, parent.width - 36)
            visible: !root.startupFailed
            spacing: 4

            Repeater {
                model: root._initialStartupComplete ? [] : root.startupLoadItems

                Text {
                    required property var modelData
                    objectName: "shellLoadStep"
                    width: parent.width
                    text: (modelData.done ? "+  " : modelData.active ? "●  " : "·  ") + modelData.label
                    color: modelData.active ? shellLoadOverlay.activeColor
                        : modelData.done ? BasePalette.muted : BasePalette.dim
                    font.family: "monospace"
                    font.pixelSize: 12
                    elide: Text.ElideRight
                }
            }

            Text {
                objectName: "shellLoadActiveDetail"
                visible: text.length > 0
                width: parent.width
                text: root.shellLoadCurrent
                textFormat: Text.PlainText
                color: shellLoadOverlay.activeColor
                font.family: "monospace"
                font.pixelSize: 11
                elide: Text.ElideRight
            }

            Item {
                width: parent.width
                height: Math.min(shellLoadEvents.implicitHeight,
                    Math.max(0, shellLoadReadout.y - shellLoadSteps.y - y - 12))
                clip: true

                Text {
                    id: shellLoadEvents
                    objectName: "shellLoadEvents"
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    text: root.shellLoadLog
                    textFormat: Text.PlainText
                    color: BasePalette.muted
                    font.family: "monospace"
                    font.pixelSize: 11
                }
            }
        }

        Column {
            id: shellLoadReadout
            objectName: "shellLoadReadout"
            anchors.centerIn: parent
            width: Math.min(280, parent.width - 36)
            spacing: 12

            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                objectName: "shellLoadPhaseLabel"
                text: root.shellLoadLabel + (root.startupFailed
                    ? " · " + Number(root.startupElapsedSeconds).toFixed(1) + " s" : "")
                color: root.startupFailed ? BasePalette.negative : shellLoadOverlay.activeColor
                font.family: "monospace"
                font.pixelSize: 12
            }

            Rectangle {
                id: shellLoadTrack
                visible: !root.startupFailed
                width: parent.width
                height: 6
                color: BasePalette.line

                Rectangle {
                    id: shellLoadFill
                    objectName: "shellLoadProgressFill"
                    width: parent.width * root.shellLoadPercent / 100
                    height: parent.height
                    color: BasePalette.dim
                }

                Rectangle {
                    objectName: "shellLoadProgressActive"
                    visible: root.shellLoadPercent < 100
                    width: Math.min(16, Math.max(3, shellLoadFill.width))
                    x: Math.max(0, shellLoadFill.width - width)
                    height: shellLoadTrack.height
                    color: shellLoadOverlay.activeColor
                }
            }

            Text {
                visible: !root.startupFailed
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                objectName: "shellLoadPercentLabel"
                text: String(root.shellLoadPercent) + "% · "
                    + Number(root.startupElapsedSeconds).toFixed(1) + " s"
                color: BasePalette.dim
                font.family: "monospace"
                font.pixelSize: 12
            }

            Text {
                objectName: "shellLoadFileLog"
                visible: root.startupFailed && root.shellLoadCurrent.length > 0
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: root.shellLoadCurrent
                textFormat: Text.PlainText
                color: BasePalette.text
                font.family: "monospace"
                font.pixelSize: 12
                wrapMode: Text.Wrap
            }
        }
    }

    Dialog {
        id: dataVaultPopup
        objectName: "dataVaultPopup"
        anchors.centerIn: parent
        width: Math.min(490, root.width - 24)
        height: Math.min(540, root.height - 24)
        title: "DATAVALV"
        modal: true
        dim: false
        standardButtons: Dialog.Close
        background: Rectangle {
            color: RuntimeTheme.GGTheme.panel
            border.color: RuntimeTheme.GGTheme.edge
            radius: root.frameRadius
        }
    }

    PackageTransferController {
        id: packageTransfers
        objectName: "packageTransferController"
        surfaceHost: root.surfaceHost
        contextEpoch: root.packageContextEpoch
        exportReference: root.currentPackagePreflight() ? root.packageRef(root.packageSelection) : null
        exportName: { var row = root.currentPackage(root.packageSelection); return row ? row.name : "paket" }
        sanitizeText: function(value, maximum) { return root.packagePlain(value, maximum) }
        onNoticeChanged: commandPalette.statusMessage = notice
        onReviewChangedByRequest: root.publishPackageImportPreview()
        onDetailsRequested: root.openSettingsPage("EXTENSIONS")
        onMountRequested: function(path) { root.attachImportedPackage(path) }
        onPreviewReady: function(document) {
            if (!root.workspace || !root.workspace.openVaultFile || root.workspace.editorDirty === true) {
                packageTransfers.notice = "Paketkälltexten är läst. Spara den öppna bufferten och välj källtexten igen."
                return
            }
            if (root.workspace.openVaultFile("package-review",document.packageReference.path,document) !== true) {
                packageTransfers.notice = "Paketkälltexten kunde inte öppnas. Den tidigare bufferten är kvar."
                return
            }
            root.commandPaletteOpen = false
        }
    }

    DataVault {
        id: dataVault
        objectName: "dataVault"
        parent: dataVaultPopup.visible ? dataVaultPopup.contentItem : telemetry.vaultContainer
        anchors.fill: parent
        host: root.surfaceHost
        mountedFolders: root.dataVaultFolders
        expanded: dataVaultPopup.visible
        activeSiteFile: workspace ? workspace.siteRelativePath : ""
        onExpandRequested: dataVaultPopup.open()
        onFoldersEdited: function(folders) {
            root.dataVaultFolders = folders
            root.persistDesktopSettings()
        }
        onAddReferenceRequested: function(branch, path, source) {
            dataVault.referenceAdded(root.addDataVaultReference(branch, path, source))
        }
        onTextChosen: function(branch, path, document) {
            if (workspace) {
                root.narrowPane = "WORKSPACE"
                if (workspace.openVaultFile(branch, path, document))
                    dataVaultPopup.close()
                else
                    dataVault.message = "Spara eller kasta ändringarna i CODE först."
            }
        }
        onSiteChosen: function(path) {
            if (workspace) {
                root.narrowPane = "WORKSPACE"
                if (workspace.chooseSnippet(path))
                    dataVaultPopup.close()
                else
                    dataVault.message = "Spara eller kasta ändringarna i CODE först."
            }
        }
    }

    WalletPopup { property string uiColorScope: "ui.widget.Main.WalletPopup.25";
        id: walletPopup
        objectName: "walletPopup"
        z: 9997
        onActivated: root.raiseFloatingPanel(walletPopup)
        visible: root.walletOpen
        x: root.walletX < 0 ? Math.max(12, root.width - 346) : root.walletX
        y: root.walletY < 0 ? 44 : root.walletY
        surfaceHost: root.surfaceHost
        frameBorder: root.frameBorder
        frameRadius: root.frameRadius
        layoutLocked: root.visualLayoutLocked
        visualWidth: root.visualSurfaceMetric("wallet", "width", -1)
        visualHeight: root.visualSurfaceMetric("wallet", "height", -1)
        statusJson: root.cryptoStatusJson
        statusSnapshot: root.cryptoStatus
        externallyManagedStatus: true
        onRequestClose: root.closeWallet()
        onWalletStatusUpdated: function(raw) {
            root.cryptoStatusJson = raw
            root.applyCryptoWalletLabel()
        }
        onOpenDesk: {
            if (workspace) {
                workspace.openCrypto("WALLET")
                root.narrowPane = "WORKSPACE"
            }
        }
        onXChanged: {
            if (visible)
                root.walletX = x
        }
        onYChanged: {
            if (visible)
                root.walletY = y
        }
        onVisibleChanged: {
            if (visible)
                walletPopup.pull()
        }
    }

    SettingsPopup { property string uiColorScope: "ui.widget.Main.SettingsPopup.26";
        id: settingsPopup
        objectName: "settingsPopup"
        settingsStatus: root.desktopSettingsStatus
        settingsDetail: root.desktopSettingsDetail
        reducedMotion: root.reducedMotion
        onReducedMotionChangedByUser: function(value) {
            root.reducedMotion = value
            root.persistDesktopSettings()
        }
        z: 9998
        onActivated: root.raiseFloatingPanel(settingsPopup)
        visible: root.settingsOpen
        x: Math.max(0, Math.min(root.settingsX < 0 ? 12 : root.settingsX,
            root.width - width))
        y: root.settingsY < 0 ? 60 : root.settingsY
        chatWidthRatio: root.alphaChatWidthRatio
        telemetryWidth: root.alphaTelemetryWidth
        accentColor: RuntimeTheme.GGTheme.accent
        paletteRoles: root.paletteRoles
        frameBorder: root.frameBorder
        frameRadius: root.frameRadius
        layoutLocked: root.visualLayoutLocked
        visualWidth: root.visualSurfaceMetric("settings", "width", -1)
        visualHeight: root.visualSurfaceMetric("settings", "height", -1)
        showDemoFixtures: root.alphaShowDemoFixtures
        showProductSourceTabs: root.showProductSourceTabs
        showOpenTabInInput: root.showOpenTabInInput
        showInnerEditorChrome: root.showInnerEditorChrome
        hostKind: workspace ? workspace.hostKind : "CODE"
        engineTarget: root.engineTarget
        permissionStatusJson: root.permissionStatusJson
        modelUsageJson: root.engineTarget === "GPT_TUI" || root.engineTarget === "FLOW_TUI" ? root.gptWalletJson : root.engineTarget === "GROK_TUI" ? root.grokWalletJson : "{}"
        onPermissionStatusRequested: root.refreshSettingsPermissionStatus()
        utilityHeight: root.alphaUtilityHeight
        desktopShell: root.desktopShell
        visualThemeId: root.visualThemeId
        visualProfileId: root.visualProfileId
        visualThemesJson: root.visualThemesJson
        visualProfilesJson: root.visualProfilesJson
        visualSurfaceRegistryJson: root.visualSurfaceRegistryJson
        visualSelectedSurface: root.visualSelectedSurface
        visualEditorMode: root.visualEditorMode
        visualSourceText: root.visualSourceText
        visualSourcePath: root.visualSourcePath
        visualSourceStatus: root.visualSourceStatus
        extensionsJson: root.workbenchExtensionsJson
        packagesJson: root.packagesJson
        packageResultJson: root.packageResultJson
        workspaceFoldersJson: JSON.stringify(root.workspaceFolders || [])
        workspaceTrusted: root.workspaceTrusted

        onCloseRequested: root.closeSettings()
        backgroundImage: root.backgroundImage
        backgroundImageState: root.backgroundImageState
        onBackgroundImageChangedByUser: function(value) { root.chooseBackgroundImage(value) }
        onChatWidthRatioChangedByUser: function(value) {
            root.alphaChatWidthRatio = value
            root.persistDesktopSettings()
        }
        onTelemetryWidthChangedByUser: function(value) {
            root.alphaTelemetryWidth = value
            root.persistDesktopSettings()
        }
        onAccentColorChangedByUser: function(value) {
            root.cyan = value
            root.persistDesktopSettings()
        }
        onPaletteRolesChangedByUser: function(value) {
            root.paletteRoles=RuntimeTheme.GGTheme.normalizeOverrides(value)
            root.persistDesktopSettings()
        }
        onFrameBorderChangedByUser: function(value) {
            root.frameBorder = value
            root.persistDesktopSettings()
        }
        onFrameRadiusChangedByUser: function(value) {
            root.frameRadius = value
            root.persistDesktopSettings()
        }
        onDemoVisibilityChangedByUser: function(value) {
            root.alphaShowDemoFixtures = value
            root.persistDesktopSettings()
        }
        onProductSourceTabsChangedByUser: function(value) {
            root.showProductSourceTabs = value
            root.persistDesktopSettings()
        }
        onShowOpenTabInInputChangedByUser: function(value) {
            root.showOpenTabInInput = value
            root.persistDesktopSettings()
        }
        onShowInnerEditorChromeChangedByUser: function(value) {
            root.showInnerEditorChrome = value
            root.persistDesktopSettings()
        }
        onHostKindChangedByUser: function(value) {
            if (workspace && workspace.setHostKind)
                workspace.setHostKind(value)
            root.closeSettings()
        }
        onSpawnInstanceRequested: {
            if (workspace && workspace.spawnHostInstance)
                workspace.spawnHostInstance()
            root.closeSettings()
        }
        onEngineTargetChangedByUser: function(value) {
            root.engineTarget = value
            root.persistDesktopSettings()
        }
        onUtilityHeightChangedByUser: function(value) {
            root.alphaUtilityHeight = value
            root.persistDesktopSettings()
        }
        onDesktopShellChangedByUser: function(value) {
            root.desktopShell = value
        }
        onExtensionEnabledChangedByUser: function(extensionId, enabled) {
            root.setWorkbenchExtensionEnabled(extensionId, enabled)
        }
        onResetExtensionsRequested: root.resetWorkbenchExtensions()
        onPackagesRefreshRequested: root.packagesRefreshRequested()
        onPackagePreflightRequested: function(refJson) { root.packagePreflightRequested(refJson) }
        onWorkspaceFoldersChangedByUser: function(foldersJson) {
            try {
                var folders = JSON.parse(foldersJson || "[]")
                root.workspaceFolders = folders instanceof Array ? folders : []
            } catch (err) {
                root.workspaceFolders = []
            }
            root.persistDesktopSettings()
        }
        onWorkspaceTrustedChangedByUser: function(value) {
            root.workspaceTrusted = Boolean(value)
            root.persistDesktopSettings()
        }
        onVisualThemeRequested: function(value) {
            root.setVisualTheme(value)
        }
        onVisualSaveThemeRequested: function(value) {
            root.saveVisualThemeAs(value)
        }
        onVisualProfileRequested: function(value) {
            root.setVisualProfile(value)
        }
        onVisualSaveProfileRequested: function(value) {
            root.saveVisualProfileAs(value)
        }
        onVisualResetProfileRequested: root.resetVisualProfile()
        onVisualSurfaceRequested: function(value) {
            root.selectVisualSurface(value)
            if (settingsPopup && settingsPopup.page === "EDITOR")
                root.openVisualSource(value)
        }
        onVisualSourceRequested: function(value) {
            root.openVisualSource(value)
        }
        onVisualLockRequested: function(value) {
            root.setVisualLock(value)
        }
        onVisualModeRequested: function(value) {
            root.setVisualEditorMode(value)
        }
        onVisualSourceSaveRequested: function(value) {
            root.saveVisualSource(value)
        }
        onVisualSourceCloseRequested: root.closeVisualSource()
        onResetVisualRequested: root.resetVisualStandard()
        onXChanged: {
            if (visible) {
                root.settingsX = x
                root.settingsMoved = true
            }
        }
        onYChanged: {
            if (visible) {
                root.settingsY = y
                root.settingsMoved = true
            }
        }
    }

    CommandPalette { property string uiColorScope: "ui.widget.Main.CommandPalette.27";
        id: commandPalette
        objectName: "commandPalette"
        parent: root.contentItem
        anchors.fill: parent
        z: 9999
        onActivated: root.raiseFloatingPanel(commandPalette)
        visible: root.commandPaletteOpen
        title: root.commandPaletteMode === "QUICK_OPEN"
            ? "QUICK OPEN"
            : "COMMAND PALETTE"
        placeholderText: root.commandPaletteMode === "QUICK_OPEN"
            ? "Search files, views or settings..."
            : "Type a command..."
        footerHint: root.commandPaletteMode === "QUICK_OPEN"
            ? "Ctrl+P"
            : "Ctrl+Shift+P / F1"
        commands: root.commandPaletteItems()

        onCommandRequested: function(commandId) {
            root.executeCommand(commandId)
        }
        onDismissed: root.closeCommandPalette()
    }

    VisualLayoutOverlay { property string uiColorScope: "ui.widget.Main.VisualLayoutOverlay.28";
        id: visualLayoutOverlay
        objectName: "visualLayoutOverlay"
        parent: root.contentItem
        anchors.fill: parent
        z: 10000
        surfaceModel: root.visualSurfaceModel()
        layoutUnlocked: !root.visualLayoutLocked
        editorMode: root.visualEditorMode
        sourceSurface: root.visualSelectedSurface
        sourceText: root.visualSourceText
        sourcePath: root.visualSourcePath
        sourceStatus: root.visualSourceStatus
        frameBorder: root.frameBorder
        accentColor: RuntimeTheme.GGTheme.accent

        onSurfaceResizeRequested: function(surfaceId, corner, dx, dy) {
            root.raiseFloatingSurface(surfaceId)
            root.resizeVisualSurface(surfaceId, corner, dx, dy)
        }
        onSurfaceMoveRequested: function(surfaceId, dx, dy) {
            root.raiseFloatingSurface(surfaceId)
            root.moveVisualSurface(surfaceId, dx, dy)
        }
        onSourceSaveRequested: function(surfaceId, source) {
            if (root.visualSelectedSurface !== surfaceId)
                root.selectVisualSurface(surfaceId)
            root.saveVisualSource(source)
        }
        onSourceCloseRequested: root.closeVisualSource()
    }

    WebAgentCursor { property string uiColorScope: "ui.widget.Main.WebAgentCursor.29";
        id: deskAgentCursor
        objectName: "deskAgentCursor"
        parent: root.contentItem
        z: 10001
        visible: true
        shape: root.deskShape
        x: root.deskX - deskAgentCursor.hotX
        y: root.deskY - deskAgentCursor.hotY
    }
}
