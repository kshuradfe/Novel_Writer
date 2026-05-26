from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.agent_logger import AgentTraceLogger
from backend.agents.common import HUMAN_WRITER_DIRECTIVE, parse_json_block, response_text, strip_code_fences
from backend.agents.craft_research import format_craft_research_brief, format_story_analysis_brief
from backend.agents.llm_tools import (
    ToolCallError,
    call_tool_structured,
    create_message,
    extract_usage,
    make_tool,
    supports_tools,
)
from backend.agents.story_structure import ensure_outline_functions
from backend.memory.store import NovelMemory


# ---------------------------------------------------------------------------
# Tool schema (Anthropic Tools 强结构化输出)
# ---------------------------------------------------------------------------

_BLUEPRINT_TOOL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "theme": {"type": "string"},
        "genre": {"type": "string"},
        "narrator_persona": {
            "type": "object",
            "description": "本书叙述者的稳定人格画像；写在这里的口吻、节奏、避讳词将被 writer 在每一章自动注入。让叙述声音具体到一个'有脾气的人'，而不是一个抽象的高质量文本生成器。",
            "properties": {
                "voice": {
                    "type": "string",
                    "description": "60-120 字的叙述口吻自画像，建议第一人称：'我习惯怎样进入场景、对什么敏感、对什么冷漠、用什么语速说话'。"
                },
                "tics": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "3-6 条习惯性句式或词汇癖好。例如：'喜欢用单字短句作段落''不爱用感叹号''句末偶尔会冒出口语化自言自语'。"
                },
                "pace": {
                    "type": "string",
                    "description": "节奏偏好：例如'慢热、重感官、不爱推动''场景之间常用一拍空白过渡'。"
                },
                "avoid": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "3-6 条主动回避的写法：例如'不写总结性心理句''不爱用比喻堆叠''不写匀速对仗的排比'。"
                },
                "perspective_bias": {
                    "type": "string",
                    "description": "视角倾向：例如'贴近视点角色但保留克制旁观距离''不进入次要角色内心''允许自由间接体短暂滑入'。"
                },
            },
        },
        "outline": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "chapter": {"type": "integer"},
                    "title": {"type": "string"},
                    "goal": {"type": "string"},
                    "key_event": {"type": "string"},
                    "mood": {"type": "string"},
                    "chapter_function": {
                        "type": "string",
                        "enum": [
                            "setup",
                            "escalation",
                            "investigation",
                            "reversal",
                            "emotional_payoff",
                            "reveal",
                            "aftermath",
                        ],
                    },
                    "emotional_goal": {"type": "string"},
                    "elasticity_note": {"type": "string"},
                    "pov": {"type": "string"},
                },
                "required": ["chapter", "title", "goal", "chapter_function"],
            },
        },
        "foreshadows": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "content": {"type": "string"},
                    "planted_chapter": {"type": "integer"},
                    "resolve_chapter": {"type": "integer"},
                    "how_to_plant": {"type": "string"},
                    "how_to_resolve": {"type": "string"},
                },
                "required": ["id", "content"],
            },
        },
        "characters": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "traits": {"type": "array", "items": {"type": "string"}},
                    "background": {"type": "string"},
                    "arc": {"type": "string"},
                    "current_state": {"type": "string"},
                    "relations": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "target": {"type": "string"},
                                "surface": {"type": "string"},
                                "underlying": {"type": "string"},
                                "last_interaction": {"type": "string"},
                                "trust_level": {"type": "string"},
                            },
                        },
                    },
                    "knowledge": {
                        "type": "object",
                        "properties": {
                            "critical_secrets": {"type": "array", "items": {"type": "string"}},
                            "suspects": {"type": "array", "items": {"type": "string"}},
                            "wrong_beliefs": {"type": "array", "items": {"type": "string"}},
                        },
                    },
                    "agenda": {
                        "type": "object",
                        "properties": {
                            "immediate": {"type": "string"},
                            "deferred": {"type": "string"},
                            "concealed": {"type": "string"},
                        },
                    },
                    "inner_voice": {"type": "string"},
                    "physical_and_buffs": {"type": "string"},
                },
                "required": ["name"],
            },
        },
    },
    "required": ["title", "outline", "characters"],
}


