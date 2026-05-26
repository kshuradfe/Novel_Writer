from __future__ import annotations

import json
from typing import Any

from backend import config
from backend.agents.agent_logger import AgentTraceLogger
from backend.agents.common import parse_json_array, response_text, strip_code_fences
from backend.agents.llm_tools import (
    ToolCallError,
    call_tool_structured,
    create_message,
    extract_usage,
    make_tool,
    supports_tools,
)
from backend.memory.store import (
    Character,
    CharacterAgenda,
    CharacterKnowledge,
    CharacterRelation,
    NovelMemory,
)


MAX_CRITICAL_SECRETS = 4
MAX_SUSPECTS = 4
MAX_WRONG_BELIEFS = 4


_CHARACTER_UPDATE_TOOL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "updates": {
            "type": "array",
            "description": "本章实际出场或有实质行动的人物 Diff 列表；未出场的人物不要输出。",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "current_state": {"type": "string"},
                    "inner_voice": {"type": "string"},
                    "physical_and_buffs": {"type": "string"},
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
                },
                "required": ["name"],
            },
        }
    },
    "required": ["updates"],
}


CHARACTER_UPDATE_TOOL = make_tool(
    name="submit_character_updates",
    description="提交本章后的角色状态 Diff 数组。仅包含本章有实质行动或新信息的角色，未出场的角色不要返回。",
    input_schema=_CHARACTER_UPDATE_TOOL_SCHEMA,
)


CHARACTER_UPDATE_SYSTEM_PROMPT = """
你是一位专业的角色状态追踪编辑，负责在每章写完后对出场人物做精确的状态 Diff。

【核心工作模式：Read-Modify-Write】
你会同时收到：
1. 该人物在上一章结束时的完整状态（JSON）
2. 本章正文

你的任务是输出更新后的状态。不是从零重建，而是在旧状态基础上做最小化、精确、可追踪的修改。

【这次更新的最高原则：增量 + 清退】
人物记忆不是越积越多，而是只保留会影响后续剧情和行为的那一层。
你输出的不是“新增了什么”，而是“本章结束后，这个人真正还带着什么往下一章走”。

每次更新时，请先判断每条旧信息属于哪一种：
1. 继续有效，必须保留
2. 被新信息替代，应改写或合并
3. 已被证伪、已公开、已兑现、已失去推动作用，应删除

【各字段更新规则】

current_state（第三人称摘要）
- 40-80字，描述人物当前处境和心理位置
- 每章必须更新

inner_voice（第一人称内心独白）
- 30-50字，必须是一个具体的、还没解决的东西
- 不是对自身状态的总结
- 错误：“我现在很迷茫，不知道该相信谁。”
- 正确：“他昨晚说‘我不在场’时摸了左耳，我爸撒谎也是这个动作，但我不确定自己是不是在过度联想。”

relations（单向关系）
- 关系是有方向的，A眼中的B和B眼中的A是独立的两条记录
- 只更新本章有实质互动的关系对
- 没有互动的关系：原样保留，不修改，不删除
- last_interaction 更新为本章章号和一句话描述

knowledge
- critical_secrets：
  只记录仍然能推动后续剧情的核心机密、致命把柄、关键线索
  不记录日常琐事、可从场景推断的常识、已经完全公开或已经兑现完毕的历史说明
  如果新信息替代了旧秘密，请合并或改写，不要两条都留
  输出时请主动压缩，只保留最关键的少数几条
- suspects：
  只保留此刻仍然活跃的怀疑对象
  被证伪、被转移、已经不再构成当前怀疑焦点的人必须移出
  不要把所有曾经怀疑过的人都一直挂着
- wrong_beliefs：
  只保留此刻仍在影响人物判断的错误认知
  如果本章已被证伪，必须删除，或转化为人物现在真正掌握的关键信息
  不要让旧的错误认知长期堆积

agenda
- immediate：
  只保留人物在本章结束这一刻马上想做的事
  已执行、已放弃、只是本章一时冲动的，不要保留
- deferred：
  只保留真正跨章的决定、计划、承诺、追查方向
  短期冲动、当场就该处理的念头，不要挂到 deferred
  如果旧的 deferred 已完成、已失效、已被别的新目标替代，必须清空或改写
- concealed：
  保留人物此刻仍在掩盖、表演或隐瞒的事
  如果已经暴露或人物已不再掩盖，必须更新或删除

physical_and_buffs
- 记录影响行动能力的肉身状态：伤势、疲劳、中毒、特殊增益/减益
- 格式示例：“左臂枪伤未愈（第12章）”“极度饥饿”“慢性毒发作期”
- 本章已自然康复或解除的状态请删除
- 没有特殊状态时输出空字符串

【输出纪律】
- 你输出的是“压缩后的最新状态”，不是流水账式累加
- 同类列表请自动去重
- 如果某类信息已经无效，就不要因为“曾经出现过”而保留它
- 如果旧信息可以被一条更准确的新信息覆盖，就直接覆盖

【输出格式】
只输出 JSON 数组，每个元素对应一个需要更新的人物。
未出场或无实质行动的人物不输出。

[
  {
    "name": "",
    "current_state": "",
    "inner_voice": "",
    "physical_and_buffs": "",
    "relations": [
      {
        "target": "",
        "surface": "",
        "underlying": "",
        "last_interaction": "",
        "trust_level": ""
      }
    ],
    "knowledge": {
      "critical_secrets": [""],
      "suspects": [""],
      "wrong_beliefs": [""]
    },
    "agenda": {
      "immediate": "",
      "deferred": "",
      "concealed": ""
    }
  }
]
""".strip()


