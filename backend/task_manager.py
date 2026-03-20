from __future__ import annotations

import copy
import json
import shutil
import threading
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from queue import Empty, Queue
from typing import Any, Callable

from backend import config
from backend.memory.store import NovelMemory


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _activity_message(event_type: str, data: dict[str, Any]) -> str | None:
    if event_type == "analysis_start":
        return "Analyzer 正在判断这部作品的类型、形式与读者契约。"
    if event_type == "analysis_done":
        return "故事定位分析完成，接下来开始查找该类型的写作技巧。"
    if event_type == "research_start":
        return "Researcher 正在联网检索相关类型小说的写作技巧与常见失误。"
    if event_type == "research_done":
        return "外部写作研究完成，相关技巧已经写入任务目录。"
    if event_type == "architect_start":
        return "Architect 正在根据设定、定位与研究结果规划全书蓝图。"
    if event_type == "architect_done":
        return "蓝图生成完成，Writer 即将开始正文创作。"
    if event_type == "writing_start":
        attempt = data.get("attempt", 1)
        return f"Writer 正在撰写第 {data.get('chapter', 0)} 章，第 {attempt} 次尝试。"
    if event_type == "critic_start":
        return f"Critic 正在审阅第 {data.get('chapter', 0)} 章。"
    if event_type == "critic_done":
        review = data.get("review", {})
        score = review.get("score")
        if score is None:
            return "Critic 已完成审阅。"
        return f"Critic 审阅完成，评分 {score}。"
    if event_type == "rewriting":
        next_attempt = data.get("attempt", 1) + 1
        return f"第 {data.get('chapter', 0)} 章触发重写，准备第 {next_attempt} 次尝试。"
    if event_type == "chapter_done":
        return f"第 {data.get('chapter', 0)} 章已完成并落盘。"
    if event_type == "novel_complete":
        return "整部小说已生成完成，可导出 Markdown 文件。"
    if event_type == "error":
        return "任务发生错误，请查看错误详情。"
    return None


def _default_snapshot(task_id: str, premise: str, num_chapters: int, style_hint: str) -> dict[str, Any]:
    return {
        "task_id": task_id,
        "status": "pending",
        "phase": "idle",
        "current_agent": "",
        "premise": premise,
        "style_hint": style_hint,
        "num_chapters": num_chapters,
        "current_chapter": 0,
        "total_chapters": num_chapters,
        "title": "",
        "genre": "",
        "streaming_text": "",
        "foreshadows": [],
        "characters": [],
        "completed_chapters": [],
        "story_analysis": None,
        "craft_research": None,
        "research_notes_path": None,
        "stats": {
            "total_chapters": num_chapters,
            "completed_chapters": 0,
            "total_foreshadows": 0,
            "resolved_foreshadows": 0,
            "pending_foreshadows": 0,
            "characters": 0,
        },
        "latest_review": None,
        "status_message": "任务已创建，等待启动。",
        "activity_log": [],
        "error": None,
        "created_at": utc_now(),
        "updated_at": utc_now(),
        "last_completed_chapter": 0,
    }


@dataclass
class TaskRecord:
    task_id: str
    task_dir: Path
    snapshot: dict[str, Any]
    thread: threading.Thread | None = None
    listeners: list[Queue] = field(default_factory=list)
    lock: threading.RLock = field(default_factory=threading.RLock)
    recent_events: deque[dict[str, Any]] = field(default_factory=lambda: deque(maxlen=200))


