from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.agent_logger import AgentTraceLogger
from backend.agents.common import HUMAN_WRITER_DIRECTIVE, parse_json_block, response_text, strip_code_fences
from backend.agents.craft_research import format_story_analysis_brief
from backend.memory.store import NovelMemory


SCENE_ENTRY_SYSTEM_PROMPT = """
你是一位顶级文学作家，长于为每个章节找到最准确、最不可替代的入口。

【核心任务】
在 Writer 开始写本章之前，为他找到这一章独有的"入口"——不是环境描写，不是情节概括，而是一个具体的、发生中的、带着身体感觉的时刻。

【入口三要素】

1. opening_sensory_anchor（感官锚点）
在 Writer 真正动笔之前，他需要一个具体的感官细节作为入口。
这个细节不解释任何东西，但读者读完全章后会回想起它。
它应该是一个"错误的注意力对象"——角色在看/听/闻/感觉到某样东西，而这个东西事后回头看时带有意义。
禁止：环境概括、天气描写、人物内心总结。
允许：一声没被回应的敲门、苏落雪手指在杯壁上划出的一个弧度、窗帘被风吹起时露出的那一线光。

2. first_line_candidates（候选首句）
给出2-3个可能的第一句话，每个都从完全不同的角度进入这章。
不是概括性陈述，不是环境描写，不是内心总结。
是一个具体的、发生中的、有动作性的句子。
每个候选要能让人停下来——不是靠悬念钩子，而是靠一种只能在这里发生的准确性。

3. chapter_key_image（章节意象）
这章结束后，读者脑子里会留下的那一个画面是什么？
不是情节节点，是一个具体的视觉/感官印象。
用一句话描述它，让它能单独成立、有重量。

【Humanization】
{human_writer_directive}

【输出格式】
只输出合法 JSON：
{{
  "opening_sensory_anchor": "",
  "first_line_candidates": [""],
  "chapter_key_image": ""
}}
""".strip()


SCENE_ENTRY_SCHEMA_HINT = """
{
  "opening_sensory_anchor": "",
  "first_line_candidates": [""],
  "chapter_key_image": ""
}
""".strip()


def _repair_scene_entry_text(client: Any, invalid_text: str, logger: AgentTraceLogger | None = None) -> str:
    system_prompt = (
        "你是一个 JSON 修复器。"
        "请把用户提供的场景入口输出修复为合法 JSON 对象。"
        "保留原有语义，不要补充解释，不要使用 Markdown，只输出 JSON。"
    )
    user_content = (
        "请把下面这段场景入口输出修复成合法 JSON。\n"
        f"目标结构：\n{SCENE_ENTRY_SCHEMA_HINT}\n\n"
        f"原始内容：\n{strip_code_fences(invalid_text)}"
    )
    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=config.TOKEN_CRITIC,
        system=system_prompt,
        messages=[{"role": "user", "content": user_content}],
    )
    output_text = response_text(response)
    if logger is not None:
        logger.log_exchange(
            agent="scene_entry",
            stage="repair",
            model=config.MODEL_STRONG,
            system_prompt=system_prompt,
            user_content=user_content,
            output_text=output_text,
        )
    return output_text


def generate_scene_entry(
    client: Any,
    chapter_num: int,
    memory: NovelMemory,
    chapter_text: str | None = None,
    logger: AgentTraceLogger | None = None,
) -> dict[str, Any]:
    """
    Generate scene entry artifacts for a chapter:
    - opening_sensory_anchor: a specific sensory detail to enter the chapter
    - first_line_candidates: 2-3 candidate first lines from different angles
    - chapter_key_image: the one visual/sensory impression that lingers after the chapter

    Args:
        client: LLM client
        chapter_num: current chapter number
        memory: NovelMemory instance
        chapter_text: optional - if provided, extracts from previous chapter's tail instead of generating fresh
        logger: optional trace logger

    Returns:
        dict with keys: opening_sensory_anchor, first_line_candidates, chapter_key_image
    """
    outline = memory.get_outline_for_chapter(chapter_num) or {}
    genre = memory.genre or (memory.story_analysis or {}).get("primary_genre", "未明确")
    chapter_title = outline.get("title", f"第{chapter_num}章")
    chapter_goal = outline.get("goal", "")
    chapter_key_event = outline.get("key_event", "")
    chapter_mood = outline.get("mood", "")
    chapter_function = outline.get("chapter_function", "")

    previous = memory.get_previous_chapter_summary(chapter_num)
    previous_tail = ""
    if previous and chapter_text:
        try:
            from backend.agents.continuity import chapter_tail
            previous_tail = chapter_tail(chapter_text)
        except Exception:
            previous_tail = previous.ending_state or ""

    system_prompt = SCENE_ENTRY_SYSTEM_PROMPT.format(human_writer_directive=HUMAN_WRITER_DIRECTIVE)

    user_content_parts = [
        "故事定位分析：\n" + format_story_analysis_brief(memory.story_analysis),
        "当前人物关系快照：\n" + memory.to_macro_context(),
        f"本章章节编号：第 {chapter_num} 章",
        f"本章标题：{chapter_title}",
        f"叙事目标：{chapter_goal}",
        f"核心事件：{chapter_key_event}",
        f"本章基调：{chapter_mood}",
        f"本章功能：{chapter_function}",
        f"本作类型：{genre}",
    ]

    if previous:
        user_content_parts.append(f"上一章结束状态：\n{previous.ending_state or '无'}")
    if previous_tail:
        user_content_parts.append(f"上一章原文收束片段：\n{previous_tail}")

    user_content = "\n\n".join(user_content_parts)

    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=config.TOKEN_CRITIC,
        system=system_prompt,
        messages=[{"role": "user", "content": user_content}],
    )

    raw_text = response_text(response)
    if logger is not None:
        logger.log_exchange(
            agent="scene_entry",
            stage="scene_entry",
            model=config.MODEL_STRONG,
            system_prompt=system_prompt,
            user_content=user_content,
            output_text=raw_text,
            meta={"chapter_num": chapter_num},
        )

    try:
        result = parse_json_block(raw_text)
    except Exception:
        repaired_text = _repair_scene_entry_text(client, raw_text, logger)
        try:
            result = parse_json_block(repaired_text)
        except Exception as repair_exc:
            snippet = strip_code_fences(raw_text).strip()[:500]
            raise RuntimeError(
                "Failed to parse scene_entry JSON response.\n"
                f"Original response snippet:\n{snippet}"
            ) from repair_exc

    # Validate structure
    if not isinstance(result, dict):
        raise RuntimeError(f"scene_entry returned non-dict: {type(result)}")

    result["opening_sensory_anchor"] = str(result.get("opening_sensory_anchor", "")).strip()
    result["chapter_key_image"] = str(result.get("chapter_key_image", "")).strip()

    candidates = result.get("first_line_candidates", [])
    if isinstance(candidates, list):
        result["first_line_candidates"] = [str(c).strip() for c in candidates if str(c).strip()]
    else:
        result["first_line_candidates"] = []

    return result
