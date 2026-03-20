from __future__ import annotations

import json
from typing import Any

from backend import config
from backend.agents.common import parse_json_array, response_text, strip_code_fences
from backend.memory.store import (
    Character,
    CharacterAgenda,
    CharacterKnowledge,
    CharacterRelation,
    NovelMemory,
)


CHARACTER_UPDATE_SYSTEM_PROMPT = """
你是一位专业的角色状态追踪编辑，负责在每章写完后对出场人物做精确的状态 Diff。

【核心工作模式：Read-Modify-Write】
你会同时收到：
1. 该人物在上一章结束时的完整状态（JSON）
2. 本章正文

你的任务是输出更新后的状态。不是从零重建，而是在旧状态基础上做最小化的精确修改。

【各字段更新规则】

current_state（第三人称摘要）
- 40-80字，描述人物当前处境和心理位置
- 每章必须更新

inner_voice（第一人称内心独白）
- 30-50字，必须是一个具体的、还没解决的东西
- 不是对自身状态的总结
- 错误：「我现在很迷茫，不知道该相信谁。」
- 正确：「他昨晚说“我不在场”时摸了左耳，我爸撒谎也是这个动作，但我不确定自己是不是在过度联想。」

relations（单向关系）
- 关系是有方向的，A眼中的B和B眼中的A是独立的两条记录
- 只更新本章有实质互动的关系对
- 没有互动的关系：原样保留，不修改，不删除
- last_interaction 更新为本章章号和一句话描述

knowledge
- critical_secrets：只记录核心机密、致命把柄、能推动剧情的关键线索
  不记录日常琐事和可从场景推断的常识
  本章新增的才加入，旧的继续保留
- suspects：本章新增的怀疑加入；若本章已证实或推翻，则移出
- wrong_beliefs：
  本章之前就有的错误认知继续保留
  本章被识破的错误认知移到 critical_secrets，并从 wrong_beliefs 删除
  本章新产生的错误认知加入

agenda
- immediate：本章末尾若已执行则清空；未执行则保留原文
- deferred：这是跨章追踪字段，只要没有章节正文明确交代了结果，就原样保留
  本章完成了旧的 deferred 才清空；有新的跨章计划才新增
- concealed：本章有变化才更新，没变化原样保留

physical_and_buffs
- 记录影响行动能力的肉身状态：伤势、疲劳、中毒、特殊增益/减益
- 格式示例：「左臂枪伤未愈（第12章）」「极度饥饿」「慢性毒发作期」
- 本章已自然康复或解除的状态请删除
- 没有特殊状态时输出空字符串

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


def _clean_list(items: Any) -> list[str]:
    if not isinstance(items, list):
        return []
    cleaned: list[str] = []
    for item in items:
        text = str(item).strip()
        if text:
            cleaned.append(text)
    return cleaned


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
        char.current_state = str(update["current_state"])

    if update.get("inner_voice"):
        char.inner_voice = str(update["inner_voice"])

    if "physical_and_buffs" in update:
        char.physical_and_buffs = str(update.get("physical_and_buffs", ""))

    if "relations" in update and isinstance(update["relations"], list):
        existing = {rel.target: rel for rel in char.relations}
        ordered_targets = [rel.target for rel in char.relations]

        for rel_data in update["relations"]:
            if not isinstance(rel_data, dict):
                continue
            target = str(rel_data.get("target", "")).strip()
            if not target:
                continue
            replacement = CharacterRelation(
                target=target,
                surface=str(rel_data.get("surface", "")),
                underlying=str(rel_data.get("underlying", "")),
                last_interaction=str(rel_data.get("last_interaction", "")),
                trust_level=str(rel_data.get("trust_level", "")),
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
            char.agenda.immediate = str(agenda.get("immediate", ""))
        if "deferred" in agenda:
            char.agenda.deferred = str(agenda.get("deferred", ""))
        if "concealed" in agenda:
            char.agenda.concealed = str(agenda.get("concealed", ""))


def _repair_character_updates(client: Any, invalid_text: str) -> str:
    response = client.messages.create(
        model=config.MODEL_FAST,
        max_tokens=config.TOKEN_CHARACTER,
        system=(
            "你是 JSON 修复器。"
            "请将用户提供的人物状态更新结果修复为一个合法 JSON 数组。"
            "保留原有语义，不要添加说明，不要使用 Markdown，只输出 JSON。"
        ),
        messages=[
            {
                "role": "user",
                "content": (
                    "请将下面这段人物状态更新输出修复成合法 JSON 数组。\n"
                    "目标结构：每个元素包含 name, current_state, inner_voice, "
                    "physical_and_buffs, relations, knowledge, agenda 字段。\n\n"
                    f"原始内容：\n{strip_code_fences(invalid_text)}"
                ),
            }
        ],
    )
    return response_text(response)


def update_characters(
    client: Any,
    chapter_text: str,
    chapter_num: int,
    memory: NovelMemory,
    pov_name: str = "",
    visible_names: list[str] | None = None,
) -> list[dict[str, Any]]:
    if not memory.characters:
        return []

    if visible_names is not None:
        visible = {name for name in visible_names if str(name).strip()}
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

    response = client.messages.create(
        model=config.MODEL_FAST,
        max_tokens=config.TOKEN_CHARACTER,
        system=CHARACTER_UPDATE_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": "\n\n".join(
                    [
                        f"第 {chapter_num} 章正文：\n{chapter_text}",
                        "以下是各人物在本章开始前的完整状态，请在此基础上做 Diff 更新：",
                        old_states_block,
                    ]
                ),
            }
        ],
    )

    raw_text = response_text(response).strip()
    if not raw_text:
        return []

    try:
        updates = parse_json_array(raw_text)
    except Exception:
        repaired_text = _repair_character_updates(client, raw_text)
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
