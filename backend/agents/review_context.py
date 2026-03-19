from __future__ import annotations

from typing import Any

from backend.agents.story_structure import infer_story_stage
from backend.memory.store import ChapterSummary, NovelMemory
from backend.task_manager import TaskManager


def _chapter_state_payload(summary: ChapterSummary) -> dict[str, Any]:
    return {
        "chapter_num": summary.chapter_num,
        "title": summary.title,
        "summary": summary.summary,
        "key_events": summary.key_events,
        "mood": summary.mood,
        "ending_state": summary.ending_state,
        "continuity_flags": summary.continuity_flags,
        "hanging_threads": summary.hanging_threads,
    }


def build_chapter_review_context(
    task_manager: TaskManager,
    task_id: str,
    memory: NovelMemory,
    chapter_num: int,
    total_chapters: int,
    relevant_contexts: list[str] | None = None,
) -> dict[str, Any]:
    relevant_contexts = relevant_contexts or []
    recent_summaries = memory.get_recent_chapter_summaries_before(chapter_num, limit=3)

    recent_full_chapters: list[dict[str, Any]] = []
    for summary in recent_summaries:
        try:
            text = task_manager.read_chapter_text(task_id, summary.chapter_num)
        except FileNotFoundError:
            text = ""
        recent_full_chapters.append(
            {
                "chapter_num": summary.chapter_num,
                "title": summary.title,
                "text": text,
            }
        )

    outline = memory.get_outline_for_chapter(chapter_num) or {}
    previous = memory.get_previous_chapter_summary(chapter_num)

    return {
        "recent_full_chapters": recent_full_chapters,
        "recent_state_memory": [_chapter_state_payload(item) for item in recent_summaries],
        "current_outline": {
            "chapter": chapter_num,
            "title": outline.get("title", f"第{chapter_num}章"),
            "goal": outline.get("goal", ""),
            "key_event": outline.get("key_event", ""),
            "mood": outline.get("mood", ""),
            "chapter_function": outline.get("chapter_function", ""),
        },
        "chapter_position": {
            "chapter_num": chapter_num,
            "total_chapters": total_chapters,
            "story_stage": infer_story_stage(chapter_num, total_chapters),
            "chapter_function": outline.get("chapter_function", ""),
        },
        "previous_ending_state": previous.ending_state if previous else "",
        "long_range_callback": relevant_contexts[0] if relevant_contexts else "",
    }


def format_chapter_review_context(review_context: dict[str, Any]) -> str:
    sections: list[str] = []

    position = review_context.get("chapter_position", {})
    sections.append(
        "\n".join(
            [
                "当前章节结构位置：",
                f"- 第 {position.get('chapter_num', 0)} 章 / 共 {position.get('total_chapters', 0)} 章",
                f"- 所处阶段：{position.get('story_stage', '') or 'unknown'}",
                f"- 目标章节功能：{position.get('chapter_function', '') or 'unknown'}",
            ]
        )
    )

    outline = review_context.get("current_outline", {})
    sections.append(
        "\n".join(
            [
                "当前章节大纲：",
                f"- 标题：{outline.get('title', '')}",
                f"- 目标：{outline.get('goal', '')}",
                f"- 核心事件：{outline.get('key_event', '')}",
                f"- 基调：{outline.get('mood', '')}",
            ]
        )
    )

    previous_ending_state = str(review_context.get("previous_ending_state", "")).strip()
    if previous_ending_state:
        sections.append("上一章结束状态：\n" + previous_ending_state)

    recent_states = review_context.get("recent_state_memory", [])
    if recent_states:
        state_blocks: list[str] = []
        for item in recent_states:
            lines = [
                f"第{item.get('chapter_num', 0)}章《{item.get('title', '')}》",
                f"摘要：{item.get('summary', '')}",
            ]
            key_events = item.get("key_events") or []
            if key_events:
                lines.append("关键事件：" + "；".join(key_events))
            if item.get("ending_state"):
                lines.append("结束状态：" + item["ending_state"])
            continuity_flags = item.get("continuity_flags") or []
            if continuity_flags:
                lines.append("连续性硬事实：" + "；".join(continuity_flags))
            hanging_threads = item.get("hanging_threads") or []
            if hanging_threads:
                lines.append("悬挂问题：" + "；".join(hanging_threads))
            state_blocks.append("\n".join(lines))
        sections.append("前3章状态记忆：\n" + "\n\n".join(state_blocks))

    recent_full_chapters = review_context.get("recent_full_chapters", [])
    if recent_full_chapters:
        full_blocks = []
        for item in recent_full_chapters:
            full_blocks.append(
                f"第{item.get('chapter_num', 0)}章《{item.get('title', '')}》原文：\n{item.get('text', '')}"
            )
        sections.append("前3章整章重读材料：\n" + "\n\n".join(full_blocks))

    long_range_callback = str(review_context.get("long_range_callback", "")).strip()
    if long_range_callback:
        sections.append("更早的长程回调片段：\n" + long_range_callback)

    return "\n\n".join(section for section in sections if section.strip())
