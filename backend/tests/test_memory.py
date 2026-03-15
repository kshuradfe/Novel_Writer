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
            genre="悬疑",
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

    def test_recent_context_and_writer_context(self) -> None:
        self.memory.add_chapter(
            ChapterSummary(
                chapter_num=1,
                title="开端",
                summary="林舟回乡。",
                key_events=["回到故乡", "发现黑伞"],
                mood="压抑",
            )
        )
        self.assertIn("林舟回乡", self.memory.get_recent_context())
        writer_context = self.memory.to_writer_context()
        self.assertIn("林舟", writer_context)
        self.assertIn("F001", writer_context)

    def test_save_and_load_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            target = Path(tempdir) / "memory.json"
            self.memory.save(str(target))
            loaded = NovelMemory.load(str(target))
            self.assertEqual(loaded.title, self.memory.title)
            self.assertEqual(loaded.foreshadows[0].id, "F001")


if __name__ == "__main__":
    unittest.main()