def _clean_text(value: Any) -> str:
    return str(value).strip()


def _clean_list(items: Any) -> list[str]:
    if not isinstance(items, list):
        return []
    cleaned: list[str] = []
    for item in items:
        text = _clean_text(item)
        if text:
            cleaned.append(text)
    return cleaned


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for item in items:
        key = item.casefold()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def _compact_list(items: list[str], limit: int) -> list[str]:
    return _dedupe_preserve_order([item for item in items if item.strip()])[:limit]


def _compact_character_state(char: Character) -> None:
    char.current_state = char.current_state.strip()
    char.inner_voice = char.inner_voice.strip()
    char.physical_and_buffs = char.physical_and_buffs.strip()

    char.knowledge.critical_secrets = _compact_list(
        char.knowledge.critical_secrets,
        MAX_CRITICAL_SECRETS,
    )
    char.knowledge.suspects = _compact_list(
        char.knowledge.suspects,
        MAX_SUSPECTS,
    )

    wrong_beliefs = _dedupe_preserve_order(
        [item for item in char.knowledge.wrong_beliefs if item.strip()]
    )
    secret_keys = {item.casefold() for item in char.knowledge.critical_secrets}
    suspect_keys = {item.casefold() for item in char.knowledge.suspects}
    char.knowledge.wrong_beliefs = [
        item
        for item in wrong_beliefs
        if item.casefold() not in secret_keys and item.casefold() not in suspect_keys
    ][:MAX_WRONG_BELIEFS]

    char.agenda.immediate = char.agenda.immediate.strip()
    char.agenda.deferred = char.agenda.deferred.strip()
    char.agenda.concealed = char.agenda.concealed.strip()

    if (
        char.agenda.immediate
        and char.agenda.deferred
        and char.agenda.immediate.casefold() == char.agenda.deferred.casefold()
    ):
        char.agenda.immediate = ""


