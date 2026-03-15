from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.common import parse_json_block, response_text
from backend.memory.store import NovelMemory


CHARACTER_SYSTEM_PROMPT = """
你负责更新人物当前状态。只输出 JSON 数组。
仅更新本章实际出现的人物；未出场人物不要编造变化。
格式：
[{"name":"角色名","current_state":"新的状态"}]
""".strip()


def update_characters(client: Any, chapter_text: str, chapter_num: int, memory: NovelMemory) -> list[dict[str, str]]:
    profile_text = "\n".join(
        [f"- {character.name}: {character.current_state} | 特征：{'、'.join(character.traits)}" for character in memory.characters]
    )
    response = client.messages.create(
        model=config.MODEL_FAST,
        max_tokens=1024,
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
    updates = parse_json_block('{"items": ' + response_text(response).strip() + "}")["items"]
    mapping = {item["name"]: item["current_state"] for item in updates if item.get("name")}
    for character in memory.characters:
        if character.name in mapping:
            character.current_state = mapping[character.name]
    return updates