BLUEPRINT_TOOL = make_tool(
    name="submit_blueprint",
    description="提交小说蓝图：标题、主题、类型、章节大纲、伏笔、人物。outline 必须按 chapter 升序，characters 必须非空。",
    input_schema=_BLUEPRINT_TOOL_SCHEMA,
)


ARCHITECT_SYSTEM_PROMPT = """
你是一位资深文学策划编辑，专精于长篇悬疑、推理与文学小说的结构设计。你的任务不是把故事写成死板的路线图，而是给出一份能支撑长篇连载、同时给 Writer 留出真正创作空间的弹性蓝图。

【底层作家心智】
{human_writer_directive}

【结构设计原则】
- 章节节点优先描述“核心冲突点 / 情绪目标 / 类型承诺”，不要规定角色必须通过哪些固定步骤到达。
- 允许节点是弹性的，重点是这一章要在整体结构里起什么作用，而不是角色必须按你设计的动作清单推进。
- 大纲必须给 Writer 留白，让角色在具体场景中有涌现空间。

【核心目标】
1. 伏笔必须自然埋设、后期兑现。
2. 人物弧线必须是内在变化，不只是情节被动推动。
3. 章节目标必须清晰，且和全书主题、类型承诺一致。
4. 每章都要承担明确的章节功能，避免中段大量“局部成立但整体漂移”的章节。
5. 在长线规划中主动设计 1-2 个反高潮节点：结果没有如预期爆炸，而是更冷、更空、更难受，从而增加真实感。

【章节功能要求】
每个章节都必须标注一个 `chapter_function`，可选值仅限：
- `setup`
- `escalation`
- `investigation`
- `reversal`
- `emotional_payoff`
- `reveal`
- `aftermath`

【人物建模要求】
- 每个主要人物除了基础设定外，还要有可跨章追踪的“永久记忆骨架”。
- 你输出的人物结构必须包含：
  - `relations`：有向关系列表。A眼中的B与B眼中的A分开写。初始可以为空，但如果故事设定一开始就存在强关系（旧识、仇恨、隐瞒、血缘、上下级），应直接写入。
  - `knowledge.critical_secrets`：只写核心秘密、致命把柄或推动剧情的关键线索；不要写琐事。
  - `knowledge.suspects`：故事开场时人物已经明确怀疑的对象。
  - `knowledge.wrong_beliefs`：故事开场时人物抱持但实际错误的认知。
  - `agenda.immediate`：当前章内最想做的事。
  - `agenda.deferred`：已经决定但尚未执行、需要跨章追踪的计划。
  - `agenda.concealed`：人物正在掩盖或表演的东西。
  - `inner_voice`：这个人物此刻脑子里最具体、最私密、最没有解决的问题。
  - `physical_and_buffs`：会影响行动的肉身状态、伤势、异常状态或增益/减益；没有就写空字符串。
- 每个出场人物在每个重要场景里至少有一个只属于他的细节，让读者记住他是谁。
- 功能性角色也要有一处反常或特异之处，哪怕最终与主线无关，也能增加叙事空气感。

【补充原则】
- 如果故事向读者承诺了谜题、情绪兑现、世界奇观或道德审判，后文必须真正兑现。

【字段说明】
- `goal`：本章真正要达成的冲突推进，不要写成流水账。
- `emotional_goal`：本章读者和人物最终应抵达的情绪位置。
- `elasticity_note`：Writer 在这一章里可以偏离什么、保留什么，帮助大纲保持弹性。

【叙述者人格 narrator_persona（关键，新增字段）】
- 在动笔之前，先想清楚"这本书的叙述者是一个怎样的人"。
- 不要写成抽象的"擅长 X 的作家"，而是写出他的脾气、敏感点、说话速度、避讳。
- 这份 persona 会被 Writer 在每一章自动加载，是整本书声音稳定且有个性的关键。
- 必须填充以下字段（允许为空数组，但不要交白卷）：
  * `voice`：60-120 字第一人称自画像。
  * `tics`：3-6 条习惯性句式 / 词汇癖好。
  * `pace`：节奏偏好。
  * `avoid`：3-6 条主动回避的写法。
  * `perspective_bias`：视角倾向。

【输出要求】
只输出一个合法 JSON 对象，不含 Markdown、注释或额外说明。
""".strip()


