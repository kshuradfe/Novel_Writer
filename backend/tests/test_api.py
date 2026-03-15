from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.run import create_app
from backend.task_manager import TaskManager


class ApiTests(unittest.TestCase):
    def test_status_chapter_and_export_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            manager = TaskManager(output_root=Path(tempdir), runner=lambda **kwargs: None)
            task_id = manager.create_task("设定", 2, "")
            manager.emit(task_id, "architect_start")
            manager.emit(
                task_id,
                "architect_done",
                {"title": "测试小说", "genre": "悬疑", "foreshadows": [], "characters": [], "total_chapters": 2, "stats": {}},
            )
            manager.save_chapter_text(task_id, 1, "章节正文")
            manager.emit(
                task_id,
                "chapter_done",
                {"chapter": 1, "title": "启程", "score": 8.0, "resolved_foreshadows": [], "characters": [], "foreshadows": [], "mood": "压抑", "stats": {"completed_chapters": 1}},
            )
            app = create_app(manager)
            client = TestClient(app)

            status_response = client.get(f"/api/status/{task_id}")
            self.assertEqual(status_response.status_code, 200)
            self.assertEqual(status_response.json()["title"], "测试小说")

            chapter_response = client.get(f"/api/chapter/{task_id}/1")
            self.assertEqual(chapter_response.status_code, 200)
            self.assertIn("章节正文", chapter_response.json()["text"])

            export_response = client.get(f"/api/export/{task_id}")
            self.assertEqual(export_response.status_code, 200)
            self.assertIn("text/markdown", export_response.headers["content-type"])

    def test_delete_task_endpoint(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            manager = TaskManager(output_root=Path(tempdir), runner=lambda **kwargs: None)
            task_id = manager.create_task("待删除任务", 1, "")
            app = create_app(manager)
            client = TestClient(app)

            delete_response = client.delete(f"/api/tasks/{task_id}")
            self.assertEqual(delete_response.status_code, 200)
            self.assertFalse((Path(tempdir) / task_id).exists())


if __name__ == "__main__":
    unittest.main()
