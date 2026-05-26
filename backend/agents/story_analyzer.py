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


STORY_ANALYZER_SYSTEM_PROMPT = """
你是一位小说项目分析师，负责在正式规划蓝图前识别这部作品真正要写成什么形式。

【你的任务】
根据用户提供的故事设定、章节数和风格锚点，判断：
1. 这部小说的主类型、次类型与更准确的“形式”
2. 它向读者承诺了什么阅读体验与叙事契约
3. 它最容易出现的结构风险与风格风险
4. 应该重点研究哪些写作技巧与常见失误

【分析原则】
- 原则层面保持普适：不要替读者完成最后一步理解、不要用解释取代场景、不要只靠句式制造“文学感”
- 执行层面必须类型化：推理、情感、成长、奇幻、惊悚、文学小说的重点完全不同
- 如果故事向读者承诺了某种谜题、情感兑现或世界观奇观，后文就必须兑现，而不是中途转移重点

【输出要求】
只输出合法 JSON，不含任何额外说明：
{
  "primary_genre": "",
  "subgenres": ["", ""],
  "novel_form": "",
  "narrative_mode": "",
  "reader_contract": "",
  "information_rhythm": "",
  "structural_promises": ["", "", ""],
  "craft_focus": ["", "", ""],
  "risks": ["", "", ""],
  "search_queries": ["", "", ""]
}
""".strip()


STORY_ANALYSIS_SCHEMA_HINT = """
{
  "primary_genre": "",
  "subgenres": ["", ""],
  "novel_form": "",
  "narrative_mode": "",
  "reader_contract": "",
  "information_rhythm": "",
  "structural_promises": ["", "", ""],
  "craft_focus": ["", "", ""],
  "risks": ["", "", ""],
  "search_queries": ["", "", ""]
}
""".strip()


_STORY_ANALYSIS_TOOL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "primary_genre": {"type": "string"},
        "subgenres": {"type": "array", "items": {"type": "string"}},
        "novel_form": {"type": "string"},
        "narrative_mode": {"type": "string"},
        "reader_contract": {"type": "string"},
        "information_rhythm": {"type": "string"},
        "structural_promises": {"type": "array", "items": {"type": "string"}},
        "craft_focus": {"type": "array", "items": {"type": "string"}},
        "risks": {"type": "array", "items": {"type": "string"}},
        "search_queries": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["primary_genre", "reader_contract"],
}


STORY_ANALYSIS_TOOL = make_tool(
    name="submit_story_analysis",
    description="提交对该小说的类型/形式/读者契约/结构承诺/风险/搜索查询的结构化分析。",
    input_schema=_STORY_ANALYSIS_TOOL_SCHEMA,
)


def _repair_story_analysis(client: Any, invalid_text: str, logger: AgentTraceLogger | None = None) -> str:
    system_prompt = (
        "你是 JSON 修复器。"
        "请把用户提供的故事分析结果修复为一个合法 JSON 对象。"
        "保留原有语义，不要添加说明，不要使用 Markdown，只输出 JSON。"
    )
    user_content = (
        "请把下面这段故事分析输出修复成合法 JSON。\n"
        f"目标结构：{STORY_ANALYSIS_SCHEMA_HINT}\n\n"
        f"原始内容：\n{strip_code_fences(invalid_text)}"
    )
    response = create_message(
        client,
        model=config.MODEL_FAST,
        system=system_prompt,
        user=user_content,
        max_tokens=config.TOKEN_ANALYZER,
        temperature=config.TEMP_STRUCTURED,
        top_p=config.TOP_P_STRUCTURED,
    )
    output_text = response_text(response)
    if logger is not None:
        logger.log_exchange(
            agent="story_analyzer",
            stage="analysis_repair",
            model=config.MODEL_FAST,
            system_prompt=system_prompt,
            user_content=user_content,
            output_text=output_text,
            usage=extract_usage(response),
        )
    return output_text


def analyze_story(
    client: Any,
    premise: str,
    num_chapters: int,
    style_hint: str,
    logger: AgentTraceLogger | None = None,
) -> dict[str, Any]:
    user_content = (
        f"故事设定：{premise}\n"
        f"章节数：{num_chapters}\n"
        f"风格锚点：{style_hint or '未提供'}\n"
        "请先判断它真正属于什么形式的小说，再给出后续写作需要研究的技巧方向。"
    )

    payload: dict[str, Any] | None = None

    if supports_tools(config.MODEL_FAST):
        try:
            tool_input, response = call_tool_structured(
                client,
                model=config.MODEL_FAST,
                system=STORY_ANALYZER_SYSTEM_PROMPT,
                user=user_content,
                tool=STORY_ANALYSIS_TOOL,
                max_tokens=config.TOKEN_ANALYZER,
                temperature=config.TEMP_STRUCTURED,
                top_p=config.TOP_P_STRUCTURED,
            )
            payload = tool_input
            if logger is not None:
                logger.log_exchange(
                    agent="story_analyzer",
                    stage="analysis",
                    model=config.MODEL_FAST,
                    system_prompt=STORY_ANALYZER_SYSTEM_PROMPT,
                    user_content=user_content,
                    output_text=str(tool_input),
                    meta={"num_chapters": num_chapters, "mode": "tools"},
                    usage=extract_usage(response),
                )
        except ToolCallError:
            payload = None

    if payload is None:
        response = create_message(
            client,
            model=config.MODEL_FAST,
            system=STORY_ANALYZER_SYSTEM_PROMPT,
            user=user_content,
            max_tokens=config.TOKEN_ANALYZER,
            temperature=config.TEMP_STRUCTURED,
            top_p=config.TOP_P_STRUCTURED,
        )

        raw_text = response_text(response)
        if logger is not None:
            logger.log_exchange(
                agent="story_analyzer",
                stage="analysis",
                model=config.MODEL_FAST,
                system_prompt=STORY_ANALYZER_SYSTEM_PROMPT,
                user_content=user_content,
                output_text=raw_text,
                meta={"num_chapters": num_chapters, "mode": "json"},
                usage=extract_usage(response),
            )
        try:
            payload = parse_json_block(raw_text)
        except Exception:
            repaired = _repair_story_analysis(client, raw_text, logger)
            payload = parse_json_block(repaired)

    payload["subgenres"] = [str(item).strip() for item in payload.get("subgenres", []) if str(item).strip()][:3]
    payload["structural_promises"] = [
        str(item).strip() for item in payload.get("structural_promises", []) if str(item).strip()
    ][:4]
    payload["craft_focus"] = [str(item).strip() for item in payload.get("craft_focus", []) if str(item).strip()][:5]
    payload["risks"] = [str(item).strip() for item in payload.get("risks", []) if str(item).strip()][:5]
    payload["search_queries"] = [
        str(item).strip() for item in payload.get("search_queries", []) if str(item).strip()
    ][: config.RESEARCH_MAX_QUERIES]
    return payload
