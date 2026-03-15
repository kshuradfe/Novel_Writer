from __future__ import annotations

import sys
import traceback
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import config
from backend.agents.architect import build_blueprint
from backend.agents.character import update_characters
from backend.agents.critic import critique_chapter
from backend.agents.summarizer import summarize_chapter
from backend.agents.writer import write_chapter
from backend.memory.store import NovelMemory
from backend.memory.vector_store import build_vector_store
from backend.task_manager import TaskManager


def get_anthropic_client() -> Any:
    if not config.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY is not configured.")
    try:
        from anthropic import Anthropic
    except ImportError as exc:
        raise RuntimeError("anthropic package is not installed.") from exc
    return Anthropic(api_key=config.ANTHROPIC_API_KEY)


def _style_prompt(style_hint: str) -> str:
    base = config.STYLE_PROMPT
    if not style_hint.strip():
        return base
    return (
        base
        + "\n\n"
        + "【本作品的风格锚点 — 在普适准则基础上叠加以下特定风格要求】\n"
        + style_hint.strip()
        + "\n\n"
        + "注意：风格锚点定义创作方向，普适准则是底线，两者同时生效，风格锚点不能凌驾于普适准则之上。"
    )


def _rewrite_notes(issues: list[dict[str, Any]]) -> str:
    lines = []
    for issue in issues:
        lines.append(
            f"- [{issue.get('type', 'issue')}/{issue.get('severity', 'minor')}] "
            f"{issue.get('description', '')}；建议：{issue.get('suggestion', '')}"
        )
    return "\n".join(lines)


def generate_novel(
    task_manager: TaskManager,
    task_id: str,
    premise: str,
    num_chapters: int,
    style_hint: str = "",
    resume: bool = False,
    llm_client: Any | None = None,
) -> None:
    client = llm_client or get_anthropic_client()
    vector_store = build_vector_store(enabled=False)
    style_prompt = _style_prompt(style_hint)

    try:
        memory = task_manager.load_memory(task_id) if resume else None
        if memory is None:
            memory = NovelMemory()
            task_manager.emit(task_id, "architect_start")
            blueprint = build_blueprint(client, premise, num_chapters, memory)
            task_manager.save_blueprint(task_id, blueprint)
            task_manager.persist_memory(task_id, memory)
            task_manager.emit(
                task_id,
                "architect_done",
                {
                    "title": memory.title,
                    "genre": memory.genre,
                    "foreshadows": [item.__dict__ for item in memory.foreshadows],
                    "characters": [item.__dict__ for item in memory.characters],
                    "total_chapters": len(memory.outline),
                    "stats": memory.get_stats(),
                },
            )
        else:
            task_manager.update_snapshot(
                task_id,
                status="running",
                phase="writing",
                current_agent="Writer",
                title=memory.title,
                genre=memory.genre,
                foreshadows=[item.__dict__ for item in memory.foreshadows],
                characters=[item.__dict__ for item in memory.characters],
                stats=memory.get_stats(),
            )

        snapshot = task_manager.get_snapshot(task_id)
        start_chapter = snapshot.get("last_completed_chapter", 0) + 1
        total_chapters = len(memory.outline) or num_chapters

        for chapter_num in range(start_chapter, total_chapters + 1):
            rewrite_notes = ""
            for attempt in range(config.MAX_CRITIC_RETRIES + 1):
                task_manager.emit(
                    task_id,
                    "writing_start",
                    {"chapter": chapter_num, "total": total_chapters, "attempt": attempt + 1},
                )
                chapter_text = write_chapter(
                    client=client,
                    chapter_num=chapter_num,
                    memory=memory,
                    style_prompt=style_prompt,
                    stream_callback=lambda token, task_id=task_id: task_manager.emit(
                        task_id, "writing_token", {"token": token}
                    ),
                    rewrite_notes=rewrite_notes,
                )

                task_manager.emit(task_id, "critic_start", {"chapter": chapter_num})
                review = critique_chapter(client, chapter_text, chapter_num, memory)
                task_manager.emit(task_id, "critic_done", {"review": review, "chapter": chapter_num})

                if review.get("pass") or attempt == config.MAX_CRITIC_RETRIES:
                    for fid in review.get("resolved_foreshadows", []):
                        memory.mark_foreshadow_resolved(fid, f"第{chapter_num}章")

                    character_updates = update_characters(client, chapter_text, chapter_num, memory)
                    outline = memory.get_outline_for_chapter(chapter_num) or {}
                    chapter_title = outline.get("title", f"第{chapter_num}章")
                    summary = summarize_chapter(client, chapter_text, chapter_num, chapter_title)
                    memory.add_chapter(summary)
                    task_manager.save_chapter_text(task_id, chapter_num, chapter_text)
                    task_manager.persist_memory(task_id, memory)
                    vector_store.add_chapter(chapter_num, chapter_text)

                    task_manager.emit(
                        task_id,
                        "chapter_done",
                        {
                            "chapter": chapter_num,
                            "title": chapter_title,
                            "score": review.get("score", 0),
                            "resolved_foreshadows": review.get("resolved_foreshadows", []),
                            "characters": [item.__dict__ for item in memory.characters],
                            "foreshadows": [item.__dict__ for item in memory.foreshadows],
                            "mood": summary.mood,
                            "stats": memory.get_stats(),
                            "character_updates": character_updates,
                        },
                    )
                    break

                rewrite_notes = _rewrite_notes(review.get("issues", []))
                task_manager.emit(
                    task_id,
                    "rewriting",
                    {"chapter": chapter_num, "attempt": attempt + 1, "issues": review.get("issues", [])},
                )

        export_path = task_manager.build_export(task_id)
        task_manager.emit(
            task_id,
            "novel_complete",
            {
                "stats": memory.get_stats(),
                "export_url": f"/api/export/{task_id}",
                "export_path": str(export_path),
            },
        )
    except Exception as exc:
        message = f"{exc}\n{traceback.format_exc()}"
        task_manager.emit(task_id, "error", {"message": message})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.run:app", host="0.0.0.0", port=8000, reload=False)
