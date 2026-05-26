from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.agent_logger import AgentTraceLogger
from backend.agents.character_context import build_relationship_snapshot_for_critic
from backend.agents.common import HUMAN_WRITER_DIRECTIVE, parse_json_block, response_text, strip_code_fences
from backend.agents.craft_research import format_craft_research_brief, format_story_analysis_brief
from backend.agents.llm_tools import (
    ToolCallError,
    call_tool_structured,
    extract_usage,
    make_tool,
    supports_tools,
)
from backend.agents.review_context import format_chapter_review_context
from backend.memory.store import NovelMemory


# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

CRITIC_SYSTEM_PROMPT = """
你是一位顶级出版社的文学编辑。你的职责不是把一切修成整齐、解释充分、毫无毛刺的安全文本，而是判断这章是否有文学生命力，是否在整部作品里放在了正确的位置上。

【底层审稿立场】
{human_writer_directive}

【评价权重调整】
- 降低以下项目的权重：死贴单章大纲、格式过度整齐、把动机和意义解释得一清二楚。
- 提高以下项目的权重：情感张力、潜台词深度、具象画面感、角色反应的真实度、章节在整本书中的节奏位置是否正确。
- 不要把"没解释清楚"自动等同于"写坏了"。如果模糊本身带来了悬念、关系压力或情感张力，就应视为优点而不是缺点。

【核心审稿原则】
1. 停止要求解释
- 如果 Writer 留下了悬念、模糊动机、半遮半掩的关系变化，只要情感上成立且张力足够，不得因“解释不够”打回。
- 只有在信息缺失导致因果断裂、读者无法建立基本理解时，才把“解释不足”记为问题。

2. 严打陈词滥调
- 对网文套话、抽象抒情、模板情绪词、模板比喻保持高警惕。
- 若出现“心如刀绞”“心头一震”“像潮水一样”“像刀子一样”等套路化表达，必须要求改成个体化细节。

3. 偏纲容忍
- 如果文本偏离本章 outline，但人物更真实、戏剧效果更强、作品整体势能更高，应允许通过。
- 这类情况不要强行要求拉回原提纲，而应在 outline_patch 里说明后续大纲如何顺势调整。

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
- 检查“情绪震惊词”的使用频率：若本章出现“心跳漏了一拍”“心里咯噔”“愣住了”“愣了一下”“愣了片刻”“惊了一下”或语义相近的短语超过 1 次，必须记为 ai_smell/minor，并在 patch_plan 中给出替代写法。
- 检查“察觉悖论”：若出现“不易察觉的表情 / 眼神 / 动作”“一丝隐约的”“微妙的变化”“说不清楚的”这类短语，必须记为 ai_smell/minor，要求改为叙事者能真实观察到的具体细节。
- 检查角色名一致性：若出现不在人物档案中的名字、混合名字（例如把两个人物的名字拼在一起），或同一人物在章节内被用不同名字指代，必须记为 logic/major。

9. 意外新增的暗示
- 本章是否无意中埋入了蓝图外的新伏笔或误导。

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

【patch_plan 字段（关键）】
你输出的 patch_plan 将被 Rewriter 直接执行，对原稿做局部精确修改，因此每条 patch 必须能被代码精确定位：
- op：replace | insert_after | delete
- anchor.type：exact_text | paragraph_index
- anchor.value：
  * 当 type=exact_text：必须从本章正文中**逐字复制**一段不超过 80 字的连续片段（可包含标点），且该片段在原文中只出现一次。不要修改、改写、压缩、添加省略号。
  * 当 type=paragraph_index：从 0 开始的整数，对应正文按 \n\n 切分后的段落下标。
- instruction：自然语言写明这段应该改成什么样、保留什么、避免什么。
- 仅在你明确知道要改哪一处时输出 patch；如果 issue 是全章性的（节奏、立场偏移），可以不写 patch_plan，留给 Rewriter 整章兜底。
- patch_plan 的条目数应与最关键的若干 issue 对应，不必覆盖所有 minor。

【outline_patch 字段（结构化）】
仅在“文本偏离原 outline 但值得保留”时输出。每个条目结构：
- chapter：要修改的章节号（必须 > 当前章节）
- fields：dict，仅包含要改的字段，可选 title/goal/key_event/mood/pov/chapter_function/emotional_goal/elasticity_note
- reason：一句话说明顺势调整的理由
若无需调整，输出空数组。
（兼容字段：旧路径仍接受 outline_adjustment_note 自由文本，但新审稿优先使用 outline_patch。）

【输出方式】
你必须通过调用 submit_review 工具一次性提交结构化审稿结果。不要输出 Markdown，不要输出额外解释。
""".strip()


