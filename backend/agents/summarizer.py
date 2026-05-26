from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.agent_logger import AgentTraceLogger
from backend.agents.common import parse_json_block, response_text, strip_code_fences
from backend.agents.llm_tools import (
    ToolCallError,
    call_tool_structured,
    create_message,
    extract_usage,
    make_tool,
    supports_tools,
)
from backend.memory.store import ChapterSummary


SUMMARIZER_SYSTEM_PROMPT = """
你是一位专业的“状态记忆编辑”，负责为长篇小说的每一章生成可供后续章节继续写作的记忆卡。
你的重点不是做流水账式剧情总结，而是提炼“后面继续写时最不能忘的状态”。

【你的核心任务】
除了记录发生了什么，更要记录：
1. 谁现在在怀疑谁、误解谁、回避谁
2. 谁在本章说了谎、隐瞒了什么、伪装了什么
3. 哪些紧张关系、未解问题、立场变化，会直接影响下一章的写法
4. 读者目前知道什么，不知道什么

【写作标准】
- summary：100字以内，压缩本章最重要的推进、转折与章末张力
- key_events：最多 3 条，只保留会影响后续章节的事件
- mood：一个词或短语，供下章承接气氛
- suspicion_threads：最多 4 条，写清“谁对谁产生了什么怀疑/判断”
- active_lies：最多 4 条，写清“谁撒了什么谎、隐瞒了什么、假装了什么”
- opening_state：40-90字，写清本章开场时的人物位置、局势、目标
- ending_state：60-120字，写清本章结尾时的人物站位、地点、伤势、战力/境界、关键物、当前目标和悬挂问题
- scene_transition：若本章发生明确时间/地点跳转，写清跳转方式；若没有，写“无显式跳转”
- continuity_flags：最多 5 条，只写下一章必须承接的硬事实
- hanging_threads：最多 4 条，写清本章结尾仍悬而未决的问题

【重要原则】
- 以“后续 Writer 必须记住什么”为标准，而不是以“本章发生了多少事”为标准
- 关系状态、谎言、误会、立场偏移，优先级高于次要情节
- 不要写空泛评论，不要解释主题，不要做文学赏析
- 若本章没有明确怀疑关系或谎言，可输出空数组

【输出格式】
只输出合法 JSON：
{
  "summary": "",
  "key_events": ["", "", ""],
  "mood": "",
  "suspicion_threads": ["A怀疑B...", "..."],
  "active_lies": ["X谎称...", "..."],
  "opening_state": "",
  "ending_state": "",
  "scene_transition": "",
  "continuity_flags": ["", ""],
  "hanging_threads": ["", ""]
}
""".strip()


SUMMARY_SCHEMA_HINT = """
{
  "summary": "",
  "key_events": ["", "", ""],
  "mood": "",
  "suspicion_threads": ["A怀疑B...", "..."],
  "active_lies": ["X谎称...", "..."],
  "opening_state": "",
  "ending_state": "",
  "scene_transition": "",
  "continuity_flags": ["", ""],
  "hanging_threads": ["", ""]
}
""".strip()


_SUMMARY_TOOL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "≤100 字，压缩本章最重要的推进、转折与章末张力。"},
        "key_events": {
            "type": "array",
            "items": {"type": "string"},
            "description": "最多 3 条，仅保留会影响后续章节的事件。",
        },
        "mood": {"type": "string"},
        "suspicion_threads": {
            "type": "array",
            "items": {"type": "string"},
            "description": "最多 4 条：谁对谁产生了什么怀疑/判断。",
        },
        "active_lies": {
            "type": "array",
            "items": {"type": "string"},
            "description": "最多 4 条：谁撒了什么谎、隐瞒了什么、假装了什么。",
        },
        "opening_state": {"type": "string"},
        "ending_state": {"type": "string"},
        "scene_transition": {"type": "string"},
        "continuity_flags": {
            "type": "array",
            "items": {"type": "string"},
            "description": "最多 5 条：下一章必须承接的硬事实。",
        },
        "hanging_threads": {
            "type": "array",
            "items": {"type": "string"},
            "description": "最多 4 条：本章结尾仍悬而未决的问题。",
        },
    },
    "required": ["summary", "key_events", "mood", "ending_state"],
}


SUMMARY_TOOL = make_tool(
    name="submit_chapter_state",
    description="提交本章的状态记忆卡（用于后续章节继续写作的硬事实摘要）。",
    input_schema=_SUMMARY_TOOL_SCHEMA,
)


