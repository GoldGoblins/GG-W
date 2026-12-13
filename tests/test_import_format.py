"""Actual import/reader/CLI/UI format receipts; only owned bounded fixtures."""
from __future__ import annotations

import gc
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
from PySide6.QtCore import QCoreApplication, QEvent, QObject, QUrl
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication
from PIL import Image

from backend import knowledge_atlas as atlas
from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget
from tests.test_knowledge_atlas import make_pdf

PROJECT = Path(__file__).resolve().parents[1]


class ImportFormatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temporary = TemporaryDirectory(prefix="gg-import-format-")
        self.budget = ArtifactBudget(Path(self.temporary.name))
        self.budget.__enter__()
        self.path = self.budget.path
        self.store = self.path / "store"

    def tearDown(self):
        try:
            self.budget.check_budget()
        finally:
            try: self.budget.__exit__(*sys.exc_info())
            finally: self.temporary.cleanup()

    def imported(self, path):
        result = atlas.import_paths([str(path)], root=self.store)
        self.assertEqual(result["status"], "IMPORTED", result)
        return result["results"][0]

    def test_misnamed_pdf_image_and_text_rejected_before_reader_or_store(self):
        pdf = self.path / "manual.pdf"; make_pdf(pdf, ["Owned original PDF"])
        disguised = self.path / "manual.txt"; disguised.write_bytes(pdf.read_bytes())
        png = self.path / "wrong.png"; Image.new("RGB", (6, 8), "green").save(png, format="JPEG")
        text = self.path / "note.pdf"; text.write_text("Harmless plain text", encoding="utf-8")
        with patch.object(atlas, "_extract", side_effect=AssertionError("MISMATCH_REACHED_PARSER")):
            result = atlas.import_paths([str(p) for p in (disguised, png, text)], root=self.store)
        self.assertEqual(result["errors"], 3)
        self.assertEqual([r["format_info"]["identified_format"] for r in result["results"]], ["PDF", "JPEG", "UTF8_TEXT"])
        for row in result["results"]:
            self.assertEqual(row["reason"], "FILE_FORMAT_MISMATCH")
            self.assertEqual(row["format_info"]["parse_status"], "NOT_RUN")
            self.assertEqual(row["format_info"]["reader"], "NONE")
        with atlas._db(self.store) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM sources").fetchone()[0], 0)
        self.assertFalse((self.store / "blobs").exists())

    def test_real_image_and_pdf_parse_records_reopen_with_exact_revision_and_cache(self):
        image = self.path / "rotor.png"; Image.new("RGB", (9, 7), "red").save(image)
        item = self.imported(image)
        self.assertEqual(item["format_info"]["parser_reported_format"], "PNG")
        source = atlas.detail(item["source_id"], root=self.store)["node"]
        first = source["revision"]
        self.assertEqual(source["format_info"], item["format_info"])
        Image.new("RGB", (11, 6), "blue").save(image); self.imported(image)
        old = atlas.page_image(item["source_id"], root=self.store, revision=first)
        self.assertTrue(old["historical"])
        self.assertEqual(old["format_info"], item["format_info"])
        self.assertEqual(old["format_info"]["payload_sha256"], item["format_info"]["payload_sha256"])
        current = atlas.detail(item["source_id"], root=self.store)["node"]
        self.assertNotEqual(current["format_info"]["payload_sha256"], item["format_info"]["payload_sha256"])
        self.assertEqual(self.imported(image)["status"], "CACHED")
        pdf = self.path / "reference.pdf"; make_pdf(pdf, ["Actual bounded PDF parsing"])
        parsed = self.imported(pdf)["format_info"]
        self.assertEqual((parsed["identified_format"], parsed["reader"], parsed["parse_status"]), ("PDF", "QT_PDF", "PARSED"))

    def test_signature_is_candidate_not_parse_and_invalid_json_is_separate(self):
        truncated = self.path / "truncated.png"; truncated.write_bytes(b"\x89PNG\r\n\x1a\nnot an image")
        broken = self.path / "broken.json"; broken.write_text('{"text":NaN}', encoding="utf-8")
        unsupported = self.path / "unsupported.gif"; unsupported.write_bytes(b"GIF89a\x01\x00")
        result = atlas.import_paths([str(p) for p in (truncated, broken, unsupported)], root=self.store)
        image, text, gif = result["results"]
        self.assertEqual(image["reason"], "INVALID_IMAGE")
        self.assertEqual(image["format_info"]["identification_basis"], "SIGNATURE_CANDIDATE")
        self.assertEqual(image["format_info"]["parse_status"], "FAILED")
        self.assertEqual(text["reason"], "INVALID_JSON_FORMAT")
        self.assertEqual(text["format_info"]["identified_format"], "UTF8_TEXT")
        self.assertEqual(gif["reason"], "UNSUPPORTED_FILE_TYPE")
        self.assertEqual(gif["format_info"]["identified_format"], "GIF")
        self.assertEqual(list(self.store.glob(".import-*")), [])
        self.assertEqual(list((self.store / "blobs").iterdir()), [])

    def test_public_cli_keeps_unicode_json_and_structured_format_fields(self):
        path = self.path / "unicode.json"; path.write_text('{"text":"Räkor 🐉"}', encoding="utf-8")
        code, out, err, trigger = run_bounded([sys.executable, "-X", "utf8", "-B", str(PROJECT / "gg-knowledge"),
            "--root", str(self.store), "import", str(path)], cwd=PROJECT, timeout=15, max_output_bytes=65536)
        self.assertEqual((code, trigger), (0, "NONE"), err)
        record = json.loads(out)["results"][0]
        self.assertEqual(record["format_info"]["identified_format"], "JSON")
        self.assertEqual(record["format_info"]["payload_sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertIn("Räkor 🐉", atlas.source_page(record["source_id"], root=self.store)["text"])

    def test_zip_directory_and_misnamed_member_have_distinct_actual_outcomes(self):
        archive = self.path / "bundle.zip"
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr("wrong.pdf", "This is plain UTF-8 text.")
            handle.writestr("good.txt", "Owned original text")
        listed = atlas.zip_list(archive)
        self.assertEqual(listed["format_info"]["parse_status"], "DIRECTORY_PARSED_MEMBERS_NOT_READ")
        result = atlas.import_zip(archive, ["wrong.pdf", "good.txt"], listed["archive_digest"], root=self.store)
        self.assertEqual((result["imported"], result["errors"]), (1, 1))
        self.assertEqual(result["results"][0]["format_info"]["identified_format"], "UTF8_TEXT")
        self.assertEqual(result["results"][0]["format_info"]["parse_status"], "NOT_RUN")
        corrupt = self.path / "truncated.zip"; corrupt.write_bytes(b"PK\x03\x04truncated")
        failed = atlas.zip_list(corrupt)
        self.assertEqual(failed["format_info"]["identified_format"], "ZIP")
        self.assertEqual(failed["format_info"]["parse_status"], "FAILED")
        disguised = self.path / "pretend.zip"; disguised.write_text("Harmless text", encoding="utf-8")
        self.assertEqual(atlas.zip_list(disguised)["reason"], "FILE_FORMAT_MISMATCH")

    def test_legacy_and_damaged_format_receipts_never_gain_parse_success(self):
        path = self.path / "text.txt"; path.write_text("Owned unchanged text", encoding="utf-8")
        item = self.imported(path)
        with atlas._db(self.store) as db:
            db.execute("UPDATE import_formats SET body=?", ('{"schema":"gg.import-format.v1","payload_sha256":"wrong"}',))
        self.assertEqual(atlas.detail(item["source_id"], root=self.store)["node"]["format_info"]["parse_status"], "RECEIPT_DAMAGED")
        with atlas._db(self.store) as db: db.execute("DELETE FROM import_formats")
        self.assertEqual(self.imported(path)["format_info"]["parse_status"], "NOT_RECORDED")

    def test_normal_mz_text_is_not_a_pe_file_and_complete_pe_header_stays_candidate(self):
        path = self.path / "note.txt"
        path.write_text("MZ is a normal prefix in this harmless UTF-8 note.", encoding="utf-8")
        self.assertEqual(self.imported(path)["format_info"]["identified_format"], "UTF8_TEXT")
        # Header-only inert bytes, not an executable and never executed.
        header = bytearray(80); header[:2] = b"MZ"; header[60:64] = (64).to_bytes(4, "little"); header[64:68] = b"PE\0\0"
        other = self.path / "header.txt"; other.write_bytes(header)
        item = atlas.import_paths([str(other)], root=self.store)["results"][0]
        self.assertEqual(item["format_info"]["identified_format"], "PE_CANDIDATE")
        self.assertEqual(item["format_info"]["parse_status"], "NOT_RUN")

    def test_identity_matching_incomplete_or_inconsistent_receipt_is_damaged(self):
        path = self.path / "original.txt"; path.write_text("Owned unchanged original", encoding="utf-8")
        item = self.imported(path); complete = item["format_info"]
        short = {k: complete[k] for k in ("schema", "payload_sha256", "declared_extension", "parse_status")}
        cases = [short, {**complete, "reader": "NONE"}, {**complete, "identified_format": "PDF"},
                 {**complete, "payload_bytes": True}, {**complete, "parse_status": "FAILED"}]
        for value in cases:
            with self.subTest(value=value):
                with atlas._db(self.store) as db: db.execute("UPDATE import_formats SET body=?", (json.dumps(value),))
                actual = atlas.detail(item["source_id"], root=self.store)["node"]["format_info"]
                self.assertEqual(actual["parse_status"], "RECEIPT_DAMAGED")
                self.assertEqual(actual["identified_format"], "UNKNOWN")

    def test_actual_zip_directory_parser_failure_preserves_candidate_and_outcome(self):
        archive = self.path / "bad-extra.zip"
        entry = zipfile.ZipInfo("note.txt"); entry.extra = b"\x99\x99\x05\x00x"
        with zipfile.ZipFile(archive, "w") as handle: handle.writestr(entry, "Owned text")
        result = atlas.zip_list(archive)
        self.assertEqual(result["reason"], "ZIP_UNREADABLE")
        info = result["format_info"]
        self.assertEqual(info["declared_extension"], ".zip")
        self.assertEqual(info["identified_format"], "ZIP")
        self.assertEqual(info["reader"], "BOUNDED_ZIP_DIRECTORY")
        self.assertEqual(info["parse_status"], "FAILED")
        self.assertEqual(atlas.import_zip(archive, ["note.txt"], "unused", root=self.store)["format_info"], info)

    def test_unsupported_zip_version_and_invalid_member_encoding_are_structured(self):
        archive = self.path / "version.zip"
        entry = zipfile.ZipInfo("note.txt"); entry.extract_version = 99
        with zipfile.ZipFile(archive, "w") as handle: handle.writestr(entry, "Owned text")
        invalid = self.path / "name.zip"
        with zipfile.ZipFile(invalid, "w") as handle: handle.writestr("note.txt", "Owned text")
        raw = bytearray(invalid.read_bytes()); central = raw.index(b"PK\x01\x02")
        for offset in (6, central + 8): raw[offset:offset+2] = (int.from_bytes(raw[offset:offset+2], "little") | 0x800).to_bytes(2, "little")
        raw[30] = 255; raw[central + 46] = 255; invalid.write_bytes(raw)
        for path, reason in ((archive, "ZIP_FEATURE_UNSUPPORTED"), (invalid, "ZIP_MEMBER_NAME_INVALID")):
            with self.subTest(path=path.name):
                result = atlas.zip_list(path)
                self.assertEqual(result["status"], "ERROR")
                self.assertEqual(result["reason"], reason)
                self.assertEqual(result["format_info"]["identified_format"], "ZIP")
                self.assertEqual(result["format_info"]["parse_status"], "FAILED")

    def test_broken_deflate_member_is_read_failure_without_claimed_source_format(self):
        archive = self.path / "bad-deflate.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as handle:
            handle.writestr("note.txt", "Owned source contents " * 3)
        raw = bytearray(archive.read_bytes())
        start = 30 + int.from_bytes(raw[26:28], "little") + int.from_bytes(raw[28:30], "little")
        size = int.from_bytes(raw[18:22], "little"); raw[start:start+size] = b"\xff" * size
        archive.write_bytes(raw)
        listed = atlas.zip_list(archive)
        self.assertEqual(listed["status"], "ZIP_SELECTION_REQUIRED")
        result = atlas.import_zip(archive, ["note.txt"], listed["archive_digest"], root=self.store)
        item = result["results"][0]
        self.assertEqual(item["reason"], "ZIP_MEMBER_READ_FAILED")
        self.assertEqual(item["format_info"]["identified_format"], "UNKNOWN")
        self.assertEqual(item["format_info"]["reader"], "ZIP_MEMBER_READ")
        self.assertEqual(item["format_info"]["parse_status"], "FAILED")

    def test_actual_qml_import_signal_displays_format_and_retained_source_fields(self):
        from tests.test_knowledge_reader import Host, variant
        from shiboken6 import delete
        host = Host(self.store)
        QQmlEngine.setObjectOwnership(host, QQmlEngine.CppOwnership)
        view = QQuickView()
        try:
            view.setSource(QUrl.fromLocalFile(str(PROJECT / "qml/components/KnowledgeSurface.qml")))
            self.assertEqual(view.status(), QQuickView.Ready, [e.toString() for e in view.errors()])
            root = view.rootObject(); root.setProperty("surfaceHost", host)
            path = self.path / "wrong.pdf"; path.write_text("Actual harmless text", encoding="utf-8")
            result = atlas.import_paths([str(path)], root=self.store)
            host.knowledgeImportFinished.emit(json.dumps(result)); self.app.processEvents()
            messages = variant(root.property("importMessages"))
            self.assertIn(".pdf", messages[0]); self.assertIn("UTF8_TEXT", messages[0]); self.assertIn("NONE", messages[0])
            valid = self.path / "valid.txt"; valid.write_text("Owned retained source", encoding="utf-8")
            imported = atlas.import_paths([str(valid)], root=self.store)
            host.knowledgeImportFinished.emit(json.dumps(imported)); self.app.processEvents()
            self.assertIn("tolkad", variant(root.property("importMessages"))[0])
            detail = atlas.detail(imported["results"][0]["source_id"], root=self.store)
            root.setProperty("selectedNode", detail["node"]); self.app.processEvents()
            label = root.findChild(QObject, "knowledgeSourceFormat")
            self.assertIsNotNone(label)
            self.assertIn("UTF8_TEXT", label.property("text"))
            self.assertEqual(root.property("selectionSummary"), detail["node"]["summary"])
            self.assertFalse(view.isVisible())
        finally:
            view.setSource(QUrl()); delete(view); host.bridge.shutdown(); delete(host)
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            self.app.processEvents(); gc.collect()


if __name__ == "__main__": unittest.main()
