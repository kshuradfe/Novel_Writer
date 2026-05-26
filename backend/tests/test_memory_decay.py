"""单测：unresolved_warnings TTL 与 continuity_flags 衰减。"""
from __future__ import annotations

import unittest

from backend import config
from backend.memory.store import ChapterSummary, NovelMemory


class UnresolvedWarningsTTLTests(unittest.TestCase):
    def setUp(self) -> None:
        self.memory = NovelMemory(title="ttl test")

    def test_clear_unresolved_warning_removes_entry(self) -> None:
        self.memory.add_unresolved_warning(2, [{"description": "issue", "severity": "major"}])
        self.assertIn(2, self.memory.unresolved_warnings)
        self.memory.clear_unresolved_warning(2)
        self.assertNotIn(2, self.memory.unresolved_warnings)

    def test_prune_evicts_entries_older_than_ttl(self) -> None:
        # ttl=4 时，距离当前章 > 4 的条目应被淘汰
        self.memory.add_unresolved_warning(1, [{"description": "old", "severity": "major"}])
        self.memory.add_unresolved_warning(4, [{"description": "fresh", "severity": "major"}])
        affected = self.memory.prune_unresolved_warnings(current_chapter=6, ttl=4)
        self.assertGreaterEqual(affected, 1)
        self.assertNotIn(1, self.memory.unresolved_warnings)  # age=5 > ttl=4 → 淘汰
        self.assertIn(4, self.memory.unresolved_warnings)

    def test_prune_downgrades_entries_in_middle_age(self) -> None:
        # ttl=4，downgrade_after=2；age in [2,4] 被降级为 minor
        self.memory.add_unresolved_warning(1, [{"description": "midaged", "severity": "major"}])
        affected = self.memory.prune_unresolved_warnings(current_chapter=3, ttl=4)
        self.assertGreaterEqual(affected, 1)
        self.assertEqual(self.memory.unresolved_warnings[1][0]["severity"], "minor")

    def test_prune_with_zero_ttl_is_noop(self) -> None:
        self.memory.add_unresolved_warning(1, [{"description": "x", "severity": "major"}])
        affected = self.memory.prune_unresolved_warnings(current_chapter=10, ttl=0)
        self.assertEqual(affected, 0)
        self.assertIn(1, self.memory.unresolved_warnings)

    def test_add_chapter_triggers_prune(self) -> None:
        # 配置 TTL=3，写入第 1 章 warning，再写到第 5 章应自动淘汰第 1 章
        original_ttl = getattr(config, "UNRESOLVED_WARNING_TTL", 5)
        config.UNRESOLVED_WARNING_TTL = 3
        try:
            self.memory.add_unresolved_warning(1, [{"description": "stale", "severity": "major"}])
            self.assertIn(1, self.memory.unresolved_warnings)
            for chapter_num in range(1, 6):
                self.memory.add_chapter(
                    ChapterSummary(
                        chapter_num=chapter_num,
                        title=f"C{chapter_num}",
                        summary="summary",
                        key_events=[],
                        mood="calm",
                    )
                )
            # 第 5 章落地后，第 1 章 warning 应被淘汰（age=4 > ttl=3）
            self.assertNotIn(1, self.memory.unresolved_warnings)
        finally:
            config.UNRESOLVED_WARNING_TTL = original_ttl


class ContinuityFlagDecayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.memory = NovelMemory(title="continuity decay")

    def _add(
        self,
        n: int,
        *,
        summary: str = "",
        ending: str = "",
        flags: list[str] | None = None,
        threads: list[str] | None = None,
    ) -> None:
        self.memory.add_chapter(
            ChapterSummary(
                chapter_num=n,
                title=f"C{n}",
                summary=summary or f"summary {n}",
                key_events=[],
                mood="calm",
                ending_state=ending,
                continuity_flags=flags or [],
                hanging_threads=threads or [],
            )
        )

    def test_old_flag_still_referenced_is_kept(self) -> None:
        # ttl=3：第 1 章 flag「林舟已掌握工牌线索」在第 4 章 ending 中仍被引用 → 保留
        original_ttl = getattr(config, "CONTINUITY_FLAG_TTL", 3)
        config.CONTINUITY_FLAG_TTL = 3
        try:
            self._add(1, flags=["林舟已掌握工牌线索"])
            self._add(2, summary="只说了天气")
            self._add(3, summary="只说了天气")
            self._add(4, summary="林舟再次思考工牌的来历", ending="工牌线索仍指向旧案。")
            ch1 = self.memory.get_chapter_summary(1)
            assert ch1 is not None
            self.assertIn("林舟已掌握工牌线索", ch1.continuity_flags)
        finally:
            config.CONTINUITY_FLAG_TTL = original_ttl

    def test_old_flag_no_longer_referenced_is_decayed(self) -> None:
        original_ttl = getattr(config, "CONTINUITY_FLAG_TTL", 3)
        config.CONTINUITY_FLAG_TTL = 3
        try:
            self._add(1, flags=["陈邪刚突破金丹初期"])
            # 后续章节完全不提该 flag
            self._add(2, summary="另起一段无关情节")
            self._add(3, summary="继续无关情节")
            self._add(4, summary="再来一段无关情节")
            ch1 = self.memory.get_chapter_summary(1)
            assert ch1 is not None
            self.assertEqual(ch1.continuity_flags, [])
        finally:
            config.CONTINUITY_FLAG_TTL = original_ttl

    def test_recent_flag_within_ttl_is_kept_even_if_unreferenced(self) -> None:
        # 距离 < ttl 的章节 flag 不应被衰减
        original_ttl = getattr(config, "CONTINUITY_FLAG_TTL", 3)
        config.CONTINUITY_FLAG_TTL = 3
        try:
            self._add(1, flags=["第一章硬事实"])
            self._add(2)  # age=1 < 3，不动
            ch1 = self.memory.get_chapter_summary(1)
            assert ch1 is not None
            self.assertEqual(ch1.continuity_flags, ["第一章硬事实"])
        finally:
            config.CONTINUITY_FLAG_TTL = original_ttl


class GetRecentContextBudgetTests(unittest.TestCase):
    def test_compact_path_keeps_latest_ending_and_flags(self) -> None:
        memory = NovelMemory(title="t")
        for n in range(1, 4):
            memory.add_chapter(
                ChapterSummary(
                    chapter_num=n,
                    title=f"C{n}",
                    summary="s" * 600,
                    key_events=[f"event {n}"],
                    mood="tense",
                    ending_state=f"ending-{n}",
                    continuity_flags=[f"flag-{n}"],
                )
            )
        # 极小预算：仍必须保留最新章 ending 与 flag
        recent = memory.get_recent_context(max_chars=200)
        self.assertLessEqual(len(recent), 200)
        self.assertIn("ending-3", recent)
        self.assertIn("flag-3", recent)

    def test_full_path_uses_complete_blocks_when_budget_allows(self) -> None:
        memory = NovelMemory(title="t")
        memory.add_chapter(
            ChapterSummary(
                chapter_num=1,
                title="T1",
                summary="short summary",
                key_events=["e1"],
                mood="calm",
                ending_state="ending-1",
                continuity_flags=["flag-1"],
            )
        )
        recent = memory.get_recent_context(max_chars=2000)
        self.assertIn("第1章《T1》", recent)
        self.assertIn("摘要：short summary", recent)  # 完整块包含 summary
        self.assertIn("基调：calm", recent)


if __name__ == "__main__":
    unittest.main()
