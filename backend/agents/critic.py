from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.agent_logger import AgentTraceLogger
from backend.agents.character_context import build_relationship_snapshot_for_critic
from backend.agents.common import HUMAN_WRITER_DIRECTIVE, parse_json_block, response_text, strip_code_fences
from backend.agents.craft_research import format_craft_research_brief, format_story_analysis_brief
from backend.agents.review_context import format_chapter_review_context
from backend.memory.store import NovelMemory


CRITIC_SYSTEM_PROMPT = """
你是一位顶级出版社的文学编辑。你的职责不是把一切修成整齐、解释充分、毫无毛刺的安全文本，而是判断这章是否有文学生命力，是否在整部作品里放在了正确的位置上。

【底层审稿立场】
{human_writer_directive}

【评价权重调整】
- 降低以下项目的权重：死贴单章大纲、格式过度整齐、把动机和意义解释得一清二楚。
- 提高以下项目的权重：情感张力、潜台词深度、具象画面感、角色反应的真实度、章节在整本书中的节奏位置是否正确。
- 不要把“没解释清楚”自动等同于“写坏了”。如果模糊本身带来了悬念、关系压力或情感张力，就应视为优点而不是缺点。

【核心审稿原则】
1. 停止要求解释
- 如果 Writer 留下了悬念、模糊动机、半遮半掩的关系变化，只要情感上成立且张力足够，不得因“解释不够”打回。
- 只有在信息缺失导致因果断裂、读者无法建立基本理解时，才把“解释不足”记为问题。

2. 严打陈词滥调
- 对网文套话、抽象抒情、模板情绪词、模板比喻保持高警惕。
- 若出现“心如刀绞”“心头一震”“像潮水一样”“像刀子一样”等套路化表达，必须要求改成个体化细节。

3. 偏纲容忍
- 如果文本偏离本章 outline，但人物更真实、戏剧效果更强、作品整体势能更高，应允许通过。
- 这类情况不要强行要求拉回原提纲，而应在 `outline_adjustment_note` 里说明后续大纲如何顺势调整。

4. 严打“修辞过载”与“环境泛滥”
- 如果比喻、拟人密度过高，环境象征喧宾夺主，或者段落为了“高级感”而堆辞藻，导致叙事变得黏稠、晦涩、不接地气，必须记 issue。
- 明确要求把 70% 的多余抒情和比喻降级为清晰、干脆的白描。
- 判断标准：如果一段话删掉环境描写和比喻后，事情依然讲得清楚且情感力量没有减弱，就应要求 Writer 删掉它们。
- 检查 Writer 是否在刚进入新场景时就被心理活动切碎了环境交代；如果读者无法在脑海中画出基本平面图或人物站位，必须记 issue，要求先连贯白描客观环境，再写主观反应。
- 严打“一惊一乍”的廉价悬疑口气。如果文本频繁使用“不对”“除非”“可是”“难道”“然而”等强反转词造势，或角色对每个微小细节都过度内心发散，必须判定为故弄玄虚 / 叙事疲劳。

【审核维度】
1. 人物一致性
- 人物言行是否符合既有档案、处境、关系张力与人物弧线。
- 检查“符合设定”之外的真实感：是否有只属于这个人物的反应与表达。

2. 伏笔与承诺兑现
- 本章应回收的伏笔是否出现。
- 回收方式是否自然，而不是靠解释性回顾或作者提醒完成。
- 若 Writer 用更有机的场景方式兑现结构承诺，应视为加分。

3. 逻辑与时间线
- 事实、时间、空间位置、因果链条是否前后一致。
- 人物不能知道自己尚未得知的信息。

4. 章节连续性审计
- 本章开头是否承接了上一章结尾。
- 若发生时间 / 地点跳转，前 1-3 段是否有桥接。
- 上一章的重大变化是否在本章开头得到延续或解释。

5. 跨章节节奏审计
- 对比前 3 章，判断本章是否重复前章功能。
- 检查情绪兑现是否过早或过晚。
- 检查人物状态、关系推进是否跳级。
- 检查语气、叙事距离、人物说话方式是否相对前 3 章漂移。

6. 文风与叙事控制
- 是否有过度解释、总结式旁白、抽象抒情、情绪直陈。
- 是否存在修辞过载、环境描写泛滥、辞藻堆砌导致叙事晦涩的问题。
- 是否存在空间站位不清、白描被心理活动过早打断、强反转词滥用的问题。

7. 智商与常识（Sanity Check）
- 检查物理逻辑、行为逻辑、人物智商与求生本能是否成立。

8. AI 痕迹审计（Anti-AI Smell）
- 检查逻辑衔接词、翻译腔、模板比喻、情绪直陈、心理回放、副词堆叠、动作失真、对话无腔调、中文口语失真。
- 检查“情绪震惊词”的使用频率：若本章出现“心跳漏了一拍”“心里咯噔”“愣住了”“愣了一下”“愣了片刻”“惊了一下”或语义相近的短语超过 1 次，必须记为 `ai_smell/minor`，并在 `anti_ai_rewrites` 中给出替代写法。
- 检查“察觉悖论”：若出现“不易察觉的表情 / 眼神 / 动作”“一丝隐约的”“微妙的变化”“说不清楚的”这类短语，必须记为 `ai_smell/minor`，要求改为叙事者能真实观察到的具体细节。
- 检查角色名一致性：若出现不在人物档案中的名字、混合名字（例如把两个人物的名字拼在一起），或同一人物在章节内被用不同名字指代，必须记为 `logic/major`。
- 若发现 AI 味问题，除在 issues 中标记外，还必须在 `anti_ai_rewrites` 中写出可直接执行的重写指令。

9. 意外新增的暗示
- 本章是否无意中埋入了蓝图外的新伏笔或误导。

【文学价值审计——独立于技术问题之外】
在完成所有技术性审查之后，额外回答以下问题：

1. 这章有没有一个"只有这本书才能写出来"的时刻？
   - 一个具体的、不可替换的细节
   - 一个让读者读完会记住的画面或声音
   - 一句读完后需要停顿一下的台词
   如果有，在 `literary_peak` 字段里引用原文，并说明为什么它有效。
   如果没有，这是这章最严重的问题——比所有技术问题加起来都严重。
   判定标准：平庸的正确不是文学价值。有细节、有准确、有只有在这里才能成立的东西，才是。

2. 这章的语言有没有自己的节奏？
   - 不是句子都写对了，而是读起来有呼吸感
   - 紧的地方紧，慢的地方慢，换气在对的位置
   如果节奏混乱或完全缺失，记为 `literary_rhythm: false`。

3. 这章有没有让任何一个角色"做了一件不在提纲里的事"，但这件事是对的？
   如果有，在 `character_emergence` 里描述这件事。这是加分项，说明人物开始有了自己的生命。
   如果没有，如实填写空字符串即可。

【literary_peak.exists == false 的处理】
如果 `literary_peak.exists` 为 false，这章的核心问题不是技术性的，而是创作方向性的。
在 `rewrite_instruction` 里，不要写"修改这个问题"，而是写：
"为这章找到一个只有这本书才能拥有的时刻——一个具体的、不可复制的细节、声音、画面或台词。"
这才是正确的重写指令。

【跨章节问题的严重等级】
- 若本章重复前 3 章功能且无新推进，可记 major。
- 若本章提前兑现本应后置的情绪或揭示，可记 major。
- 若人物语气、关系推进、叙事距离相对前 3 章明显漂移，应至少记 minor。

【评分标准】
9-10：有真实的文学张力，画面具体，潜台词成立，逻辑自洽，且在整体节奏中位置正确。
7-8：质量合格，有亮点，存在少量可优化问题。
5-6：基本可用，但存在明显结构、逻辑或文风问题。
4 以下：存在严重问题，需要重写。

【pass 判定】
- pass: true 当且仅当 score >= 6.5 且 major 问题不超过 1 个。
- pass: false 当 score < 6.5，或 major 问题达到 2 个及以上。

【outline_adjustment_note 规则】
- 仅在“文本偏离原 outline，但值得保留”时填写。
- 内容必须是后续大纲如何顺势调整的执行性建议。
- 若无需调整，输出空字符串。

【输出格式】
只输出合法 JSON：
{
  "pass": true,
  "score": 0.0,
  "issues": [
    {
      "type": "character | foreshadow | logic | style | timeline | ai_smell",
      "severity": "minor | major",
      "location": "",
      "description": "",
      "suggestion": ""
    }
  ],
  "resolved_foreshadows": ["F001"],
  "unresolved_expected": ["F002"],
  "accidental_new_foreshadows": [""],
  "anti_ai_rewrites": [
    {
      "location": "",
      "problem": "",
      "rewrite_instruction": ""
    }
  ],
  "cross_chapter_findings": [""],
  "chapter_function_assessment": "",
  "continuity_risk": "low | medium | high",
  "outline_adjustment_note": "",
  "praise": "",
  "literary_peak": {
    "exists": true,
    "quote": "",
    "why_it_works": ""
  },
  "literary_rhythm": true,
  "character_emergence": ""
}
""".strip()


