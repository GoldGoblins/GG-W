#!/usr/bin/env python3
"""Build GG's compact, searchable and interactive upgrade checklist.

This reads the durable JSON, not the old research scratch tree. Completion is
never inferred from old research, from a phase step, or from a user's PDF tick.
Run --check for a data-only validation. PDF authoring requires the artifact
operation marker described by the PDF skill to have been run by the caller.

Dependencies: reportlab and pypdf. Use --dependency-dir to reuse an existing
installation. An existing local .runtime/pdf-authoring-libs installation is
discovered automatically; third-party packages are never added to the source export.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA = REPO_ROOT / "knowledge/research/gg-desktop-upgrade-checklist-2026-11-29.json"
DEFAULT_OUTPUT = REPO_ROOT / "output/pdf/GG AI Desktop - Uppgraderingschecklista.pdf"
LOCAL_DEPENDENCIES = REPO_ROOT / ".runtime/pdf-authoring-libs"
STATUS = {"väntande": "Väntande", "pågår": "Pågår", "klart": "Verifierat klart"}
VERIFICATION_STAGES = (("code_test", "Kod/test"), ("live", "Live"))
W, H = 595.276, 841.89
MARGIN = 35.0
GUTTER = 18.0
BOTTOM = 45.0
TOP = H - 79.0
INK = "#192A37"
ACCENT = "#7A591C"
MUTED = "#52616C"
LINE = "#D8DDE0"


def clean(value: Any) -> str:
    """Keep searchable Swedish text while normalizing unsupported dash forms."""
    return re.sub("[\u2010-\u2015\u2212]", "-", str(value or "")).replace("\u00a0", " ")


def entries(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [*data["first_phase"]["steps"], *data["cards"]]


def field_name(item: dict[str, Any]) -> str:
    """Keep legacy single-checkbox names for CODE/TEST, never for live proof."""
    return "check_" + re.sub(r"[^a-zA-Z0-9_]", "_", item["id"])


def live_field_name(item: dict[str, Any]) -> str:
    return "live_" + re.sub(r"[^a-zA-Z0-9_]", "_", item["id"])


def stage_field_name(item: dict[str, Any], stage: str) -> str:
    if stage == "code_test":
        return field_name(item)
    if stage == "live":
        return live_field_name(item)
    raise ValueError(f"Unknown verification stage: {stage}")


def verified_checks(data: dict[str, Any]) -> dict[str, bool]:
    """Read-only, canonical expected form values; personal ticks are excluded."""
    return {
        stage_field_name(item, stage): item["verification"][stage]["verified"]
        for item in entries(data)
        for stage, _ in VERIFICATION_STAGES
    }


def merge_checks(data: dict[str, Any], previous: dict[str, bool], *,
                 preserve: bool = True) -> tuple[dict[str, bool], set[str]]:
    """Preserve each personal field independently without changing any gate.

    A v1 PDF contains only check_* fields, so its ticks can only become personal
    CODE/TEST ticks. No per-item fallback or promotion into live_* is allowed.
    """
    canonical = verified_checks(data)
    manual = {
        name for name, checked in previous.items()
        if preserve and checked is True and name in canonical and not canonical[name]
    }
    return {name: verified or name in manual for name, verified in canonical.items()}, manual


def verification_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "items": len(items),
        "code_test": sum(item["verification"]["code_test"]["verified"] for item in items),
        "live": sum(item["verification"]["live"]["verified"] for item in items),
        "complete": sum(item["verification"]["verified"] for item in items),
    }


def _evidence(value: Any, ident: str) -> None:
    if not isinstance(value, list):
        raise ValueError(f"Evidence must be a list: {ident}")
    for evidence in value:
        if not isinstance(evidence, dict) or any(
            not isinstance(evidence.get(key), str) or not evidence[key].strip()
            for key in ("kind", "result")
        ):
            raise ValueError(f"Evidence needs an explicit kind and result: {ident}")


def _verification_stage(value: Any, ident: str) -> bool:
    required = {"verified", "verified_at", "source_version", "summary", "evidence"}
    if not isinstance(value, dict) or not required.issubset(value):
        raise ValueError(f"Incomplete verification stage: {ident}")
    if type(value["verified"]) is not bool:
        raise ValueError(f"Verification must be a boolean: {ident}")
    if not isinstance(value["summary"], str):
        raise ValueError(f"Verification summary must be text: {ident}")
    for key in ("verified_at", "source_version"):
        if value[key] is not None and not isinstance(value[key], str):
            raise ValueError(f"Verification {key} must be text or null: {ident}")
    _evidence(value["evidence"], ident)
    if value["verified"]:
        if any(not isinstance(value[key], str) or not value[key].strip()
               for key in ("verified_at", "source_version", "summary")) or not value["evidence"]:
            raise ValueError(f"Verified stage needs dated evidence, source version and summary: {ident}")
        try:
            stamp = datetime.fromisoformat(value["verified_at"].replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"Invalid verification timestamp: {ident}") from exc
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError(f"Verification timestamp needs a timezone: {ident}")
    return value["verified"]


def validate_data(data: dict[str, Any]) -> dict[str, Any]:
    if data.get("schema") != "gg.desktop.upgrade-checklist.v2":
        raise ValueError("Unsupported checklist schema")
    cards = data.get("cards", [])
    categories = data.get("categories", [])
    if len(cards) != data["source_catalog"]["card_count"] or len(cards) != 602:
        raise ValueError("The checklist must retain all 602 original cards")
    if len(categories) != 20 or len(set(categories)) != 20:
        raise ValueError("The checklist must retain all 20 original categories")
    seen: set[str] = set()
    seen_fields: set[str] = set()
    card_ids = {card["id"] for card in cards}
    for item in entries(data):
        ident = item.get("id")
        if not ident or ident in seen:
            raise ValueError(f"Missing or duplicate stable ID: {ident!r}")
        seen.add(ident)
        if not item.get("title") or item.get("status") not in STATUS:
            raise ValueError(f"Invalid title/status: {ident}")
        verification = item.get("verification", {})
        if not isinstance(verification, dict) or type(verification.get("verified")) is not bool:
            raise ValueError(f"Aggregate verification must be a boolean: {ident}")
        code = _verification_stage(verification.get("code_test"), f"{ident}/code_test")
        live = _verification_stage(verification.get("live"), f"{ident}/live")
        if live and not code:
            raise ValueError(f"Live verification requires verified code/test: {ident}")
        done = code and live
        if verification["verified"] != done or (item["status"] == "klart") != done:
            raise ValueError(f"Status and verification disagree: {ident}")
        if code and not live and item["status"] != "pågår":
            raise ValueError(f"Code/test without live verification must remain in progress: {ident}")
        _evidence(item.get("evidence", []), str(ident))
        for stage, _ in VERIFICATION_STAGES:
            name = stage_field_name(item, stage)
            if name in seen_fields:
                raise ValueError(f"Duplicate form field name: {name}")
            seen_fields.add(name)
        for related in item.get("related_card_ids", []):
            if related not in card_ids:
                raise ValueError(f"Unknown related card {related}: {ident}")
    for card in cards:
        if not re.fullmatch(r"\d{2}\.\d{2}", card["id"]):
            raise ValueError(f"Invalid original card ID: {card['id']}")
        if card.get("category") not in categories:
            raise ValueError(f"Unknown category: {card['id']}")
    return {
        "cards": len(cards), "categories": len(categories),
        "phase_steps": len(data["first_phase"]["steps"]),
        "fields": len(seen_fields),
        "verification": verification_counts(entries(data)),
        "statuses": dict(Counter(item["status"] for item in entries(data))),
    }


def load_pdf_modules(dependency_dir: Path | None) -> tuple[Any, Any, Any, Any, Any, Any]:
    if dependency_dir:
        sys.path.insert(0, str(dependency_dir.resolve()))
    try:
        from reportlab.pdfgen import canvas
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.lib import colors
        from pypdf import PdfReader, PdfWriter
    except ImportError as exc:
        raise SystemExit("reportlab and pypdf are required; reuse their existing installation with --dependency-dir") from exc
    return canvas, pdfmetrics, TTFont, colors, PdfReader, PdfWriter


def register_fonts(pdfmetrics: Any, TTFont: Any) -> None:
    candidates = [
        (Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/segoeui.ttf",
         Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/segoeuib.ttf"),
        (Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
         Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")),
    ]
    for regular, bold in candidates:
        if regular.is_file() and bold.is_file():
            pdfmetrics.registerFont(TTFont("GGText", str(regular)))
            pdfmetrics.registerFont(TTFont("GGBold", str(bold)))
            return
    raise RuntimeError("No Swedish-capable font found (Segoe UI or DejaVu Sans required)")


def wrap(value: Any, width: float, font: str, size: float, pdfmetrics: Any) -> list[str]:
    result: list[str] = []
    for paragraph in clean(value).splitlines() or [""]:
        words = paragraph.split()
        line = ""
        for word in words:
            candidate = f"{line} {word}".strip()
            if pdfmetrics.stringWidth(candidate, font, size) <= width:
                line = candidate
            else:
                if line:
                    result.append(line)
                # Rare long tokens are split without discarding searchable text.
                line = ""
                for char in word:
                    if pdfmetrics.stringWidth(line + char, font, size) > width and line:
                        result.append(line)
                        line = ""
                    line += char
        if line or not words:
            result.append(line)
    return result


def source_uri(source: dict[str, Any]) -> str:
    if source.get("url"):
        return source["url"]
    path = Path(source["path"])
    if not path.is_absolute():
        path = REPO_ROOT / path
    return path.resolve().as_uri()


def read_existing_checks(path: Path, PdfReader: Any) -> dict[str, bool]:
    if not path.is_file():
        return {}
    reader = PdfReader(str(path))
    fields = reader.get_fields() or {}
    if not fields:
        raise ValueError("Existing PDF has no canonical form fields; manual ticks cannot be preserved safely")
    checks: dict[str, bool] = {}
    widgets: dict[str, bool] = {}
    for page in reader.pages:
        for ref in page.get("/Annots", []):
            widget = ref.get_object()
            if widget.get("/Subtype") != "/Widget":
                continue
            parent = widget.get("/Parent")
            parent = parent.get_object() if parent else widget
            name = str(parent.get("/T", widget.get("/T", "")))
            value = widget.get("/V", parent.get("/V", "/Off"))
            checked = str(value) != "/Off"
            if name in widgets:
                raise ValueError(f"Ambiguous duplicate widget: {name}")
            widgets[name] = checked
    if set(fields) != set(widgets):
        raise ValueError("Existing canonical fields and page widgets differ; manual ticks cannot be preserved safely")
    for name, field in fields.items():
        checked = str(field.get("/V", "/Off")) != "/Off"
        if name not in widgets or widgets[name] != checked:
            raise ValueError(f"Existing canonical field/widget disagree: {name}")
        checks[name] = checked
    return checks


def evidence_text(evidence: dict[str, Any]) -> str:
    value = " - ".join(str(evidence.get(key) or "") for key in ("command", "result") if evidence.get(key))
    if evidence.get("path"):
        value += " [" + evidence["path"] + "]"
    return value


def build_plan(data: dict[str, Any], pdfmetrics: Any, manual: set[str]) -> list[dict[str, Any]]:
    pages: list[dict[str, Any]] = [
        {"kind": "intro", "title": "Uppgraderingschecklista", "anchor": "intro"},
        {"kind": "toc", "title": "Innehåll", "anchor": "contents"},
    ]
    scope_lines = wrap(data["first_phase"]["scope"], W - 2 * MARGIN, "GGText", 8.5, pdfmetrics)
    phase_page = {"kind": "phase", "title": data["first_phase"]["title"], "anchor": "first-phase",
                  "scope_lines": scope_lines, "items": []}
    pages.append(phase_page)
    y = TOP - 7 - len(scope_lines) * 11 - 18
    for item in data["first_phase"]["steps"]:
        blocks = []
        for label, value in [("Arbete", item["description"]),
                             ("Klart när", " ".join(item["acceptance"]))]:
            blocks.append((label, wrap(value, W - 2 * MARGIN, "GGText", 8.3, pdfmetrics)))
        current_evidence: set[str] = set()
        for stage, label in VERIFICATION_STAGES:
            verification = item["verification"][stage]
            value = ("Verifierat. " if verification["verified"] else "Ej verifierat. ") + verification["summary"]
            if verification["verified"]:
                value += f" Kontrollerat {verification['verified_at']}. Källa: {verification['source_version']}"
            blocks.append((label, wrap(value, W - 2 * MARGIN, "GGText", 8.3, pdfmetrics)))
            for evidence in verification["evidence"]:
                value = evidence_text(evidence)
                current_evidence.add(value)
                blocks.append((label + " - belägg", wrap(value, W - 2 * MARGIN, "GGText", 7.7, pdfmetrics)))
        # Preserve distinct historical results without repeating evidence that
        # is already assigned to one of the two canonical verification stages.
        for evidence in item.get("evidence", []):
            value = evidence_text(evidence)
            if value not in current_evidence:
                blocks.append(("Historik - belägg", wrap(value, W - 2 * MARGIN, "GGText", 7.7, pdfmetrics)))
        titles = wrap(f"{item['id']}  {item['title']}", W - 2 * MARGIN, "GGBold", 9.3, pdfmetrics)
        height = 40 + len(titles) * 11 + sum(13 + len(lines) * 10 for _, lines in blocks)
        if height > TOP - 12 - BOTTOM:
            raise ValueError(f"Phase step too large for a page; shorten its evidence: {item['id']}")
        if y - height < BOTTOM:
            phase_page = {"kind": "phase", "title": data["first_phase"]["title"], "items": []}
            pages.append(phase_page)
            y = TOP - 12
        phase_page["items"].append({"item": item, "y": y, "height": height, "titles": titles, "blocks": blocks})
        y -= height + 11
    width = (W - 2 * MARGIN - GUTTER) / 2
    for number, category in enumerate(data["categories"], 1):
        category_cards = [card for card in data["cards"] if card["category"] == category]
        page = {"kind": "category", "title": f"{number:02d}  {category}", "anchor": f"category-{number:02d}", "items": []}
        pages.append(page)
        column, y = 0, TOP - 21
        for item in category_cards:
            titles = wrap(f"{item['id']}  {item['title']}", width, "GGBold", 8.4, pdfmetrics)
            description = wrap(item["description"], width, "GGText", 7.5, pdfmetrics)
            result = wrap(item.get("result_summary", ""), width, "GGText", 7.2, pdfmetrics) if item.get("result_summary") else []
            height = 35 + len(titles) * 10 + len(description) * 9.2 + len(result) * 8.8 + (11 if result else 0)
            if height > TOP - BOTTOM - 22:
                raise ValueError(f"Checklist card too large for a column: {item['id']}")
            if y - height < BOTTOM:
                if column == 0:
                    column, y = 1, TOP - 21
                else:
                    page = {"kind": "category", "title": f"{number:02d}  {category}", "items": []}
                    pages.append(page)
                    column, y = 0, TOP - 21
            page["items"].append({"item": item, "x": MARGIN + column * (width + GUTTER), "y": y,
                                  "height": height, "width": width, "titles": titles,
                                  "description": description, "result": result})
            # Leave room for the next title's ascenders above its baseline;
            # otherwise the previous separator runs through that title.
            y -= height + 16
    return pages


def write_pdf(data: dict[str, Any], output: Path, plan: list[dict[str, Any]], checks: dict[str, bool],
              manual: set[str], modules: tuple[Any, ...]) -> dict[str, Any]:
    canvas, pdfmetrics, TTFont, colors, PdfReader, PdfWriter = modules
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=(W, H), pageCompression=1)
    c.setTitle("GG AI Desktop - Uppgraderingschecklista")
    c.setAuthor("Gold Goblins")
    c.setSubject("Kod/test och live verifieras separat; personliga kryss ändrar aldrig klart-status")
    page_numbers = {page["anchor"]: i + 1 for i, page in enumerate(plan) if "anchor" in page}

    def text(value: str, x: float, y: float, font: str = "GGText", size: float = 8.5, color: str = INK) -> None:
        c.setFillColor(colors.HexColor(color))
        c.setFont(font, size)
        c.drawString(x, y, clean(value))

    def paragraph(value: str, x: float, y: float, width: float, size: float = 9, leading: float = 13,
                  font: str = "GGText", color: str = INK) -> float:
        for line in wrap(value, width, font, size, pdfmetrics):
            text(line, x, y, font, size, color)
            y -= leading
        return y

    def link(label: str, uri: str, x: float, y: float, size: float = 8) -> None:
        text(label, x, y, size=size, color=ACCENT)
        c.linkURL(uri, (x, y - 2, x + pdfmetrics.stringWidth(clean(label), "GGText", size), y + size + 1), relative=0, thickness=0)

    def checkbox(item: dict[str, Any], stage: str, label: str, x: float, y: float, size: float) -> None:
        name = stage_field_name(item, stage)
        c.acroForm.checkbox(name=name, tooltip=clean(f"{item['id']} {label}: egen avbockning ändrar inte verifiering eller fortsättningsgrind"),
                            x=x, y=y - 2, size=10, checked=checks[name], buttonStyle="check",
                            borderWidth=0.7, borderColor=colors.HexColor(MUTED),
                            fillColor=colors.white, textColor=colors.HexColor(INK), forceBorder=True)
        caption = label + (" (egen markering)" if name in manual else "")
        text(caption, x + 15, y, size=size, color=ACCENT if name in manual else INK)

    def checkbox_row(item: dict[str, Any], x: float, y: float, *, phase: bool) -> None:
        spacing, size = (168, 8.2) if phase else (125, 7.1)
        for index, (stage, label) in enumerate(VERIFICATION_STAGES):
            checkbox(item, stage, label, x + index * spacing, y, size)

    for index, page in enumerate(plan, 1):
        if "anchor" in page:
            c.bookmarkPage(page["anchor"])
            c.addOutlineEntry(clean(page["title"]), page["anchor"], level=0, closed=False)
        text("GG AI DESKTOP", MARGIN, H - 29, "GGBold", 8.3, ACCENT)
        text(data["updated_at"][:10], W - MARGIN - 49, H - 29, size=7.5, color=MUTED)
        c.setStrokeColor(colors.HexColor(LINE))
        c.line(MARGIN, H - 39, W - MARGIN, H - 39)
        text(page["title"], MARGIN, H - 62, "GGBold", 16 if page["kind"] == "intro" else 12)
        if page["kind"] == "intro":
            y = TOP - 23
            y = paragraph("En arbetslista från idé till verifierat resultat", MARGIN, y, W - 2 * MARGIN, 15, 20, "GGBold", ACCENT) - 12
            y = paragraph(data["original_intent"], MARGIN, y, W - 2 * MARGIN, 10, 15) - 18
            main_counts = verification_counts(data["cards"])
            phase_counts = verification_counts(data["first_phase"]["steps"])
            y = paragraph(f"602 huvudkort / 20 kapitel. Kod/test: {main_counts['code_test']} av 602. "
                          f"Live: {main_counts['live']} av 602. Helt klara: {main_counts['complete']}.",
                          MARGIN, y, W - 2 * MARGIN, 10, 15, "GGBold") - 8
            y = paragraph(f"Första etappen ({phase_counts['items']} steg): kod/test {phase_counts['code_test']}, "
                          f"live {phase_counts['live']}, båda verifierade {phase_counts['complete']}.",
                          MARGIN, y, W - 2 * MARGIN, 10, 15, "GGBold") - 15
            if data.get("execution_policy", {}).get("defer_live_until_all_code_test_complete") is True:
                total = main_counts['items'] + phase_counts['items']
                code = main_counts['code_test'] + phase_counts['code_test']
                live = main_counts['live'] + phase_counts['live']
                y = paragraph(f"Aktuell arbetsordning: slutför kod/test för samtliga {total} punkter "
                              f"före återstående samlade LIVE-prov. Totalt nu: {code} kod/test och {live} LIVE.",
                              MARGIN, y, W - 2 * MARGIN, 10, 15, "GGBold", ACCENT) - 15
            elif data.get("execution_policy", {}).get("batch_delivery"):
                batch = data['execution_policy']['batch_delivery']
                y = paragraph(f"Aktuell etapp: cirka {batch['target_new_whole_code_test_points']} nya kod/test-punkter "
                              f"sedan senaste omstarten; {batch['accepted_since_basis']} godkända hittills. "
                              "Därefter sammanhängande patch, vanlig omstart och faktiska LIVE-prov före nästa etapp.",
                              MARGIN, y, W - 2 * MARGIN, 10, 15, "GGBold", ACCENT) - 15
            for title, value in [
                ("Två rutor per punkt", "Kod/test gäller genomförd ändring och verifierade test. Live gäller separat dokumenterad provning efter omstart. Den angivna liveomfattningen kan vara ett normalt flöde; rutan intygar inte automatiskt alla felvägar eller direkt MCP-provning."),
                ("Helt klart och arbete i grupper", "Både kod/test och live måste vara verifierade med daterad källa och evidens i JSON innan punkten är helt klar. Oberoende och relaterat arbete får genomföras i samma grupp utifrån verkliga beroenden. Ett delsteg färdigmarkerar inte sitt huvudkort."),
                ("Egna markeringar", "Båda rutorna är interaktiva och kan sparas i en PDF-läsare. Personliga kryss bevaras och märks egen markering vid regenerering; de ändrar aldrig JSON-status, verifieringsantal eller fortsättningsgrind. Äldre enkla kryss förs endast till Kod/test, aldrig till Live."),
                ("Historik och regenerering", "Originalkatalogens forskning är idéunderlag. Produktens befintliga design bevaras. Generatorn bevarar normalt egna kryss separat för varje ruta. --manual-checks reset återställer personliga kryss; verifierade JSON-värden behålls."),
            ]:
                text(title, MARGIN, y, "GGBold", 10)
                y = paragraph(value, MARGIN, y - 16, W - 2 * MARGIN, 9, 13) - 17
            text("Underlag", MARGIN, y, "GGBold", 10)
            y -= 18
            for source in data["sources"]:
                link(source["label"], source_uri(source), MARGIN, y, 8.5)
                y -= 18
        elif page["kind"] == "toc":
            y = TOP - 17
            rows = [("Första etappen - avgränsade ändringar och belägg", "first-phase")]
            rows += [(f"{number:02d}  {category}", f"category-{number:02d}") for number, category in enumerate(data["categories"], 1)]
            for label, anchor in rows:
                text(label, MARGIN, y, "GGBold" if anchor == "first-phase" else "GGText", 9.5)
                text(str(page_numbers[anchor]), W - MARGIN - 18, y, size=9.5, color=ACCENT)
                c.linkRect("", anchor, (MARGIN, y - 4, W - MARGIN, y + 12), relative=0, thickness=0)
                y -= 25
            paragraph("Klicka på en rad för att gå till kapitlet. Varje huvudkort behåller sitt ID från originalkatalogen. Detaljer och källor finns i det länkade originalunderlaget.",
                      MARGIN, y - 12, W - 2 * MARGIN, 9, 13, color=MUTED)
        elif page["kind"] == "phase":
            scope_y = TOP - 7
            for line in page.get("scope_lines", []):
                text(line, MARGIN, scope_y, size=8.5, color=MUTED)
                scope_y -= 11
            for placement in page["items"]:
                item, y = placement["item"], placement["y"]
                for line in placement["titles"]:
                    text(line, MARGIN, y, "GGBold", 9.3)
                    y -= 11
                text(STATUS[item["status"]] + " / berör " + ", ".join(item["related_card_ids"]),
                     MARGIN, y - 1, size=7.5, color=ACCENT)
                y -= 15
                checkbox_row(item, MARGIN, y, phase=True)
                y -= 20
                for label, lines in placement["blocks"]:
                    text(label, MARGIN, y, "GGBold", 7.8, MUTED)
                    y -= 12
                    for line in lines:
                        text(line, MARGIN, y, size=7.7 if label.endswith("belägg") else 8.3)
                        y -= 10
        else:
            for placement in page["items"]:
                item, x, y = placement["item"], placement["x"], placement["y"]
                c.bookmarkHorizontalAbsolute("card-" + item["id"].replace(".", "-"), y + 4)
                for line in placement["titles"]:
                    text(line, x, y, "GGBold", 8.4)
                    y -= 10
                text(STATUS[item["status"]], x, y - 1, size=7.1, color=ACCENT)
                y -= 14
                checkbox_row(item, x, y, phase=False)
                y -= 17
                for line in placement["description"]:
                    text(line, x, y, size=7.5)
                    y -= 9.2
                if placement["result"]:
                    text("Resultat", x, y - 1, "GGBold", 7.2, MUTED)
                    y -= 11
                    for line in placement["result"]:
                        text(line, x, y, size=7.2)
                        y -= 8.8
                c.setStrokeColor(colors.HexColor(LINE))
                c.line(x, placement["y"] - placement["height"] - 3, x + placement["width"], placement["y"] - placement["height"] - 3)
        c.setStrokeColor(colors.HexColor(LINE))
        c.line(MARGIN, 34, W - MARGIN, 34)
        text("Kod/test + Live krävs för klart. Egna kryss ändrar inte verifieringen.", MARGIN, 23, size=7, color=MUTED)
        text(f"{index} / {len(plan)}", W - MARGIN - 36, 23, size=7, color=MUTED)
        c.linkRect("", "contents", (MARGIN, 18, MARGIN + 180, 32), relative=0, thickness=0)
        c.showPage()
    c.save()
    buffer.seek(0)
    writer = PdfWriter()
    writer.clone_document_from_reader(PdfReader(buffer))
    from pypdf.generic import BooleanObject, NameObject
    writer.root_object["/AcroForm"].get_object()[NameObject("/NeedAppearances")] = BooleanObject(False)
    writer.update_page_form_field_values(None, {name: "/Yes" if checked else "/Off" for name, checked in checks.items()}, auto_regenerate=False)
    writer.add_metadata({"/GGChecklistSchema": data["schema"], "/GGManualChecks": str(len(manual)),
                         "/GGUpdatedAt": data["updated_at"]})
    output.parent.mkdir(parents=True, exist_ok=True)
    # Atomic publication also preserves an existing user-marked output if the
    # write or the canonical/widget/AP validation fails.
    fd, temporary = tempfile.mkstemp(prefix=".gg-checklist-", suffix=".pdf", dir=output.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            writer.write(stream)
        report = validate_pdf(Path(temporary), checks, PdfReader, data)
        os.replace(temporary, output)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return report


def validate_pdf(path: Path, expected: dict[str, bool], PdfReader: Any,
                 data: dict[str, Any] | None = None) -> dict[str, Any]:
    reader = PdfReader(str(path))
    fields = reader.get_fields() or {}
    if set(fields) != set(expected):
        raise ValueError("Canonical /Fields do not match the checklist entries")
    widgets: dict[str, bool] = {}
    for page in reader.pages:
        for ref in page.get("/Annots", []):
            widget = ref.get_object()
            if widget.get("/Subtype") != "/Widget":
                continue
            parent = widget.get("/Parent")
            parent = parent.get_object() if parent else widget
            name = str(parent.get("/T", widget.get("/T", "")))
            value = str(widget.get("/V", parent.get("/V", "/Off")))
            appearance_state = str(widget.get("/AS", "/Off"))
            normal = widget.get("/AP", {}).get("/N")
            normal = normal.get_object() if normal else None
            if not name or name in widgets or not normal or value not in ("/Off", "/Yes"):
                raise ValueError(f"Missing/ambiguous widget or normal appearance: {name}")
            if appearance_state != value:
                raise ValueError(f"Widget appearance disagrees with its effective value: {name}")
            # Both appearances are needed: every initially empty live box must
            # remain visibly interactive when a PDF reader toggles it later.
            for state in ("/Off", "/Yes"):
                if state not in normal or not normal[state].get_object().get_data():
                    raise ValueError(f"Missing/empty appearance stream {state}: {name}")
            widgets[name] = value != "/Off"
    if set(widgets) != set(expected):
        raise ValueError("Page /Widget annotations do not match the checklist entries")
    for name, checked in expected.items():
        if fields[name].get("/FT") != "/Btn" or int(fields[name].get("/Ff", 0)) & 1:
            raise ValueError(f"Checklist field is not an interactive checkbox: {name}")
        canonical = str(fields[name].get("/V", "/Off"))
        if canonical != ("/Yes" if checked else "/Off") or widgets[name] != checked:
            raise ValueError(f"Canonical field/widget state mismatch: {name}")
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    if "Uppgraderingschecklista" not in text or "602" not in text:
        raise ValueError("Expected searchable text is missing")
    if data is not None:
        # Joining wrapped text without whitespace also handles long tokens
        # split across lines. Every original title and description is checked.
        searchable = re.sub(r"\s+", "", clean(text))
        required_text = [category for category in data["categories"]]
        required_text.extend(value for item in data["cards"] for value in
                             (item["id"], item["title"], item["description"]))
        for value in required_text:
            if re.sub(r"\s+", "", clean(value)) not in searchable:
                raise ValueError(f"Missing original checklist text: {value}")
    return {"pages": len(reader.pages), "fields": len(fields), "widgets": len(widgets),
            "checked": sum(expected.values()), "appearance_streams_validated": len(widgets),
            "checked_code_test": sum(value for name, value in expected.items() if name.startswith("check_")),
            "checked_live": sum(value for name, value in expected.items() if name.startswith("live_")),
            "searchable_text": True}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--dependency-dir", type=Path,
                        default=LOCAL_DEPENDENCIES if LOCAL_DEPENDENCIES.is_dir() else None)
    parser.add_argument("--preserve-from", type=Path, help="Previous filled PDF; defaults to --output when it exists")
    parser.add_argument("--manual-checks", choices=("preserve", "reset"), default="preserve")
    parser.add_argument("--check", action="store_true", help="Validate JSON only; do not import PDF dependencies or author a PDF")
    parser.add_argument("--validate-pdf", type=Path, help="Read-only validation of an existing generated PDF")
    args = parser.parse_args()
    data = json.loads(args.data.read_text(encoding="utf-8"))
    summary = validate_data(data)
    if args.check:
        print(json.dumps(summary, ensure_ascii=False))
        return 0
    modules = load_pdf_modules(args.dependency_dir)
    canvas, pdfmetrics, TTFont, colors, PdfReader, PdfWriter = modules
    verified = verified_checks(data)
    if args.validate_pdf:
        # Existing personal values are intentionally accepted and never promoted
        # into JSON verification status by read-only validation.
        values = read_existing_checks(args.validate_pdf, PdfReader)
        if set(values) != set(verified):
            raise ValueError("Existing PDF fields differ from the durable checklist")
        print(json.dumps(validate_pdf(args.validate_pdf, values, PdfReader, data), ensure_ascii=False))
        return 0
    if args.preserve_from is not None and not args.preserve_from.is_file():
        parser.error("--preserve-from must name an existing PDF; no manual checks have been reset")
    previous = args.preserve_from or args.output
    old_checks = read_existing_checks(previous, PdfReader) if args.manual_checks == "preserve" else {}
    checks, manual = merge_checks(data, old_checks, preserve=args.manual_checks == "preserve")
    register_fonts(pdfmetrics, TTFont)
    plan = build_plan(data, pdfmetrics, manual)
    result = write_pdf(data, args.output, plan, checks, manual, modules)
    print(json.dumps({**summary, **result, "manual_checks_preserved": len(manual), "output": str(args.output.resolve())}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
