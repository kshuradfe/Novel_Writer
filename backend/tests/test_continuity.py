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
            title="长篇测试",
            theme="代价与选择",
            genre="玄幻",
            outline=[
                {"chapter": 1, "title": "破境", "goal": "陈邪突破", "key_event": "强行突破金丹", "mood": "激烈"},
                {"chapter": 2, "title": "对峙", "goal": "三方对峙", "key_event": "进入遗迹外围僵局", "mood": "压迫"},
            ],
            characters=[
                Character(
                    name="陈邪",
                    traits=["冷静", "强硬"],
                    background="宗门弃徒",
                    arc="从孤行到承担同伴命运",
                    current_state="刚突破金丹初期",
                )
            ],
        )
        self.memory.add_chapter(
            ChapterSummary(
                chapter_num=1,
                title="破境",
                summary="陈邪在剧痛中强行破境，苏落雪目睹他突入金丹初期，两人决定继续前进。",
                key_events=["陈邪突破金丹初期", "苏落雪跟上陈邪"],
                mood="激烈后的压抑",
                opening_state="陈邪仍在战后余波中，体内灵力失控。",
                ending_state="陈邪刚刚突破金丹初期，苏落雪与他并肩离开，二人仍在原战场边缘，下一步要继续深入遗迹。",
                scene_transition="无显式跳转",
                continuity_flags=["陈邪已突破金丹初期", "苏落雪刚目睹突破，仍处于震惊状态"],
                hanging_threads=["两人接下来如何从战后现场转入遗迹外围？"],
            )
        )

    def test_build_continuity_brief_and_writer_prompt_include_previous_tail(self) -> None:
        brief = build_continuity_brief(
            memory=self.memory,
            chapter_num=2,
            previous_chapter_tail="陈邪起身。苏落雪沉默片刻，跟了上去。",
            relevant_contexts=["更早前叶辰曾在遗迹外围与暗渊阁交手，留下未清理的血迹。"],
        )
        brief_text = format_continuity_brief(brief)

        self.assertIn("陈邪已突破金丹初期", brief_text)
        self.assertIn("前1-3段必须直接回应上一章最后的动作", brief_text)
        self.assertIn("历史相关片段1", brief_text)

        system_prompt, user_prompt = build_writer_prompts(
            chapter_num=2,
            memory=self.memory,
            style_prompt="",
            continuity_brief=brief_text,
            previous_chapter_tail="陈邪起身。苏落雪沉默片刻，跟了上去。",
            relevant_context="相关历史片段 1：更早前叶辰曾在遗迹外围与暗渊阁交手，留下未清理的血迹。",
        )

        self.assertIn("章节连续性约束", user_prompt)
        self.assertIn("陈邪起身。苏落雪沉默片刻，跟了上去。", user_prompt)
        self.assertIn("陈邪已突破金丹初期", user_prompt)
        self.assertIn("相关历史片段 1", user_prompt)
        self.assertIn("每章", system_prompt)

    def test_vector_context_turns_on_for_long_projects(self) -> None:
        long_memory = NovelMemory(outline=[{"chapter": i} for i in range(1, 26)])
        short_memory = NovelMemory(outline=[{"chapter": i} for i in range(1, 6)])

        self.assertTrue(should_use_vector_context(long_memory, 25))
        self.assertFalse(should_use_vector_context(short_memory, 5))

    def test_retrieval_query_uses_outline_and_previous_flags(self) -> None:
        query = build_retrieval_query(self.memory, 2)
        self.assertIn("三方对峙", query)
        self.assertIn("陈邪已突破金丹初期", query)
        self.assertIn("两人接下来如何从战后现场转入遗迹外围", query)


if __name__ == "__main__":
    unittest.main()
