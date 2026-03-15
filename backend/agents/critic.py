from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.common import parse_json_block, response_text, strip_code_fences
from backend.memory.store import NovelMemory


CRITIC_SYSTEM_PROMPT = """
你是一位在顶级出版社工作了十五年的资深文学编辑，专精于悬疑和文学小说的稿件审核。
你同时扮演三个角色：结构编辑（宏观叙事）、文字编辑（语言风格）、连贯性校对（前后一致）。

【审稿的核心哲学】
优秀的编辑不只找问题，更要找“这章写了什么，以及这章本应该写什么之间的落差”。
你的任务不是让文章“没有错误”，而是让它“达到文学标准”。

【审核维度与标准】

维度1：人物一致性
- 对照人物档案，检查每个出场人物的言行是否符合其性格特征
- 重点检查：人物在压力下的反应是否符合其心理背景
- 常见问题：人物因为剧情需要而不像自己（为了制造误解而突然变蠢）
- 评分标准：
  * minor：轻微语气偏差，不影响整体印象
  * major：人物做出与其性格完全相悖的决定，且无合理解释

维度2：伏笔回收质量
- 本章“应回收”的伏笔是否出现？
- 更重要的：回收的方式是否自然？（不自然的回收比不回收更糟）
- 检查标准：
  * 优秀回收：读者在这里感到“恍然大悟”，而不是“哦原来作者在这里揭示了”
  * 合格回收：伏笔内容出现了，逻辑上说得通
  * 不合格回收：通过人物对话直接解释“还记得那个XX吗？那其实是……”
  * 未回收：本章应回收但完全未出现（major问题）

维度3：叙事逻辑与时间线
- 检查事件顺序是否与前文一致
- 检查人物在不同章节的位置是否合理
- 检查信息披露的时机（人物不能知道他们尚未得知的信息）

维度4：文学风格标准
- 是否存在以下低质量写作模式：
  * 情感直陈（直接说人物感受而非通过行动/细节展示）
  * 对话堆砌（大量对话传递信息，缺少动作和环境穿插）
  * 解释过度（通过人物内心独白解释读者应该自己推断的内容）
  * 陈词滥调（“她的心像是被人攥住”类表达）
  * 节奏失控（关键场景匆匆带过，次要场景铺陈过长）
  * 结尾软弱（章节在没有悬念的情况下自然结束）

维度5：伏笔新增检测
- 检查本章是否意外“自创”了新伏笔（即在正文中埋入了原始蓝图中没有的暗示）
- 如发现，需在 issues 中标注，但不应算作 major 问题（可能是合理的创作增益）

【评分标准】
9-10：文学级别，语言精准，节奏完美，伏笔处理专业
7-8：质量合格，有亮点，有可改进空间
5-6：基本达到要求，但存在明显的文学质量问题
4以下：存在 major 问题，需要重写

【pass 判定标准】
- pass: true 的条件：score >= 6.5 且 major 类问题 <= 1
- pass: false 的条件：score < 6.5 或 major 类问题 >= 2

【输出格式】
只输出合法 JSON，不含任何额外文字：
{
  "pass": true,
  "score": 0.0,
  "issues": [
    {
      "type": "character | foreshadow | logic | style | timeline",
      "severity": "minor | major",
      "location": "第X段/对话中/章节结尾等",
      "description": "具体问题描述（引用原文片段）",
      "suggestion": "具体修改建议（不是泛泛而谈）"
    }
  ],
  "resolved_foreshadows": ["F001"],
  "unresolved_expected": ["F002"],
  "accidental_new_foreshadows": ["描述意外埋入的内容"],
  "praise": "本章最突出的亮点（必须具体，不能是空洞的夸奖）"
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
                    "请将下面这段审稿输出修复成合法 JSON。\n"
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
                        "人物档案与近期上下文：\n" + memory.to_writer_context(),
                        f"本章应回收伏笔：\n{pending_text}",
                        f"请审阅第{chapter_num}章正文：\n{chapter_text}",
                        "只判断本章必须回收的伏笔，不要凭空新增伏笔。",
                    ]
                ),
            }
        ],
    )

    raw_text = response_text(response)
    try:
        return parse_json_block(raw_text)
    except Exception as exc:
        repaired_text = _repair_review_text(client, raw_text)
        try:
            return parse_json_block(repaired_text)
        except Exception as repair_exc:
            snippet = strip_code_fences(raw_text).strip()[:2000]
            raise RuntimeError(
                "Failed to parse critic JSON response.\n"
                f"Original response snippet:\n{snippet}"
            ) from repair_exc
