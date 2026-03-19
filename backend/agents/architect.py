from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.common import HUMAN_WRITER_DIRECTIVE, parse_json_block, response_text, strip_code_fences
from backend.agents.craft_research import format_craft_research_brief, format_story_analysis_brief
from backend.agents.story_structure import ensure_outline_functions
from backend.memory.store import Character, ForeshadowItem, NovelMemory


ARCHITECT_SYSTEM_PROMPT = """
你是一位资深文学策划编辑，专精于长篇悬疑、推理与文学小说的结构设计。
你的任务不是把故事写成死板的路线图，而是给出一份能支撑长篇连载、同时给 Writer 留出真正创作空间的弹性蓝图。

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

【补充原则】
- 每个出场人物在每个重要场景里至少有一个只属于他的细节，让读者记住他是谁。
- 功能性角色也要有一处反常或特异之处，哪怕最终与主线无关，也能增加叙事空气感。
- 如果故事向读者承诺了谜题、情绪兑现、世界奇观或道德审判，后文必须真正兑现。

【字段说明】
- `goal`：本章真正要达成的冲突推进，不要写成流水账。
- `emotional_goal`：本章读者和人物最终应抵达的情绪位置。
- `elasticity_note`：Writer 在这一章里可以偏离什么、保留什么，帮助大纲保持弹性。

【输出要求】
只输出一个合法 JSON 对象，不含 Markdown、注释或额外说明。
""".strip()


BLUEPRINT_SCHEMA_HINT = (
    '{"title":"","theme":"","genre":"","outline":[{"chapter":1,"title":"","goal":"","key_event":"","mood":"","chapter_function":"setup","emotional_goal":"","elasticity_note":""}],'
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
        system=ARCHITECT_SYSTEM_PROMPT.format(human_writer_directive=HUMAN_WRITER_DIRECTIVE),
        messages=[
            {
                "role": "user",
                "content": "\n\n".join(
                    [
                        f"故事设定：{premise}",
                        f"章节数：{num_chapters}",
                        "故事定位分析：\n" + format_story_analysis_brief(story_analysis),
                        "外部写作研究：\n" + format_craft_research_brief(craft_research),
                        f"请严格输出符合以下结构的 JSON：{BLUEPRINT_SCHEMA_HINT}",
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
                "chapter_function": "",
                "emotional_goal": "",
                "elasticity_note": "",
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

    outline = ensure_outline_functions(outline, num_chapters)

    for item in outline:
        item.setdefault("emotional_goal", "")
        item.setdefault("elasticity_note", "")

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
