from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.common import parse_json_block, response_text, strip_code_fences
from backend.agents.craft_research import format_craft_research_brief, format_story_analysis_brief
from backend.memory.store import NovelMemory


CRITIC_SYSTEM_PROMPT = """
你是一位在顶级出版社工作多年的资深文学编辑，专精于长篇悬疑、推理与文学小说的审稿。
你的任务不是只找语病，而是判断这一章是否兑现了这部作品对读者做出的承诺。

【审稿哲学】
- 先判断“这章应该完成什么”，再判断“它实际上完成了什么”
- 不只检查文字是否顺，还要检查人物、线索、物理逻辑与常识是否成立
- 对推理/悬疑类，公平投放线索、谜题兑现和常识自洽优先级极高
- 对所有类型，都要遵守叙事诚实：不要替读者做完最后一步理解

【审核维度】
1. 人物一致性
- 人物言行是否符合既有档案、处境、关系张力与人物弧线
- 特别检查：高智商人物是否突然降智，谨慎人物是否无理由犯低级错误，胆怯人物是否无铺垫地做出极高风险决定

2. 伏笔与承诺兑现
- 本章应回收的伏笔是否出现
- 回收方式是否自然，还是靠解释、回忆杀、作者提示来硬性兑现
- 本章是否朝着作品既定的类型承诺推进，例如谜题、情感弧线、真相揭示、关系变化

3. 逻辑与时间线
- 事实、时间、空间位置、因果链条是否前后一致
- 人物不能知道自己尚未得知的信息
- 章节内的行动顺序与线索出现顺序必须自洽

4. 文风与叙事控制
- 是否过度解释、情绪直陈、句式故作“冷峻”或“文学性”
- 是否通过人物对话传递本该由场景承载的信息
- 是否在动作之后立刻补一句总结，削弱了场景本身的力量

5. 智商与常识（Sanity Check）
- 专门检查物理逻辑：例如衣物干湿变化、伤口位置、血迹流向、门窗锁闭方式、距离与时间是否合理
- 专门检查行为逻辑：人物是否做出违背其智商设定、经验常识或求生本能的举动
- 对密室、不可能犯罪、药物、天气、监控、现场痕迹等要格外严格
- 若一个关键情节只有在“所有人都忽然变笨”或“现实规律短暂失效”时才成立，应判为 major

6. AI 痕迹审计（Anti-AI Smell）
- 检查逻辑衔接：是否出现“此外”“总之”“综上所述”等非小说用语
- 检查翻译腔：句式是否过于工整，是否堆叠“一个……的……样子的……”这类多重定语
- 检查词汇丰富度：是否反复使用“微微”“缓缓”“突然”等 AI 常用副词
- 若逻辑衔接词过多、整体像总结报告或提纲，应判为 major
- 若只是个别句子读起来像翻译腔，可判为 minor

7. 意外新增的暗示
- 本章是否无意中埋入了蓝图外的新伏笔或误导
- 如有，请指出，但不要把一切有趣细节都算成伏笔

【评分标准】
9-10：兑现充分，语言精准，逻辑稳固，类型承诺与文学性兼具
7-8：质量合格，有亮点，有少量可优化问题
5-6：基本可用，但存在明显结构、逻辑或文风问题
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
            "你是一个 JSON 修复器。"
            "请把用户提供的审稿结果修复为合法 JSON 对象。"
            "保留原有语义，不要补充解释，不要使用 Markdown，只输出 JSON。"
        ),
        messages=[
            {
                "role": "user",
                "content": (
                    "请把下面这段审稿输出修复成合法 JSON。\n"
                    f"目标结构：\n{REVIEW_SCHEMA_HINT}\n\n"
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
                        (
                            "请特别执行一次“智商与常识”审计："
                            "检查密室锁法、伤口/痕迹位置、天气与衣物状态、距离与时间、"
                            "药物与现场反应是否合理；同时检查人物行为是否符合其智商、经验与处境。"
                        ),
                        "只判断本章必须回收的伏笔，不要凭空新增伏笔义务。",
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