BLUEPRINT_SCHEMA_HINT = (
    '{"title":"","theme":"","genre":"",'
    '"narrator_persona":{"voice":"","tics":[""],"pace":"","avoid":[""],"perspective_bias":""},'
    '"outline":[{"chapter":1,"title":"","goal":"","key_event":"","mood":"","chapter_function":"setup","emotional_goal":"","elasticity_note":"","pov":""}],'
    '"foreshadows":[{"id":"F001","content":"","planted_chapter":1,"resolve_chapter":2,"how_to_plant":"","how_to_resolve":""}],'
    '"characters":[{"name":"","traits":[""],"background":"","arc":"","current_state":"","relations":[{"target":"","surface":"","underlying":"","last_interaction":"","trust_level":""}],"knowledge":{"critical_secrets":[""],"suspects":[""],"wrong_beliefs":[""]},"agenda":{"immediate":"","deferred":"","concealed":""},"inner_voice":"","physical_and_buffs":""}]}'
)


def _default_character_payload(item: dict[str, Any]) -> dict[str, Any]:
    relations: list[dict[str, str]] = []
    for rel in item.get("relations", []):
        if not isinstance(rel, dict):
            continue
        relations.append(
            {
                "target": str(rel.get("target", "")),
                "surface": str(rel.get("surface", "")),
                "underlying": str(rel.get("underlying", "")),
                "last_interaction": str(rel.get("last_interaction", "")),
                "trust_level": str(rel.get("trust_level", "")),
            }
        )

    raw_knowledge = item.get("knowledge", {}) if isinstance(item.get("knowledge", {}), dict) else {}
    raw_agenda = item.get("agenda", {}) if isinstance(item.get("agenda", {}), dict) else {}

    def _string_list(value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        return [str(entry).strip() for entry in value if str(entry).strip()]

    return {
        "name": str(item.get("name", "")),
        "traits": _string_list(item.get("traits", [])),
        "background": str(item.get("background", "")),
        "arc": str(item.get("arc", "")),
        "current_state": str(item.get("current_state", "")),
        "relations": relations,
        "knowledge": {
            "critical_secrets": _string_list(raw_knowledge.get("critical_secrets", [])),
            "suspects": _string_list(raw_knowledge.get("suspects", [])),
            "wrong_beliefs": _string_list(raw_knowledge.get("wrong_beliefs", [])),
        },
        "agenda": {
            "immediate": str(raw_agenda.get("immediate", "")),
            "deferred": str(raw_agenda.get("deferred", "")),
            "concealed": str(raw_agenda.get("concealed", "")),
        },
        "inner_voice": str(item.get("inner_voice", "")),
        "physical_and_buffs": str(item.get("physical_and_buffs", "")),
    }
def _has_meaningful_characters(characters: list[dict[str, Any]]) -> bool:
    return any(str(item.get("name", "")).strip() for item in characters if isinstance(item, dict))


def _is_blueprint_complete(blueprint: dict[str, Any]) -> bool:
    return bool(blueprint.get("outline")) and _has_meaningful_characters(blueprint.get("characters", []))


def _parse_blueprint_response(text: str, client: Any, logger: AgentTraceLogger | None = None) -> dict[str, Any]:
    try:
        return parse_json_block(text)
    except Exception:
        repaired_output = _repair_blueprint_text(client, text, logger)
        return parse_json_block(repaired_output)


def _build_architect_prompts(
    premise: str,
    num_chapters: int,
    story_analysis: dict[str, Any] | None,
    craft_research: dict[str, Any] | None,
) -> tuple[str, str]:
    system_prompt = ARCHITECT_SYSTEM_PROMPT.format(human_writer_directive=HUMAN_WRITER_DIRECTIVE)
    user_content = "\n\n".join(
        [
            f"故事设定：{premise}",
            f"章节数：{num_chapters}",
            "故事定位分析：\n" + format_story_analysis_brief(story_analysis),
            "外部写作研究：\n" + format_craft_research_brief(craft_research),
            "重要约束：characters 字段不能为空，且必须至少包含支撑主要冲突的核心人物；如果人物为空，这份蓝图就是无效输出。",
            f"请严格输出符合以下结构的 JSON：{BLUEPRINT_SCHEMA_HINT}",
        ]
    )
    return system_prompt, user_content


def _request_blueprint_text(
    client: Any,
    premise: str,
    num_chapters: int,
    story_analysis: dict[str, Any] | None,
    craft_research: dict[str, Any] | None,
    logger: AgentTraceLogger | None = None,
) -> str:
    system_prompt, user_content = _build_architect_prompts(
        premise, num_chapters, story_analysis, craft_research
    )
    response = create_message(
        client,
        model=config.MODEL_STRONG,
        system=system_prompt,
        user=user_content,
        max_tokens=config.TOKEN_ARCHITECT,
        temperature=config.TEMP_ARCHITECT,
        top_p=config.TOP_P_ARCHITECT,
    )
    output_text = response_text(response)
    if logger is not None:
        logger.log_exchange(
            agent="architect",
            stage="blueprint_request",
            model=config.MODEL_STRONG,
            system_prompt=system_prompt,
            user_content=user_content,
            output_text=output_text,
            meta={"num_chapters": num_chapters, "mode": "json"},
            usage=extract_usage(response),
        )
    return output_text


def _request_blueprint_payload(
    client: Any,
    premise: str,
    num_chapters: int,
    story_analysis: dict[str, Any] | None,
    craft_research: dict[str, Any] | None,
    logger: AgentTraceLogger | None = None,
) -> dict[str, Any]:
    """优先 tools 路径直接拿到 dict；失败/不支持则回落 JSON+解析+修复。"""

    if supports_tools(config.MODEL_STRONG):
        system_prompt, user_content = _build_architect_prompts(
            premise, num_chapters, story_analysis, craft_research
        )
        try:
            tool_input, response = call_tool_structured(
                client,
                model=config.MODEL_STRONG,
                system=system_prompt,
                user=user_content,
                tool=BLUEPRINT_TOOL,
                max_tokens=config.TOKEN_ARCHITECT,
                temperature=config.TEMP_ARCHITECT,
                top_p=config.TOP_P_ARCHITECT,
            )
            if logger is not None:
                logger.log_exchange(
                    agent="architect",
                    stage="blueprint_request",
                    model=config.MODEL_STRONG,
                    system_prompt=system_prompt,
                    user_content=user_content,
                    output_text=str(tool_input),
                    meta={"num_chapters": num_chapters, "mode": "tools"},
                    usage=extract_usage(response),
                )
            return tool_input
        except ToolCallError:
            # 模型未调用 tool 或 provider 拒绝，回落 JSON
            pass

    raw_text = _request_blueprint_text(
        client, premise, num_chapters, story_analysis, craft_research, logger
    )
    return _parse_blueprint_response(raw_text, client, logger)


def _repair_blueprint_text(client: Any, invalid_text: str, logger: AgentTraceLogger | None = None) -> str:
    system_prompt = (
        "你是 JSON 修复器。"
        "请将用户提供的蓝图内容修复为一个合法 JSON 对象。"
        "保留原有语义，不要添加说明，不要使用 Markdown，只输出 JSON。"
    )
    user_content = (
        "请把下面这段蓝图输出修复成合法 JSON。\n"
        f"目标结构：{BLUEPRINT_SCHEMA_HINT}\n\n"
        f"原始内容：\n{strip_code_fences(invalid_text)}"
    )
    response = create_message(
        client,
        model=config.MODEL_STRONG,
        system=system_prompt,
        user=user_content,
        max_tokens=config.TOKEN_ARCHITECT,
        temperature=config.TEMP_STRUCTURED,
        top_p=config.TOP_P_STRUCTURED,
    )
    output_text = response_text(response)
    if logger is not None:
        logger.log_exchange(
            agent="architect",
            stage="blueprint_repair",
            model=config.MODEL_STRONG,
            system_prompt=system_prompt,
            user_content=user_content,
            output_text=output_text,
            usage=extract_usage(response),
        )
    return output_text


def _normalize_blueprint(
    blueprint: dict[str, Any],
    num_chapters: int,
    story_analysis: dict[str, Any] | None = None,
) -> dict[str, Any]:
    outline = list(blueprint.get("outline", []))[:num_chapters]
    while len(outline) < num_chapters:
        outline.append(
            {
                "chapter": len(outline) + 1,
                "title": f"第{len(outline) + 1}章",
                "goal": "",
                "key_event": "",
                "mood": "",
                "chapter_function": "",
                "emotional_goal": "",
                "elasticity_note": "",
                "pov": "",
            }
        )

    for index, item in enumerate(outline, start=1):
        item["chapter"] = index
        item.setdefault("title", f"第{index}章")
        item.setdefault("goal", "")
        item.setdefault("key_event", "")
        item.setdefault("mood", "")
        item.setdefault("chapter_function", "")
        item.setdefault("emotional_goal", "")
        item.setdefault("elasticity_note", "")
        item.setdefault("pov", "")

    outline = ensure_outline_functions(outline, num_chapters)
    for item in outline:
        item.setdefault("emotional_goal", "")
        item.setdefault("elasticity_note", "")
        item.setdefault("pov", "")

    characters = [_default_character_payload(item) for item in blueprint.get("characters", []) if isinstance(item, dict)]

    narrator_persona = _normalize_narrator_persona(blueprint.get("narrator_persona"))

    return {
        "title": blueprint.get("title", "未命名小说"),
        "theme": blueprint.get("theme", ""),
        "genre": blueprint.get("genre") or (story_analysis or {}).get("primary_genre", "") or "未分类",
        "narrator_persona": narrator_persona,
        "outline": outline,
        "foreshadows": list(blueprint.get("foreshadows", [])),
        "characters": characters,
    }


def _normalize_narrator_persona(raw: Any) -> dict[str, Any] | None:
    """对 architect 输出的 narrator_persona 做最小归一化；空/无效时返回 None。"""
    if not isinstance(raw, dict):
        return None

    def _str(value: Any) -> str:
        return str(value).strip() if value is not None else ""

    def _str_list(value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        return [str(item).strip() for item in value if str(item).strip()]

    persona = {
        "voice": _str(raw.get("voice")),
        "tics": _str_list(raw.get("tics")),
        "pace": _str(raw.get("pace")),
        "avoid": _str_list(raw.get("avoid")),
        "perspective_bias": _str(raw.get("perspective_bias")),
    }
    # 全空则视作未生成
    if not any([persona["voice"], persona["tics"], persona["pace"], persona["avoid"], persona["perspective_bias"]]):
        return None
    return persona


def build_blueprint(
    client: Any,
    premise: str,
    num_chapters: int,
    memory: NovelMemory,
    story_analysis: dict[str, Any] | None = None,
    craft_research: dict[str, Any] | None = None,
    logger: AgentTraceLogger | None = None,
) -> dict[str, Any]:
    raw_payload = _request_blueprint_payload(
        client, premise, num_chapters, story_analysis, craft_research, logger
    )

    try:
        blueprint = _normalize_blueprint(raw_payload, num_chapters, story_analysis)
    except Exception:
        retry_payload = _request_blueprint_payload(
            client, premise, num_chapters, story_analysis, craft_research, logger
        )
        blueprint = _normalize_blueprint(retry_payload, num_chapters, story_analysis)

    if not _is_blueprint_complete(blueprint):
        retry_payload = _request_blueprint_payload(
            client, premise, num_chapters, story_analysis, craft_research, logger
        )
        blueprint = _normalize_blueprint(retry_payload, num_chapters, story_analysis)
        if not _is_blueprint_complete(blueprint):
            raise RuntimeError("Architect produced an invalid blueprint: characters are missing.")

    memory.title = blueprint.get("title", "")
    memory.theme = blueprint.get("theme", "")
    memory.genre = blueprint.get("genre", "")
    memory.outline = list(blueprint.get("outline", []))
    memory.foreshadows = [NovelMemory._foreshadow_from_dict(item) for item in blueprint.get("foreshadows", [])]
    memory.characters = [NovelMemory._character_from_dict(item) for item in blueprint.get("characters", [])]
    persona = blueprint.get("narrator_persona")
    if isinstance(persona, dict) and config.ENABLE_NARRATOR_PERSONA:
        memory.narrator_persona = persona
    return blueprint
