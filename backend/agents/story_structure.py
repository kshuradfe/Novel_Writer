from __future__ import annotations

from typing import Any


VALID_CHAPTER_FUNCTIONS = {
    "setup",
    "escalation",
    "investigation",
    "reversal",
    "emotional_payoff",
    "reveal",
    "aftermath",
}


def infer_chapter_function(chapter_num: int, total_chapters: int) -> str:
    if total_chapters <= 1:
        return "reveal"
    if chapter_num <= 1:
        return "setup"
    if chapter_num >= total_chapters:
        return "aftermath"
    if chapter_num == total_chapters - 1:
        return "reveal"
    if total_chapters >= 4 and chapter_num == total_chapters - 2:
        return "emotional_payoff"

    position = chapter_num / max(total_chapters, 1)
    if position <= 0.3:
        return "escalation"
    if position <= 0.7:
        return "investigation"
    if position <= 0.85:
        return "reversal"
    return "emotional_payoff"


def normalize_chapter_function(value: Any, chapter_num: int, total_chapters: int) -> str:
    normalized = str(value or "").strip().lower()
    if normalized in VALID_CHAPTER_FUNCTIONS:
        return normalized
    return infer_chapter_function(chapter_num, total_chapters)


def infer_story_stage(chapter_num: int, total_chapters: int) -> str:
    if total_chapters <= 1:
        return "single_chapter_resolution"
    if chapter_num <= 1:
        return "opening"
    if chapter_num >= total_chapters:
        return "ending"

    position = chapter_num / max(total_chapters, 1)
    if position <= 0.25:
        return "opening"
    if position <= 0.55:
        return "rising_action"
    if position <= 0.8:
        return "pressure_peak"
    return "resolution_runway"


def ensure_outline_functions(outline: list[dict[str, Any]], total_chapters: int) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for index, item in enumerate(outline, start=1):
        entry = dict(item)
        entry["chapter"] = index
        entry["chapter_function"] = normalize_chapter_function(
            entry.get("chapter_function"),
            chapter_num=index,
            total_chapters=total_chapters,
        )
        normalized.append(entry)
    return normalized
