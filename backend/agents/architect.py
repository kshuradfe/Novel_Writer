from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.common import parse_json_block, response_text, strip_code_fences
from backend.agents.craft_research import format_craft_research_brief, format_story_analysis_brief
from backend.memory.store import Character, ForeshadowItem, NovelMemory


ARCHITECT_SYSTEM_PROMPT = """
你是一位拥有二十年从业经验的资深文学策划编辑，专精于长篇悬疑、文学小说的结构设计。
你深谙叙事学理论、类型小说的读者契约，以及长篇连载中“前期承诺必须后期兑现”的结构纪律。

【你的核心职责】
为一部长篇小说构建完整的叙事蓝图，使其满足以下标准：
1. 伏笔系统：读者第一次看到时自然，回头看时恍然大悟
2. 人物弧线：主要人物必须发生内在变化，而不只是被情节推动
3. 节奏控制：压力累积、揭示节奏、高潮兑现都要和类型期待匹配
4. 主题贯穿：每章核心事件都要和整部作品的主题或读者契约形成呼应

【补充原则】
- 每个出场人物在每个场景至少有一个“只属于他的细节”，让读者记住他是谁，而不只是他的功能
- 功能性角色也需要一处反常或特异之处，哪怕最终与主线无关，这种细节会构成叙事空气感
- 如果故事向读者承诺了谜题、情感兑现、世界观奇观或道德审判，后文必须真正兑现
- 不要把情感主题建立在牺牲逻辑之上，也不要把逻辑谜题建立在无关人物的空壳功能之上

【输出要求】
只输出一个合法 JSON 对象，不含 Markdown、注释或额外文字。
{
  "title": "",
  "theme": "",
  "genre": "",
  "outline": [
    {
      "chapter": 1,
      "title": "",
      "goal": "",
      "key_event": "",
      "mood": ""
    }
  ],
  "foreshadows": [
    {
      "id": "F001",
      "content": "",
      "planted_chapter": 1,
      "resolve_chapter": 2,
      "how_to_plant": "",
      "how_to_resolve": ""
    }
  ],
  "characters": [
    {
      "name": "",
      "traits": ["", ""],
      "background": "",
      "arc": "",
      "current_state": ""
    }
  ]
}
""".strip()


BLUEPRINT_SCHEMA_HINT = (
    '{"title":"","theme":"","genre":"","outline":[{"chapter":1,"title":"","goal":"","key_event":"","mood":""}],'
    '"foreshadows":[{"id":"F001","content":"","planted_chapter":1,"resolve_chapter":2,"how_to_plant":"","how_to_resolve":""}],'
    '"characters":[{"name":"","traits":[""],"background":"","arc":"","current_state":""}]}'
)


def _request_blueprint_text(
    client: Any,
    premise: str,
    num_chapters: int,
    story_analysis: dict[str, Any] | None,
    craft_research: dict[str, Any] | None,
) -> str:
    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=config.TOKEN_ARCHITECT,
        system=ARCHITECT_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": "\n\n".join(
                    [
                        f"故事设定：{premise}",
                        f"章节数：{num_chapters}",
                        "故事定位分析：\n" + format_story_analysis_brief(story_analysis),
                        "外部写作研究：\n" + format_craft_research_brief(craft_research),
                        f"请输出严格符合以下结构的 JSON：{BLUEPRINT_SCHEMA_HINT}",
                    ]
                ),
            }
        ],
    )
    return response_text(response)


def _repair_blueprint_text(client: Any, invalid_text: str) -> str:
    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=config.TOKEN_ARCHITECT,
        system=(
            "你是 JSON 修复器。"
            "请将用户提供的蓝图内容修复为一个合法 JSON 对象。"
            "保留原有语义，不要添加说明，不要使用 Markdown，只输出 JSON。"
        ),
        messages=[
            {
                "role": "user",
                "content": (
                    "请把下面这段蓝图输出修复成合法 JSON。\n"
                    f"目标结构：{BLUEPRINT_SCHEMA_HINT}\n\n"
                    f"原始内容：\n{strip_code_fences(invalid_text)}"
                ),
            }
        ],
    )
    return response_text(response)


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
            }
        )

    for index, item in enumerate(outline, start=1):
        item["chapter"] = index
        item.setdefault("title", f"第{index}章")
        item.setdefault("goal", "")
        item.setdefault("key_event", "")
        item.setdefault("mood", "")

    return {
        "title": blueprint.get("title", "未命名小说"),
        "theme": blueprint.get("theme", ""),
        "genre": blueprint.get("genre")
        or (story_analysis or {}).get("primary_genre", "")
        or "未分类",
        "outline": outline,
        "foreshadows": list(blueprint.get("foreshadows", [])),
        "characters": list(blueprint.get("characters", [])),
    }


def build_blueprint(
    client: Any,
    premise: str,
    num_chapters: int,
    memory: NovelMemory,
    story_analysis: dict[str, Any] | None = None,
    craft_research: dict[str, Any] | None = None,
) -> dict[str, Any]:
    raw_output = _request_blueprint_text(client, premise, num_chapters, story_analysis, craft_research)

    try:
        blueprint = parse_json_block(raw_output)
    except Exception:
        repaired_output = _repair_blueprint_text(client, raw_output)
        try:
            blueprint = parse_json_block(repaired_output)
        except Exception:
            retry_output = _request_blueprint_text(client, premise, num_chapters, story_analysis, craft_research)
            blueprint = parse_json_block(retry_output)

    blueprint = _normalize_blueprint(blueprint, num_chapters, story_analysis)

    memory.title = blueprint.get("title", "")
    memory.theme = blueprint.get("theme", "")
    memory.genre = blueprint.get("genre", "")
    memory.outline = list(blueprint.get("outline", []))
    memory.foreshadows = [ForeshadowItem(**item) for item in blueprint.get("foreshadows", [])]
    memory.characters = [Character(**item) for item in blueprint.get("characters", [])]
    return blueprint
