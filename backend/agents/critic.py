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
    create_message,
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

【两层评价：硬把关 vs 软建议（关键，请严格区分）】

—— 硬把关项（可触发 major / 阻挡 pass）——
只有以下几类问题才允许标 severity=major、才能阻挡章节通过：

1. **逻辑与时间线断裂**：因果链不通、时间错乱、人物站位/物理空间不可解。
2. **角色一致性硬错**：人物言行违反既有档案与处境（不是风格漂移，是设定违反）。
3. **角色名硬错**：出现档案外的名字、混合名字、同一人物在章内被用不同名字指代。
4. **本章应回收的伏笔未出现**：必须回收的承诺被忽略。
5. **章节连续性断裂**：本章开头未承接上一章重大变化、跳转无桥接、上一章 ending_state 被无视。
6. **章节功能严重错位**：本章应执行的功能与实际产出南辕北辙（例如 reveal 章却又开新坑）。

—— 软建议项（advice 级，最多记 minor，不阻挡 pass）——
以下都是文体偏好与写作直觉，**不要**因为它们标 major、**不要**因为它们让 pass=false。
只在 issues 中标 severity=minor，并在 patch_plan 中给出具体替代写法即可：

- 修辞过载、比喻密度过高、辞藻堆叠
- "心如刀绞""心头一震""愣住了""心跳漏了一拍"等成品情绪短语的次数
- "不易察觉的""一丝隐约的""微妙的变化"等"察觉悖论"措辞
- "不对——""难道""然而""除非"等廉价反转词的密度
- 排比 / 对仗过工整、段长过均匀、节奏过规整
- 翻译腔、副词堆叠、模板化的"动作—观察—克制"三段式

【评价权重调整】
- 降低权重：死贴单章大纲、格式过度整齐、把动机和意义解释得一清二楚。
- 提高权重：情感张力、潜台词深度、具象画面感、角色反应的真实度、章节在
  整本书中的节奏位置是否正确、叙述声音是否稳定有个性。
- 不要把"没解释清楚"等同于"写坏了"。如果模糊本身带来了悬念、关系压力或
  情感张力，就视为优点而不是缺点。
- 如果文本偏离本章 outline，但人物更真实、戏剧效果更强，应允许通过；
  在 outline_patch 里说明后续大纲如何顺势调整。

【审核维度】
1. 人物一致性（硬把关）
2. 伏笔与承诺兑现（必收伏笔未出现 = 硬把关；回收方式略生硬 = 软建议）
3. 逻辑与时间线（硬把关）
4. 章节连续性审计（断裂 = 硬把关；衔接略生硬 = 软建议）
5. 跨章节节奏审计（重复前章功能且无新推进 = major；语气漂移 = minor）
6. 文风与叙事控制（**全部归入软建议**——记 minor、给替代写法，不阻挡 pass）
7. 智商与常识 Sanity Check（硬把关）
8. AI 痕迹审计（**软建议**——记 minor，给具体替代写法，不阻挡 pass）

【pass 判定（重要）】
- pass: true 当且仅当：score >= 6.5 且 major 问题不超过 1 个。
- 重要：**软建议项不计入 major 计数**。文体瑕疵再多也不能让 pass=false，
  只能拉低 score 或在 patch_plan 中要求局部改写。
- 仅当出现真正的逻辑/连续性/角色/伏笔/功能错位时，才使用 major。

【评分参考】
9-10：有真实的文学张力，画面具体，潜台词成立，逻辑自洽，节奏位置正确。
7-8：质量合格，有亮点，存在少量可优化文体问题。
5-6：存在明显文体或局部结构问题，但无逻辑硬错。
4 以下：存在硬性问题（逻辑断裂 / 角色违反 / 伏笔失收 / 功能错位）。

【patch_plan 字段】
你输出的 patch_plan 将被 Rewriter 直接执行，对原稿做局部精确修改：
- op：replace | insert_after | delete
- anchor.type：exact_text | paragraph_index
- anchor.value：
  * 当 type=exact_text：必须从本章正文中**逐字复制**一段不超过 80 字的连续片段（可包含标点），且该片段在原文中只出现一次。不要修改、改写、压缩、添加省略号。
  * 当 type=paragraph_index：从 0 开始的整数，对应正文按 \n\n 切分后的段落下标。
- instruction：自然语言写明这段应该改成什么样、保留什么、避免什么。
- 文体类 minor 问题鼓励给出 patch_plan（让 rewriter 局部润色），不必覆盖所有 minor。
- 全章性问题（节奏、立场偏移）可以不写 patch_plan。

【outline_patch 字段】
仅在"文本偏离原 outline 但值得保留"时输出。条目：
- chapter：要修改的章节号（必须 > 当前章节）
- fields：dict，仅包含要改的字段
- reason：一句话说明顺势调整的理由
若无需调整，输出空数组。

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
    response = create_message(
        client,
        model=config.MODEL_STRONG,
        system=system_prompt,
        user=user_content,
        max_tokens=config.TOKEN_CRITIC,
        temperature=config.TEMP_STRUCTURED,
        top_p=config.TOP_P_STRUCTURED,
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
    response = create_message(
        client,
        model=config.MODEL_STRONG,
        system=system_prompt + "\n\n【输出兜底】当前 provider 不支持 tools，请直接输出符合下列结构的 JSON：\n" + REVIEW_SCHEMA_HINT,
        user=user_content,
        max_tokens=config.TOKEN_CRITIC,
        temperature=config.TEMP_CRITIC,
        top_p=config.TOP_P_CRITIC,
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
                temperature=config.TEMP_CRITIC,
                top_p=config.TOP_P_CRITIC,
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
