from __future__ import annotations

from typing import Any

from backend import config
from backend.memory.store import NovelMemory


def should_use_vector_context(memory: NovelMemory, planned_total_chapters: int) -> bool:
    total = max(planned_total_chapters, len(memory.outline), len(memory.chapters))
    return total >= config.VECTOR_CONTEXT_THRESHOLD


def build_retrieval_query(memory: NovelMemory, chapter_num: int) -> str:
    outline = memory.get_outline_for_chapter(chapter_num) or {}
    previous = memory.get_previous_chapter_summary(chapter_num)

    parts = [
        f"章节标题：{outline.get('title', f'第{chapter_num}章')}",
        f"叙事目标：{outline.get('goal', '')}",
        f"核心事件：{outline.get('key_event', '')}",
        f"本章基调：{outline.get('mood', '')}",
    ]

    if previous:
        if previous.ending_state:
            parts.append("上一章结束状态：" + previous.ending_state)
        if previous.continuity_flags:
            parts.append("必须承接：" + "；".join(previous.continuity_flags))
        if previous.hanging_threads:
            parts.append("悬挂问题：" + "；".join(previous.hanging_threads))

    pending = memory.get_pending_foreshadows(chapter_num)
    if pending:
        parts.append("待回收伏笔：" + "；".join(item.content for item in pending[:3]))

    return "\n".join(part for part in parts if part.strip())


def chapter_tail(text: str, max_chars: int = 900) -> str:
    cleaned = text.strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[-max_chars:]


def build_continuity_brief(
    memory: NovelMemory,
    chapter_num: int,
    previous_chapter_tail: str = "",
    relevant_contexts: list[str] | None = None,
) -> dict[str, list[str]]:
    """构建本章连续性 brief。

    注意：``relevant_contexts`` 参数仅作签名兼容保留，**不再注入到 brief 中**。
    历史回调由调用方（main.py）以 ``relevant_context_text`` 直接拼入 writer user prompt，
    避免与 brief 中重复，造成同一批历史正文在 prompt 内出现两次、稀释模型注意力。
    """
    previous = memory.get_previous_chapter_summary(chapter_num)
    _ = relevant_contexts  # 保留参数以兼容老调用方，故意丢弃

    must_carry_forward: list[str] = []
    required_bridge: list[str] = []
    relevant_past_callbacks: list[str] = []  # 始终为空：历史回调由调用方直接注入 user prompt
    opening_guardrails: list[str] = []

    if previous:
        if previous.ending_state:
            must_carry_forward.append(f"上一章结束状态：{previous.ending_state}")
        must_carry_forward.extend(previous.continuity_flags[:4])
        if previous.hanging_threads:
            must_carry_forward.extend(
                [f"未解决问题：{item}" for item in previous.hanging_threads[:3]]
            )

        if previous.scene_transition:
            required_bridge.append(f"上一章转场记录：{previous.scene_transition}")

        required_bridge.append("若本章紧接上一章，前1-3段必须直接回应上一章最后的动作、发现或局势变化。")
        required_bridge.append("若本章存在时间或地点跳转，前1-3段必须明确写出桥接信息，不能无说明地切换场景。")

        opening_guardrails.extend(
            [
                "上一章的重大状态变化必须在本章开头被延续、兑现或解释。",
                "不要丢失上一章结尾的人物站位、关系张力、伤势、战力变化或关键物持有情况。",
            ]
        )

        unresolved = memory.unresolved_warnings.get(previous.chapter_num, [])
        for issue in unresolved:
            description = str(issue.get("description", "")).strip()
            suggestion = str(issue.get("suggestion", "")).strip()
            if description:
                must_carry_forward.append(f"Previous chapter unresolved major issue: {description}")
            if suggestion:
                opening_guardrails.append(f"Resolve carried issue with care: {suggestion}")

    if previous_chapter_tail:
        opening_guardrails.append("不要无视上一章收尾原文中的最后一个动作、对白或悬念。")

    return {
        "must_carry_forward": must_carry_forward,
        "required_bridge": required_bridge,
        "relevant_past_callbacks": relevant_past_callbacks,
        "opening_guardrails": opening_guardrails,
    }


def format_continuity_brief(brief: dict[str, list[str]]) -> str:
    sections: list[str] = []
    labels = {
        "must_carry_forward": "必须承接",
        "required_bridge": "桥接要求",
        "relevant_past_callbacks": "历史回调",
        "opening_guardrails": "开场护栏",
    }
    for key, label in labels.items():
        items = [item for item in brief.get(key, []) if item]
        if items:
            sections.append(label + "：\n" + "\n".join(f"- {item}" for item in items))
    return "\n\n".join(sections) if sections else "本章无额外连续性约束。"
