#!/usr/bin/env python3
from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from contextlib import ExitStack
import os
import unittest
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))


class OmniMemoryBudgetTests(unittest.TestCase):
    def setUp(self):
        from backend import long_memory, omni_gpt_profiles
        from backend.test_artifact_budget import ArtifactBudget
        self.memory, self.profiles = long_memory, omni_gpt_profiles
        self.contexts = ExitStack()
        self.addCleanup(self.contexts.close)
        temporary = self.contexts.enter_context(tempfile.TemporaryDirectory(prefix="gg-omni-memory-"))
        self.budget = self.contexts.enter_context(ArtifactBudget(Path(temporary)))
        self.root = self.budget.path / "profiles"
        self.root.mkdir()
        self.contexts.enter_context(patch.dict(os.environ, {"GG_LONG_MEMORY_ROOT": str(self.budget.path / "memory")}))
        self.contexts.enter_context(patch("backend.thought_desk._research", return_value={"id": "RESEARCH", "method_matches": []}))
        for spec in self.profiles.PROFILE_SPECS:
            folder = self.root / spec.folder
            folder.mkdir()
            (folder / spec.primary[0]).write_text(
                "DEFAULT_CORE_SENTINEL\n" + spec.label + "\n" + "Bounded profile reference guidance. " * 90,
                encoding="utf-8",
            )
        long_memory.maintain("ADD", "Finish", statement="red", source_text="Original red decision", source_id="fixture:clear")
        long_memory.maintain("ADD", "Finish", statement="aqua", source_text="Later aqua decision is uncertain", source_id="fixture:later", assertion="POSSIBLE_CHANGE")

    def assert_whole_state_or_omission(self, context):
        if "last clear value: red" in context:
            self.assertIn("STATE?", context)
            self.assertIn("Later aqua decision is uncertain", context)
            self.assertIn("source origin declared, displayed stored quotes checked locally", context)
        else:
            self.assertTrue("omitted_lessons=" in context or "context_omitted=budget" in context, context)
        self.assertIn("[/GG LONG MEMORY]", context)

    def test_compact_budget_keeps_default_core_and_whole_state_or_explicit_omission(self):
        context = self.profiles.build_context("Finish aqua", root=self.root, max_chars=2200, include_registry=False)
        self.assertLessEqual(len(context), 2200)
        self.assertIn("[PROFILE idekompassen", context)
        self.assertIn("DEFAULT_CORE_SENTINEL", context)
        self.assert_whole_state_or_omission(context)

    def test_roomier_compact_context_carries_the_actual_indivisible_state_package(self):
        context = self.profiles.build_context("Finish aqua", root=self.root, max_chars=5000, include_registry=False)
        self.assertLessEqual(len(context), 5000)
        self.assertIn("last clear value: red", context)
        self.assert_whole_state_or_omission(context)

    def test_final_overflow_rerenders_memory_instead_of_cutting_a_state_package(self):
        real_render = self.memory.render
        full = real_render("Finish aqua", budget=900)
        omission = "[GG LONG MEMORY]\ncontext_omitted=budget\nuncertainty=STATE_OR_SOURCE_NOT_SHOWN\n[/GG LONG MEMORY]"
        exercised = False
        for cap in range(2200, 5001, 50):
            calls = []
            def render(_query, *, budget):
                calls.append(budget)
                return real_render(_query, budget=budget)
            # The actual registry plus a complete real state package crosses
            # the final-join boundary at a small total context budget.
            with patch.object(self.memory, "render", side_effect=render), patch("backend.thought_desk.sit", return_value={"text": "[SAME_TASK_DESK]\nparallel_agent_brain=FORBIDDEN\n[/SAME_TASK_DESK]", "seats": {}}):
                context = self.profiles.build_context("Finish aqua", root=self.root, max_chars=cap, include_registry=True)
            if len(calls) > 1 and len(omission) <= calls[-1] < len(full):
                exercised = True
                self.assertLessEqual(len(context), cap)
                self.assertNotIn("last clear value: red", context)
                self.assertNotIn("Later aqua decision is uncertain", context)
                self.assert_whole_state_or_omission(context)
                break
        self.assertTrue(exercised, "Final overflow fixture never reached a smaller nonzero memory budget")


def main() -> int:
    from backend.omni_gpt_profiles import (
        PROFILE_SPECS,
        build_context,
        profile_inventory,
        select_profiles,
    )

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for spec in PROFILE_SPECS:
            folder = root / spec.folder
            folder.mkdir()
            (folder / spec.primary[0]).write_text(
                "# " + spec.label + "\n" + spec.purpose + "\n",
                encoding="utf-8",
            )
        inventory = profile_inventory(root)
        assert inventory["available"] == 7
        assert inventory["expected"] == 7
        assert len(inventory["profiles"]) == 7
        selected = {record.spec.slug for record in select_profiles("WordPress webshop", root)}
        assert "idekompassen" in selected
        assert "webmaster" in selected
        context = build_context("Installera Fedora och lokal AI", root=root, max_chars=8000)
        assert "default_lens=GG Idékompassen" in context
        assert "ai-installator" in context
        assert "AGENTS.md" in context
        assert "Reuse the active approval for in-scope fixes" in context
        assert "[GG SYSTEM ONE]" in context
        assert "authority=NONE" in context
        compact = build_context(
            "Jag har en idé om en GPT och vill förstå vad jag menar",
            root=root,
            max_chars=2200,
            include_registry=False,
        )
        assert "Compact turn context" in compact
        assert "[PROFILE idekompassen" in compact
        assert "selected_for_this_turn=idekompassen" in compact
        assert "[SAME_TASK_DESK]" in compact
        assert "parallel_agent_brain=FORBIDDEN" in compact
        assert "Verify uncertain outcomes before repeating an effect" in compact
        modeling = build_context("Modellera en figur från en bild i Blender EXT", root=root, max_chars=8000)
        assert "[GG BLENDER WORKFLOW]" in modeling
        assert "gg-blender-reference-workflow/SKILL.md" in modeling
        assert len(modeling) <= 8000
        modeling_compact = build_context("Modellera från en bild", root=root, max_chars=2200,
                                         include_registry=False)
        assert "[GG BLENDER WORKFLOW]" in modeling_compact
        assert "[PROFILE idekompassen" in modeling_compact
        assert len(modeling_compact) <= 2200
        unrelated = build_context("OSINT anomalier och blockchain", root=root, max_chars=8000)
        assert "[GG BLENDER WORKFLOW]" not in unrelated

    import main
    from backend.grok_worker_contract import ENGINE_GPT_TUI, ENGINE_LOCAL_QWEN

    compiled = "CHAT=UNIVERSAL\n[GG OMNIGPT PROFILE LAYER]\n..."
    assert main.prompt_for_resident_engine(
        "hej",
        compiled,
        ENGINE_GPT_TUI,
    ) == "hej"
    assert main.prompt_for_resident_engine(
        "hej",
        compiled,
        ENGINE_LOCAL_QWEN,
    ) == compiled

    prompt, _context = main.build_effective_prompt(
        "Jag har en idé om en GPT och vill förstå den innan vi bygger",
        "@current",
        "ws.file.workspace-object-node",
        engine_target=ENGINE_GPT_TUI,
    )
    assert "default_lens=GG Idékompassen (always active)" in prompt
    assert "[PROFILE idekompassen" in prompt
    assert "available_profiles:" in prompt
    print("OMNIGPT_PROFILE_ROUTING_TEST=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