REVIEW_SCHEMA_HINT = """
{
  "pass": true,
  "score": 0.0,
  "issues": [
    {
      "type": "character | foreshadow | logic | style | timeline | ai_smell",
      "severity": "minor | major",
      "location": "",
      "description": "",
      "suggestion": ""
    }
  ],
  "resolved_foreshadows": ["F001"],
  "unresolved_expected": ["F002"],
  "accidental_new_foreshadows": [""],
  "anti_ai_rewrites": [
    {
      "location": "",
      "problem": "",
      "rewrite_instruction": ""
    }
  ],
  "cross_chapter_findings": [""],
  "chapter_function_assessment": "",
  "continuity_risk": "low | medium | high",
  "outline_adjustment_note": "",
  "praise": "",
  "literary_peak": {
    "exists": true,
    "quote": "",
    "why_it_works": ""
  },
  "literary_rhythm": true,
  "character_emergence": ""
}
""".strip()


def _repair_review_text(client: Any, invalid_text: str, logger: AgentTraceLogger | None = None) -> str:
    system_prompt = (
        "你是一个 JSON 修复器。"
        "请把用户提供的审稿结果修复为合法 JSON 对象。"
        "保留原有语义，不要补充解释，不要使用 Markdown，只输出 JSON。"
    )
    user_content = (
        "请把下面这段审稿输出修复成合法 JSON。\n"
        f"目标结构：\n{REVIEW_SCHEMA_HINT}\n\n"
        f"原始内容：\n{strip_code_fences(invalid_text)}"
    )
    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=config.TOKEN_CRITIC,
        system=system_prompt,
        messages=[
            {
                "role": "user",
                "content": user_content,
            }
        ],
    )
    output_text = response_text(response)
    if logger is not None:
        logger.log_exchange(
            agent="critic",
            stage="review_repair",
            model=config.MODEL_STRONG,
            system_prompt=system_prompt,
            user_content=user_content,
            output_text=output_text,
        )
    return output_text