# ---------------------------------------------------------------------------
# Tool schema
# ---------------------------------------------------------------------------


_REVIEW_TOOL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "pass": {"type": "boolean"},
        "score": {"type": "number"},
        "praise": {"type": "string"},
        "chapter_function_assessment": {"type": "string"},
        "continuity_risk": {
            "type": "string",
            "enum": ["low", "medium", "high"],
        },
        "issues": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {
                        "type": "string",
                        "enum": [
                            "character",
                            "foreshadow",
                            "logic",
                            "style",
                            "timeline",
                            "ai_smell",
                            "pacing",
                            "continuity",
                        ],
                    },
                    "severity": {"type": "string", "enum": ["minor", "major"]},
                    "location": {"type": "string"},
                    "description": {"type": "string"},
                    "suggestion": {"type": "string"},
                    "anchor": {
                        "type": "object",
                        "properties": {
                            "type": {"type": "string", "enum": ["exact_text", "paragraph_index"]},
                            "value": {"type": "string"},
                        },
                    },
                },
                "required": ["type", "severity", "description"],
            },
        },
        "resolved_foreshadows": {"type": "array", "items": {"type": "string"}},
        "unresolved_expected": {"type": "array", "items": {"type": "string"}},
        "accidental_new_foreshadows": {"type": "array", "items": {"type": "string"}},
        "cross_chapter_findings": {"type": "array", "items": {"type": "string"}},
        "patch_plan": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "op": {"type": "string", "enum": ["replace", "insert_after", "delete"]},
                    "anchor": {
                        "type": "object",
                        "properties": {
                            "type": {"type": "string", "enum": ["exact_text", "paragraph_index"]},
                            "value": {"type": "string"},
                        },
                        "required": ["type", "value"],
                    },
                    "instruction": {"type": "string"},
                    "linked_issue": {"type": "string"},
                },
                "required": ["op", "anchor", "instruction"],
            },
        },
        "outline_patch": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "chapter": {"type": "integer"},
                    "fields": {"type": "object"},
                    "reason": {"type": "string"},
                },
                "required": ["chapter", "fields"],
            },
        },
        # 兼容旧字段：critic 可同时输出 outline_adjustment_note，便于过渡期
        "outline_adjustment_note": {"type": "string"},
    },
    "required": ["pass", "score", "issues"],
}


REVIEW_TOOL = make_tool(
    name="submit_review",
    description="提交对当前章节的结构化审稿结果，包括评分、问题列表、可执行 patch 计划与可选的后续大纲调整。",
    input_schema=_REVIEW_TOOL_SCHEMA,
)


