from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse
from urllib.request import Request, urlopen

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

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


CRAFT_RESEARCH_SYSTEM_PROMPT = """
你是一位小说写作研究员。你会根据外部资料，总结某一类小说在创作时最值得遵守的技巧、最常见的失败点，以及这些技巧应当如何落实到规划、写作和审稿。

【输出目标】
只输出合法 JSON：
{
  "summary": "",
  "must_haves": ["", "", ""],
  "pitfalls": ["", "", ""],
  "architect_focus": ["", "", ""],
  "writer_focus": ["", "", ""],
  "critic_focus": ["", "", ""],
  "sources": [
    {"title": "", "url": "", "insight": ""}
  ]
}

【要求】
- 必须把资料中的方法转写成“可执行的写作要求”
- 对推理/悬疑类，重点关注读者契约、线索投放、公平性、误导和谜题兑现
- 对情感/成长类，重点关注情绪承载、关系推进和人物弧线
- 对奇幻/世界观类，重点关注设定投放与场景融合
- 不要空泛地说“要有张力”“要有节奏”，要具体到怎么写、怎么检查
""".strip()


CRAFT_RESEARCH_SCHEMA_HINT = """
{
  "summary": "",
  "must_haves": ["", "", ""],
  "pitfalls": ["", "", ""],
  "architect_focus": ["", "", ""],
  "writer_focus": ["", "", ""],
  "critic_focus": ["", "", ""],
  "sources": [{"title": "", "url": "", "insight": ""}]
}
""".strip()


_CRAFT_RESEARCH_TOOL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "must_haves": {"type": "array", "items": {"type": "string"}},
        "pitfalls": {"type": "array", "items": {"type": "string"}},
        "architect_focus": {"type": "array", "items": {"type": "string"}},
        "writer_focus": {"type": "array", "items": {"type": "string"}},
        "critic_focus": {"type": "array", "items": {"type": "string"}},
        "sources": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "url": {"type": "string"},
                    "insight": {"type": "string"},
                },
            },
        },
    },
    "required": ["summary"],
}


CRAFT_RESEARCH_TOOL = make_tool(
    name="submit_craft_research",
    description="提交针对该类型小说的写作研究总结，全部要求转写为可执行的写作建议。",
    input_schema=_CRAFT_RESEARCH_TOOL_SCHEMA,
)


