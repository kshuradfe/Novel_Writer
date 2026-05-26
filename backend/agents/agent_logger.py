from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backend import config


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _stringify_content(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                if item.get("type") == "text":
                    parts.append(str(item.get("text", "")))
                else:
                    parts.append(json.dumps(item, ensure_ascii=False))
            else:
                parts.append(str(item))
        return "\n".join(part for part in parts if part.strip())
    if isinstance(content, dict):
        return json.dumps(content, ensure_ascii=False, indent=2)
    return str(content)


class AgentTraceLogger:
    def __init__(self, task_dir: Path, enabled: bool | None = None, filename: str | None = None) -> None:
        self.enabled = config.ENABLE_AGENT_TEXT_LOG if enabled is None else enabled
        self.path = task_dir / (filename or config.AGENT_TEXT_LOG_FILENAME)
        self._lock = threading.RLock()

    def log_exchange(
        self,
        *,
        agent: str,
        stage: str,
        model: str,
        system_prompt: str,
        user_content: Any,
        output_text: str,
        meta: dict[str, Any] | None = None,
        usage: dict[str, int] | None = None,
    ) -> None:
        if not self.enabled:
            return

        self.path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "timestamp": _utc_now(),
            "agent": agent,
            "stage": stage,
            "model": model,
            "input": {
                "system_prompt": system_prompt,
                "user_content": _stringify_content(user_content),
            },
            "output_text": output_text,
            "meta": meta or {},
            "usage": usage or {},
        }
        with self._lock:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False, indent=2))
                handle.write("\n\n")


def build_agent_trace_logger(task_dir: Path) -> AgentTraceLogger:
    return AgentTraceLogger(task_dir=task_dir)
