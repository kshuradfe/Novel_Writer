from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.agents.foreshadow import get_instructions
from backend.memory.store import (
    ChapterSummary,
    Character,
    CharacterAgenda,
    CharacterKnowledge,
    CharacterRelation,
    ForeshadowItem,
    NovelMemory,
)


class NovelMemoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.memory = NovelMemory(
            title="Test Novel",
            theme="Fate and choice",
            genre="Mystery",
            outline=[{"chapter": 1, "title": "Opening"}],
            foreshadows=[
                ForeshadowItem(
                    id="F001",
                    content="A black umbrella at the doorway",
                    planted_chapter=1,
                    resolve_chapter=3,
                    how_to_plant="A quick visual detail in the corner",
                    how_to_resolve="Returns during the rain-soaked reveal",
                )
            ],
            characters=[
                Character(
                    name="Lin Zhou",
                    traits=["restrained", "sharp"],
                    background="Reporter",
                    arc="Learns to face the truth",
                    current_state="Just returned to the old town",
                    relations=[
                        CharacterRelation(
                            target="Tang Yu",
                            surface="polite distance",
                            underlying="guarded toward her",
                            last_interaction="Chapter 1: met again in the rain",
                            trust_level="half-trusting",
                        )
                    ],
                    knowledge=CharacterKnowledge(
                        critical_secrets=["A second set of footprints appeared at the fire scene"],
                        suspects=["Tang Yu"],
                        wrong_beliefs=["Believes Shen Mo knows nothing about the old case"],
                    ),
                    agenda=CharacterAgenda(
                        immediate="Search the old house again",
                        deferred="Find the witness tied to the fire",
                        concealed="Hide his suspicion of Tang Yu",
                    ),
                    inner_voice="She did not tell the truth, but I still cannot press harder.",
                    physical_and_buffs="Old knee injury aches in the cold",
                )
            ],
        )

    def test_foreshadow_queries_and_stats(self) -> None:
        self.assertEqual(len(self.memory.get_foreshadows_to_plant(1)), 1)
        self.assertEqual(len(self.memory.get_pending_foreshadows(3)), 1)
        self.memory.mark_foreshadow_resolved("F001", "Chapter 3")
        stats = self.memory.get_stats()
        self.assertEqual(stats["resolved_foreshadows"], 1)
        self.assertEqual(stats["pending_foreshadows"], 0)

    def test_macro_context_uses_latest_chapter_and_excludes_character_dump(self) -> None:
        self.memory.add_chapter(
            ChapterSummary(
                chapter_num=1,
                title="Opening",
                summary="Lin Zhou returns to town and finds a trace tied to the old case.",
                key_events=["Returns home", "Finds the umbrella"],
                mood="heavy",
                suspicion_threads=["Lin Zhou begins suspecting Shen Mo is hiding his eyewitness role."],
                active_lies=["Shen Mo claims he never saw the umbrella."],
                opening_state="Lin Zhou has just arrived back in town and is surveying the old house.",
                ending_state="Lin Zhou confirms the umbrella is tied to the old case and chooses to keep digging.",
                scene_transition="No explicit jump.",
                continuity_flags=["Lin Zhou has confirmed the umbrella belongs to the old case."],
                hanging_threads=["Why is Shen Mo denying he has seen the umbrella?"],
            )
        )
        self.memory.add_unresolved_warning(
            1,
            [
                {
                    "type": "logic",
                    "severity": "major",
                    "description": "Timing of the witness statement is still inconsistent.",
                    "suggestion": "Do not assume the witness timeline is clean in the next chapter.",
                }
            ],
        )

        macro_context = self.memory.to_macro_context()
        self.assertIn("Theme: Fate and choice", macro_context)
        self.assertIn("Recent chapters:", macro_context)
        # ending_state, continuity_flags, hanging_threads moved to continuity_brief (deduplication)
        self.assertNotIn("Previous chapter ending state:", macro_context)
        self.assertNotIn("Continuity facts that must carry forward:", macro_context)
        self.assertIn("Outstanding major issues carried forward:", macro_context)
        self.assertNotIn("Lin Zhou |", macro_context)
        self.assertEqual(self.memory.to_writer_context(), macro_context)

    def test_recent_context_truncates_to_recent_material(self) -> None:
        for chapter_num in range(1, 4):
            self.memory.add_chapter(
                ChapterSummary(
                    chapter_num=chapter_num,
                    title=f"Chapter {chapter_num}",
                    summary=f"Summary {chapter_num} " + ("x" * 500),
                    key_events=[f"Event {chapter_num}"],
                    mood="tense",
                    ending_state=f"Ending {chapter_num}",
                    continuity_flags=[f"Flag {chapter_num}"],
                )
            )

        recent = self.memory.get_recent_context(max_chars=300)
        self.assertLessEqual(len(recent), 300)
        self.assertIn("Ending 3", recent)
        self.assertIn("Flag 3", recent)

    def test_endgame_foreshadow_context_and_instructions_are_capped(self) -> None:
        self.memory.outline = [
            {"chapter": 1, "title": "One", "chapter_function": "setup"},
            {"chapter": 2, "title": "Two", "chapter_function": "investigation"},
            {"chapter": 3, "title": "Three", "chapter_function": "reveal"},
            {"chapter": 4, "title": "Four", "chapter_function": "aftermath"},
        ]
        self.memory.foreshadows = [
            ForeshadowItem(
                id=f"F00{i}",
                content=f"Foreshadow {i}",
                planted_chapter=1,
                resolve_chapter=i,
                how_to_plant="Plant quietly",
                how_to_resolve="Resolve carefully",
            )
            for i in range(1, 6)
        ]
        self.memory.add_chapter(
            ChapterSummary(
                chapter_num=3,
                title="Three",
                summary="Reveal chapter summary.",
                key_events=["Event"],
                mood="tense",
                ending_state="Reveal has just landed.",
            )
        )

        macro_context = self.memory.to_macro_context()
        instructions = get_instructions(4, self.memory)

        self.assertIn("Endgame reduction note", macro_context)
        self.assertIn("可留待续集或让其自然悬置", instructions)
        self.assertEqual(instructions.count("回收手法"), 3)

    def test_save_and_load_round_trip_preserves_new_fields(self) -> None:
        self.memory.add_chapter(
            ChapterSummary(
                chapter_num=1,
                title="Opening",
                summary="Summary",
                key_events=["Event"],
                mood="calm",
            )
        )
        self.memory.add_unresolved_warning(
            1,
            [
                {
                    "type": "logic",
                    "severity": "major",
                    "description": "Bridge into chapter two is still weak.",
                    "suggestion": "Open chapter two by resolving the spatial jump.",
                }
            ],
        )

        with tempfile.TemporaryDirectory() as tempdir:
            target = Path(tempdir) / "memory.json"
            self.memory.save(str(target))
            loaded = NovelMemory.load(str(target))
            self.assertEqual(loaded.title, self.memory.title)
            self.assertEqual(loaded.foreshadows[0].id, "F001")
            self.assertEqual(loaded.characters[0].relations[0].target, "Tang Yu")
            self.assertEqual(loaded.characters[0].agenda.deferred, "Find the witness tied to the fire")
            self.assertEqual(loaded.unresolved_warnings[1][0]["severity"], "major")

    def test_load_old_character_and_old_knowledge_format_is_backward_compatible(self) -> None:
        payload = {
            "title": "Old Format",
            "characters": [
                {
                    "name": "Lin Zhou",
                    "traits": ["restrained"],
                    "background": "Reporter",
                    "arc": "Faces truth",
                    "current_state": "Observing",
                    "knowledge": {"knows": ["Old-style knowledge field"]},
                }
            ],
            "chapters": [],
            "foreshadows": [],
            "outline": [],
        }
        loaded = NovelMemory.from_dict(payload)
        self.assertEqual(loaded.characters[0].name, "Lin Zhou")
        self.assertEqual(loaded.characters[0].knowledge.critical_secrets, ["Old-style knowledge field"])
        self.assertEqual(loaded.characters[0].agenda.deferred, "")
        self.assertEqual(loaded.characters[0].relations, [])

    def test_load_incomplete_foreshadow_object_is_backward_compatible(self) -> None:
        payload = {
            "foreshadows": [
                {
                    "id": "F002",
                    "content": "Incomplete foreshadow",
                    "planted_chapter": 2,
                    "resolve_chapter": 5,
                }
            ],
            "characters": [],
            "chapters": [],
            "outline": [],
        }
        loaded = NovelMemory.from_dict(payload)
        self.assertEqual(loaded.foreshadows[0].how_to_plant, "")
        self.assertEqual(loaded.foreshadows[0].how_to_resolve, "")


if __name__ == "__main__":
    unittest.main()