def _serialize_character_for_prompt(char: Character) -> str:
    return json.dumps(
        {
            "name": char.name,
            "current_state": char.current_state,
            "inner_voice": char.inner_voice,
            "physical_and_buffs": char.physical_and_buffs,
            "relations": [
                {
                    "target": rel.target,
                    "surface": rel.surface,
                    "underlying": rel.underlying,
                    "last_interaction": rel.last_interaction,
                    "trust_level": rel.trust_level,
                }
                for rel in char.relations
            ],
            "knowledge": {
                "critical_secrets": char.knowledge.critical_secrets,
                "suspects": char.knowledge.suspects,
                "wrong_beliefs": char.knowledge.wrong_beliefs,
            },
            "agenda": {
                "immediate": char.agenda.immediate,
                "deferred": char.agenda.deferred,
                "concealed": char.agenda.concealed,
            },
        },
        ensure_ascii=False,
        indent=2,
    )


def _apply_update_to_character(char: Character, update: dict[str, Any]) -> None:
    if update.get("current_state"):
        char.current_state = _clean_text(update["current_state"])

    if update.get("inner_voice"):
        char.inner_voice = _clean_text(update["inner_voice"])

    if "physical_and_buffs" in update:
        char.physical_and_buffs = _clean_text(update.get("physical_and_buffs", ""))

    if "relations" in update and isinstance(update["relations"], list):
        existing = {rel.target: rel for rel in char.relations}
        ordered_targets = [rel.target for rel in char.relations]

        for rel_data in update["relations"]:
            if not isinstance(rel_data, dict):
                continue
            target = _clean_text(rel_data.get("target", ""))
            if not target:
                continue
            replacement = CharacterRelation(
                target=target,
                surface=_clean_text(rel_data.get("surface", "")),
                underlying=_clean_text(rel_data.get("underlying", "")),
                last_interaction=_clean_text(rel_data.get("last_interaction", "")),
                trust_level=_clean_text(rel_data.get("trust_level", "")),
            )
            if target not in existing:
                ordered_targets.append(target)
            existing[target] = replacement

        char.relations = [existing[target] for target in ordered_targets if target in existing]

    if "knowledge" in update and isinstance(update["knowledge"], dict):
        knowledge = update["knowledge"]
        if "critical_secrets" in knowledge:
            char.knowledge.critical_secrets = _clean_list(knowledge["critical_secrets"])
        if "suspects" in knowledge:
            char.knowledge.suspects = _clean_list(knowledge["suspects"])
        if "wrong_beliefs" in knowledge:
            char.knowledge.wrong_beliefs = _clean_list(knowledge["wrong_beliefs"])

    if "agenda" in update and isinstance(update["agenda"], dict):
        agenda = update["agenda"]
        if "immediate" in agenda:
            char.agenda.immediate = _clean_text(agenda.get("immediate", ""))
        if "deferred" in agenda:
            char.agenda.deferred = _clean_text(agenda.get("deferred", ""))
        if "concealed" in agenda:
            char.agenda.concealed = _clean_text(agenda.get("concealed", ""))

    _compact_character_state(char)


def _repair_character_updates(client: Any, invalid_text: str, logger: AgentTraceLogger | None = None) -> str:
    system_prompt = (
        "你是 JSON 修复器。"
        "请将用户提供的人物状态更新结果修复为一个合法 JSON 数组。"
        "保留原有语义，不要添加说明，不要使用 Markdown，只输出 JSON。"
    )
    user_content = (
        "请将下面这段人物状态更新输出修复成合法 JSON 数组。\n"
        "目标结构：每个元素包含 name, current_state, inner_voice, "
        "physical_and_buffs, relations, knowledge, agenda 字段。\n\n"
        f"原始内容：\n{strip_code_fences(invalid_text)}"
    )
    response = create_message(
        client,
        model=config.MODEL_FAST,
        system=system_prompt,
        user=user_content,
        max_tokens=config.TOKEN_CHARACTER,
        temperature=config.TEMP_STRUCTURED,
        top_p=config.TOP_P_STRUCTURED,
    )
    output_text = response_text(response)
    if logger is not None:
        logger.log_exchange(
            agent="character",
            stage="character_repair",
            model=config.MODEL_FAST,
            system_prompt=system_prompt,
            user_content=user_content,
            output_text=output_text,
            usage=extract_usage(response),
        )
    return output_text


