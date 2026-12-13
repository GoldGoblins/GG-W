"""Two-stage checklist invariants and real interactive PDF regression tests.

The caller must run the PDF skill's artifact marker before running this module:
the PDF tests author only small, owned, automatically cleaned test artifacts.
No running desktop, network, canonical checklist, or user PDF is changed.
"""
from __future__ import annotations

import copy
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.test_artifact_budget import ArtifactBudget
from tools.research import build_upgrade_checklist as builder


def stage(verified: bool, *, live: bool = False) -> dict:
    return {
        "verified": verified,
        "verified_at": "2026-11-29T19:12:19+01:00" if verified else None,
        "source_version": "Synthetic test fixture, not a product verification" if verified else None,
        "summary": "Fixtur: angivet normalt flöde efter omstart." if live else "Fixtur: kod och test.",
        "evidence": [{"kind": "live" if live else "test", "result": "Synthetic fixture result",
                      "path": "tests/test_upgrade_checklist_generator.py"}] if verified else [],
    }


def fixture() -> dict:
    """611 points with the intended 9 code / 2 live / 2 complete separation."""
    categories = [f"Kapitel {number:02d}" for number in range(1, 21)]
    cards = []
    for number, category in enumerate(categories, 1):
        for offset in range(1, (30 if number < 20 else 32) + 1):
            cards.append({
                "id": f"{number:02d}.{offset:02d}", "category": category,
                "title": f"Förslag {number:02d}.{offset:02d} med sökbar svensk titel",
                "description": f"Bevara källa, återgång och verifierat resultat för förslag {number:02d}.{offset:02d}.",
                "status": "väntande", "result_summary": "", "evidence": [],
                "verification": {"verified": False, "code_test": stage(False), "live": stage(False, live=True)},
            })
    for card in cards[:3]:
        card["status"] = "pågår"
    steps = []
    for number in range(1, 10):
        live = number in (3, 4)
        steps.append({
            "id": f"K1.{number:02d}", "title": f"Avgränsat steg {number}",
            "description": "Fixtur för två oberoende verifieringsdelar.",
            "acceptance": ["Båda delarna krävs för helt klart."],
            "related_card_ids": ["01.01"], "status": "klart" if live else "pågår",
            "result_summary": "Fixturens angivna omfattning.", "evidence": [],
            "verification": {"verified": live, "code_test": stage(True), "live": stage(live, live=True)},
        })
    return {
        "schema": "gg.desktop.upgrade-checklist.v2", "updated_at": "2026-11-29T19:30:00+01:00",
        "original_intent": "Fixtur: kontrollera kod/test och live var för sig.",
        "source_catalog": {"card_count": 602}, "sources": [],
        "categories": categories, "cards": cards,
        "first_phase": {"title": "Första etappen", "scope": "Live avser bara det dokumenterade normala flödet.", "steps": steps},
    }


class ChecklistValidationTests(unittest.TestCase):
    def test_counts_and_complete_gate_require_both_stages(self):
        summary = builder.validate_data(fixture())
        self.assertEqual(summary["fields"], 1222)
        self.assertEqual(summary["verification"], {"items": 611, "code_test": 9, "live": 2, "complete": 2})
        self.assertEqual(summary["statuses"], {"klart": 2, "pågår": 10, "väntande": 599})

    def test_rejects_false_complete_and_truthy_verification(self):
        for mutation in ("false_complete", "aggregate_string", "stage_string"):
            with self.subTest(mutation=mutation):
                data = fixture()
                item = data["first_phase"]["steps"][0]
                if mutation == "false_complete":
                    item["status"] = "klart"
                    item["verification"]["verified"] = True
                elif mutation == "aggregate_string":
                    item["verification"]["verified"] = "false"
                else:
                    item["verification"]["code_test"]["verified"] = "true"
                with self.assertRaises(ValueError):
                    builder.validate_data(data)

    def test_rejects_live_without_verified_code_test(self):
        data = fixture()
        item = data["cards"][0]
        item["verification"]["live"] = stage(True, live=True)
        with self.assertRaisesRegex(ValueError, "Live verification requires"):
            builder.validate_data(data)

    def test_verified_stage_requires_dated_source_summary_and_evidence(self):
        mutations = {"verified_at": ("yesterday", "2026-11-29T19:12:19"),
                     "source_version": ("",), "summary": ("",), "evidence": ([],)}
        for key, values in mutations.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    data = fixture()
                    data["first_phase"]["steps"][0]["verification"]["code_test"][key] = value
                    with self.assertRaises(ValueError):
                        builder.validate_data(data)

    def test_legacy_tick_is_code_only_and_never_promoted_to_live(self):
        data = fixture()
        item = data["cards"][0]
        checks, manual = builder.merge_checks(data, {builder.field_name(item): True})
        self.assertTrue(checks[builder.field_name(item)])
        self.assertFalse(checks[builder.live_field_name(item)])
        self.assertEqual(manual, {builder.field_name(item)})
        self.assertFalse(item["verification"]["verified"])

    def test_personal_code_and_live_ticks_are_independent_of_gate(self):
        data = fixture()
        original = copy.deepcopy(data)
        first, second = data["cards"][:2]
        previous = {builder.field_name(first): True, builder.live_field_name(second): True}
        checks, manual = builder.merge_checks(data, previous)
        self.assertTrue(checks[builder.field_name(first)])
        self.assertFalse(checks[builder.live_field_name(first)])
        self.assertFalse(checks[builder.field_name(second)])
        self.assertTrue(checks[builder.live_field_name(second)])
        self.assertEqual(manual, set(previous))
        self.assertEqual(data, original)
        reset, reset_manual = builder.merge_checks(data, previous, preserve=False)
        self.assertEqual(reset, builder.verified_checks(data))
        self.assertFalse(reset_manual)
        self.assertEqual(builder.verification_counts(builder.entries(data))["complete"], 2)


class ChecklistPdfTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = builder.load_pdf_modules(builder.LOCAL_DEPENDENCIES if builder.LOCAL_DEPENDENCIES.is_dir() else None)
        builder.register_fonts(cls.modules[1], cls.modules[2])

    def small_pdf(self, path: Path, names: dict[str, bool]):
        canvas = self.modules[0].Canvas(str(path), pagesize=(builder.W, builder.H))
        canvas.drawString(35, 780, "Uppgraderingschecklista 602")
        for index, (name, checked) in enumerate(names.items()):
            canvas.acroForm.checkbox(name=name, x=40, y=700-index*25, checked=checked,
                                    buttonStyle="check", size=10)
        canvas.showPage()
        canvas.save()

    def test_pdf_roundtrip_preserves_legacy_and_independent_live_ticks(self):
        data = fixture()
        before = copy.deepcopy(data)
        first, second = data["cards"][:2]
        reader_class, writer_class = self.modules[4:6]
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve(), byte_cap=16 * 1024**2) as budget:
            legacy = budget.path / "legacy.pdf"
            self.small_pdf(legacy, {builder.field_name(first): True})
            previous = builder.read_existing_checks(legacy, reader_class)
            checks, manual = builder.merge_checks(data, previous)
            self.assertFalse(checks[builder.live_field_name(first)])
            output = budget.path / "two-stage.pdf"
            plan = builder.build_plan(data, self.modules[1], manual)
            self.assertEqual(sum(len(page.get("items", [])) for page in plan if page["kind"] == "category"), 602)
            self.assertTrue(all(item["y"]-item["height"] >= builder.BOTTOM
                                for page in plan for item in page.get("items", [])))
            report = builder.write_pdf(data, output, plan, checks, manual, self.modules)
            self.assertEqual((report["fields"], report["widgets"]), (1222, 1222))
            self.assertEqual((report["checked_code_test"], report["checked_live"]), (10, 2))
            fields = reader_class(str(output)).get_fields()
            self.assertEqual(str(fields[builder.field_name(first)]["/V"]), "/Yes")
            self.assertEqual(str(fields[builder.live_field_name(first)]["/V"]), "/Off")

            # A user then ticks only Live on a different, still unverified card.
            edited = budget.path / "personally-marked.pdf"
            writer = writer_class()
            writer.clone_document_from_reader(reader_class(str(output)))
            writer.update_page_form_field_values(None, {builder.live_field_name(second): "/Yes"}, auto_regenerate=False)
            with edited.open("wb") as stream:
                writer.write(stream)
            values = builder.read_existing_checks(edited, reader_class)
            checks, manual = builder.merge_checks(data, values)
            self.assertEqual(manual, {builder.field_name(first), builder.live_field_name(second)})
            regenerated = budget.path / "regenerated.pdf"
            report = builder.write_pdf(data, regenerated, builder.build_plan(data, self.modules[1], manual),
                                       checks, manual, self.modules)
            self.assertEqual((report["checked_code_test"], report["checked_live"]), (10, 3))
            self.assertFalse(checks[builder.live_field_name(first)])
            self.assertFalse(checks[builder.field_name(second)])
            self.assertEqual(data, before)
            text = "\n".join(page.extract_text() or "" for page in reader_class(str(regenerated)).pages)
            self.assertIn("egen markering", text)
            budget.check_budget()

    def test_rejects_orphan_widgets_stale_values_and_missing_toggle_appearance(self):
        from pypdf.generic import ArrayObject, NameObject

        reader_class, writer_class = self.modules[4:6]
        expected = {"check_fixture": False, "live_fixture": False}
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve(), byte_cap=16 * 1024**2) as budget:
            source = budget.path / "source.pdf"
            self.small_pdf(source, expected)
            builder.validate_pdf(source, expected, reader_class)
            for defect in ("orphan", "stale_value", "missing_yes_appearance"):
                with self.subTest(defect=defect):
                    writer = writer_class()
                    writer.clone_document_from_reader(reader_class(str(source)))
                    widget = writer.pages[0]["/Annots"][0].get_object()
                    if defect == "orphan":
                        form = writer.root_object["/AcroForm"].get_object()
                        form[NameObject("/Fields")] = ArrayObject(list(form["/Fields"])[1:])
                    elif defect == "stale_value":
                        widget[NameObject("/V")] = NameObject("/Yes")
                    else:
                        normal = widget["/AP"]["/N"].get_object()
                        del normal[NameObject("/Yes")]
                    broken = budget.path / f"{defect}.pdf"
                    with broken.open("wb") as stream:
                        writer.write(stream)
                    if defect == "orphan":
                        with self.assertRaises(ValueError):
                            builder.read_existing_checks(broken, reader_class)
                    else:
                        with self.assertRaises(ValueError):
                            builder.validate_pdf(broken, expected, reader_class)
            budget.check_budget()

    def test_phase_height_guard_stops_unbounded_evidence(self):
        data = fixture()
        data["first_phase"]["steps"][0]["verification"]["code_test"]["evidence"][0]["result"] = "Långt belägg. " * 3000
        with self.assertRaisesRegex(ValueError, "Phase step too large"):
            builder.build_plan(data, self.modules[1], set())


if __name__ == "__main__":
    unittest.main()
