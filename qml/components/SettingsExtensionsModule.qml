pragma ComponentBehavior: Bound


import "." as RuntimeTheme
import QtQuick
import QtQuick.Controls

Item {
    id: root
    readonly property bool narrow: width < 440
    objectName: "settingsExtensionsModule"

    property string extensionsJson: "[]"
    property string packagesJson: "[]"
    property string packageResultJson: "{}"
    signal extensionEnabledChangedByUser(string extensionId, bool enabled)
    signal resetExtensionsRequested()
    signal packagesRefreshRequested()
    signal packagePreflightRequested(string refJson)

    implicitHeight: root.narrow ? Math.max(520, body.implicitHeight + 34) : 520

    function rows() {
        try {
            var value = JSON.parse(root.extensionsJson || "[]")
            return value instanceof Array ? value : []
        } catch (err) {
            return []
        }
    }

    function filteredRows() {
        var query = root.searchText.trim().toLowerCase()
        var source = root.listRows()
        if (!query)
            return source
        var result = []
        for (var i = 0; i < source.length; ++i) {
            var row = source[i] || {}
            var haystack = [
                row.id,
                row.name,
                row.kind,
                row.group,
                row.description,
                row.hostKind,
                row.activation, row.format, row.provider, row.task, row.purpose,
                row.artifact_kind, row.content_kind, row.management, row.management_provenance,
                row.publisher, row.maintainer, row.maintenance,
                (row.requirements || []).join(" "),
                (row.version_requirements || []).join(" "),
                root.termsTooltip(row),
                (row.origins || []).map(function(origin) { return origin.value || "" }).join(" "),
                (row.supported_engines || []).join(" "),
                (row.commands || []).join(" "),
                (row.views || []).join(" "),
                (row.settings || []).join(" ")
            ].join(" ").toLowerCase()
            if (haystack.indexOf(query) >= 0)
                result.push(row)
        }
        return result
    }

    function enabledCount() {
        var source = root.rows()
        var count = 0
        for (var i = 0; i < source.length; ++i) {
            if (source[i] && source[i].enabled)
                count += 1
        }
        return count
    }

    function packageRows() {
        try {
            var value = JSON.parse(root.packagesJson || "[]")
            return value instanceof Array ? value : []
        } catch (err) {
            return []
        }
    }

    function listRows() {
        return root.rows().map(function(row) { return Object.assign({}, row, {_package: false}) })
            .concat(root.packageRows().map(function(row) { return Object.assign({}, row, {_package: true}) }))
    }

    onPackagesJsonChanged: {
        var selected
        try { selected = JSON.parse(root.inspectedPackageRefJson || "{}") } catch (err) { selected = {} }
        if (selected.id && !root.packageRows().some(function(row) { return row.id === selected.id }))
            root.inspectedPackageRefJson = "{}"
    }

    function packageText(value) {
        // Explicit ranges: Qt property-escape regexes do not reliably filter controls.
        return String(value || "").replace(/[\u0000-\u001f\u007f-\u009f\u00ad\u0600-\u0605\u061c\u06dd\u070f\u0890-\u0891\u08e2\u180e\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u206f\ufeff\ufff9-\ufffb]/g, " ")
            .replace(/\ud804[\udcbd\udccd]|\ud80d[\udc30-\udc3f]|\ud82f[\udca0-\udca3]|\ud834[\udd73-\udd7a]|\udb40[\udc01\udc20-\udc7f]/g, " ")
            .replace(/\b[0-9a-f]{64}\b/gi, "[revision]")
            .replace(/\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b/gi, "[referens]")
    }

    function packageVersion(row) {
        return row.version && row.version.declared
            ? root.packageText(row.version.declared) : "version saknas"
    }

    function packageReference(row) {
        return {id: String(row.id || ""), source_revision: String(row.source_revision || "")}
    }

    function inspectPackage(row) {
        var reference = root.packageReference(row)
        if (!reference.id || !reference.source_revision)
            return
        root.inspectedPackageRefJson = JSON.stringify(reference)
        root.packagePreflightRequested(root.inspectedPackageRefJson)
        var terms = root.termsTooltip(row)
        if (terms) {
            root.termsDetailsText = terms
            termsDetails.open()
        }
    }

    function packageResult(row) {
        var selected, result
        try {
            selected = JSON.parse(root.inspectedPackageRefJson || "{}")
            result = JSON.parse(root.packageResultJson || "{}")
        } catch (err) {
            return null
        }
        if (selected.id !== row.id)
            return null
        if (selected.source_revision !== row.source_revision)
            return {uiState: "STALE"}
        var reference = result.reference || {id: result.package_id, source_revision: result.source_revision}
        if (reference.id !== selected.id)
            return {uiState: "PENDING"}
        if (reference.source_revision !== selected.source_revision || result.error === "PACKAGE_SOURCE_CHANGED")
            return {uiState: "STALE"}
        return result
    }

    function resourceText(resource) {
        var state = {PRESENT: "finns", MISSING: "saknas", CHANGED: "ändrad", UNKNOWN: "okänd", BLOCKED: "blockerad"}
        return root.packageText(resource.path || "resurs") + ": " + (state[resource.status] || "okänd")
    }

    function packageSummary(row) {
        if (row._importReviewData)
            return "Importgranskning · " + row._importReviewData.files.length + " inkluderade filer · "
                + (row._importReviewData.coverage === "PARTIAL" ? "redovisade luckor" : "filbytes verifierade")
        var offers = (row.catalog_terms_view || {}).offers || []
        if (offers.length) {
            var historical = offers.some(function(offer) { return offer.state === "HISTORICAL" })
            return (historical ? "Historiska erbjudanden" : "Deklarerade erbjudanden")
                + " · " + offers.length + " · kontotillgång och användbar kvot okända"
        }
        if (row.catalog_terms_history)
            return "Sparade källvillkor · aktuella erbjudanden och kontotillgång okända"
        var result = root.packageResult(row)
        if (result && result.uiState === "STALE")
            return "Inaktuell förkontroll · paketet har ändrats; kontrollera igen."
        if (result && result.uiState === "PENDING")
            return "Förkontroll väntar · inget nytt resultat för detta paket."
        if (result) {
            var resources = result.resources || []
            var issues = resources.filter(function(item) { return item.status !== "PRESENT" })
            if (issues.length)
                return root.resourceText(issues[0]) + (issues.length > 1 ? " · +" + (issues.length - 1) + " resurser" : "")
            if (result.omissions && result.omissions.length)
                return root.packageText(result.omissions[0].path || "Paketet") + ": ofullständig kontroll"
            if (result.integration === "POLICY_BLOCKED")
                return "Integration blockerad av motorns policy · statisk kontroll."
            if (result.error)
                return "Förkontrollen kunde inte slutföras · kontrollera igen."
            return "Statisk kontroll · laddning och fungerande integration är oprövade."
        }
        return root.packageText(row.provider || "lokalt paket") + " · " + root.packageText(row.format || "okänd typ")
            + " · " + root.packageText(row.task || row.purpose || "laddning och integration är oprövade")
    }

    function componentTooltip(row) {
        return ["Deklarerad utgivare: " + root.packageText(row.publisher || "okänd"),
                "Deklarerat underhållsansvar: " + root.packageText(row.maintainer || "okänt"),
                "Deklarerat underhåll: " + root.packageText(row.maintenance || "okänt"),
                "Deklarerade versionskrav: " + root.packageText((row.version_requirements || []).join(", ") || "okända"),
                "Deklarerade förkrav: " + root.packageText((row.requirements || []).join(", ") || "okända")].join("\n")
    }

    function packageTooltip(row) {
        if (row._importReviewData) {
            var review = row._importReviewData, lines = [root.packageText(row.name), root.packageSummary(row),
                "Filtyper och ursprung är deklarerade. Motorinstallation och integration är oprövade.",
                root.componentTooltip(row)]
            for (var i = 0; i < review.files.length; ++i)
                lines.push(root.packageText(review.files[i].path) + " · " + root.packageText(review.files[i].role)
                           + " · " + review.files[i].bytes + " byte")
            for (var j = 0; j < review.availability.length; ++j)
                if (review.availability[j].status !== "INCLUDED")
                    lines.push(root.packageText(review.availability[j].path) + " · "
                        + root.packageText(review.availability[j].status) + " · " + root.packageText(review.availability[j].reason))
            for (var k = 0; k < (row.origins || []).length; ++k)
                lines.push("Deklarerat ursprung: " + root.packageText(row.origins[k].value))
            return lines.join("\n")
        }
        var lines = [root.packageText(row.name || "PAKET") + " · " + root.packageVersion(row),
                     root.packageText(row.format || "okänd typ") + " · " + root.packageText(row.provider || "lokalt paket"),
                     "Deklarerat motorstöd: " + root.packageText((row.supported_engines || []).join(", ") || "okänt"),
                     root.packageSummary(row), root.componentTooltip(row),
                     "Deklarerad artefakt: " + root.packageText(row.artifact_kind || "UNKNOWN")
                         + " / innehållstyp: " + root.packageText(row.content_kind || "UNKNOWN")]
        var terms = root.termsTooltip(row)
        if (terms) lines.push(terms)
        var management = {UPSTREAM_MANAGED: "Upstream-hanterat", LOCAL_VARIANT: "Egen variant",
                          LOCAL_EDITABLE: "Eget redigerbart", UNKNOWN: "Okänd"}
        lines.push("Hantering: " + (management[row.management] || "Okänd")
                   + " · deklarationsursprung: " + root.packageText(row.management_provenance || "UNKNOWN"))
        var origins = row.origins || []
        if (!origins.length)
            lines.push("Ursprung: ej deklarerat")
        for (var originIndex = 0; originIndex < origins.length; ++originIndex) {
            var origin = origins[originIndex]
            lines.push("Ursprung (" + root.packageText(origin.kind || "UNKNOWN") + " / "
                       + root.packageText(origin.provenance || "UNKNOWN") + "): " + root.packageText(origin.value))
        }
        var stages = row.stages || {}
        lines.push("Installation: oprövad")
        lines.push(stages.discovery && stages.discovery.status === "CATALOG_DETECTED"
            ? "Upptäckt: lokal katalog · motorns upptäckt är oprövad"
            : "Upptäckt: okänd · motorns upptäckt är oprövad")
        lines.push("Laddning: oprövad")
        lines.push(stages.integration && stages.integration.status === "POLICY_BLOCKED"
            ? "Fungerande integration: blockerad av deklarerad motorpolicy"
            : "Fungerande integration: oprövad")
        var result = root.packageResult(row)
        if (result && !result.uiState) {
            var resources = result.resources || []
            for (var i = 0; i < resources.length; ++i)
                lines.push(root.resourceText(resources[i]))
            var omissions = result.omissions || []
            for (var j = 0; j < omissions.length; ++j)
                lines.push(root.packageText(omissions[j].path || "Paketet") + ": ej fullständigt kontrollerad")
        }
        return lines.join("\n")
    }

    function termsTooltip(row) {
        var lines = []
        var views = []
        if (row.catalog_terms_view)
            views.push({view: row.catalog_terms_view, label: "Deklarerade källvillkor"})
        else if (row._importReviewData && row.catalog_terms)
            lines.push("Importens källvillkor är deklarerade; konto och drift är inte verifierade.")
        var history = row.catalog_terms_history
        if (history)
            views.push({view: history.view, label: "Sparade källvillkor · byteunderlag läst " + history.recorded_at
                + " · konto inte verifierat"})
        var kinds = {SIGNUP_CREDIT: "signupcredit", RECURRING_FREE_TIER: "återkommande frinivå",
                     PAID: "betalmodell", UNKNOWN: "okänd prisgrund"}
        function known(value) { return value === null || value === undefined || value === "" ? "okänd" : String(value) }
        function source(label, section) {
            var s = (section || {}).source || {}
            return label + ": " + known(s.url) + " · kontrollerad " + known(s.checked_at)
                + " · giltighetsgräns " + known(s.valid_until)
        }
        for (var v = 0; v < views.length; ++v) {
            lines.push(views[v].label)
            var offers = views[v].view.offers || []
            for (var i = 0; i < offers.length; ++i) {
                var o = offers[i], price = o.price || {}, access = o.access || {}, q = o.quota || {}
                var status = o.state === "HISTORICAL" ? "HISTORISKT" : o.state === "RECENT_DECLARATION"
                    ? "nylig deklaration" : "framtida/obekräftat"
                lines.push(o.provider + " / " + o.model + " / " + (o.modalities || []).join(", ")
                    + " · plan " + known(o.plan) + " · " + status)
                lines.push("Deklarerad prisform: " + (kinds[price.kind] || kinds.UNKNOWN)
                    + " · prisgrund " + known(price.basis) + " · aktuell prisform "
                    + (kinds[o.current_price_kind] || kinds.UNKNOWN))
                lines.push("Erbjudandeperiod: " + known((o.period || {}).starts_at) + " — " + known((o.period || {}).ends_at))
                lines.push(source("Erbjudandekälla", {source:o.source}))
                lines.push(source("Priskälla", price))
                lines.push("Åtkomstkrav: " + ((access.requirements || []).join(", ") || "okända")
                    + " · seat " + known(access.seat_type) + " · admin " + known(access.admin_enable)
                    + " · APIcredits " + known(access.api_credits))
                lines.push(source("Åtkomstkälla", access))
                lines.push("Rapporterat abonnemang: " + known((o.subscription || {}).reported_plan)
                    + " · faktiskt konto: okänt")
                lines.push(source("Abonnemangskälla", o.subscription))
                lines.push("Rapporterad drift: " + known((o.drift || {}).reported_status) + " · faktisk drift: oprövad")
                lines.push(source("Driftkälla", o.drift))
                lines.push("Gemensam kvotpool: " + o.provider + " / " + known(q.pool_id)
                    + " · deklarerad kapacitet " + known(q.capacity) + " · deklarerat kvar " + known(q.remaining)
                    + " " + known(q.unit) + " · användbar kvot okänd")
                lines.push("Återställning: " + known(q.reset_at) + " · rollover " + known(q.rollover))
                lines.push(source("Kvotkälla", q))
            }
            lines.push("Delade pooler räknas en gång per provider; deklarerad kvot är inte verifierad kontokapacitet.")
        }
        var savedAccess = (history || {}).preserved_access || []
        for (var a = 0; a < savedAccess.length; ++a) {
            var old = savedAccess[a]
            lines.push("Senast sparat känt åtkomstfält · " + old.provider + " / " + old.model + " / "
                + (old.modalities || []).join(", ") + " · plan " + known(old.plan) + " · " + old.field + ": "
                + (old.value instanceof Array ? old.value.join(", ") : known(old.value))
                + " · källbytes sparade " + old.recorded_at)
            lines.push(source("Sparad åtkomstkälla", old))
        }
        var savedPrice = (history || {}).preserved_price || []
        for (var p = 0; p < savedPrice.length; ++p) {
            var oldPrice = savedPrice[p]
            var priceAge = oldPrice.source_age === "HISTORICAL" ? "HISTORISKT källunderlag"
                : oldPrice.source_age === "RECENT_DECLARATION" ? "nyligt sparat källunderlag" : "framtida/obekräftat källunderlag"
            lines.push("Senast sparat känt prisfält · " + oldPrice.provider + " / " + oldPrice.model + " / "
                + (oldPrice.modalities || []).join(", ") + " · plan " + known(oldPrice.plan) + " · " + oldPrice.field + ": "
                + (oldPrice.field === "kind" ? (kinds[oldPrice.value] || kinds.UNKNOWN) : known(oldPrice.value))
                + " · " + priceAge + " · deklarerad kontrolltid " + known(oldPrice.source_age_days) + " dagar gammal"
                + " · källbytes sparade " + oldPrice.recorded_at + " · aktuell prisgrund och kontotillgång inte verifierade")
            lines.push(source("Sparad priskälla", oldPrice))
        }
        return lines.map(function(line) { return root.packageText(line) }).join("\n")
    }

    property string inspectedPackageRefJson: "{}"
    property string searchText: ""
    property string termsDetailsText: ""

    Dialog {
        id: termsDetails
        objectName: "settingsCatalogTermsDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(860, parent ? Math.max(240, parent.width - 40) : 860)
        height: Math.min(620, parent ? Math.max(200, parent.height - 40) : 620)
        title: "Källvillkor · deklaration och historik"
        standardButtons: Dialog.Close
        contentItem: ScrollView {
            id: termsScroll
            clip: true
            TextArea {
                objectName: "settingsCatalogTermsText"
                width: termsScroll.availableWidth
                text: root.termsDetailsText
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                textFormat: TextEdit.PlainText
                color: RuntimeTheme.GGTheme.text
                font.family: "monospace"
                font.pixelSize: 11
                background: Rectangle { color: RuntimeTheme.GGTheme.panel }
            }
        }
    }

    GgFrame { property string uiColorScope: "ui.widget.SettingsExtensionsModule.GgFrame.1";
        anchors.fill: parent
        leftLegend: "EXTENSIONS · CONTRIBUTIONS"
        rightLegend: root.enabledCount() + " / " + root.rows().length
        backgroundColor: RuntimeTheme.GGTheme.panel
        borderColor: RuntimeTheme.GGTheme.edge
    }

    Column {
        id: body
        anchors.fill: parent
        anchors.leftMargin: 14
        anchors.rightMargin: 14
        anchors.topMargin: 22
        anchors.bottomMargin: 12
        spacing: 8

        GGText { colorKey: "ui.SettingsExtensionsModule.1";
            width: parent.width
            text: "Built-in contributions are the VS Code-style extension seam "
                + "for the existing GG surfaces. Standard keeps every current "
                + "surface enabled. Required core rows cannot be disabled."
            color: RuntimeTheme.GGTheme.text
            wrapMode: Text.WordWrap
            font.family: "monospace"
            font.pixelSize: 11
        }

        Grid {
            objectName: "settingsExtensionFilterRow"
            columns: root.narrow ? 1 : 3
            rowSpacing: root.narrow ? 8 : 0
            columnSpacing: 8
            width: parent.width

            GgField { property string uiColorScope: "ui.widget.SettingsExtensionsModule.GgField.2";
                id: extensionSearch
                objectName: "settingsExtensionSearch"
                width: root.narrow ? parent.width : Math.max(160, parent.width - resetButton.implicitWidth - refreshPackagesButton.implicitWidth - 16)
                placeholderText: "Filter extensions, views, commands..."
                text: root.searchText
                onTextChanged: root.searchText = text
            }

            GgButton { property string uiColorScope: "ui.control.SettingsExtensionsModule.1";
                id: resetButton
                text: "RESET STANDARD"
                onClicked: root.resetExtensionsRequested()
            }

            GgButton {
                id: refreshPackagesButton
                objectName: "settingsPackagesRefreshButton"
                text: "UPPDATERA"
                onClicked: root.packagesRefreshRequested()
            }
        }

        GGText { colorKey: "ui.SettingsExtensionsModule.2";
            width: parent.width
            text: "Built-in activation controls presentation only. Package metadata is declared; "
                + "installation, loading and integration may be unknown."
            color: RuntimeTheme.GGTheme.dim
            wrapMode: Text.WordWrap
            font.family: "monospace"
            font.pixelSize: 10
        }

        ListView {
            id: extensionList
            width: parent.width
            height: root.narrow ? 240 : Math.max(120, parent.height - 128)
            clip: true
            spacing: 5
            model: root.filteredRows()
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: GgScrollBar { property string uiColorScope: "ui.widget.SettingsExtensionsModule.GgScrollBar.4";}

            delegate: Rectangle {
                required property var modelData
                required property int index
                objectName: modelData._package ? "settingsPackageRow" : "settingsContributionRow"
                width: extensionList.width - 8
                height: 58
                color: !modelData._package && modelData.enabled ? "#1c211f" : RuntimeTheme.GGTheme.panel
                border.width: 1
                border.color: !modelData._package && modelData.enabled ? "#51675a" : RuntimeTheme.GGTheme.line
                radius: 2
                HoverHandler { id: packageHover }
                ToolTip {
                    id: packageTip
                    objectName: "settingsPackageTooltip"
                    visible: packageHover.hovered
                    delay: 500
                    text: modelData._package
                        ? (modelData.catalog_terms_view || modelData.catalog_terms_history
                            ? root.packageSummary(modelData) + "\nÖppna VILLKOR för källor, egna datum och sparad historik."
                            : root.packageTooltip(modelData))
                        : root.packageText(modelData.description || modelData.name) + "\n" + root.componentTooltip(modelData)
                          + "\nArbetsyta: " + root.packageText(modelData.hostKind || "ej angiven")
                          + "\nKommandon: " + root.packageText((modelData.commands || []).join(", ") || "ej angivna")
                    contentItem: Text {
                        text: packageTip.text
                        font: packageTip.font
                        wrapMode: Text.Wrap
                        color: packageTip.palette.toolTipText
                        textFormat: Text.PlainText
                    }
                }

                Column {
                    anchors.left: parent.left
                    anchors.leftMargin: 9
                    anchors.right: actionButton.left
                    anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 2

                    GGText { colorKey: "ui.SettingsExtensionsModule.3";
                        width: parent.width
                        objectName: "settingsExtensionTitle"
                        textFormat: Text.PlainText
                        text: modelData._package
                            ? root.packageText(modelData.name || "PAKET") + "  ·  " + root.packageVersion(modelData)
                            : String(modelData.name || modelData.id || "EXTENSION") + "  ·  " + String(modelData.version || "")
                        color: RuntimeTheme.GGTheme.bright
                        font.family: "monospace"
                        font.pixelSize: 11
                        font.bold: true
                        elide: Text.ElideRight
                    }

                    GGText { colorKey: "ui.SettingsExtensionsModule.4";
                        width: parent.width
                        objectName: "settingsExtensionDetail"
                        textFormat: Text.PlainText
                        text: modelData._package ? root.packageSummary(modelData)
                            : String(modelData.id || "") + "  ·  " + String(modelData.description || "")
                        color: RuntimeTheme.GGTheme.dim
                        font.family: "monospace"
                        font.pixelSize: 9
                        elide: Text.ElideRight
                    }
                }

                GgButton { property string uiColorScope: "ui.control.SettingsExtensionsModule.2";
                    id: actionButton
                    objectName: modelData._package ? "settingsPackagePreflightButton" : "settingsContributionToggleButton"
                    anchors.right: parent.right
                    anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    width: 92
                    height: 25
                    text: modelData._importReviewData ? "GRANSKAD" : modelData._package
                        ? (modelData.catalog_terms_view || modelData.catalog_terms_history ? "VILLKOR" : "FÖRKONTROLL") : modelData.required
                        ? "REQUIRED" : (modelData.enabled ? "DISABLE" : "ENABLE")
                    enabled: !modelData._importReviewData && (modelData._package ? Boolean(modelData.id && modelData.source_revision) : !modelData.required)
                    checkable: !modelData._package && !modelData.required
                    checked: !modelData._package && Boolean(modelData.enabled)
                    onClicked: {
                        if (modelData._package)
                            root.inspectPackage(modelData)
                        else
                            root.extensionEnabledChangedByUser(String(modelData.id || ""), !Boolean(modelData.enabled))
                    }
                }
            }
        }

        GGText { colorKey: "ui.SettingsExtensionsModule.5";
            visible: root.filteredRows().length === 0
            width: parent.width
            text: "No contribution matches the current filter."
            color: RuntimeTheme.GGTheme.accent
            font.family: "monospace"
            font.pixelSize: 11
        }
    }
}
