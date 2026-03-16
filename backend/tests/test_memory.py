from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.memory.store import ChapterSummary, Character, ForeshadowItem, NovelMemory


class NovelMemoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.memory = NovelMemory(
            title="测试小说",
            theme="命运与选择",
            genre="悬疑推理",
            outline=[{"chapter": 1, "title": "开端"}],
            foreshadows=[
                ForeshadowItem(
                    id="F001",
                    content="门口的黑伞",
                    planted_chapter=1,
                    resolve_chapter=3,
                    how_to_plant="角落一闪而过",
                    how_to_resolve="雨夜再次出现",
                )
            ],
            characters=[
                Character(
                    name="林舟",
                    traits=["克制", "敏锐"],
                    background="记者",
                    arc="学会直面真相",
                    current_state="刚回到故乡",
                )
            ],
        )

    def test_foreshadow_queries_and_stats(self) -> None:
        self.assertEqual(len(self.memory.get_foreshadows_to_plant(1)), 1)
        self.assertEqual(len(self.memory.get_pending_foreshadows(3)), 1)
        self.memory.mark_foreshadow_resolved("F001", "第3章")
        stats = self.memory.get_stats()
        self.assertEqual(stats["resolved_foreshadows"], 1)
        self.assertEqual(stats["pending_foreshadows"], 0)

    def test_recent_context_and_writer_context_include_state_memory(self) -> None:
        self.memory.add_chapter(
            ChapterSummary(
                chapter_num=1,
                title="开端",
                summary="林舟回乡后发现旧案留下的异常痕迹。",
                key_events=["回到故乡", "发现黑伞"],
                mood="压抑",
                suspicion_threads=["林舟开始怀疑沈默在隐瞒当年的目击经历"],
                active_lies=["沈默谎称自己从未见过那把黑伞"],
            )
        )
        recent_context = self.memory.get_recent_context()
        self.assertIn("林舟回乡后发现旧案", recent_context)
        self.assertIn("怀疑关系", recent_context)
        self.assertIn("谎言与隐瞒", recent_context)

        writer_context = self.memory.to_writer_context()
        self.assertIn("林舟", writer_context)
        self.assertIn("近期剧情", writer_context)
        self.assertIn("沈默谎称自己从未见过那把黑伞", writer_context)

    def test_save_and_load_round_trip_preserves_state_memory(self) -> None:
        self.memory.add_chapter(
            ChapterSummary(
                chapter_num=1,
                title="开端",
                summary="摘要",
                key_events=["事件"],
                mood="平静",
                suspicion_threads=["林舟怀疑唐雨与旧案有关"],
                active_lies=["唐雨隐瞒了她认识死者的事实"],
            )
        )

        with tempfile.TemporaryDirectory() as tempdir:
            target = Path(tempdir) / "memory.json"
            self.memory.save(str(target))
            loaded = NovelMemory.load(str(target))
            self.assertEqual(loaded.title, self.memory.title)
            self.assertEqual(loaded.foreshadows[0].id, "F001")
            self.assertEqual(loaded.chapters[0].suspicion_threads[0], "林舟怀疑唐雨与旧案有关")
            self.assertEqual(loaded.chapters[0].active_lies[0], "唐雨隐瞒了她认识死者的事实")


if __name__ == "__main__":
    unittest.main()
