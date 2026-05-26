from __future__ import annotations

from typing import Any

from backend.agents.story_structure import infer_story_stage
from backend.memory.store import ChapterSummary, NovelMemory
from backend.task_manager import TaskManager


# 仅为"上一章"保留整章原文；更早章节只注入压缩后的状态记忆。
PREVIOUS_FULL_CHAPTERS_LIMIT = 1
RECENT_STATE_LIMIT = 3
LONG_RANGE_SNIPPET_MAX_CHARS = 400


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


def _truncate_snippet(text: str, max_chars: int = LONG_RANGE_SNIPPET_MAX_CHARS) -> str:
    cleaned = (text or "").strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[:max_chars].rstrip() + "…"


def build_chapter_review_context(
    task_manager: TaskManager,
    task_id: str,
    memory: NovelMemory,
    chapter_num: int,
    total_chapters: int,
    relevant_contexts: list[str] | None = None,
) -> dict[str, Any]:
    """构造 critic 的跨章节上下文。

    上下文瘦身策略：
    - `recent_full_chapters` 只保留**上一章**整章原文（即最多 1 章），避免把前 3 章正文都塞进 prompt。
    - `recent_state_memory` 仍保留前 3 章的 summary/ending_state 等结构化记忆，供 critic 做跨章节漂移审计。
    - `long_range_callback` 仅取向量检索的 top-1，并截断到 ≤ 400 字。
    """
    relevant_contexts = relevant_contexts or []
    recent_summaries = memory.get_recent_chapter_summaries_before(chapter_num, limit=RECENT_STATE_LIMIT)

    full_targets = recent_summaries[-PREVIOUS_FULL_CHAPTERS_LIMIT:] if PREVIOUS_FULL_CHAPTERS_LIMIT > 0 else []
    full_target_nums = {summary.chapter_num for summary in full_targets}

    recent_full_chapters: list[dict[str, Any]] = []
    for summary in full_targets:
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

    # 状态记忆覆盖更广，但不与 full chapters 重复"整章"内容
    recent_state_memory = [
        _chapter_state_payload(summary)
        for summary in recent_summaries
        if summary.chapter_num not in full_target_nums or True  # 仍保留状态摘要，便于结构化审计
    ]

    outline = memory.get_outline_for_chapter(chapter_num) or {}
    previous = memory.get_previous_chapter_summary(chapter_num)

    long_range_callback = ""
    if relevant_contexts:
        long_range_callback = _truncate_snippet(relevant_contexts[0])

    return {
        "recent_full_chapters": recent_full_chapters,
        "recent_state_memory": recent_state_memory,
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
        "long_range_callback": long_range_callback,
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
        sections.append("最近章节状态记忆（仅状态摘要）：\n" + "\n\n".join(state_blocks))

    recent_full_chapters = review_context.get("recent_full_chapters", [])
    if recent_full_chapters:
        full_blocks = []
        for item in recent_full_chapters:
            full_blocks.append(
                f"第{item.get('chapter_num', 0)}章《{item.get('title', '')}》原文：\n{item.get('text', '')}"
            )
        sections.append("上一章整章原文（仅最近一章）：\n" + "\n\n".join(full_blocks))

    long_range_callback = str(review_context.get("long_range_callback", "")).strip()
    if long_range_callback:
        sections.append("更早的长程回调片段（已截断）：\n" + long_range_callback)

    return "\n\n".join(section for section in sections if section.strip())
