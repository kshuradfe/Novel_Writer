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
                opening_state="林舟刚回到故乡，仍在观察旧宅里的异样。",
                ending_state="林舟站在旧宅门口，确认黑伞和旧案有关，决定继续查下去。",
                scene_transition="无显式跳转",
                continuity_flags=["林舟已确认黑伞与旧案有关"],
                hanging_threads=["沈默为什么否认见过黑伞？"],
            )
        )
        recent_context = self.memory.get_recent_context()
        self.assertIn("林舟回乡后发现旧案", recent_context)
        self.assertIn("怀疑关系", recent_context)
        self.assertIn("谎言与隐瞒", recent_context)
        self.assertIn("收束状态", recent_context)
        self.assertIn("下一章必须承接", recent_context)

        writer_context = self.memory.to_writer_context()
        self.assertIn("林舟", writer_context)
        self.assertIn("近期剧情", writer_context)
        self.assertIn("沈默谎称自己从未见过那把黑伞", writer_context)
        self.assertIn("上一章结束状态", writer_context)
        self.assertIn("当前必须承接的连续性事实", writer_context)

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
                opening_state="众人刚在雨夜抵达别墅。",
                ending_state="唐雨带着隐瞒回到房间，林舟开始怀疑她。",
                scene_transition="从餐厅转入各自房间",
                continuity_flags=["唐雨仍隐瞒自己认识死者"],
                hanging_threads=["林舟是否会立刻试探唐雨？"],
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
            self.assertEqual(loaded.chapters[0].continuity_flags[0], "唐雨仍隐瞒自己认识死者")
            self.assertEqual(loaded.chapters[0].ending_state, "唐雨带着隐瞒回到房间，林舟开始怀疑她。")


if __name__ == "__main__":
    unittest.main()
