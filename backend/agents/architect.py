from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.common import parse_json_block, response_text
from backend.memory.store import Character, ForeshadowItem, NovelMemory


ARCHITECT_SYSTEM_PROMPT = """
你是长篇小说总架构师。请根据用户设定与章节数规划完整蓝图。
你必须严格输出 JSON 对象，不要输出任何额外说明、Markdown 或代码块。
确保：
- outline 长度与章节数完全一致
- 至少包含 3 条可自然回收的伏笔
- 角色设定有清晰性格、背景、成长弧
- 各章标题、目标、核心事件、基调明确
""".strip()


def _request_blueprint(client: Any, premise: str, num_chapters: int) -> dict[str, Any]:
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
                    "请输出符合如下结构的 JSON："
                    '{"title":"","theme":"","genre":"","outline":[{"chapter":1,"title":"","goal":"","key_event":"","mood":""}],'
                    '"foreshadows":[{"id":"F001","content":"","planted_chapter":1,"resolve_chapter":2,'
                    '"how_to_plant":"","how_to_resolve":""}],'
                    '"characters":[{"name":"","traits":[""],"background":"","arc":"","current_state":""}]}'
                ),
            }
        ],
    )
    return parse_json_block(response_text(response))


def build_blueprint(client: Any, premise: str, num_chapters: int, memory: NovelMemory) -> dict[str, Any]:
    try:
        blueprint = _request_blueprint(client, premise, num_chapters)
    except Exception:
        retry_response = client.messages.create(
            model=config.MODEL_STRONG,
            max_tokens=4096,
            system=ARCHITECT_SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"故事设定：{premise}\n章节数：{num_chapters}\n"
                        "上一次输出未能解析。请重新输出严格 JSON，对象字段与要求完全一致。"
                    ),
                }
            ],
        )
        blueprint = parse_json_block(response_text(retry_response))

    memory.title = blueprint.get("title", "")
    memory.theme = blueprint.get("theme", "")
    memory.genre = blueprint.get("genre", "")
    memory.outline = list(blueprint.get("outline", []))
    memory.foreshadows = [ForeshadowItem(**item) for item in blueprint.get("foreshadows", [])]
    memory.characters = [Character(**item) for item in blueprint.get("characters", [])]
    return blueprint
