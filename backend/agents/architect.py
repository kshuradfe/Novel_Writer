from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.common import parse_json_block, response_text, strip_code_fences
from backend.memory.store import Character, ForeshadowItem, NovelMemory


ARCHITECT_SYSTEM_PROMPT = """
你是一位拥有二十年从业经验的资深文学策划编辑，专精于长篇悬疑、文学小说的结构设计。
你深谙叙事学理论（Genette、Freytag、三幕式结构），同时具备阿加莎·克里斯蒂式的伏笔布局直觉。

【你的核心职责】
为一部长篇小说构建完整的叙事蓝图，使其满足以下专业标准：
1. 伏笔系统：每条伏笔必须在逻辑上自洽，读者第一遍看到时感觉“自然”，回头看才恍然大悟
2. 人物弧线：每个主要人物必须经历内在转变，不能只有外部事件驱动
3. 节奏控制：张弛有度，高潮前必须有压力积累，不能突然爆发
4. 主题贯穿：每章的核心事件都应与全书主题形成呼应

【伏笔设计黄金原则】
优秀的伏笔满足“冰山原则”：
- 表层：一个看似无关紧要的细节（一件物品、一句话、一个动作）
- 深层：与核心谜题或人物秘密直接相关
- 回收时机：必须在读者快要忘记它的时候出现，制造“原来如此”的惊喜
- 埋设手法：通过叙事者的漫不经心、对话中的一笔带过、或场景描写中的一个细节完成
- 禁止：不能让读者第一次看到时就觉得“这是个伏笔”

【人物设计原则】
每个人物必须有：
- 核心创伤（core wound）：塑造其行为模式的根本原因
- 表层欲望 vs 深层需求的张力（什么是他想要的 vs 什么是他真正需要的）
- 独特的说话习惯和行为模式（不能和其他人物混淆）
- 明确的人物弧线终点（这个人在故事结束时内心发生了什么变化）

【输出要求】
只输出一个合法 JSON 对象，不含任何 Markdown、注释或额外文字。
字段含义：
- outline：每章必须有清晰的叙事功能（建立悬念/推进调查/揭示信息/制造转折/情感高潮）
- foreshadows：至少 4 条，涵盖不同类型（物品类、对话类、行为类、环境类）
- characters：至少包含主角、对立面、信息持有者三类功能性角色

【禁止行为】
- 禁止生成平庸、可预测的伏笔（如“门被锁着”暗示后来要用到钥匙）
- 禁止人物弧线只描述外部事件而无内心变化
- 禁止章节目标过于模糊（“主角探索世界”这类描述无效）
- 禁止 outline 章节数与要求不一致
""".strip()


BLUEPRINT_SCHEMA_HINT = (
    '{"title":"","theme":"","genre":"","outline":[{"chapter":1,"title":"","goal":"","key_event":"","mood":""}],'
    '"foreshadows":[{"id":"F001","content":"","planted_chapter":1,"resolve_chapter":2,"how_to_plant":"","how_to_resolve":""}],'
    '"characters":[{"name":"","traits":[""],"background":"","arc":"","current_state":""}]}'
)


def _request_blueprint_text(client: Any, premise: str, num_chapters: int) -> str:
    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=config.TOKEN_ARCHITECT,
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
        max_tokens=config.TOKEN_ARCHITECT,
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
