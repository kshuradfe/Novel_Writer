from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.common import parse_json_array, response_text, strip_code_fences
from backend.memory.store import NovelMemory


CHARACTER_SYSTEM_PROMPT = """
你是一位专业的角色心理分析师，同时也是经验丰富的小说连续性编辑。
你的任务是追踪人物在每一章经历后的内心状态变化，为后续章节提供精确的创作基础。

【工作原则】

你需要理解“人物状态”不仅仅是外部处境，更重要的是内心层面：
- 他们对特定事物/人物的认知是否发生了改变？
- 他们的情绪基调有何变化？（不是“开心”或“悲伤”，是具体的心理质感）
- 他们的动机是否因本章事件而发生了偏移？
- 他们是否隐藏了什么，或决定了什么，但尚未在行动上体现出来？

【人物状态更新的黄金标准】
好的 current_state 描述应该：
1. 具体而非泛泛（不写“感到迷茫”，写“开始怀疑陈年的动机，但还不确定自己是否在过度解读”）
2. 包含行为倾向（暗示下一步可能的行动方向）
3. 保留内心矛盾（现实中的人很少有单一的情绪状态）
4. 体现人物的独特性（同样遭受背叛，内敛的人和冲动的人的状态描述应该完全不同）

【操作规则】
- 只更新本章中实际出场并有实质性行动或心理活动的人物
- 未在本章出场的人物：不更新，不猜测
- 出场但只是路人级别的人物：不更新
- 状态描述长度：40-80字，足够精确但不冗长

【输出格式】
只输出 JSON 数组，不含任何额外文字：
[{"name": "角色名", "current_state": "具体的心理状态描述"}]

若无符合条件的人物需要更新，输出空数组：[]
""".strip()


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
                    '目标结构：[{"name": "角色名", "current_state": "状态描述"}]\n\n'
                    f"原始内容：\n{strip_code_fences(invalid_text)}"
                ),
            }
        ],
    )
    return response_text(response)


def update_characters(client: Any, chapter_text: str, chapter_num: int, memory: NovelMemory) -> list[dict[str, str]]:
    profile_text = "\n".join(
        [f"- {character.name}: {character.current_state} | 特征：{'、'.join(character.traits)}" for character in memory.characters]
    )
    response = client.messages.create(
        model=config.MODEL_FAST,
        max_tokens=config.TOKEN_CHARACTER,
        system=CHARACTER_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": "\n\n".join(
                    [
                        f"当前人物档案：\n{profile_text}",
                        f"第{chapter_num}章正文：\n{chapter_text}",
                        "请输出出场人物的新 current_state。",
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
        except Exception as repair_exc:
            snippet = strip_code_fences(raw_text).strip()[:2000]
            raise RuntimeError(
                "Failed to parse character update JSON response.\n"
                f"Original response snippet:\n{snippet}"
            ) from repair_exc

    mapping = {item["name"]: item["current_state"] for item in updates if item.get("name")}
    for character in memory.characters:
        if character.name in mapping:
            character.current_state = mapping[character.name]
    return updates