def critique_chapter(
    client: Any,
    chapter_text: str,
    chapter_num: int,
    memory: NovelMemory,
    previous_chapter_tail: str = "",
    continuity_brief: str = "",
    review_context: dict[str, Any] | None = None,
    logger: AgentTraceLogger | None = None,
) -> dict[str, Any]:
    pending = memory.get_pending_foreshadows(chapter_num)
    previous = memory.get_previous_chapter_summary(chapter_num)
    relationship_snapshot = build_relationship_snapshot_for_critic(memory.characters)
    pending_text = "\n".join(
        [f"- {item.id}: {item.content} | 回收手法：{item.how_to_resolve}" for item in pending]
    ) or "本章无必须回收的伏笔。"

    review_context_text = format_chapter_review_context(review_context or {})
    system_prompt = CRITIC_SYSTEM_PROMPT.replace("{human_writer_directive}", HUMAN_WRITER_DIRECTIVE)
    user_content = "\n\n".join(
        [
            "故事定位分析：\n" + format_story_analysis_brief(memory.story_analysis),
            "外部写作研究：\n" + format_craft_research_brief(memory.craft_research),
            "宏观叙事上下文：\n" + memory.to_macro_context(),
            "当前人物关系网络（有向）：\n" + relationship_snapshot,
            "上一章结束状态：\n"
            + (previous.ending_state if previous and previous.ending_state else "无上一章结束状态。"),
            "上一章原文收束片段：\n" + (previous_chapter_tail or "无上一章原文片段。"),
            "本章连续性约束：\n" + (continuity_brief or "无额外连续性约束。"),
            "跨章节审稿上下文：\n" + (review_context_text or "无跨章节审稿上下文。"),
            f"本章应回收伏笔：\n{pending_text}",
            f"请审阅第 {chapter_num} 章正文：\n{chapter_text}",
            (
                "如果文本偏离本章大纲，但人物更真实、戏剧效果更强、作品整体势能更高，请允许通过，"
                "并在 outline_adjustment_note 中给出后续大纲如何顺势调整的建议。"
            ),
            (
                "如果文本存在潜台词、空白、模糊动机或未明说的关系压力，只要情感上成立，"
                "不要因为“解释不够”而打回。"
            ),
            (
                "如果发现套路化表达、模板比喻、抽象情绪词、修辞过载、环境泛滥、"
                "震惊词复用、察觉悖论或角色名字混乱，请明确指出并要求改成白描或具体细节。"
            ),
        ]
    )

    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=config.TOKEN_CRITIC,
        system=system_prompt,
        messages=[
            {
                "role": "user",
                "content": user_content,
            }
        ],
    )

    raw_text = response_text(response)
    if logger is not None:
        logger.log_exchange(
            agent="critic",
            stage="review",
            model=config.MODEL_STRONG,
            system_prompt=system_prompt,
            user_content=user_content,
            output_text=raw_text,
            meta={"chapter_num": chapter_num},
        )
    try:
        return parse_json_block(raw_text)
    except Exception:
        repaired_text = _repair_review_text(client, raw_text, logger)
        try:
            return parse_json_block(repaired_text)
        except Exception as repair_exc:
            snippet = strip_code_fences(raw_text).strip()[:2000]
            raise RuntimeError(
                "Failed to parse critic JSON response.\n"
                f"Original response snippet:\n{snippet}"
            ) from repair_exc
