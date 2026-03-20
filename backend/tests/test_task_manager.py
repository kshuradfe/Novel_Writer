from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from backend.memory.store import ChapterSummary, NovelMemory
from backend.task_manager import TaskManager


class TaskManagerTests(unittest.TestCase):
    def test_emit_persists_snapshot_and_chapter_export(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            manager = TaskManager(output_root=Path(tempdir))
            task_id = manager.create_task("a premise", 3, "")
            manager.emit(task_id, "architect_start")
            manager.emit(
                task_id,
                "architect_done",
                {"title": "Novel", "genre": "Mystery", "foreshadows": [], "characters": [], "total_chapters": 3, "stats": {}},
            )
            manager.save_chapter_text(task_id, 1, "正文")
            manager.emit(
                task_id,
                "chapter_done",
                {"chapter": 1, "title": "Chapter One", "score": 8.5, "resolved_foreshadows": [], "characters": [], "foreshadows": [], "mood": "heavy", "stats": {"completed_chapters": 1}},
            )

            snapshot = manager.get_snapshot(task_id)
            self.assertEqual(snapshot["title"], "Novel")
            self.assertEqual(snapshot["completed_chapters"][0]["title"], "Chapter One")

            export_path = manager.build_export(task_id)
            self.assertTrue(export_path.exists())
            self.assertIn("正文", export_path.read_text(encoding="utf-8"))

    def test_load_memory_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            manager = TaskManager(output_root=Path(tempdir))
            task_id = manager.create_task("a premise", 3, "")
            memory = NovelMemory(title="Test")
            memory.add_chapter(ChapterSummary(chapter_num=1, title="Chapter One", summary="Summary", key_events=["Event"], mood="calm"))
            manager.persist_memory(task_id, memory)
            loaded = manager.load_memory(task_id)
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded.title, "Test")

    def test_writing_token_does_not_persist_streaming_text(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            manager = TaskManager(output_root=Path(tempdir))
            task_id = manager.create_task("a premise", 3, "")
            manager.emit(task_id, "writing_start", {"chapter": 1, "total": 3, "attempt": 1})
            manager.emit(task_id, "writing_token", {"token": "片段"})

            snapshot = manager.get_snapshot(task_id)
            self.assertEqual(snapshot["streaming_text"], "片段")

            state_path = Path(tempdir) / task_id / "state.json"
            payload = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertNotIn("streaming_text", payload)

    def test_mark_interrupted_and_resume_reinvokes_runner(self) -> None:
        calls: list[dict[str, object]] = []

        def fake_runner(**kwargs):
            calls.append(kwargs)

        with tempfile.TemporaryDirectory() as tempdir:
            manager = TaskManager(output_root=Path(tempdir), runner=fake_runner)
            task_id = manager.create_task("设定", 5, "")
            state_path = Path(tempdir) / task_id / "state.json"
            payload = json.loads(state_path.read_text(encoding="utf-8"))
            payload["status"] = "running"
            payload["last_completed_chapter"] = 2
            state_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            manager.mark_interrupted_and_resume()
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["task_id"], task_id)


if __name__ == "__main__":
    unittest.main()
