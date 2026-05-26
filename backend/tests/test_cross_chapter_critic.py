from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.agents.architect import _normalize_blueprint
from backend.agents.critic import critique_chapter
from backend.agents.review_context import build_chapter_review_context, format_chapter_review_context
from backend.main import _rewrite_notes
from backend.memory.store import ChapterSummary, Character, NovelMemory
from backend.task_manager import TaskManager


class _RecordingResponse:
    def __init__(self, text: str) -> None:
        self.content = [type("Block", (), {"text": text})()]


class _RecordingMessages:
    def __init__(self, text: str) -> None:
        self.text = text
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if "tools" in kwargs:
            raise RuntimeError("tools not supported in fake client")
        return _RecordingResponse(self.text)


class _RecordingClient:
    def __init__(self, text: str) -> None:
        self.messages = _RecordingMessages(text)


class CrossChapterCriticTests(unittest.TestCase):
    def setUp(self) -> None:
        self.memory = NovelMemory(
            title="长篇测试",
            theme="代价与真相",
            genre="悬疑",
            outline=[
                {
                    "chapter": 1,
                    "title": "雨夜",
                    "goal": "建立谜团",
                    "key_event": "尸体被发现",
                    "mood": "压抑",
                    "chapter_function": "setup",
                },
                {
                    "chapter": 2,
                    "title": "盘问",
                    "goal": "推进调查",
                    "key_event": "证词出现裂缝",
                    "mood": "紧绷",
                    "chapter_function": "investigation",
                },
                {
                    "chapter": 3,
                    "title": "误导",
                    "goal": "加深怀疑",
                    "key_event": "错误线索出现",
                    "mood": "迷雾",
                    "chapter_function": "investigation",
                },
                {
                    "chapter": 4,
                    "title": "跳场",
                    "goal": "局势升级",
                    "key_event": "战场对峙",
                    "mood": "压迫",
                    "chapter_function": "reversal",
                },
            ],
            characters=[
                Character(
                    name="陈邪",
                    traits=["冷静", "强硬"],
                    background="宗门弃徒",
                    arc="从孤行到承担同伴命运",
                    current_state="刚突破后仍保持戒备",
                )
            ],
        )
        self.memory.add_chapter(
            ChapterSummary(
                chapter_num=1,
                title="雨夜",
                summary="众人发现尸体，疑云初起。",
                key_events=["发现尸体"],
                mood="压抑",
                ending_state="所有人被迫留在别墅里。",
                continuity_flags=["无人可以离开别墅"],
                hanging_threads=["是谁先发现尸体的？"],
            )
        )
        self.memory.add_chapter(
            ChapterSummary(
                chapter_num=2,
                title="盘问",
                summary="第一轮盘问后，证词开始不一致。",
                key_events=["证词裂缝出现"],
                mood="紧绷",
                ending_state="女管家明显在隐瞒事情。",
                continuity_flags=["女管家仍未说出凌晨看到的人影"],
                hanging_threads=["那个人影是谁？"],
            )
        )
        self.memory.add_chapter(
            ChapterSummary(
                chapter_num=3,
                title="误导",
                summary="错误线索把怀疑导向花匠。",
                key_events=["花匠被怀疑"],
                mood="迷雾",
                ending_state="真正关键的抽屉仍未打开。",
                continuity_flags=["关键抽屉还没有被打开"],
                hanging_threads=["抽屉里到底有什么？"],
            )
        )

    def test_normalize_blueprint_fills_chapter_function(self) -> None:
        blueprint = {
            "title": "测试",
            "theme": "真相",
            "genre": "悬疑",
            "outline": [
                {"chapter": 1, "title": "A", "goal": "", "key_event": "", "mood": ""},
                {"chapter": 2, "title": "B", "goal": "", "key_event": "", "mood": ""},
                {"chapter": 3, "title": "C", "goal": "", "key_event": "", "mood": ""},
            ],
            "foreshadows": [],
            "characters": [],
        }
        normalized = _normalize_blueprint(blueprint, 3)
        self.assertTrue(all(item.get("chapter_function") for item in normalized["outline"]))

    def test_review_context_contains_recent_full_chapters(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            manager = TaskManager(output_root=Path(tempdir))
            task_id = manager.create_task("长篇测试", 4, "")
            manager.persist_memory(task_id, self.memory)
            manager.save_chapter_text(task_id, 1, "第一章全文：尸体在雨夜被发现。")
            manager.save_chapter_text(task_id, 2, "第二章全文：所有人开始互相盘问。")
            manager.save_chapter_text(task_id, 3, "第三章全文：花匠成了错误嫌疑人。")

            context = build_chapter_review_context(
                task_manager=manager,
                task_id=task_id,
                memory=self.memory,
                chapter_num=4,
                total_chapters=4,
                relevant_contexts=["更早片段：第1章里那把未使用的钥匙。"],
            )
            formatted = format_chapter_review_context(context)

            self.assertIn("第三章全文：花匠成了错误嫌疑人。", formatted)
            # P0-2 上下文瘦身：仅保留上一章整章原文，前 N-2/N-3 章不再注入整章正文
            self.assertNotIn("第一章全文：尸体在雨夜被发现。", formatted)
            self.assertNotIn("第二章全文：所有人开始互相盘问。", formatted)
            self.assertIn("目标章节功能：reversal", formatted)
            self.assertIn("更早的长程回调片段", formatted)

    def test_critique_prompt_reads_prior_full_chapters(self) -> None:
        review_json = (
            '{"pass": true, "score": 8.0, "issues": [], "resolved_foreshadows": [], '
            '"unresolved_expected": [], "accidental_new_foreshadows": [], '
            '"anti_ai_rewrites": [], "cross_chapter_findings": [], '
            '"chapter_function_assessment": "fulfilled", "continuity_risk": "low", "praise": ""}'
        )
        client = _RecordingClient(review_json)
        review_context = {
            "recent_full_chapters": [
                {"chapter_num": 1, "title": "雨夜", "text": "第一章全文：尸体在雨夜被发现。"},
                {"chapter_num": 2, "title": "盘问", "text": "第二章全文：所有人开始互相盘问。"},
                {"chapter_num": 3, "title": "误导", "text": "第三章全文：花匠成了错误嫌疑人。"},
            ],
            "recent_state_memory": [],
            "current_outline": {
                "chapter": 4,
                "title": "跳场",
                "goal": "局势升级",
                "key_event": "战场对峙",
                "mood": "压迫",
                "chapter_function": "reversal",
            },
            "chapter_position": {
                "chapter_num": 4,
                "total_chapters": 4,
                "story_stage": "ending",
                "chapter_function": "reversal",
            },
            "previous_ending_state": "关键抽屉仍未打开。",
            "long_range_callback": "更早片段：第1章里那把未使用的钥匙。",
        }

        critique_chapter(
            client=client,
            chapter_text="残阳如血，三方势力已经对峙。",
            chapter_num=4,
            memory=self.memory,
            previous_chapter_tail="他刚打开抽屉，就听见楼下有人尖叫。",
            continuity_brief="必须承接抽屉和尖叫。",
            review_context=review_context,
        )

        prompt = client.messages.calls[0]["messages"][0]["content"]
        self.assertIn("第一章全文：尸体在雨夜被发现。", prompt)
        self.assertIn("第二章全文：所有人开始互相盘问。", prompt)
        self.assertIn("第三章全文：花匠成了错误嫌疑人。", prompt)
        self.assertIn("目标章节功能：reversal", prompt)

    def test_rewrite_notes_prioritize_cross_chapter_findings(self) -> None:
        review = {
            "cross_chapter_findings": [
                "与第3章结尾相比，本章情绪兑现过早，导致关键悬念被提前耗尽。"
            ],
            "issues": [
                {
                    "type": "style",
                    "severity": "minor",
                    "location": "第6段",
                    "description": "个别句子偏直白。",
                    "suggestion": "压缩解释。",
                },
                {
                    "type": "logic",
                    "severity": "major",
                    "location": "开头三段",
                    "description": "与第3章结尾相比，本章直接跳到新战场，缺少桥接。",
                    "suggestion": "先补足从抽屉到战场的过渡。",
                },
            ],
        }

        notes = _rewrite_notes(review).splitlines()
        self.assertTrue(notes[0].startswith("- [cross_chapter]"))
        self.assertIn("缺少桥接", notes[1])


if __name__ == "__main__":
    unittest.main()