def _repair_summary_text(client: Any, invalid_text: str, logger: AgentTraceLogger | None = None) -> str:
    system_prompt = (
        "你是一个 JSON 修复器。"
        "请把用户提供的章节状态记忆修复为合法 JSON 对象。"
        "保留原有语义，不要补充说明，不要使用 Markdown，只输出 JSON。"
    )
    user_content = (
        "请把下面这段章节状态记忆修复成合法 JSON。\n"
        f"目标结构：\n{SUMMARY_SCHEMA_HINT}\n\n"
        f"原始内容：\n{strip_code_fences(invalid_text)}"
    )
    response = create_message(
        client,
        model=config.MODEL_FAST,
        system=system_prompt,
        user=user_content,
        max_tokens=config.TOKEN_SUMMARIZER,
        temperature=config.TEMP_STRUCTURED,
        top_p=config.TOP_P_STRUCTURED,
    )
    output_text = response_text(response)
    if logger is not None:
        logger.log_exchange(
            agent="summarizer",
            stage="summary_repair",
            model=config.MODEL_FAST,
            system_prompt=system_prompt,
            user_content=user_content,
            output_text=output_text,
            usage=extract_usage(response),
        )
    return output_text


def _coerce_list(value: Any, limit: int) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()][:limit]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def summarize_chapter(
    client: Any,
    chapter_text: str,
    chapter_num: int,
    chapter_title: str,
    logger: AgentTraceLogger | None = None,
) -> ChapterSummary:
    user_content = (
        f"请为第 {chapter_num} 章《{chapter_title}》生成状态记忆。\n\n"
        f"章节正文：\n{chapter_text}"
    )

    payload: dict[str, Any] | None = None

    if supports_tools(config.MODEL_FAST):
        try:
            tool_input, response = call_tool_structured(
                client,
                model=config.MODEL_FAST,
                system=SUMMARIZER_SYSTEM_PROMPT,
                user=user_content,
                tool=SUMMARY_TOOL,
                max_tokens=config.TOKEN_SUMMARIZER,
                temperature=config.TEMP_STRUCTURED,
                top_p=config.TOP_P_STRUCTURED,
            )
            payload = tool_input
            if logger is not None:
                logger.log_exchange(
                    agent="summarizer",
                    stage="summary",
                    model=config.MODEL_FAST,
                    system_prompt=SUMMARIZER_SYSTEM_PROMPT,
                    user_content=user_content,
                    output_text=str(tool_input),
                    meta={"chapter_num": chapter_num, "mode": "tools"},
                    usage=extract_usage(response),
                )
        except ToolCallError:
            payload = None

    if payload is None:
        response = create_message(
            client,
            model=config.MODEL_FAST,
            system=SUMMARIZER_SYSTEM_PROMPT,
            user=user_content,
            max_tokens=config.TOKEN_SUMMARIZER,
            temperature=config.TEMP_STRUCTURED,
            top_p=config.TOP_P_STRUCTURED,
        )

        raw_text = response_text(response)
        if logger is not None:
            logger.log_exchange(
                agent="summarizer",
                stage="summary",
                model=config.MODEL_FAST,
                system_prompt=SUMMARIZER_SYSTEM_PROMPT,
                user_content=user_content,
                output_text=raw_text,
                meta={"chapter_num": chapter_num, "mode": "json"},
                usage=extract_usage(response),
            )
        try:
            payload = parse_json_block(raw_text)
        except Exception:
            repaired_text = _repair_summary_text(client, raw_text, logger)
            try:
                payload = parse_json_block(repaired_text)
            except Exception as repair_exc:
                snippet = strip_code_fences(raw_text).strip()[:2000]
                raise RuntimeError(
                    "Failed to parse summarizer JSON response.\n"
                    f"Original response snippet:\n{snippet}"
                ) from repair_exc

    summary = str(payload.get("summary", "")).strip()[:100]
    key_events = _coerce_list(payload.get("key_events", []), 3)
    mood = str(payload.get("mood", "")).strip()
    suspicion_threads = _coerce_list(payload.get("suspicion_threads", []), 4)
    active_lies = _coerce_list(payload.get("active_lies", []), 4)
    opening_state = str(payload.get("opening_state", "")).strip()[:120]
    ending_state = str(payload.get("ending_state", "")).strip()[:220]
    scene_transition = str(payload.get("scene_transition", "")).strip()[:120]
    continuity_flags = _coerce_list(payload.get("continuity_flags", []), 5)
    hanging_threads = _coerce_list(payload.get("hanging_threads", []), 4)

    return ChapterSummary(
        chapter_num=chapter_num,
        title=chapter_title,
        summary=summary,
        key_events=key_events,
        mood=mood,
        suspicion_threads=suspicion_threads,
        active_lies=active_lies,
        opening_state=opening_state,
        ending_state=ending_state,
        scene_transition=scene_transition,
        continuity_flags=continuity_flags,
        hanging_threads=hanging_threads,
    )
