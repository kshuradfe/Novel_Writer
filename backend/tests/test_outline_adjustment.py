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
        # 模拟 provider 不支持 Anthropic tools：tools 路径直接抛异常，
        # 让 agent 自动回落到 JSON 提示路径，避免占用 payload 队列。
        if "tools" in kwargs:
            raise RuntimeError("tools not supported in fake client")
        _ = kwargs
        return _FakeResponse(next(self._payloads))


class _FakeClient:
    def __init__(self, payloads: list[str]) -> None:
        self.messages = _FakeMessages(payloads)


class OutlineAdjustmentTests(unittest.TestCase):
    def test_apply_outline_adjustment_updates_future_outline_and_preserves_pov(self) -> None:
        memory = NovelMemory(
            title="Test Novel",
            theme="Misreadings and aftermath",
            genre="Suspense",
            outline=[
                {
                    "chapter": 1,
                    "title": "Chapter One",
                    "goal": "Build the misunderstanding",
                    "key_event": "The two argue",
                    "mood": "restrained",
                    "pov": "Lin Zhou",
                    "chapter_function": "setup",
                    "emotional_goal": "",
                    "elasticity_note": "",
                },
                {
                    "chapter": 2,
                    "title": "Chapter Two",
                    "goal": "Push the investigation",
                    "key_event": "Find evidence",
                    "mood": "tense",
                    "pov": "Tang Yu",
                    "chapter_function": "investigation",
                    "emotional_goal": "",
                    "elasticity_note": "",
                },
                {
                    "chapter": 3,
                    "title": "Chapter Three",
                    "goal": "Reveal the truth",
                    "key_event": "Face-to-face confrontation",
                    "mood": "oppressive",
                    "pov": "Lin Zhou",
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
                        "title": "Chapter Two",
                        "goal": "Carry the emotional aftershock of the argument",
                        "key_event": "Neither of them brings up the previous night directly",
                        "mood": "low-pressure",
                        "pov": "Tang Yu",
                        "chapter_function": "emotional_payoff",
                        "emotional_goal": "Turn the crack between them into a buried sting",
                        "elasticity_note": "Allow the investigation to slow down while the relationship fallout settles.",
                    },
                    {
                        "chapter": 3,
                        "title": "Chapter Three",
                        "goal": "Restart the investigation from inside the relationship aftershock",
                        "key_event": "Old evidence gains new meaning because the relationship has shifted",
                        "mood": "tense",
                        "pov": "Lin Zhou",
                        "chapter_function": "investigation",
                        "emotional_goal": "Let suspicion and concern coexist",
                        "elasticity_note": "Push the investigation only after the emotional tension has landed.",
                    },
                ]
            },
            ensure_ascii=False,
        )

        client = _FakeClient([adjustment_payload])

        with tempfile.TemporaryDirectory() as tempdir:
            manager = TaskManager(output_root=Path(tempdir))
            task_id = manager.create_task("test premise", 3, "")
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
                review={"outline_adjustment_note": "Keep the emotional aftershock and retune the next chapters around it."},
                chapter_text="After the argument, neither of them says what matters.",
                chapter_summary="The fallout of the argument changes the emotional tone of the next move.",
            )

            self.assertEqual(memory.outline[1]["goal"], "Carry the emotional aftershock of the argument")
            self.assertEqual(memory.outline[1]["chapter_function"], "emotional_payoff")
            self.assertEqual(memory.outline[1]["pov"], "Tang Yu")
            self.assertEqual(memory.outline[2]["pov"], "Lin Zhou")

            blueprint_path = Path(tempdir) / task_id / "blueprint.json"
            blueprint = json.loads(blueprint_path.read_text(encoding="utf-8"))
            self.assertEqual(blueprint["outline"][1]["pov"], "Tang Yu")
            self.assertEqual(
                blueprint["outline"][2]["elasticity_note"],
                "Push the investigation only after the emotional tension has landed.",
            )


if __name__ == "__main__":
    unittest.main()
