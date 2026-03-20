from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from backend.main import _apply_outline_adjustment
from backend.memory.store import NovelMemory
from backend.task_manager import TaskManager


class _FakeResponse:
    def __init__(self, text: str) -> None:
        self.content = [type("Block", (), {"text": text})()]


class _FakeMessages:
    def __init__(self, payloads: list[str]) -> None:
        self._payloads = iter(payloads)

    def create(self, **kwargs):
        _ = kwargs
        return _FakeResponse(next(self._payloads))


class _FakeClient:
    def __init__(self, payloads: list[str]) -> None:
        self.messages = _FakeMessages(payloads)


class OutlineAdjustmentTests(unittest.TestCase):
    def test_apply_outline_adjustment_updates_future_outline_and_persists_blueprint(self) -> None:
        memory = NovelMemory(
            title="测试小说",
            theme="误解与余波",
            genre="悬疑",
            outline=[
                {
                    "chapter": 1,
                    "title": "第一章",
                    "goal": "建立误会",
                    "key_event": "二人争执",
                    "mood": "克制",
                    "chapter_function": "setup",
                    "emotional_goal": "",
                    "elasticity_note": "",
                },
                {
                    "chapter": 2,
                    "title": "第二章",
                    "goal": "推进调查",
                    "key_event": "找到证据",
                    "mood": "紧绷",
                    "chapter_function": "investigation",
                    "emotional_goal": "",
                    "elasticity_note": "",
                },
                {
                    "chapter": 3,
                    "title": "第三章",
                    "goal": "揭露真相",
                    "key_event": "当面对质",
                    "mood": "压迫",
                    "chapter_function": "reveal",
                    "emotional_goal": "",
                    "elasticity_note": "",
                },
            ],
        )

        adjustment_payload = json.dumps(
            {
                "updated_outline": [
                    {
                        "chapter": 2,
                        "title": "第二章",
                        "goal": "承接争执后的关系余波",
                        "key_event": "两人都没有立刻提起昨晚那场争执",
                        "mood": "低压",
                        "chapter_function": "emotional_payoff",
                        "emotional_goal": "让裂缝变成表面平静下的刺",
                        "elasticity_note": "允许调查推进变慢，先写关系余震。",
                    },
                    {
                        "chapter": 3,
                        "title": "第三章",
                        "goal": "在关系余震中重新推进调查",
                        "key_event": "旧证据因两人关系变化而显出新意义",
                        "mood": "紧绷",
                        "chapter_function": "investigation",
                        "emotional_goal": "让怀疑和在意并存",
                        "elasticity_note": "调查推进以关系张力为前提。",
                    },
                ]
            },
            ensure_ascii=False,
        )

        client = _FakeClient([adjustment_payload])

        with tempfile.TemporaryDirectory() as tempdir:
            manager = TaskManager(output_root=Path(tempdir))
            task_id = manager.create_task("测试", 3, "")
            manager.persist_memory(task_id, memory)
            manager.save_blueprint(
                task_id,
                {
                    "title": memory.title,
                    "theme": memory.theme,
                    "genre": memory.genre,
                    "outline": memory.outline,
                    "foreshadows": [],
                    "characters": [],
                },
            )

            _apply_outline_adjustment(
                client=client,
                task_manager=manager,
                task_id=task_id,
                memory=memory,
                current_chapter=1,
                review={"outline_adjustment_note": "保留争执后的低压关系余波，并顺势调整后续调查重心。"},
                chapter_text="他们吵完之后，谁都没有再提那句话。",
                chapter_summary="两人的争执没有解决，反而把后续调查的情绪底色改成了压抑和回避。",
            )

            self.assertEqual(memory.outline[1]["goal"], "承接争执后的关系余波")
            self.assertEqual(memory.outline[1]["chapter_function"], "emotional_payoff")
            self.assertEqual(memory.outline[2]["goal"], "在关系余震中重新推进调查")

            blueprint_path = Path(tempdir) / task_id / "blueprint.json"
            blueprint = json.loads(blueprint_path.read_text(encoding="utf-8"))
            self.assertEqual(blueprint["outline"][1]["goal"], "承接争执后的关系余波")
            self.assertEqual(blueprint["outline"][2]["elasticity_note"], "调查推进以关系张力为前提。")


if __name__ == "__main__":
    unittest.main()
