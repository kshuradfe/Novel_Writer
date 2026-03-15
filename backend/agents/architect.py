from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.common import parse_json_block, response_text, strip_code_fences
from backend.memory.store import Character, ForeshadowItem, NovelMemory


ARCHITECT_SYSTEM_PROMPT = """
你是长篇小说总架构师。
请根据用户设定与章节数规划完整蓝图，并且只输出一个合法 JSON 对象。

硬性要求：
- `outline` 长度必须与章节数完全一致
- 至少提供 3 条可自然回收的伏笔
- 角色设定必须包含清晰的人物特征、背景、弧线与初始状态
- 每章都要有标题、目标、核心事件与基调
- 不要输出 Markdown、解释文字、注释或代码块
""".strip()


BLUEPRINT_SCHEMA_HINT = (
    '{"title":"","theme":"","genre":"","outline":[{"chapter":1,"title":"","goal":"","key_event":"","mood":""}],'
    '"foreshadows":[{"id":"F001","content":"","planted_chapter":1,"resolve_chapter":2,"how_to_plant":"","how_to_resolve":""}],'
    '"characters":[{"name":"","traits":[""],"background":"","arc":"","current_state":""}]}'
)


def _request_blueprint_text(client: Any, premise: str, num_chapters: int) -> str:
    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=4096,
        system=ARCHITECT_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": (
                    f"故事设定：{premise}\n"
                    f"章节数：{num_chapters}\n"
                    f"请输出严格符合以下结构的 JSON：{BLUEPRINT_SCHEMA_HINT}"
                ),
            }
        ],
    )
    return response_text(response)


def _repair_blueprint_text(client: Any, invalid_text: str) -> str:
    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=4096,
        system=(
            "你是 JSON 修复器。"
            "请将用户提供的内容修复为一个合法 JSON 对象。"
            "保留原有语义，不要添加说明，不要使用 Markdown，只输出 JSON。"
        ),
        messages=[
            {
                "role": "user",
                "content": (
                    "请将下面这段蓝图输出修复成合法 JSON。\n"
                    f"目标结构：{BLUEPRINT_SCHEMA_HINT}\n\n"
                    f"原始内容：\n{strip_code_fences(invalid_text)}"
                ),
            }
        ],
    )
    return response_text(response)


def _normalize_blueprint(blueprint: dict[str, Any], num_chapters: int) -> dict[str, Any]:
    outline = list(blueprint.get("outline", []))
    outline = outline[:num_chapters]
    for index, item in enumerate(outline, start=1):
        item["chapter"] = index
        item.setdefault("title", f"第{index}章")
        item.setdefault("goal", "")
        item.setdefault("key_event", "")
        item.setdefault("mood", "")

    foreshadows = list(blueprint.get("foreshadows", []))
    characters = list(blueprint.get("characters", []))

    return {
        "title": blueprint.get("title", "未命名小说"),
        "theme": blueprint.get("theme", ""),
        "genre": blueprint.get("genre", ""),
        "outline": outline,
        "foreshadows": foreshadows,
        "characters": characters,
    }


def build_blueprint(client: Any, premise: str, num_chapters: int, memory: NovelMemory) -> dict[str, Any]:
    raw_output = _request_blueprint_text(client, premise, num_chapters)

    try:
        blueprint = parse_json_block(raw_output)
    except Exception:
        repaired_output = _repair_blueprint_text(client, raw_output)
        try:
            blueprint = parse_json_block(repaired_output)
        except Exception:
            retry_output = _request_blueprint_text(client, premise, num_chapters)
            blueprint = parse_json_block(retry_output)

    blueprint = _normalize_blueprint(blueprint, num_chapters)

    memory.title = blueprint.get("title", "")
    memory.theme = blueprint.get("theme", "")
    memory.genre = blueprint.get("genre", "")
    memory.outline = list(blueprint.get("outline", []))
    memory.foreshadows = [ForeshadowItem(**item) for item in blueprint.get("foreshadows", [])]
    memory.characters = [Character(**item) for item in blueprint.get("characters", [])]
    return blueprint