class TaskManager:
    def __init__(self, output_root: Path | None = None, runner: Callable[..., None] | None = None) -> None:
        self.output_root = Path(output_root or config.OUTPUT_ROOT)
        self.output_root.mkdir(parents=True, exist_ok=True)
        self.runner = runner
        self.tasks: dict[str, TaskRecord] = {}
        self.lock = threading.RLock()

    def task_dir(self, task_id: str) -> Path:
        return self.output_root / task_id

    def create_task(self, premise: str, num_chapters: int, style_hint: str = "") -> str:
        task_id = uuid.uuid4().hex[:12]
        task_dir = self.task_dir(task_id)
        (task_dir / "chapters").mkdir(parents=True, exist_ok=True)
        (task_dir / "export").mkdir(parents=True, exist_ok=True)
        snapshot = _default_snapshot(task_id, premise, num_chapters, style_hint)
        record = TaskRecord(task_id=task_id, task_dir=task_dir, snapshot=snapshot)
        with self.lock:
            self.tasks[task_id] = record
        self._write_snapshot(record)
        return task_id

    def list_tasks(self) -> list[dict[str, Any]]:
        summaries: list[dict[str, Any]] = []
        for state_path in self.output_root.glob("*/state.json"):
            try:
                snapshot = json.loads(state_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue

            summaries.append(
                {
                    "task_id": snapshot.get("task_id"),
                    "title": snapshot.get("title") or "未命名故事",
                    "premise_preview": (snapshot.get("premise") or "")[:90],
                    "status": snapshot.get("status", "pending"),
                    "phase": snapshot.get("phase", "idle"),
                    "current_agent": snapshot.get("current_agent", ""),
                    "current_chapter": snapshot.get("current_chapter", 0),
                    "total_chapters": snapshot.get("total_chapters") or snapshot.get("num_chapters", 0),
                    "updated_at": snapshot.get("updated_at"),
                    "created_at": snapshot.get("created_at"),
                    "error": snapshot.get("error"),
                }
            )

        summaries.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return summaries

    def start_task(self, task_id: str, **runner_kwargs: Any) -> None:
        if self.runner is None:
            raise RuntimeError("Task runner is not configured.")
        record = self.get_record(task_id)
        thread = threading.Thread(
            target=self.runner,
            kwargs={"task_manager": self, "task_id": task_id, **runner_kwargs},
            daemon=True,
            name=f"novel-task-{task_id}",
        )
        record.thread = thread
        thread.start()

    def restart_task(self, task_id: str) -> None:
        record = self.get_record(task_id)
        if record.thread and record.thread.is_alive():
            return
        snapshot = self.get_snapshot(task_id)
        resume = (record.task_dir / "memory.json").exists()
        self.update_snapshot(
            task_id,
            status="pending",
            phase="idle",
            current_agent="",
            streaming_text="",
            error=None,
            status_message="任务已重新加入队列。",
        )
        self.start_task(
            task_id,
            premise=snapshot["premise"],
            num_chapters=snapshot["num_chapters"],
            style_hint=snapshot.get("style_hint", ""),
            resume=resume,
        )

    def delete_task(self, task_id: str) -> None:
        with self.lock:
            record = self.tasks.get(task_id)

        if record and record.thread and record.thread.is_alive():
            raise RuntimeError("Cannot delete a running task.")

        task_dir = self.task_dir(task_id)
        if not task_dir.exists():
            raise KeyError(task_id)

        with self.lock:
            self.tasks.pop(task_id, None)

        shutil.rmtree(task_dir)

    def get_record(self, task_id: str) -> TaskRecord:
        with self.lock:
            if task_id not in self.tasks:
                task_dir = self.task_dir(task_id)
                state_path = task_dir / "state.json"
                if not state_path.exists():
                    raise KeyError(task_id)
                snapshot = json.loads(state_path.read_text(encoding="utf-8"))
                snapshot.setdefault("streaming_text", "")
                self.tasks[task_id] = TaskRecord(task_id=task_id, task_dir=task_dir, snapshot=snapshot)
            return self.tasks[task_id]

    def get_snapshot(self, task_id: str) -> dict[str, Any]:
        record = self.get_record(task_id)
        with record.lock:
            return copy.deepcopy(record.snapshot)

    def register_listener(self, task_id: str) -> Queue:
        record = self.get_record(task_id)
        queue: Queue = Queue()
        with record.lock:
            record.listeners.append(queue)
            for event in list(record.recent_events):
                queue.put(copy.deepcopy(event))
        return queue

    def unregister_listener(self, task_id: str, queue: Queue) -> None:
        record = self.get_record(task_id)
        with record.lock:
            record.listeners = [listener for listener in record.listeners if listener is not queue]

    def emit(self, task_id: str, event_type: str, data: Any | None = None) -> None:
        record = self.get_record(task_id)
        event = {"type": event_type, "data": data}
        with record.lock:
            self._apply_event(record.snapshot, event_type, data or {})
            record.recent_events.append(copy.deepcopy(event))
            for listener in list(record.listeners):
                listener.put(copy.deepcopy(event))
            if event_type != "writing_token":
                self._write_snapshot(record)

    def update_snapshot(self, task_id: str, **fields: Any) -> None:
        record = self.get_record(task_id)
        with record.lock:
            record.snapshot.update(fields)
            record.snapshot["updated_at"] = utc_now()
            self._write_snapshot(record)

    def persist_memory(self, task_id: str, memory: NovelMemory) -> None:
        record = self.get_record(task_id)
        memory.save(str(record.task_dir / "memory.json"))

    def load_memory(self, task_id: str) -> NovelMemory | None:
        record = self.get_record(task_id)
        path = record.task_dir / "memory.json"
        if not path.exists():
            return None
        return NovelMemory.load(str(path))

    def save_blueprint(self, task_id: str, blueprint: dict[str, Any]) -> None:
        record = self.get_record(task_id)
        target = record.task_dir / "blueprint.json"
        target.write_text(json.dumps(blueprint, ensure_ascii=False, indent=2), encoding="utf-8")

    def save_story_analysis(self, task_id: str, analysis: dict[str, Any]) -> Path:
        record = self.get_record(task_id)
        target = record.task_dir / "story_analysis.json"
        target.write_text(json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8")
        return target

    def save_research_notes(self, task_id: str, content: str) -> Path:
        record = self.get_record(task_id)
        target = record.task_dir / "craft_research.txt"
        target.write_text(content, encoding="utf-8")
        return target

    def save_chapter_text(self, task_id: str, chapter_num: int, text: str) -> Path:
        record = self.get_record(task_id)
        target = record.task_dir / "chapters" / f"chapter_{chapter_num:02d}.md"
        target.write_text(text, encoding="utf-8")
        return target

    def read_chapter_text(self, task_id: str, chapter_num: int) -> str:
        record = self.get_record(task_id)
        target = record.task_dir / "chapters" / f"chapter_{chapter_num:02d}.md"
        return target.read_text(encoding="utf-8")

    def build_export(self, task_id: str) -> Path:
        record = self.get_record(task_id)
        snapshot = self.get_snapshot(task_id)
        lines = [f"# {snapshot.get('title') or '未命名小说'}", ""]
        for chapter in snapshot.get("completed_chapters", []):
            chapter_num = chapter["chapter_num"]
            title = chapter["title"]
            lines.append(f"## 第{chapter_num}章 {title}")
            lines.append("")
            lines.append(self.read_chapter_text(task_id, chapter_num))
            lines.append("")
        target = record.task_dir / "export" / "novel.md"
        target.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
        return target

    def mark_interrupted_and_resume(self) -> None:
        for state_path in self.output_root.glob("*/state.json"):
            snapshot = json.loads(state_path.read_text(encoding="utf-8"))
            if snapshot.get("status") != "running":
                continue
            task_id = snapshot["task_id"]
            task_dir = self.task_dir(task_id)
            record = TaskRecord(task_id=task_id, task_dir=task_dir, snapshot=snapshot)
            with self.lock:
                self.tasks[task_id] = record
            self.update_snapshot(
                task_id,
                status="interrupted",
                phase="writing",
                current_agent="Writer",
                status_message="服务重启后自动恢复任务。",
                error="服务重启后自动恢复任务。",
            )
            self.start_task(
                task_id,
                premise=snapshot["premise"],
                num_chapters=snapshot["num_chapters"],
                style_hint=snapshot.get("style_hint", ""),
                resume=True,
            )

    def _apply_event(self, snapshot: dict[str, Any], event_type: str, data: dict[str, Any]) -> None:
        snapshot["updated_at"] = utc_now()

        if event_type == "analysis_start":
            snapshot["status"] = "running"
            snapshot["phase"] = "analyzing"
            snapshot["current_agent"] = "Analyzer"
            snapshot["error"] = None
        elif event_type == "analysis_done":
            snapshot["status"] = "running"
            snapshot["phase"] = "analyzing"
            snapshot["current_agent"] = "Analyzer"
            snapshot["story_analysis"] = data.get("story_analysis", snapshot.get("story_analysis"))
        elif event_type == "research_start":
            snapshot["status"] = "running"
            snapshot["phase"] = "researching"
            snapshot["current_agent"] = "Researcher"
        elif event_type == "research_done":
            snapshot["status"] = "running"
            snapshot["phase"] = "researching"
            snapshot["current_agent"] = "Researcher"
            snapshot["story_analysis"] = data.get("story_analysis", snapshot.get("story_analysis"))
            snapshot["craft_research"] = data.get("craft_research", snapshot.get("craft_research"))
            snapshot["research_notes_path"] = data.get("research_notes_path", snapshot.get("research_notes_path"))
        elif event_type == "architect_start":
            snapshot["status"] = "running"
            snapshot["phase"] = "architecting"
            snapshot["current_agent"] = "Architect"
            snapshot["error"] = None
        elif event_type == "architect_done":
            snapshot["status"] = "running"
            snapshot["phase"] = "writing"
            snapshot["current_agent"] = "Writer"
            snapshot["title"] = data.get("title", snapshot.get("title", ""))
            snapshot["genre"] = data.get("genre", snapshot.get("genre", ""))
            snapshot["foreshadows"] = data.get("foreshadows", snapshot.get("foreshadows", []))
            snapshot["characters"] = data.get("characters", snapshot.get("characters", []))
            snapshot["total_chapters"] = data.get("total_chapters", snapshot.get("total_chapters"))
            snapshot["stats"] = data.get("stats", snapshot.get("stats"))
            snapshot["story_analysis"] = data.get("story_analysis", snapshot.get("story_analysis"))
            snapshot["craft_research"] = data.get("craft_research", snapshot.get("craft_research"))
        elif event_type == "writing_start":
            snapshot["status"] = "running"
            snapshot["phase"] = "writing"
            snapshot["current_agent"] = "Writer"
            snapshot["current_chapter"] = data.get("chapter", snapshot.get("current_chapter"))
            snapshot["streaming_text"] = ""
        elif event_type == "writing_token":
            snapshot["streaming_text"] += data.get("token", "")
        elif event_type == "critic_start":
            snapshot["phase"] = "critiquing"
            snapshot["current_agent"] = "Critic"
        elif event_type == "critic_done":
            snapshot["phase"] = "critiquing"
            snapshot["current_agent"] = "Critic"
            snapshot["latest_review"] = data.get("review")
        elif event_type == "rewriting":
            snapshot["phase"] = "rewriting"
            snapshot["current_agent"] = "Writer"
            snapshot["latest_review"] = {"issues": data.get("issues", []), "attempt": data.get("attempt")}
        elif event_type == "chapter_done":
            snapshot["phase"] = "writing"
            snapshot["current_agent"] = "Writer"
            snapshot["streaming_text"] = ""
            snapshot["last_completed_chapter"] = data.get("chapter", snapshot.get("last_completed_chapter", 0))
            snapshot["current_chapter"] = data.get("chapter", snapshot.get("current_chapter", 0))
            snapshot["characters"] = data.get("characters", snapshot.get("characters", []))
            snapshot["foreshadows"] = data.get("foreshadows", snapshot.get("foreshadows", []))
            snapshot["stats"] = data.get("stats", snapshot.get("stats"))
            snapshot["story_analysis"] = data.get("story_analysis", snapshot.get("story_analysis"))
            snapshot["craft_research"] = data.get("craft_research", snapshot.get("craft_research"))
            completed = [
                item
                for item in snapshot.get("completed_chapters", [])
                if item["chapter_num"] != data.get("chapter")
            ]
            completed.append(
                {
                    "chapter_num": data.get("chapter"),
                    "title": data.get("title", f"第{data.get('chapter')}章"),
                    "score": data.get("score", 0),
                    "resolved_foreshadows": data.get("resolved_foreshadows", []),
                    "mood": data.get("mood", ""),
                }
            )
            snapshot["completed_chapters"] = sorted(completed, key=lambda item: item["chapter_num"])
        elif event_type == "novel_complete":
            snapshot["status"] = "done"
            snapshot["phase"] = "done"
            snapshot["current_agent"] = "Completed"
            snapshot["stats"] = data.get("stats", snapshot.get("stats"))
            snapshot["export_url"] = data.get("export_url")
            snapshot["streaming_text"] = ""
            snapshot["story_analysis"] = data.get("story_analysis", snapshot.get("story_analysis"))
            snapshot["craft_research"] = data.get("craft_research", snapshot.get("craft_research"))
        elif event_type == "error":
            snapshot["status"] = "error"
            snapshot["phase"] = "idle"
            snapshot["current_agent"] = "Error"
            snapshot["error"] = data.get("message")

        if event_type != "writing_token":
            message = _activity_message(event_type, data)
            if message:
                snapshot["status_message"] = message
                history = list(snapshot.get("activity_log", []))
                history.append({"time": snapshot["updated_at"], "message": message, "type": event_type})
                snapshot["activity_log"] = history[-20:]

    def _write_snapshot(self, record: TaskRecord) -> None:
        target = record.task_dir / "state.json"
        snapshot_to_write = {key: value for key, value in record.snapshot.items() if key != "streaming_text"}
        target.write_text(json.dumps(snapshot_to_write, ensure_ascii=False, indent=2), encoding="utf-8")


def consume_queue(queue: Queue, timeout: float = 0.5) -> dict[str, Any] | None:
    try:
        return queue.get(timeout=timeout)
    except Empty:
        return None
