from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from backend.main import generate_novel
from backend.task_manager import TaskManager


class FakeResponse:
    def __init__(self, text: str) -> None:
        self.content = [type("Block", (), {"text": text})()]


class FakeStream:
    def __init__(self, chunks: list[str]) -> None:
        self.text_stream = chunks

    def __enter__(self) -> "FakeStream":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


class FakeMessages:
    def __init__(self, create_payloads: list[str], stream_payloads: list[list[str]]) -> None:
        self._create_payloads = iter(create_payloads)
        self._stream_payloads = iter(stream_payloads)

    def create(self, **kwargs):
        _ = kwargs
        return FakeResponse(next(self._create_payloads))

    def stream(self, **kwargs):
        _ = kwargs
        return FakeStream(next(self._stream_payloads))


class FakeClient:
    def __init__(self, create_payloads: list[str], stream_payloads: list[list[str]]) -> None:
        self.messages = FakeMessages(create_payloads, stream_payloads)


class GenerationTests(unittest.TestCase):
    def test_generate_novel_runs_end_to_end_with_analysis_and_rewrite(self) -> None:
        analysis = json.dumps(
            {
                "primary_genre": "悬疑推理",
                "subgenres": ["本格推理", "心理悬疑"],
                "novel_form": "暴风雪山庄式长篇推理",
                "narrative_mode": "近距离第三人称调查视角",
                "reader_contract": "前期立下的密室与线索必须在后文公平兑现",
                "information_rhythm": "每场戏一条有效线索，其余内容负责遮掩与加压",
                "structural_promises": ["密室谜题必须解释", "人物证词必须彼此牵制"],
                "craft_focus": ["公平投放线索", "避免作者替读者解释"],
                "risks": ["后半段被主题压过推理逻辑"],
                "search_queries": ["how to write a fair play mystery novel"],
            },
            ensure_ascii=False,
        )
        blueprint = json.dumps(
            {
                "title": "雾港",
                "theme": "记忆与真相",
                "genre": "悬疑",
                "outline": [
                    {
                        "chapter": 1,
                        "title": "潮湿归途",
                        "goal": "主角回到故乡",
                        "key_event": "发现旧火灾线索",
                        "mood": "压抑",
                    }
                ],
                "foreshadows": [
                    {
                        "id": "F001",
                        "content": "被雨水浸透的工牌",
                        "planted_chapter": 1,
                        "resolve_chapter": 1,
                        "how_to_plant": "主角在旧抽屉里看到",
                        "how_to_resolve": "确认工牌属于死者",
                    }
                ],
                "characters": [
                    {
                        "name": "林舟",
                        "traits": ["克制", "敏锐", "执拗"],
                        "background": "调查记者",
                        "arc": "从回避真相到直面真相",
                        "current_state": "带着疤痕回乡",
                    }
                ],
            },
            ensure_ascii=False,
        )
        critic_fail = json.dumps(
            {
                "pass": False,
                "score": 6.2,
                "issues": [
                    {
                        "type": "foreshadow",
                        "severity": "major",
                        "description": "工牌出现但未完成呼应。",
                        "suggestion": "让主角确认工牌归属并形成情节牵引。",
                    }
                ],
                "resolved_foreshadows": [],
                "praise": "",
            },
            ensure_ascii=False,
        )
        critic_pass = json.dumps(
            {
                "pass": True,
                "score": 8.9,
                "issues": [],
                "resolved_foreshadows": ["F001"],
                "praise": "结尾留下的追查牵引自然有效。",
            },
            ensure_ascii=False,
        )
        character_update = '[{"name":"林舟","current_state":"确认工牌与旧案有关，决定继续追查"}]'
        summary = json.dumps(
            {
                "summary": "林舟回乡后在旧屋里找到浸湿工牌，并确认它与当年火灾死者有关，决定继续追查。",
                "key_events": ["回到故乡", "发现工牌", "决定追查旧案"],
                "mood": "压抑",
            },
            ensure_ascii=False,
        )

        client = FakeClient(
            create_payloads=[analysis, blueprint, critic_fail, critic_pass, character_update, summary],
            stream_payloads=[["初稿段落。"], ["重写后段落，确认工牌属于死者。"]],
        )

        with tempfile.TemporaryDirectory() as tempdir:
            manager = TaskManager(output_root=Path(tempdir))
            task_id = manager.create_task("一个记者回乡调查旧案。", 1, "")
            generate_novel(
                task_manager=manager,
                task_id=task_id,
                premise="一个记者回乡调查旧案。",
                num_chapters=1,
                llm_client=client,
                web_research_enabled=False,
            )

            snapshot = manager.get_snapshot(task_id)
            self.assertEqual(snapshot["status"], "done")
            self.assertEqual(snapshot["completed_chapters"][0]["title"], "潮湿归途")
            self.assertEqual(snapshot["foreshadows"][0]["resolved"], True)
            self.assertEqual(snapshot["story_analysis"]["primary_genre"], "悬疑推理")
            self.assertTrue((Path(tempdir) / task_id / "story_analysis.json").exists())
            self.assertTrue((Path(tempdir) / task_id / "craft_research.txt").exists())
            chapter_text = manager.read_chapter_text(task_id, 1)
            self.assertIn("确认工牌属于死者", chapter_text)
            event_types = [event["type"] for event in manager.get_record(task_id).recent_events]
            self.assertIn("analysis_done", event_types)
            self.assertIn("research_done", event_types)
            self.assertIn("rewriting", event_types)


if __name__ == "__main__":
    unittest.main()
