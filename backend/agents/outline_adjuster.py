from __future__ import annotations

import json
from typing import Any

from backend import config
from backend.agents.agent_logger import AgentTraceLogger
from backend.agents.common import parse_json_block, response_text, strip_code_fences
from backend.agents.story_structure import normalize_chapter_function
from backend.memory.store import NovelMemory


OUTLINE_ADJUSTER_SYSTEM_PROMPT = """
你是一位长篇小说结构编辑。你的任务不是重写整本大纲，而是在某一章实际写作效果优于原定提纲时，温和地微调后续章节规划。

【工作原则】
- 只改当前章节之后的 outline。
- 优先顺着已经写出来的戏剧效果、人物关系变化和情绪走势微调。
- 保留全书主题、长线伏笔、章节功能分布与总体节奏，不要把整本书推翻重来。
- 除非确有必要，不要大幅改动章节标题；重点更新 goal、key_event、mood、emotional_goal、elasticity_note。
- 如果原 outline 已经和 adjustment note 一致，可以基本保持不动。

【输出要求】
只输出合法 JSON：
{
  "updated_outline": [
    {
      "chapter": 2,
      "title": "",
      "goal": "",
      "key_event": "",
      "mood": "",
      "pov": "",
      "chapter_function": "setup | escalation | investigation | reversal | emotional_payoff | reveal | aftermath",
      "emotional_goal": "",
      "elasticity_note": ""
    }
  ]
}
""".strip()


OUTLINE_ADJUSTER_SCHEMA_HINT = """
{
  "updated_outline": [
    {
      "chapter": 2,
      "title": "",
      "goal": "",
      "key_event": "",
      "mood": "",
      "pov": "",
      "chapter_function": "setup",
      "emotional_goal": "",
      "elasticity_note": ""
    }
  ]
}
""".strip()


def _repair_outline_adjustment_text(
    client: Any,
    invalid_text: str,
    logger: AgentTraceLogger | None = None,
) -> str:
    system_prompt = (
        "你是 JSON 修复器。"
        "请把用户提供的大纲调整结果修复为合法 JSON。"
        "保留原始语义，不要添加解释，不要使用 Markdown。"
    )
    user_content = (
        "请把下面这段大纲调整结果修复成合法 JSON。\n"
        f"目标结构：\n{OUTLINE_ADJUSTER_SCHEMA_HINT}\n\n"
        f"原始内容：\n{strip_code_fences(invalid_text)}"
    )
    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=config.TOKEN_ARCHITECT,
        system=system_prompt,
        messages=[
            {
                "role": "user",
                "content": user_content,
            }
        ],
    )
    output_text = response_text(response)
    if logger is not None:
        logger.log_exchange(
            agent="outline_adjuster",
            stage="outline_adjustment_repair",
            model=config.MODEL_STRONG,
            system_prompt=system_prompt,
            user_content=user_content,
            output_text=output_text,
        )
    return output_text


def adjust_future_outline(
    client: Any,
    memory: NovelMemory,
    current_chapter: int,
    adjustment_note: str,
    chapter_text: str,
    chapter_summary: str,
    logger: AgentTraceLogger | None = None,
) -> list[dict[str, Any]]:
    future_outline = [dict(item) for item in memory.outline if int(item.get("chapter", 0)) > current_chapter]
    if not future_outline or not adjustment_note.strip():
        return []

    user_content = "\n\n".join(
        [
            f"当前章节：第{current_chapter}章",
            "Critic 给出的后续大纲调整建议：\n" + adjustment_note.strip(),
            "本章实际正文：\n" + chapter_text,
            "本章摘要：\n" + chapter_summary,
            "当前后续大纲：\n" + json.dumps(future_outline, ensure_ascii=False, indent=2),
            "请只输出更新后的 future outline，不要改动当前章以前的内容。",
        ]
    )
    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=config.TOKEN_ARCHITECT,
        system=OUTLINE_ADJUSTER_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": user_content,
            }
        ],
    )

    raw_text = response_text(response)
    if logger is not None:
        logger.log_exchange(
            agent="outline_adjuster",
            stage="outline_adjustment",
            model=config.MODEL_STRONG,
            system_prompt=OUTLINE_ADJUSTER_SYSTEM_PROMPT,
            user_content=user_content,
            output_text=raw_text,
            meta={"current_chapter": current_chapter, "future_count": len(future_outline)},
        )
    try:
        payload = parse_json_block(raw_text)
    except Exception:
        repaired = _repair_outline_adjustment_text(client, raw_text, logger)
        payload = parse_json_block(repaired)

    updated_outline = list(payload.get("updated_outline", []))
    if not updated_outline:
        return []

    normalized: list[dict[str, Any]] = []
    total_chapters = len(memory.outline)
    for item in updated_outline:
        chapter = int(item.get("chapter", 0))
        if chapter <= current_chapter:
            continue
        entry = dict(item)
        entry["chapter"] = chapter
        entry["chapter_function"] = normalize_chapter_function(
            entry.get("chapter_function"),
            chapter_num=chapter,
            total_chapters=total_chapters,
        )
        normalized.append(entry)

    future_by_chapter = {int(item["chapter"]): item for item in normalized}

    merged: list[dict[str, Any]] = []
    for original in future_outline:
        chapter = int(original.get("chapter", 0))
        updated = future_by_chapter.get(chapter)
        if not updated:
            merged.append(original)
            continue
        merged_item = dict(original)
        for key in (
            "title",
            "goal",
            "key_event",
            "mood",
            "pov",
            "chapter_function",
            "emotional_goal",
            "elasticity_note",
        ):
            if key in updated and str(updated.get(key, "")).strip():
                merged_item[key] = updated[key]
        merged.append(merged_item)
    return merged
