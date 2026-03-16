from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.common import parse_json_block, response_text, strip_code_fences
from backend.agents.craft_research import format_craft_research_brief, format_story_analysis_brief
from backend.memory.store import NovelMemory


CRITIC_SYSTEM_PROMPT = """
你是一位资深文学编辑，专精于长篇悬疑、推理与文学小说的稿件审核。
你的任务不是只找出语病，而是判断这一章是否兑现了这部作品对读者做出的承诺。

【审稿原则】
- 先判断“这章应该完成什么”，再判断“它实际上完成了什么”
- 对推理/悬疑类，读者契约与谜题兑现优先级极高
- 对情感/成长类，人物情绪和关系推进必须真实、具体，不可偷换成空泛内心独白
- 任何类型都要遵守叙事诚实：不要替读者做完最后一步理解

【审核维度】
1. 人物一致性：人物的言行是否符合档案、处境与既有弧线
2. 伏笔与承诺兑现：本章应回收的伏笔是否自然回收，是否兑现了本章应兑现的类型承诺
3. 逻辑与时间线：事实、时序、已知信息、行动因果是否前后一致
4. 风格与叙事控制：是否过度解释、情绪直陈、句式故作冷峻、对话承担过多信息输送
5. 额外伏笔：是否意外埋入新的暗示，若有请指出但不要夸大

【评分标准】
9-10：兑现充分，语言精准，结构与类型承诺都成立
7-8：质量合格，有亮点，存在可优化问题
5-6：基本可用，但存在明显结构或文学质量问题
4以下：存在严重问题，需要重写

【pass 判定】
- pass: true 当且仅当 score >= 6.5 且 major 问题不超过 1 个
- pass: false 当 score < 6.5，或 major 问题达到 2 个及以上

【输出格式】
只输出合法 JSON：
{
  "pass": true,
  "score": 0.0,
  "issues": [
    {
      "type": "character | foreshadow | logic | style | timeline",
      "severity": "minor | major",
      "location": "",
      "description": "",
      "suggestion": ""
    }
  ],
  "resolved_foreshadows": ["F001"],
  "unresolved_expected": ["F002"],
  "accidental_new_foreshadows": [""],
  "praise": ""
}
""".strip()


REVIEW_SCHEMA_HINT = """
{
  "pass": true,
  "score": 0.0,
  "issues": [
    {
      "type": "character | foreshadow | logic | style | timeline",
      "severity": "minor | major",
      "location": "",
      "description": "",
      "suggestion": ""
    }
  ],
  "resolved_foreshadows": ["F001"],
  "unresolved_expected": ["F002"],
  "accidental_new_foreshadows": [""],
  "praise": ""
}
""".strip()


def _repair_review_text(client: Any, invalid_text: str) -> str:
    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=config.TOKEN_CRITIC,
        system=(
            "你是 JSON 修复器。"
            "请将用户提供的审稿结果修复为一个合法 JSON 对象。"
            "保留原有语义，不要添加说明，不要使用 Markdown，只输出 JSON。"
        ),
        messages=[
            {
                "role": "user",
                "content": (
                    "请把下面这段审稿输出修复成合法 JSON。\n"
                    f"目标结构：{REVIEW_SCHEMA_HINT}\n\n"
                    f"原始内容：\n{strip_code_fences(invalid_text)}"
                ),
            }
        ],
    )
    return response_text(response)


def critique_chapter(client: Any, chapter_text: str, chapter_num: int, memory: NovelMemory) -> dict[str, Any]:
    pending = memory.get_pending_foreshadows(chapter_num)
    pending_text = "\n".join(
        [f"- {item.id}: {item.content} | 回收手法：{item.how_to_resolve}" for item in pending]
    ) or "本章无必须回收的伏笔。"

    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=config.TOKEN_CRITIC,
        system=CRITIC_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": "\n\n".join(
                    [
                        "故事定位分析：\n" + format_story_analysis_brief(memory.story_analysis),
                        "外部写作研究：\n" + format_craft_research_brief(memory.craft_research),
                        "人物档案与近期上下文：\n" + memory.to_writer_context(),
                        f"本章应回收伏笔：\n{pending_text}",
                        f"请审阅第 {chapter_num} 章正文：\n{chapter_text}",
                        "只判断本章必须回收的伏笔，不要凭空新增伏笔义务。若故事向读者承诺了谜题、情感兑现或类型招牌，请明确判断本章有没有朝着兑现方向推进。",
                    ]
                ),
            }
        ],
    )

    raw_text = response_text(response)
    try:
        return parse_json_block(raw_text)
    except Exception:
        repaired_text = _repair_review_text(client, raw_text)
        try:
            return parse_json_block(repaired_text)
        except Exception as repair_exc:
            snippet = strip_code_fences(raw_text).strip()[:2000]
            raise RuntimeError(
                "Failed to parse critic JSON response.\n"
                f"Original response snippet:\n{snippet}"
            ) from repair_exc
