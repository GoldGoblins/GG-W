pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Window
import QtQuick.Controls as PickerControls
import QtQuick.Dialogs as PackageDialogs

Item {
    id: root
    objectName: "packageTransferController"
    readonly property QtObject backgroundDialog: backgroundFolderPicker
    visible: false
    width: 0
    height: 0
    property var surfaceHost: null
    property int contextEpoch: 0
    property var exportReference: null
    property string exportName: "paket"
    property var sanitizeText: null
    property var operation: ({})
    property var picker: ({})
    property var review: ({})
    property string notice: ""
    property string startFailureCode: ""
    property string catalogNotice: ""
    readonly property bool busy: !!operation.kind || !!picker.kind
    signal mountRequested(string path)
    signal detailsRequested()
    signal reviewChangedByRequest()
    signal previewReady(var document)

    function plain(value, maximum) {
        if (root.sanitizeText)
            return root.sanitizeText(value, maximum || 160)
        return String(value || "").replace(/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2060-\u206f]/g, " ").slice(0, maximum || 160)
    }

    function resetScope() {
        root.operation = {}; root.picker = {}; root.review = {}
        root.notice = ""; root.catalogNotice = ""
        root.startFailureCode = ""
        folderPicker.close()
        backgroundFolderPicker.close()
        root.reviewChangedByRequest()
    }
    onContextEpochChanged: root.resetScope()
    onSurfaceHostChanged: root.resetScope()

    function validReference(value) {
        return !!value && /^package-[a-f0-9]{24}$/.test(String(value.id || ""))
            && /^[a-f0-9]{64}$/.test(String(value.source_revision || ""))
    }

    function validReview() {
        return root.review.schema === "gg.workbench.package-import-review.v1"
            && root.review.epoch === root.contextEpoch && !root.review.error
            && /^[a-f0-9]{64}$/.test(String(root.review.review_revision || ""))
            && typeof root.review.bundle_root === "string"
    }

    function commandRows() {
        var host = root.surfaceHost
        var rows = [
            {id:"package.transfer.export", label:"Exportera paketfiler…", aliases:"paket skill plugin exportera instruktioner filer",
             description:"Kopiera aktuellt förkontrollerat innehåll till en ny portabel mapp med manifest.", access:"Lokal ändring", packageAction:"transfer.export",
             available:!root.busy && root.validReference(root.exportReference) && !!host && !!host.exportWorkbenchPackage,
             unavailableReason:"Förkontrollera ett aktuellt paket och invänta pågående arbete."},
            {id:"package.transfer.review", label:"Granska paketimport…", aliases:"paket skill plugin import granska innehåll",
             description:"Läs vald portabel paketmapp och verifiera filer, ursprung och luckor före import.", access:"Paketläsning", packageAction:"transfer.review",
             available:!root.busy && !!host && !!host.inspectWorkbenchPackageImport, unavailableReason:"Invänta pågående paketarbete."},
            {id:"package.transfer.import", label:"Importera granskade paketfiler…", aliases:"paket skill plugin importera granskade instruktioner",
             description:root.validReview() ? root.plain(root.review.declaration.name, 100) + " · "
                + (root.review.coverage === "PARTIAL" ? "partiellt paket, se importgranskningen" : "verifierade filbytes; motorintegration är oprövad")
                : "Granska en portabel paketmapp innan du väljer en ny destination.", access:"Lokal ändring", packageAction:"transfer.import",
             available:!root.busy && root.validReview() && root.review.importable === true && !!host && !!host.importWorkbenchPackage,
             unavailableReason:root.validReview() && root.review.importable === false
                ? "Paketets obligatoriska filer saknas eller är ogiltiga." : "Granska importen i denna kontext först."},
            {id:"package.transfer.details", label:"Visa granskade paketfiler", aliases:"paket import detaljer filer ursprung luckor",
             description:"Visa importgranskningens filer och leverantörsdeklarationer i befintliga Settings.", access:"Navigering", packageAction:"transfer.details",
             available:root.validReview(), unavailableReason:"Ingen aktuell importgranskning."}
        ]
        if (root.validReview()) {
            for (var index = 0; index < root.review.files.length; ++index) {
                var file = root.review.files[index]
                rows.push({id:"package.transfer.preview." + index,
                    label:"Granska källtext: " + root.plain(file.path, 180),
                    aliases:"paket importerad skill plugin manifest status källtext granska läsläge",
                    description:root.plain(root.review.declaration.name, 100) + " · obetrott granskningsunderlag i CODE",
                    access:"Paketläsning",packageAction:"transfer.preview",
                    packagePreviewPath:file.path,packagePreviewSha256:file.sha256,
                    available:!root.busy && !!host && !!host.previewWorkbenchPackageImport,
                    unavailableReason:"Invänta pågående paketarbete."})
            }
        }
        return rows
    }

    function requestPreview(path, digest) {
        if (!root.validReview() || root.busy || !root.surfaceHost || !root.surfaceHost.previewWorkbenchPackageImport)
            return false
        var file = root.review.files.filter(function(item) { return item.path === path && item.sha256 === digest })
        if (file.length !== 1) return false
        var expected = {kind:"preview",epoch:root.contextEpoch,generation:0,
            bundle_root:root.review.bundle_root,review_revision:root.review.review_revision,
            path:path,source_sha256:digest}
        root.operation = expected
        root.notice = "Läser paketets källtext…"
        try {
            var receipt = JSON.parse(root.surfaceHost.previewWorkbenchPackageImport(
                expected.bundle_root, expected.review_revision, path, digest))
            if (receipt.schema !== "gg.workbench.package-request.v1" || receipt.state !== "PENDING"
                    || receipt.operation !== "preview" || typeof receipt.generation !== "number" || receipt.generation <= 0
                    || receipt.bundle_root !== expected.bundle_root || receipt.review_revision !== expected.review_revision
                    || receipt.preview_path !== path || receipt.preview_sha256 !== digest)
                throw new Error("UNAVAILABLE")
            expected.generation = receipt.generation
            root.operation = expected
            return true
        } catch (error) {
            root.operation = {}
            root.notice = "Paketkälltexten kunde inte läsas. Granska filerna igen."
            return false
        }
    }

    function backgroundFolderSelection() {
        var host = root.surfaceHost
        var agent = !!host && typeof host.desktopAgentInputActive === "function"
                && host.desktopAgentInputActive()
        var owner = root.Window.window
        return agent || !owner || !owner.active
    }

    function runAction(action) {
        if (action === "transfer.details") {
            if (!root.validReview()) return false
            root.detailsRequested(); return true
        }
        var kind = {"transfer.export":"export", "transfer.review":"import-review", "transfer.import":"import"}[action]
        if (!kind || root.busy || !root.surfaceHost) return false
        if (kind === "export" && !root.validReference(root.exportReference)) return false
        if (kind === "import" && (!root.validReview() || root.review.importable !== true)) return false
        root.startFailureCode = ""
        // Capture once, before either backend is created or shown. Fixed,
        // separate instances keep a cached manual native helper out of this route.
        var background = root.backgroundFolderSelection()
        root.picker = {kind:kind, epoch:root.contextEpoch, background:background,
                       reference:kind === "export" ? {id:root.exportReference.id,source_revision:root.exportReference.source_revision} : null}
        if (background) backgroundFolderPicker.open()
        else folderPicker.open()
        return true
    }

    function newLeaf(name, kind) {
        var value = root.plain(name || "paket", 64).replace(/[\\/:*?"<>|]/g, "_").replace(/[. ]+$/g, "")
        return "GG-" + (value || "paket") + "-" + (kind === "export" ? "export-" : "import-") + String(Date.now())
    }

    function failStart(code) {
        var message
        switch (code) {
        case "PACKAGE_TRANSFER_SOURCE_STALE":
            message = "Paketunderlaget har ändrats. Granska paketet igen."
            break
        case "PACKAGE_OPERATION_BUSY":
            message = "En paketåtgärd pågår. Vänta tills den är klar."
            break
        case "PACKAGE_TRANSFER_SELECTION_INVALID":
            message = "Mappvalet är ogiltigt. Välj en lokal mapp."
            break
        case "PACKAGE_HOST_CLOSED":
            message = "Pakettjänsten är stängd. Paketåtgärden kunde inte startas."
            break
        case "PACKAGE_TRANSFER_RECEIPT_INVALID":
            message = "Pakettjänstens startsvar kunde inte verifieras."
            break
        case "PACKAGE_TRANSFER_PUBLISHED_PACKAGE_UNVERIFIED":
            message = "Filer kan ha publicerats. Granska destinationen före ett nytt försök."
            break
        default:
            code = "PACKAGE_REQUEST_UNAVAILABLE"
            message = "Pakettjänsten är inte tillgänglig. Paketåtgärden kunde inte startas."
        }
        root.operation = {}
        root.startFailureCode = code
        root.notice = message
        return false
    }

    function acceptFolder(url) {
        var request = root.picker
        root.picker = {}
        if (request.background) backgroundFolderPicker.close()
        else folderPicker.close()
        if (!request.kind || request.epoch !== root.contextEpoch || root.operation.kind) return false
        var kind = request.kind, host = root.surfaceHost, raw
        if (!host) return root.failStart("PACKAGE_REQUEST_UNAVAILABLE")
        var destination = String(url).replace(/\/$/, "") + "/" + encodeURIComponent(root.newLeaf(
            kind === "export" ? root.exportName : (root.review.declaration || {}).name, kind))
        root.operation = {kind:kind, epoch:root.contextEpoch, generation:0}
        root.notice = kind === "import-review" ? "Granskar paketfiler…" : kind === "export" ? "Exporterar paketfiler…" : "Importerar granskade filer…"
        try {
            if (kind === "export") {
                if (!root.validReference(root.exportReference) || !root.validReference(request.reference)
                    || root.exportReference.id !== request.reference.id || root.exportReference.source_revision !== request.reference.source_revision)
                    return root.failStart("PACKAGE_TRANSFER_SOURCE_STALE")
                raw = host.exportWorkbenchPackage(JSON.stringify(request.reference), destination)
            } else if (kind === "import-review") {
                root.review = {}; root.reviewChangedByRequest()
                raw = host.inspectWorkbenchPackageImport(String(url))
            } else {
                if (!root.validReview() || root.review.importable !== true)
                    return root.failStart("PACKAGE_TRANSFER_SOURCE_STALE")
                raw = host.importWorkbenchPackage(root.review.bundle_root, destination, root.review.review_revision)
            }
            var receipt
            try { receipt = JSON.parse(raw || "{}") }
            catch (parseError) { return root.failStart("PACKAGE_TRANSFER_RECEIPT_INVALID") }
            if (!receipt || typeof receipt !== "object" || receipt instanceof Array)
                return root.failStart("PACKAGE_TRANSFER_RECEIPT_INVALID")
            if (receipt.error !== undefined) return root.failStart(receipt.error)
            if (receipt.schema !== "gg.workbench.package-request.v1" || receipt.state !== "PENDING"
                || receipt.operation !== kind || typeof receipt.generation !== "number" || receipt.generation <= 0)
                return root.failStart("PACKAGE_TRANSFER_RECEIPT_INVALID")
            root.operation = {kind:kind, epoch:request.epoch, generation:receipt.generation,
                              destination:receipt.destination, bundle_root:receipt.bundle_root}
            root.startFailureCode = ""
            return true
        } catch (error) {
            return root.failStart("PACKAGE_REQUEST_UNAVAILABLE")
        }
    }

    function acceptResult(raw) {
        var expected = root.operation, data
        try { data = JSON.parse(raw || "{}") } catch (error) { return false }
        if (!data || typeof data !== "object" || data instanceof Array
            || !expected.kind || expected.epoch !== root.contextEpoch || data.result_kind !== expected.kind
            || data.request_generation !== expected.generation) return false
        if (data.error) {
            root.operation = {}
            if (expected.kind === "import-review") root.review = {}
            root.notice = data.error === "PACKAGE_TRANSFER_PUBLISHED_PACKAGE_UNVERIFIED"
                ? "Filer kan ha publicerats. Granska destinationen före ett nytt försök."
                : (data.error === "PACKAGE_TRANSFER_DATAVAULT_DESTINATION_INVALID"
                    ? "Målet kan inte öppnas i Datavalvet. Välj en mapp utanför skyddade områden."
                    : "Paketåtgärden slutfördes inte. Ändrade filer kräver en ny granskning.")
            return true
        }
        if (expected.kind === "preview") {
            root.operation = {}
            var reference = data.reference, document = data.document
            if (!root.validReview() || root.review.review_revision !== expected.review_revision
                    || root.review.bundle_root !== expected.bundle_root
                    || data.schema !== "gg.workbench.package-preview-document.v1"
                    || data.read_only !== true || data.executed !== false || data.runtime_verified !== false
                    || data.action_authority !== "NONE" || !reference
                    || reference.schema !== "gg.workbench.package-source-reference.v1"
                    || reference.bundle_root !== expected.bundle_root || reference.review_revision !== expected.review_revision
                    || reference.path !== expected.path || reference.source_sha256 !== expected.source_sha256
                    || reference.read_only !== true || reference.action_authority !== "NONE"
                    || reference.provenance !== "UNTRUSTED_PACKAGE_SOURCE"
                    || !document || typeof document.text !== "string" || document.text.length > 4 * 1024 * 1024
                    || document.editable !== false || document.source !== reference.source
                    || document.revision !== expected.source_sha256 || !document.packageReference
                    || document.packageReference.source_sha256 !== reference.source_sha256
                    || document.packageReference.review_revision !== reference.review_revision) {
                root.notice = "Paketkälltexten saknar ett aktuellt granskningsunderlag. Granska filerna igen."
                return true
            }
            document = JSON.parse(JSON.stringify(document))
            document.packageReference = JSON.parse(JSON.stringify(reference))
            root.notice = "Granskad paketkälltext · läsläge · inga nya rättigheter."
            root.previewReady(document)
            return true
        }
        if (data.executed !== false || data.runtime_verified !== false || data.action_authority !== "NONE"
            || !(data.files instanceof Array) || data.files.length > 128
            || !(data.availability instanceof Array) || data.availability.length > 256
            || ["COMPLETE_STATIC", "PARTIAL"].indexOf(data.coverage) < 0) return false
        if (expected.kind === "import-review") {
            if (data.schema !== "gg.workbench.package-import-review.v1"
                || ["REVIEWED", "REVIEWED_PARTIAL"].indexOf(data.status) < 0
                || data.bundle_root !== expected.bundle_root
                || !/^[a-f0-9]{64}$/.test(String(data.review_revision || "")) || !data.declaration
                || typeof data.importable !== "boolean") return false
            data.epoch = root.contextEpoch
            root.review = data; root.operation = {}
            root.notice = "Granskade " + data.files.length + " filer · "
                + (data.coverage === "PARTIAL" ? "paketet har redovisade luckor" : "filbytes verifierade")
                + ". Visa granskade paketfiler för detaljer."
            if (!data.importable) root.notice += " Obligatorisk paketfil saknas eller är ogiltig; import är spärrad."
            root.reviewChangedByRequest()
        } else {
            if (data.destination !== expected.destination) return false
            if (expected.kind === "export") {
                if (data.schema !== "gg.workbench.package-export.v1" || ["EXPORTED", "EXPORTED_PARTIAL"].indexOf(data.status) < 0) return false
                root.operation = {}
                root.notice = "Exporterade " + data.files.length + " filer · " + root.plain(data.destination, 220)
                    + (data.coverage === "PARTIAL" ? " · paketet har redovisade luckor." : ".")
            } else {
                if (data.schema !== "gg.workbench.package-import.v1" || ["IMPORTED", "IMPORTED_PARTIAL"].indexOf(data.status) < 0
                    || !data.package || !root.validReference(data.reference)
                    || data.package.id !== data.reference.id || data.package.source_revision !== data.reference.source_revision
                    || String(data.package.root || "").replace(/\\/g, "/") !== String(data.destination).replace(/\\/g, "/") + "/content") return false
                root.operation = {}; root.review = {}; root.reviewChangedByRequest()
                root.notice = "Importerade filer · motorinstallation och integration är oprövade."
                root.mountRequested(data.destination)
            }
        }
        return true
    }

    function mountCompleted(path, saved) {
        root.notice = "Filer importerade · " + root.plain(path, 180)
            + (saved ? " · genväg sparad." : " · genvägens sparning är inte bekräftad.")
        root.catalogNotice = root.notice
    }
    function consumeCatalogNotice() {
        var value = root.catalogNotice; root.catalogNotice = ""; return value
    }
    function reviewRow() {
        if (!root.validReview()) return null
        var declared = root.review.declaration || {}
        return {id:"import-review",source_revision:root.review.review_revision,
            name:"Importgranskning: " + root.plain(declared.name, 100),
            format:declared.format,provider:declared.provider,task:declared.task,
            version:declared.version,supported_engines:declared.supported_engines,
            management:declared.management,origins:declared.origins,
            publisher:declared.publisher,maintainer:declared.maintainer,maintenance:declared.maintenance,
            version_requirements:declared.version_requirements,requirements:declared.requirements,
            artifact_kind:declared.artifact_kind,content_kind:declared.content_kind,
            _importReviewData:root.review}
    }

    Connections {
        target: root.surfaceHost
        ignoreUnknownSignals: true
        function onWorkbenchPackageResultChanged(raw) { root.acceptResult(raw) }
    }

    PackageDialogs.FolderDialog {
        id: folderPicker
        objectName: "packageTransferFolderPicker"
        modality: Qt.NonModal
        title: root.picker.kind === "import-review" ? "Välj portabel paketmapp med GG-PACKAGE.json"
            : "Välj föräldramapp för en ny " + (root.picker.kind === "export" ? "export" : "import")
        onAccepted: root.acceptFolder(String(selectedFolder))
        onRejected: {
            var wasChoosing = !!root.picker.kind
            root.picker = {}
            if (wasChoosing) root.notice = "Mappvalet avbröts."
        }
    }

    PackageDialogs.FolderDialog {
        id: backgroundFolderPicker
        objectName: "packageTransferBackgroundFolderPicker"
        options: PackageDialogs.FolderDialog.DontUseNativeDialog
        popupType: PickerControls.Popup.Item
        modality: Qt.NonModal
        title: root.picker.kind === "import-review" ? "Välj portabel paketmapp med GG-PACKAGE.json"
            : "Välj föräldramapp för en ny " + (root.picker.kind === "export" ? "export" : "import")
        onAccepted: root.acceptFolder(String(selectedFolder))
        onRejected: {
            var wasChoosing = !!root.picker.kind
            root.picker = {}
            if (wasChoosing) root.notice = "Mappvalet avbröts."
        }
    }
}
