from __future__ import annotations

import unittest

from backend.agents.continuity import (
    build_continuity_brief,
    build_retrieval_query,
    format_continuity_brief,
    should_use_vector_context,
)
from backend.agents.writer import build_writer_prompts
from backend.memory.store import ChapterSummary, Character, NovelMemory


class ContinuityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.memory = NovelMemory(
            title="Long-form Test",
            theme="Cost and choice",
            genre="Fantasy",
            outline=[
                {"chapter": 1, "title": "Breakthrough", "goal": "Chen Xie breaks through", "key_event": "Forced breakthrough", "mood": "violent", "pov": "Chen Xie"},
                {"chapter": 2, "title": "Standoff", "goal": "Three-way confrontation", "key_event": "Reach the outer ruins", "mood": "oppressive", "pov": "Su Luoxue"},
            ],
            characters=[
                Character(
                    name="Chen Xie",
                    traits=["calm", "unyielding"],
                    background="Disgraced disciple",
                    arc="From isolation to shared burden",
                    current_state="Has just entered early golden core",
                )
            ],
        )
        self.memory.add_chapter(
            ChapterSummary(
                chapter_num=1,
                title="Breakthrough",
                summary="Chen Xie forces a breakthrough in severe pain, and Su Luoxue witnesses him entering early golden core.",
                key_events=["Chen Xie reaches early golden core", "Su Luoxue follows him"],
                mood="post-battle pressure",
                opening_state="Chen Xie is still in the aftermath of battle and his spiritual power is unstable.",
                ending_state="Chen Xie has just broken into early golden core. Su Luoxue leaves beside him and both remain near the old battlefield.",
                scene_transition="No explicit jump.",
                continuity_flags=["Chen Xie has just broken into early golden core", "Su Luoxue is still processing the shock of his breakthrough"],
                hanging_threads=["How do they move from the breakthrough site into the outer ruins?"],
            )
        )

    def test_build_continuity_brief_and_writer_prompt_include_previous_tail(self) -> None:
        self.memory.add_unresolved_warning(
            1,
            [
                {
                    "type": "logic",
                    "severity": "major",
                    "description": "Bridge from breakthrough site to the outer ruins is still missing.",
                    "suggestion": "Open chapter two with the travel or regrouping beat before the standoff.",
                }
            ],
        )

        brief = build_continuity_brief(
            memory=self.memory,
            chapter_num=2,
            previous_chapter_tail="Chen Xie stood up. Su Luoxue stayed silent for a moment and followed him.",
            relevant_contexts=["Earlier, Ye Chen left blood traces near the outer ruins after clashing with Dark Abyss Pavilion."],
        )
        brief_text = format_continuity_brief(brief)

        self.assertIn("Previous chapter unresolved major issue", brief_text)
        self.assertIn("Resolve carried issue with care", brief_text)

        system_prompt, user_prompt = build_writer_prompts(
            chapter_num=2,
            memory=self.memory,
            style_prompt="",
            continuity_brief=brief_text,
            previous_chapter_tail="Chen Xie stood up. Su Luoxue stayed silent for a moment and followed him.",
            relevant_context="Relevant passage 1: Ye Chen once exchanged blows near the outer ruins and left blood traces there.",
        )

        self.assertIn("Previous chapter unresolved major issue", user_prompt)
        self.assertIn("Character context:", user_prompt)
        self.assertIn("Theme: Cost and choice", user_prompt)
        self.assertIn("每章", system_prompt)

    def test_vector_context_turns_on_for_long_projects(self) -> None:
        long_memory = NovelMemory(outline=[{"chapter": i} for i in range(1, 26)])
        short_memory = NovelMemory(outline=[{"chapter": i} for i in range(1, 6)])

        self.assertTrue(should_use_vector_context(long_memory, 25))
        self.assertFalse(should_use_vector_context(short_memory, 5))

    def test_retrieval_query_uses_outline_and_previous_flags(self) -> None:
        query = build_retrieval_query(self.memory, 2)
        self.assertIn("Three-way confrontation", query)
        self.assertIn("Chen Xie has just broken into early golden core", query)
        self.assertIn("How do they move from the breakthrough site into the outer ruins?", query)


if __name__ == "__main__":
    unittest.main()