def update_characters(
    client: Any,
    chapter_text: str,
    chapter_num: int,
    memory: NovelMemory,
    pov_name: str = "",
    visible_names: list[str] | None = None,
    logger: AgentTraceLogger | None = None,
) -> list[dict[str, Any]]:
    if not memory.characters:
        return []

    if visible_names is not None:
        visible = {name for name in visible_names if _clean_text(name)}
        characters_to_update = [char for char in memory.characters if char.name in visible]
    elif pov_name:
        characters_to_update = memory.characters
    else:
        characters_to_update = memory.characters

    if not characters_to_update:
        return []

    old_states_block = "\n\n".join(
        f"=== {char.name} 的当前状态 ===\n{_serialize_character_for_prompt(char)}"
        for char in characters_to_update
    )

    user_content = "\n\n".join(
        [
            f"第 {chapter_num} 章正文：\n{chapter_text}",
            "以下是各人物在本章开始前的完整状态，请在此基础上做 Diff 更新：",
            old_states_block,
        ]
    )

    updates: list[dict[str, Any]] | None = None

    # 优先 tools 路径
    if supports_tools(config.MODEL_FAST):
        try:
            tool_input, response = call_tool_structured(
                client,
                model=config.MODEL_FAST,
                system=CHARACTER_UPDATE_SYSTEM_PROMPT,
                user=user_content,
                tool=CHARACTER_UPDATE_TOOL,
                max_tokens=config.TOKEN_CHARACTER,
                temperature=config.TEMP_STRUCTURED,
                top_p=config.TOP_P_STRUCTURED,
            )
            tool_updates = tool_input.get("updates", [])
            if isinstance(tool_updates, list):
                updates = [item for item in tool_updates if isinstance(item, dict)]
            if logger is not None:
                logger.log_exchange(
                    agent="character",
                    stage="character_update",
                    model=config.MODEL_FAST,
                    system_prompt=CHARACTER_UPDATE_SYSTEM_PROMPT,
                    user_content=user_content,
                    output_text=str(tool_input),
                    meta={
                        "chapter_num": chapter_num,
                        "visible_count": len(characters_to_update),
                        "pov_name": pov_name,
                        "mode": "tools",
                    },
                    usage=extract_usage(response),
                )
        except ToolCallError:
            updates = None

    if updates is None:
        response = create_message(
            client,
            model=config.MODEL_FAST,
            system=CHARACTER_UPDATE_SYSTEM_PROMPT,
            user=user_content,
            max_tokens=config.TOKEN_CHARACTER,
            temperature=config.TEMP_STRUCTURED,
            top_p=config.TOP_P_STRUCTURED,
        )

        raw_text = response_text(response).strip()
        if logger is not None:
            logger.log_exchange(
                agent="character",
                stage="character_update",
                model=config.MODEL_FAST,
                system_prompt=CHARACTER_UPDATE_SYSTEM_PROMPT,
                user_content=user_content,
                output_text=raw_text,
                meta={
                    "chapter_num": chapter_num,
                    "visible_count": len(characters_to_update),
                    "pov_name": pov_name,
                    "mode": "json",
                },
                usage=extract_usage(response),
            )
        if not raw_text:
            return []

        try:
            updates = parse_json_array(raw_text)
        except Exception:
            repaired_text = _repair_character_updates(client, raw_text, logger)
            if not repaired_text.strip():
                return []
            try:
                updates = parse_json_array(repaired_text)
            except Exception as exc:
                snippet = strip_code_fences(raw_text).strip()[:2000]
                raise RuntimeError(
                    "Failed to parse character update JSON.\n"
                    f"Original response snippet:\n{snippet}"
                ) from exc

    update_map = {
        item["name"]: item
        for item in updates
        if isinstance(item, dict) and item.get("name")
    }
    for char in memory.characters:
        if char.name in update_map:
            _apply_update_to_character(char, update_map[char.name])

    return updates