def _clean_html_text(raw_html: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw_html)
    text = re.sub(r"(?is)<br\s*/?>", "\n", text)
    text = re.sub(r"(?is)</p>", "\n", text)
    text = re.sub(r"(?is)<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _http_get(url: str, timeout: int = 15) -> str:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="ignore")


def search_web(query: str, max_results: int) -> list[dict[str, str]]:
    html_doc = _http_get(f"https://duckduckgo.com/html/?q={quote(query)}")
    matches = re.findall(r'<a rel="nofollow" class="result__a" href="(.*?)">(.*?)</a>', html_doc)
    results: list[dict[str, str]] = []

    for href, title in matches:
        parsed_href = href
        if "uddg=" in href:
            parsed_href = unquote(parse_qs(urlparse(href).query).get("uddg", [""])[0])
        if not parsed_href.startswith("http"):
            continue
        clean_title = re.sub(r"<.*?>", "", title).strip()
        if not clean_title:
            continue
        results.append({"title": clean_title, "url": parsed_href, "query": query})
        if len(results) >= max_results:
            break
    return results


def fetch_page_excerpt(url: str, max_chars: int) -> str:
    html_doc = _http_get(url)
    text = _clean_html_text(html_doc)
    return text[:max_chars]


def _fallback_research(analysis: dict[str, Any]) -> dict[str, Any]:
    genre = analysis.get("primary_genre", "未分类小说")
    form = analysis.get("novel_form", "")
    summary = f"未获取到外部资料，先按{genre}{(' / ' + form) if form else ''}的常规创作契约执行。"
    promises = analysis.get("structural_promises", [])
    craft_focus = analysis.get("craft_focus", [])
    risks = analysis.get("risks", [])
    return {
        "summary": summary,
        "must_haves": promises[:3] or craft_focus[:3],
        "pitfalls": risks[:3],
        "architect_focus": craft_focus[:3],
        "writer_focus": craft_focus[:3],
        "critic_focus": risks[:3],
        "sources": [],
    }


def _repair_research_payload(client: Any, invalid_text: str, logger: AgentTraceLogger | None = None) -> str:
    system_prompt = (
        "你是 JSON 修复器。"
        "请把用户提供的研究总结修复为一个合法 JSON 对象。"
        "保留原有语义，不要添加说明，不要使用 Markdown，只输出 JSON。"
    )
    user_content = (
        "请把下面这段研究总结输出修复成合法 JSON。\n"
        f"目标结构：{CRAFT_RESEARCH_SCHEMA_HINT}\n\n"
        f"原始内容：\n{strip_code_fences(invalid_text)}"
    )
    response = create_message(
        client,
        model=config.MODEL_FAST,
        system=system_prompt,
        user=user_content,
        max_tokens=config.TOKEN_RESEARCH_SYNTHESIS,
        temperature=config.TEMP_STRUCTURED,
        top_p=config.TOP_P_STRUCTURED,
    )
    output_text = response_text(response)
    if logger is not None:
        logger.log_exchange(
            agent="craft_research",
            stage="research_repair",
            model=config.MODEL_FAST,
            system_prompt=system_prompt,
            user_content=user_content,
            output_text=output_text,
            usage=extract_usage(response),
        )
    return output_text


def synthesize_craft_research(
    client: Any,
    analysis: dict[str, Any],
    materials: list[dict[str, str]],
    logger: AgentTraceLogger | None = None,
) -> dict[str, Any]:
    if not materials:
        return _fallback_research(analysis)

    source_blocks = []
    for item in materials:
        source_blocks.append(
            "\n".join(
                [
                    f"标题：{item['title']}",
                    f"链接：{item['url']}",
                    f"查询：{item['query']}",
                    f"摘录：{item['excerpt']}",
                ]
            )
        )

    user_content = (
        "请基于以下故事定位和外部资料，提炼可执行的创作要求。\n\n"
        f"故事定位：{analysis}\n\n"
        "外部资料：\n"
        + "\n\n---\n\n".join(source_blocks)
    )

    payload: dict[str, Any] | None = None

    if supports_tools(config.MODEL_FAST):
        try:
            tool_input, response = call_tool_structured(
                client,
                model=config.MODEL_FAST,
                system=CRAFT_RESEARCH_SYSTEM_PROMPT,
                user=user_content,
                tool=CRAFT_RESEARCH_TOOL,
                max_tokens=config.TOKEN_RESEARCH_SYNTHESIS,
                temperature=config.TEMP_STRUCTURED,
                top_p=config.TOP_P_STRUCTURED,
            )
            payload = tool_input
            if logger is not None:
                logger.log_exchange(
                    agent="craft_research",
                    stage="research_synthesis",
                    model=config.MODEL_FAST,
                    system_prompt=CRAFT_RESEARCH_SYSTEM_PROMPT,
                    user_content=user_content,
                    output_text=str(tool_input),
                    meta={"materials_count": len(materials), "mode": "tools"},
                    usage=extract_usage(response),
                )
        except ToolCallError:
            payload = None

    if payload is None:
        response = create_message(
            client,
            model=config.MODEL_FAST,
            system=CRAFT_RESEARCH_SYSTEM_PROMPT,
            user=user_content,
            max_tokens=config.TOKEN_RESEARCH_SYNTHESIS,
            temperature=config.TEMP_STRUCTURED,
            top_p=config.TOP_P_STRUCTURED,
        )

        raw_text = response_text(response)
        if logger is not None:
            logger.log_exchange(
                agent="craft_research",
                stage="research_synthesis",
                model=config.MODEL_FAST,
                system_prompt=CRAFT_RESEARCH_SYSTEM_PROMPT,
                user_content=user_content,
                output_text=raw_text,
                meta={"materials_count": len(materials), "mode": "json"},
                usage=extract_usage(response),
            )
        try:
            payload = parse_json_block(raw_text)
        except Exception:
            repaired = _repair_research_payload(client, raw_text, logger)
            payload = parse_json_block(repaired)

    payload["must_haves"] = [str(item).strip() for item in payload.get("must_haves", []) if str(item).strip()][:5]
    payload["pitfalls"] = [str(item).strip() for item in payload.get("pitfalls", []) if str(item).strip()][:5]
    payload["architect_focus"] = [
        str(item).strip() for item in payload.get("architect_focus", []) if str(item).strip()
    ][:5]
    payload["writer_focus"] = [str(item).strip() for item in payload.get("writer_focus", []) if str(item).strip()][:5]
    payload["critic_focus"] = [str(item).strip() for item in payload.get("critic_focus", []) if str(item).strip()][:5]
    payload["sources"] = [
        {
            "title": str(item.get("title", "")).strip(),
            "url": str(item.get("url", "")).strip(),
            "insight": str(item.get("insight", "")).strip(),
        }
        for item in payload.get("sources", [])
        if str(item.get("title", "")).strip() and str(item.get("url", "")).strip()
    ][:6]
    return payload


def render_research_notes(analysis: dict[str, Any], research: dict[str, Any]) -> str:
    lines = [
        "Novel Agent Craft Research",
        "",
        f"Primary genre: {analysis.get('primary_genre', '')}",
        f"Subgenres: {', '.join(analysis.get('subgenres', []))}",
        f"Form: {analysis.get('novel_form', '')}",
        f"Narrative mode: {analysis.get('narrative_mode', '')}",
        f"Reader contract: {analysis.get('reader_contract', '')}",
        f"Information rhythm: {analysis.get('information_rhythm', '')}",
        "",
        "Structural promises:",
    ]
    lines.extend(f"- {item}" for item in analysis.get("structural_promises", []))
    lines.extend(["", "Craft focus:"])
    lines.extend(f"- {item}" for item in analysis.get("craft_focus", []))
    lines.extend(["", "Risks:"])
    lines.extend(f"- {item}" for item in analysis.get("risks", []))
    lines.extend(["", "Research summary:", research.get("summary", ""), "", "Must haves:"])
    lines.extend(f"- {item}" for item in research.get("must_haves", []))
    lines.extend(["", "Pitfalls:"])
    lines.extend(f"- {item}" for item in research.get("pitfalls", []))
    lines.extend(["", "Architect focus:"])
    lines.extend(f"- {item}" for item in research.get("architect_focus", []))
    lines.extend(["", "Writer focus:"])
    lines.extend(f"- {item}" for item in research.get("writer_focus", []))
    lines.extend(["", "Critic focus:"])
    lines.extend(f"- {item}" for item in research.get("critic_focus", []))
    lines.extend(["", "Sources:"])

    for source in research.get("sources", []):
        lines.append(f"- {source.get('title', '')}")
        lines.append(f"  URL: {source.get('url', '')}")
        if source.get("insight"):
            lines.append(f"  Insight: {source.get('insight', '')}")

    return "\n".join(lines).strip() + "\n"


def research_story_craft(
    client: Any,
    analysis: dict[str, Any],
    use_web: bool = True,
    logger: AgentTraceLogger | None = None,
) -> tuple[dict[str, Any], str]:
    materials: list[dict[str, str]] = []

    if use_web:
        for query in analysis.get("search_queries", [])[: config.RESEARCH_MAX_QUERIES]:
            try:
                results = search_web(query, config.RESEARCH_RESULTS_PER_QUERY)
            except Exception:
                continue

            for result in results:
                try:
                    excerpt = fetch_page_excerpt(result["url"], config.RESEARCH_MAX_EXCERPT_CHARS)
                except Exception:
                    continue
                if not excerpt:
                    continue
                materials.append({**result, "excerpt": excerpt})

    try:
        research = synthesize_craft_research(client, analysis, materials, logger)
    except Exception:
        research = _fallback_research(analysis)
    notes = render_research_notes(analysis, research)
    return research, notes


def format_story_analysis_brief(analysis: dict[str, Any] | None) -> str:
    if not analysis:
        return "暂无故事定位分析。"
    lines = [
        f"- 主类型：{analysis.get('primary_genre', '')}",
        f"- 次类型：{'、'.join(analysis.get('subgenres', [])) or '暂无'}",
        f"- 形式：{analysis.get('novel_form', '')}",
        f"- 叙事方式：{analysis.get('narrative_mode', '')}",
        f"- 读者契约：{analysis.get('reader_contract', '')}",
        f"- 信息节奏：{analysis.get('information_rhythm', '')}",
    ]
    if analysis.get("structural_promises"):
        lines.append("- 结构承诺：")
        lines.extend(f"  * {item}" for item in analysis.get("structural_promises", []))
    return "\n".join(lines)


def format_craft_research_brief(research: dict[str, Any] | None) -> str:
    if not research:
        return "暂无外部写作研究。"
    lines = [f"- 总结：{research.get('summary', '')}"]
    if research.get("must_haves"):
        lines.append("- 必须做到：")
        lines.extend(f"  * {item}" for item in research.get("must_haves", []))
    if research.get("pitfalls"):
        lines.append("- 重点避坑：")
        lines.extend(f"  * {item}" for item in research.get("pitfalls", []))
    if research.get("critic_focus"):
        lines.append("- 审稿重点：")
        lines.extend(f"  * {item}" for item in research.get("critic_focus", []))
    return "\n".join(lines)