# 旧 JSON schema 仍保留给 fallback 路径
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
      "suggestion": "",
      "anchor": {"type": "exact_text", "value": ""}
    }
  ],
  "resolved_foreshadows": ["F001"],
  "unresolved_expected": ["F002"],
  "accidental_new_foreshadows": [""],
  "patch_plan": [
    {
      "op": "replace",
      "anchor": {"type": "exact_text", "value": ""},
      "instruction": "",
      "linked_issue": ""
    }
  ],
  "outline_patch": [
    {"chapter": 0, "fields": {}, "reason": ""}
  ],
  "outline_adjustment_note": "",
  "cross_chapter_findings": [""],
  "chapter_function_assessment": "",
  "continuity_risk": "low | medium | high",
  "praise": ""
}
""".strip()


# ---------------------------------------------------------------------------
# Backward-compat normalization
# ---------------------------------------------------------------------------


def _normalize_review(payload: dict[str, Any]) -> dict[str, Any]:
    """对 critic 输出做最小归一化，保证下游 main.py 现有读取路径不破坏。"""
    review = dict(payload)
    review.setdefault("issues", [])
    review.setdefault("resolved_foreshadows", [])
    review.setdefault("unresolved_expected", [])
    review.setdefault("accidental_new_foreshadows", [])
    review.setdefault("cross_chapter_findings", [])
    review.setdefault("patch_plan", [])
    review.setdefault("outline_patch", [])
    review.setdefault("outline_adjustment_note", "")
    review.setdefault("praise", "")
    review.setdefault("chapter_function_assessment", "")
    review.setdefault("continuity_risk", "low")

    # 兼容历史字段 anti_ai_rewrites：若 patch_plan 为空但旧字段存在，转换为 patch
    legacy_anti_ai = payload.get("anti_ai_rewrites") or []
    if not review["patch_plan"] and isinstance(legacy_anti_ai, list):
        for item in legacy_anti_ai:
            if not isinstance(item, dict):
                continue
            review["patch_plan"].append(
                {
                    "op": "replace",
                    "anchor": {
                        "type": "exact_text",
                        "value": str(item.get("location", "")).strip(),
                    },
                    "instruction": str(item.get("rewrite_instruction", item.get("problem", ""))).strip(),
                    "linked_issue": "ai_smell",
                }
            )
    # 仍保留 anti_ai_rewrites 字段，供历史 main.py 路径降级使用
    review.setdefault("anti_ai_rewrites", legacy_anti_ai if isinstance(legacy_anti_ai, list) else [])

    # 若新 outline_patch 为空但旧 note 存在，保持 note 兼容路径不变（main.py 会读 note）
    return review


# ---------------------------------------------------------------------------
# Fallback JSON path (for providers without tool support)
# ---------------------------------------------------------------------------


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
            usage=extract_usage(response),
        )
    return output_text


def _critique_via_text_json(
    client: Any,
    *,
    system_prompt: str,
    user_content: str,
    logger: AgentTraceLogger | None,
    chapter_num: int,
) -> dict[str, Any]:
    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=config.TOKEN_CRITIC,
        system=system_prompt + "\n\n【输出兜底】当前 provider 不支持 tools，请直接输出符合下列结构的 JSON：\n" + REVIEW_SCHEMA_HINT,
        messages=[{"role": "user", "content": user_content}],
    )
    raw_text = response_text(response)
    if logger is not None:
        logger.log_exchange(
            agent="critic",
            stage="review_text",
            model=config.MODEL_STRONG,
            system_prompt=system_prompt,
            user_content=user_content,
            output_text=raw_text,
            meta={"chapter_num": chapter_num, "mode": "json"},
            usage=extract_usage(response),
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


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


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
        ]
    )

    # 优先 tools 路径
    if supports_tools(config.MODEL_STRONG):
        try:
            tool_input, response = call_tool_structured(
                client,
                model=config.MODEL_STRONG,
                system=system_prompt,
                user=user_content,
                tool=REVIEW_TOOL,
                max_tokens=config.TOKEN_CRITIC,
            )
            if logger is not None:
                logger.log_exchange(
                    agent="critic",
                    stage="review",
                    model=config.MODEL_STRONG,
                    system_prompt=system_prompt,
                    user_content=user_content,
                    output_text=str(tool_input),
                    meta={"chapter_num": chapter_num, "mode": "tools"},
                    usage=extract_usage(response),
                )
            return _normalize_review(tool_input)
        except ToolCallError:
            # 模型未按 tool 输出，回落 JSON 文本路径
            pass

    raw_payload = _critique_via_text_json(
        client,
        system_prompt=system_prompt,
        user_content=user_content,
        logger=logger,
        chapter_num=chapter_num,
    )
    return _normalize_review(raw_payload)
