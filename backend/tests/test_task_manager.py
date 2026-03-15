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
            task_id = manager.create_task("一个设定", 3, "")
            manager.emit(task_id, "architect_start")
            manager.emit(
                task_id,
                "architect_done",
                {"title": "小说", "genre": "悬疑", "foreshadows": [], "characters": [], "total_chapters": 3, "stats": {}},
            )
            manager.save_chapter_text(task_id, 1, "正文")
            manager.emit(
                task_id,
                "chapter_done",
                {"chapter": 1, "title": "第一章", "score": 8.5, "resolved_foreshadows": [], "characters": [], "foreshadows": [], "mood": "压抑", "stats": {"completed_chapters": 1}},
            )

            snapshot = manager.get_snapshot(task_id)
            self.assertEqual(snapshot["title"], "小说")
            self.assertEqual(snapshot["completed_chapters"][0]["title"], "第一章")

            export_path = manager.build_export(task_id)
            self.assertTrue(export_path.exists())
            self.assertIn("正文", export_path.read_text(encoding="utf-8"))

    def test_load_memory_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            manager = TaskManager(output_root=Path(tempdir))
            task_id = manager.create_task("一个设定", 3, "")
            memory = NovelMemory(title="测试")
            memory.add_chapter(ChapterSummary(chapter_num=1, title="第一章", summary="摘要", key_events=["事件"], mood="平静"))
            manager.persist_memory(task_id, memory)
            loaded = manager.load_memory(task_id)
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded.title, "测试")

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
