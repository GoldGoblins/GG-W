"""Authored schedules share state, remain bounded and retain source revisions."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend import knowledge_atlas as atlas, knowledge_scenes as scenes
from backend import knowledge_timeline as timeline
from backend.platform_support import local_file_path


def schedule():
    return {"schema": timeline.SCHEMA, "duration_seconds": 2, "illustrative": True,
        "keyframes": [
            {"time": 0, "state": {"rotorX": .2, "rotorY": .4, "rpm": 0}},
            {"time": 1, "state": {"rotorX": .6, "rotorY": .8, "rpm": 100}},
            {"time": 2, "state": {"rotorX": .8, "rotorY": .2, "rpm": 200}}],
        "hotspots": [{"id": "rotor", "x": "rotorX", "y": "rotorY"}],
        "indicators": [{"id": "speed", "label": "Rotation", "field": "rpm", "unit": "rpm"}]}


class TimelineTests(unittest.TestCase):
    def test_linear_seek_uses_one_state_for_hotspot_and_indicator(self):
        raw = schedule()
        original = copy.deepcopy(raw)
        value = timeline.state_at(timeline.validate(raw, hotspot_ids={"rotor"}), .5)
        self.assertAlmostEqual(value["state"]["rotorX"], .4)
        self.assertAlmostEqual(value["state"]["rotorY"], .6)
        self.assertEqual(value["state"]["rpm"], 50)
        self.assertEqual(value["hotspot_positions"][0]["x"], value["state"]["rotorX"])
        self.assertEqual(value["indicators"][0]["value"], value["state"]["rpm"])
        self.assertEqual(value, timeline.state_at(raw, .5))
        self.assertEqual(raw, original)
        self.assertTrue(value["illustrative"])
        self.assertEqual(value["model_calls"], 0)

    def test_exact_knots_endpoints_and_step_mode(self):
        raw = schedule()
        for t, rpm in [(0, 0), (1, 100), (2, 200)]:
            self.assertEqual(timeline.state_at(raw, t)["state"]["rpm"], rpm)
        raw["interpolation"] = "step"
        self.assertEqual(timeline.state_at(raw, .999)["state"]["rpm"], 0)
        self.assertEqual(timeline.state_at(raw, 1)["state"]["rpm"], 100)
        self.assertEqual(timeline.state_at(raw, 2)["state"]["rpm"], 200)

    def test_invalid_duration_or_seek_time_is_rejected(self):
        for duration in (0, -1, True, float("nan"), float("inf"), 3601):
            raw = schedule()
            raw["duration_seconds"] = duration
            with self.subTest(duration=duration), self.assertRaises(ValueError):
                timeline.validate(raw)
        for stamp in (-.1, 2.1, True, float("nan"), "1"):
            with self.subTest(stamp=stamp), self.assertRaises(ValueError):
                timeline.state_at(schedule(), stamp)

    def test_schedule_requires_ordered_matching_complete_frames(self):
        for mode in ("short", "start", "end", "duplicate", "fields"):
            raw = schedule()
            if mode == "short":
                raw["keyframes"] = raw["keyframes"][:1]
            elif mode == "start":
                raw["keyframes"][0]["time"] = .1
            elif mode == "end":
                raw["keyframes"][-1]["time"] = 1.9
            elif mode == "duplicate":
                raw["keyframes"][1]["time"] = 0
            else:
                del raw["keyframes"][1]["state"]["rpm"]
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                timeline.validate(raw)

    def test_only_finite_numbers_and_declared_fields_are_accepted(self):
        for value in (True, "__import__('os').system('noop')", {}, [], float("nan"), 2**4096):
            raw = schedule()
            raw["keyframes"][0]["state"]["rpm"] = value
            with self.subTest(value=type(value).__name__), self.assertRaises(ValueError):
                timeline.validate(raw)
        for field in ("constructor", "__proto__", "x.y", "rpm()"):
            raw = schedule()
            for row in raw["keyframes"]:
                row["state"][field] = 0
            with self.subTest(field=field), self.assertRaises(ValueError):
                timeline.validate(raw)

    def test_unknown_keys_expressions_and_invalid_interpolation_are_rejected(self):
        raw = schedule()
        raw["command"] = "do something"
        with self.assertRaises(ValueError):
            timeline.validate(raw)
        for interpolation in ("eval", "cubic(user_code)", [], True):
            raw = schedule()
            raw["interpolation"] = interpolation
            with self.subTest(interpolation=interpolation), self.assertRaises(ValueError):
                timeline.validate(raw)

    def test_hotspots_must_exist_and_stay_inside_raster(self):
        with self.assertRaisesRegex(ValueError, "HOTSPOT_NOT_FOUND"):
            timeline.validate(schedule(), hotspot_ids={"other"})
        for mode in ("position", "field", "duplicate", "missing_axis"):
            raw = schedule()
            if mode == "position":
                raw["keyframes"][1]["state"]["rotorX"] = 1.1
            elif mode == "field":
                raw["hotspots"][0]["x"] = "missing"
            elif mode == "duplicate":
                raw["hotspots"].append(raw["hotspots"][0])
            else:
                raw["hotspots"][0] = {"id": "rotor"}
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                timeline.validate(raw)

    def test_indicator_ids_fields_units_and_empty_binding_set_are_bounded(self):
        for mode in ("duplicate", "field", "unit", "none"):
            raw = schedule()
            if mode == "duplicate":
                raw["indicators"].append(raw["indicators"][0])
            elif mode == "field":
                raw["indicators"][0]["field"] = "missing"
            elif mode == "unit":
                raw["indicators"][0]["unit"] = "x" * 33
            else:
                raw["indicators"] = [];raw["hotspots"] = []
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                timeline.validate(raw)

    def test_keyframe_field_and_encoded_size_limits(self):
        raw = schedule()
        raw["keyframes"] = raw["keyframes"] * 100
        with self.assertRaisesRegex(ValueError, "KEYFRAMES_INVALID"):
            timeline.validate(raw)
        raw = schedule()
        for row in raw["keyframes"]:
            row["state"].update({"value" + str(i): i for i in range(65)})
        with self.assertRaisesRegex(ValueError, "STATE_INVALID"):
            timeline.validate(raw)
        raw = schedule();raw["extra"] = "x" * timeline.MAX_BYTES
        with self.assertRaisesRegex(ValueError, "SIZE_LIMIT"):
            timeline.validate(raw)

    def test_citation_expansion_also_respects_size_limit(self):
        raw = schedule()
        raw["citations"] = [{"source_id": "source", "page": 1, "quote": "x" * 3000} for _ in range(8)]
        raw["indicators"] = [{"id": "meter" + str(i), "label": "Meter", "field": "rpm"}
                             for i in range(32)]
        with self.assertRaisesRegex(ValueError, "SIZE_LIMIT"):
            timeline.validate(raw)


class PublishedTimelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="gg-timeline-")
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name);self.root = self.folder / "store"
        self.source = self.folder / "motor.txt"
        self.source.write_text("The rotor is inside the housing.", encoding="utf-8")
        self.source_id = atlas.import_paths([self.source], root=self.root)["results"][0]["source_id"]
        self.citation = {"source_id": self.source_id, "page": 1, "quote": "The rotor is inside the housing."}
        self.image = self.folder / "motor.png"
        Image.new("RGB", (100, 100), "#203040").save(self.image)
        self.payload = {"schema": scenes.SCHEMA, "title": "Authored rotor illustration", "image_path": str(self.image),
            "illustrative": False, "hotspots": [{"id": "rotor", "label": "Rotor", "x": .2, "y": .4,
                "summary": "The rotor is inside the housing.", "citations": [self.citation]}],
            "timeline": schedule()}

    def test_published_timeline_freezes_source_image_and_checks_shared_state(self):
        published = scenes.publish(self.payload, root=self.root)
        self.assertEqual(published["status"], "SCENE_PUBLISHED")
        stored = scenes.read(published["scene_id"], root=self.root)["scene"]
        asset = local_file_path(stored["image_url"])
        frozen = asset.read_bytes()
        Image.new("RGB", (100, 100), "white").save(self.image)
        value = scenes.state_at(published["scene_id"], .5, root=self.root)
        self.assertEqual(value["status"], "SCENE_STATE")
        self.assertEqual(value["indicators"][0]["value"], value["state"]["rpm"])
        self.assertEqual(value["hotspot_positions"][0]["x"], value["state"]["rotorX"])
        self.assertEqual(asset.read_bytes(), frozen)
        self.assertTrue(value["illustrative"])

    def test_non_illustrative_schedule_requires_checked_citations(self):
        self.payload["timeline"]["illustrative"] = False
        missing = scenes.publish(self.payload, root=self.root)
        self.assertEqual(missing["reason"], "SOURCED_TIMELINE_NEEDS_CITATION")
        self.payload["timeline"]["citations"] = [self.citation]
        published = scenes.publish(self.payload, root=self.root)
        self.assertEqual(published["status"], "SCENE_PUBLISHED")
        scene = scenes.read(published["scene_id"], root=self.root)["scene"]
        self.assertTrue(scene["timeline"]["citations"][0]["revision"])
        self.assertTrue(scene["timeline"]["indicators"][0]["citations"][0]["revision"])
        self.assertFalse(scene["timeline"]["illustrative"])

    def test_bad_timeline_quote_and_unsourced_indicator_are_rejected(self):
        self.payload["timeline"].update(illustrative=False, citations=[dict(self.citation, quote="Invented numerical model")])
        self.assertEqual(scenes.publish(self.payload, root=self.root)["reason"], "CITATION_QUOTE_NOT_ON_PAGE")
        self.payload["timeline"]["citations"] = [self.citation]
        self.payload["timeline"]["indicators"][0]["citations"] = []
        self.assertEqual(scenes.publish(self.payload, root=self.root)["reason"], "SOURCED_INDICATOR_NEEDS_CITATION")
        self.assertEqual(scenes.list_scenes(root=self.root), [])

    def test_changed_timeline_only_source_freezes_animation_even_if_quote_survives(self):
        second = self.folder / "lesson.txt"
        second.write_text("This lesson describes authored positions.", encoding="utf-8")
        sid = atlas.import_paths([second], root=self.root)["results"][0]["source_id"]
        self.payload["timeline"].update(illustrative=False, citations=[
            {"source_id": sid, "page": 1, "quote": "This lesson describes authored positions."}])
        published = scenes.publish(self.payload, root=self.root)
        self.assertEqual(published["status"], "SCENE_PUBLISHED")
        second.write_text(second.read_text(encoding="utf-8") + "\nNew context.", encoding="utf-8")
        atlas.import_paths([second], root=self.root)
        read = scenes.read(published["scene_id"], root=self.root)
        self.assertEqual(read["status"], "SCENE_READY")
        self.assertTrue(read["scene"]["stale"])
        self.assertTrue(read["scene"]["image_url"])
        rejected = scenes.state_at(published["scene_id"], .5, root=self.root)
        self.assertEqual(rejected["status"], "SCENE_STALE")
        self.assertNotIn("state", rejected)
        self.assertNotIn("indicators", rejected)

    def test_legacy_scene_remains_valid_and_has_no_implicit_animation(self):
        del self.payload["timeline"]
        published = scenes.publish(self.payload, root=self.root)
        self.assertEqual(scenes.read(published["scene_id"], root=self.root)["status"], "SCENE_READY")
        self.assertEqual(scenes.state_at(published["scene_id"], 0, root=self.root)["reason"], "SCENE_TIMELINE_NOT_FOUND")

    def test_tampered_stored_timeline_cannot_execute_or_supply_nonfinite_state(self):
        published = scenes.publish(self.payload, root=self.root)
        path = self.root / "scenes" / (published["scene_id"] + ".json")
        stored = json.loads(path.read_text(encoding="utf-8"))
        stored["timeline"]["keyframes"][0]["state"]["rpm"] = "eval('never')"
        path.write_text(json.dumps(stored), encoding="utf-8")
        value = scenes.state_at(published["scene_id"], .5, root=self.root)
        self.assertEqual(value["status"], "ERROR")
        self.assertNotIn("state", value)

    def test_oversized_scene_is_rejected_before_an_orphan_raster_is_written(self):
        self.source.write_text("x" * 4000, encoding="utf-8")
        atlas.import_paths([self.source], root=self.root)
        citation = {"source_id": self.source_id, "page": 1, "quote": "x" * 4000,
                    "revision": atlas.source_page(self.source_id, root=self.root)["revision"]}
        del self.payload["timeline"]
        self.payload["hotspots"] = [{"id": "part" + str(i), "label": "Part", "x": .2, "y": .4,
            "summary": "Bounded source text.", "citations": [citation] * 8} for i in range(64)]
        result = scenes.publish(self.payload, root=self.root)
        self.assertEqual(result["reason"], "SCENE_SIZE_LIMIT")
        self.assertEqual(list((self.root / "scenes").glob("*.png")), [])


if __name__ == "__main__":
    unittest.main()
