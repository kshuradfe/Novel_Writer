"""Rewriter agent：基于 critic 输出的 patch_plan，对原稿做局部修改。

设计目标：
- 终结「整章重写覆盖好段落」的副作用：当 critic 给出可定位的 patch 时，仅在原稿对应位置做替换/插入/删除。
- 锚点定位放在本地代码（确定性），LLM 只负责"在此处该写什么"（创造性）。
- 暴露三个工具 ``replace_span`` / ``insert_after`` / ``delete_span``，模型通过 tool_use 返回新文本。
- 失败、不命中、字数不达标等情况由 ``apply_patch_plan`` 标记 ``fallback_required=True``，由上层 main.py 决定是否整章重写。

注意：
- 本模块不直接消费 ``previous_draft`` / ``rewrite_notes`` 等历史字段；那些仍由 writer 整章重写路径使用。
- 仅依赖 anthropic SDK 的 ``messages.create``，与 ``RoutedClient`` 兼容。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from backend import config
from backend.agents.agent_logger import AgentTraceLogger
from backend.agents.llm_tools import (
    ToolCallError,
    extract_any_tool_use,
    extract_usage,
    make_tool,
    supports_tools,
)


# ---------------------------------------------------------------------------
# Tool definitions
# ---------------------------------------------------------------------------


REPLACE_SPAN_TOOL = make_tool(
    name="replace_span",
    description=(
        "在原稿中替换由 anchor 锁定的片段。new_text 必须是改写后的最终文本，"
        "保留上下文衔接，避免与前后段落重复或断裂。"
    ),
    input_schema={
        "type": "object",
        "properties": {
            "new_text": {
                "type": "string",
                "description": "替换后的最终文本，可以是一句、一段或多段；不要包含解释说明。",
            },
        },
        "required": ["new_text"],
    },
)


INSERT_AFTER_TOOL = make_tool(
    name="insert_after",
    description=(
        "在 anchor 锁定片段之后插入新内容。new_text 必须是要插入的最终文本，"
        "保留与前后段落的呼吸感，不要重复 anchor 已说过的事实。"
    ),
    input_schema={
        "type": "object",
        "properties": {
            "new_text": {
                "type": "string",
                "description": "要插入的新文本；将原样追加到 anchor 之后。",
            },
        },
        "required": ["new_text"],
    },
)


DELETE_SPAN_TOOL = make_tool(
    name="delete_span",
    description=(
        "删除 anchor 锁定的片段。confirm 必须为 true 才会执行；"
        "调用方应说明删除理由，避免误删关键信息。"
    ),
    input_schema={
        "type": "object",
        "properties": {
            "confirm": {
                "type": "boolean",
                "description": "确认删除该片段。",
            },
        },
        "required": ["confirm"],
    },
)


_OP_TO_TOOL: dict[str, dict[str, Any]] = {
    "replace": REPLACE_SPAN_TOOL,
    "insert_after": INSERT_AFTER_TOOL,
    "delete": DELETE_SPAN_TOOL,
}


# ---------------------------------------------------------------------------
# Result containers
# ---------------------------------------------------------------------------


@dataclass
class PatchOutcome:
    """单条 patch 的执行结果，便于排错与日志。"""

    op: str
    anchor_type: str
    anchor_value: str
    status: str  # "applied" | "skipped_no_match" | "skipped_ambiguous" | "skipped_llm_failed" | "skipped_invalid"
    instruction: str = ""
    linked_issue: str = ""
    detail: str = ""


@dataclass
class PatchStats:
    """聚合统计：用于决策是否回落整章重写。"""

    total: int = 0
    applied: int = 0
    skipped: int = 0
    fallback_required: bool = False
    fallback_reason: str = ""
    outcomes: list[PatchOutcome] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "applied": self.applied,
            "skipped": self.skipped,
            "fallback_required": self.fallback_required,
            "fallback_reason": self.fallback_reason,
            "outcomes": [
                {
                    "op": o.op,
                    "anchor_type": o.anchor_type,
                    "anchor_value": o.anchor_value[:60],
                    "status": o.status,
                    "instruction": o.instruction[:120],
                    "linked_issue": o.linked_issue,
                    "detail": o.detail,
                }
                for o in self.outcomes
            ],
        }


# ---------------------------------------------------------------------------
# Anchor location
# ---------------------------------------------------------------------------


def _locate_anchor(chapter_text: str, anchor: dict[str, Any]) -> tuple[int, int] | None:
    """根据 anchor 在 chapter_text 中定位 (start, end) 字符索引。

    返回 None 表示无法定位。``exact_text`` 必须能在原文里逐字匹配；
    多次命中时取**首个**位置（critic 已被指示选取唯一片段，多次命中视为锚点不合格但仍尽力执行）。
    """
    if not isinstance(anchor, dict):
        return None
    atype = str(anchor.get("type", "")).strip()
    avalue = str(anchor.get("value", "")).strip()
    if not avalue:
        return None

    if atype == "exact_text":
        idx = chapter_text.find(avalue)
        if idx < 0:
            return None
        return idx, idx + len(avalue)

    if atype == "paragraph_index":
        # paragraph_index 约定为基于「按空行分段」的 0-based 序号
        try:
            target = int(avalue)
        except (TypeError, ValueError):
            return None
        # 用与原文一致的分段方式计算每段起止
        # 段落定义：以一个或多个空行（\n\n）分隔
        cursor = 0
        para_index = 0
        # 先把开头的空白跳过
        text_len = len(chapter_text)
        while cursor < text_len:
            # 跳过开头空白行
            while cursor < text_len and chapter_text[cursor] in {"\n", "\r"}:
                cursor += 1
            if cursor >= text_len:
                break
            start = cursor
            # 找到下一段的边界：连续两个换行
            sep = chapter_text.find("\n\n", cursor)
            if sep < 0:
                end = text_len
                cursor = text_len
            else:
                end = sep
                cursor = sep + 2
            if para_index == target:
                # 修剪段尾的单个换行
                while end > start and chapter_text[end - 1] in {"\n", "\r"}:
                    end -= 1
                if end <= start:
                    return None
                return start, end
            para_index += 1
        return None

    return None


def _count_anchor_matches(chapter_text: str, anchor: dict[str, Any]) -> int:
    """仅对 exact_text 检查歧义；paragraph_index 总是唯一。"""
    if not isinstance(anchor, dict):
        return 0
    if str(anchor.get("type", "")).strip() != "exact_text":
        return 1
    avalue = str(anchor.get("value", "")).strip()
    if not avalue:
        return 0
    return chapter_text.count(avalue)


# ---------------------------------------------------------------------------
# LLM patch invocation
# ---------------------------------------------------------------------------


_REWRITER_SYSTEM_PROMPT = (
    "你是一名编辑型小说改写器，只负责对原稿做**局部**改写。\n"
    "- 你会收到当前章节的原稿、需要修改的目标片段（anchor 已锁定），以及编辑给出的修改指令。\n"
    "- 你必须通过调用提供的工具一次性返回最终改写文本，不要输出任何说明文字。\n"
    "- 改写后的文本必须能与上下文无缝衔接，不破坏原有节奏与人物声线。\n"
    "- 不要扩大修改范围；不要把整段拆掉重写；不要改变 anchor 之外的事实。\n"
    "- 不要在文本中出现任何元注释（如『以上是改写』『修改完成』等）。"
)


def _build_patch_user_prompt(
    *,
    chapter_text: str,
    anchor_type: str,
    anchor_value: str,
    target_span: str,
    op: str,
    instruction: str,
    linked_issue: str,
) -> str:
    op_hint = {
        "replace": "请用 replace_span 工具返回替换后的新文本。",
        "insert_after": "请用 insert_after 工具返回要插入到目标片段之后的新文本。",
        "delete": "请用 delete_span 工具确认删除（confirm=true）。",
    }.get(op, "请调用对应工具完成本次修改。")

    return (
        f"【章节原稿（仅作上下文，请勿整段改写）】\n{chapter_text}\n\n"
        f"【需要修改的位置】\n"
        f"- anchor.type: {anchor_type}\n"
        f"- anchor.value: {anchor_value}\n"
        f"- 目标片段（已由代码定位）：\n<<<\n{target_span}\n>>>\n\n"
        f"【操作类型】{op}\n"
        f"【关联问题】{linked_issue or '未提供'}\n"
        f"【编辑指令】{instruction}\n\n"
        f"{op_hint}"
    )


def _invoke_patch_llm(
    client: Any,
    *,
    model: str,
    system: str,
    user: str,
    op: str,
    logger: AgentTraceLogger | None,
    chapter_num: int,
    patch_index: int,
) -> tuple[str | None, dict[str, int]]:
    """对单条 patch 调用 LLM，返回 (new_text_or_None, usage_dict)。

    - replace / insert_after：从 tool_use.input["new_text"] 提取
    - delete：仅校验 confirm=True，返回 ""（空字符串表示空替换）
    - 返回 None 表示该 patch 失败，应当跳过
    """
    expected_tool = _OP_TO_TOOL.get(op)
    if expected_tool is None:
        return None, {}

    tools_payload = list(_OP_TO_TOOL.values())
    kwargs: dict[str, Any] = {
        "model": model,
        "max_tokens": 1500,
        "system": system,
        "messages": [{"role": "user", "content": user}],
        "tools": tools_payload,
        "tool_choice": {"type": "tool", "name": expected_tool["name"]},
    }
    # 采样参数：rewriter 偏中温，保持与原稿语气一致同时给一点改写空间
    if getattr(config, "ENABLE_SAMPLING_PARAMS", True):
        if getattr(config, "TEMP_REWRITER", None) is not None:
            kwargs["temperature"] = float(config.TEMP_REWRITER)
        if getattr(config, "TOP_P_REWRITER", None) is not None:
            kwargs["top_p"] = float(config.TOP_P_REWRITER)

    try:
        response = client.messages.create(**kwargs)
    except TypeError:
        # provider 不支持 temperature/top_p，去掉再试一次
        kwargs.pop("temperature", None)
        kwargs.pop("top_p", None)
        try:
            response = client.messages.create(**kwargs)
        except Exception as exc:  # noqa: BLE001
            if logger is not None:
                logger.log_exchange(
                    agent="rewriter",
                    stage=f"patch_{patch_index}_failed",
                    model=model,
                    system_prompt=system,
                    user_content=user,
                    output_text=f"<exception: {exc}>",
                    meta={"chapter_num": chapter_num, "op": op},
                )
            return None, {}
    except Exception as exc:  # noqa: BLE001
        if logger is not None:
            logger.log_exchange(
                agent="rewriter",
                stage=f"patch_{patch_index}_failed",
                model=model,
                system_prompt=system,
                user_content=user,
                output_text=f"<exception: {exc}>",
                meta={"chapter_num": chapter_num, "op": op},
            )
        return None, {}

    usage = extract_usage(response)
    tool_use = extract_any_tool_use(response)

    if tool_use is None:
        if logger is not None:
            logger.log_exchange(
                agent="rewriter",
                stage=f"patch_{patch_index}_no_tool_use",
                model=model,
                system_prompt=system,
                user_content=user,
                output_text="<no tool_use block>",
                meta={"chapter_num": chapter_num, "op": op},
                usage=usage,
            )
        return None, usage

    invoked_name, tool_input = tool_use

    if invoked_name != expected_tool["name"]:
        # 模型选错了工具——视为失败
        if logger is not None:
            logger.log_exchange(
                agent="rewriter",
                stage=f"patch_{patch_index}_wrong_tool",
                model=model,
                system_prompt=system,
                user_content=user,
                output_text=f"<expected {expected_tool['name']}, got {invoked_name}>",
                meta={"chapter_num": chapter_num, "op": op},
                usage=usage,
            )
        return None, usage

    if op == "delete":
        confirm = bool(tool_input.get("confirm", False))
        new_text = "" if confirm else None
    else:
        candidate = tool_input.get("new_text")
        new_text = str(candidate) if isinstance(candidate, str) and candidate.strip() else None

    if logger is not None:
        logger.log_exchange(
            agent="rewriter",
            stage=f"patch_{patch_index}_{op}",
            model=model,
            system_prompt=system,
            user_content=user,
            output_text=new_text if new_text is not None else "<empty/invalid>",
            meta={"chapter_num": chapter_num, "tool": invoked_name},
            usage=usage,
        )

    return new_text, usage


# ---------------------------------------------------------------------------
# Main entry
# ---------------------------------------------------------------------------


# 单次 attempt 内允许的 patch 上限：超过则上层应直接整章重写
MAX_PATCH_PLAN_LEN: int = 6
# 锚点匹配失败上限：超过则触发整章 fallback
MAX_PATCH_FAILURES: int = 3


def apply_patch_plan(
    chapter_text: str,
    patch_plan: list[dict[str, Any]],
    *,
    client: Any,
    model: str | None = None,
    chapter_num: int = 0,
    logger: AgentTraceLogger | None = None,
) -> tuple[str, PatchStats]:
    """根据 critic 的 patch_plan 对原稿做局部改写。

    Returns:
        (new_chapter_text, stats)。当 ``stats.fallback_required`` 为 True 时，
        上层应丢弃 ``new_chapter_text`` 并改走整章重写。
    """
    stats = PatchStats(total=len(patch_plan or []))
    chosen_model = (model or config.MODEL_STRONG).strip()

    if not patch_plan:
        stats.fallback_required = True
        stats.fallback_reason = "empty_patch_plan"
        return chapter_text, stats

    if len(patch_plan) > MAX_PATCH_PLAN_LEN:
        stats.fallback_required = True
        stats.fallback_reason = f"patch_plan_too_long({len(patch_plan)}>{MAX_PATCH_PLAN_LEN})"
        return chapter_text, stats

    if not supports_tools(chosen_model):
        # provider 不支持 tools：rewriter 直接放弃，让上层整章重写
        stats.fallback_required = True
        stats.fallback_reason = f"provider_no_tools({chosen_model})"
        return chapter_text, stats

    # 第一遍：对每条 patch 计算 (start, end, new_text)。注意：定位用**原始** chapter_text，
    # 应用替换从尾到头扫描，避免索引漂移。
    resolved: list[tuple[int, int, str, PatchOutcome]] = []
    failures = 0

    for patch_index, patch in enumerate(patch_plan):
        if not isinstance(patch, dict):
            stats.outcomes.append(
                PatchOutcome(
                    op="?",
                    anchor_type="",
                    anchor_value="",
                    status="skipped_invalid",
                    detail="patch entry is not an object",
                )
            )
            failures += 1
            continue

        op = str(patch.get("op", "")).strip()
        anchor = patch.get("anchor") or {}
        instruction = str(patch.get("instruction", "")).strip()
        linked_issue = str(patch.get("linked_issue", "")).strip()

        anchor_type = str(anchor.get("type", "")).strip() if isinstance(anchor, dict) else ""
        anchor_value = str(anchor.get("value", "")).strip() if isinstance(anchor, dict) else ""

        if op not in _OP_TO_TOOL:
            stats.outcomes.append(
                PatchOutcome(
                    op=op or "?",
                    anchor_type=anchor_type,
                    anchor_value=anchor_value,
                    status="skipped_invalid",
                    instruction=instruction,
                    linked_issue=linked_issue,
                    detail="unsupported op",
                )
            )
            failures += 1
            continue

        if not instruction and op != "delete":
            stats.outcomes.append(
                PatchOutcome(
                    op=op,
                    anchor_type=anchor_type,
                    anchor_value=anchor_value,
                    status="skipped_invalid",
                    linked_issue=linked_issue,
                    detail="missing instruction",
                )
            )
            failures += 1
            continue

        match_count = _count_anchor_matches(chapter_text, anchor) if anchor_type == "exact_text" else 1
        location = _locate_anchor(chapter_text, anchor)

        if location is None:
            stats.outcomes.append(
                PatchOutcome(
                    op=op,
                    anchor_type=anchor_type,
                    anchor_value=anchor_value,
                    status="skipped_no_match",
                    instruction=instruction,
                    linked_issue=linked_issue,
                    detail="anchor not found in chapter_text",
                )
            )
            failures += 1
            continue

        start, end = location
        target_span = chapter_text[start:end]

        ambiguous_note = ""
        if match_count > 1:
            ambiguous_note = f"; warning: anchor matched {match_count} times, applied to first occurrence"

        # 调用 LLM 拿改写文本
        user_prompt = _build_patch_user_prompt(
            chapter_text=chapter_text,
            anchor_type=anchor_type,
            anchor_value=anchor_value,
            target_span=target_span,
            op=op,
            instruction=instruction,
            linked_issue=linked_issue,
        )

        new_text, _usage = _invoke_patch_llm(
            client,
            model=chosen_model,
            system=_REWRITER_SYSTEM_PROMPT,
            user=user_prompt,
            op=op,
            logger=logger,
            chapter_num=chapter_num,
            patch_index=patch_index,
        )

        if new_text is None:
            stats.outcomes.append(
                PatchOutcome(
                    op=op,
                    anchor_type=anchor_type,
                    anchor_value=anchor_value,
                    status="skipped_llm_failed",
                    instruction=instruction,
                    linked_issue=linked_issue,
                    detail=f"LLM did not return valid {op} payload{ambiguous_note}",
                )
            )
            failures += 1
            continue

        # 构造最终替换文本
        if op == "replace":
            replacement = new_text
            replace_start, replace_end = start, end
        elif op == "insert_after":
            # 在 anchor 之后插入：保留原 span，再追加 new_text
            replacement = target_span + new_text
            replace_start, replace_end = start, end
        else:  # delete
            replacement = ""
            replace_start, replace_end = start, end

        resolved.append(
            (
                replace_start,
                replace_end,
                replacement,
                PatchOutcome(
                    op=op,
                    anchor_type=anchor_type,
                    anchor_value=anchor_value,
                    status="applied",
                    instruction=instruction,
                    linked_issue=linked_issue,
                    detail=f"span={replace_end - replace_start} chars; new={len(replacement)} chars{ambiguous_note}",
                ),
            )
        )

        if failures >= MAX_PATCH_FAILURES:
            # 早停：失败太多直接交给整章重写
            break

    # 检查整体可行性
    if failures >= MAX_PATCH_FAILURES:
        stats.outcomes.extend(o for *_x, o in resolved)
        stats.applied = sum(1 for o in stats.outcomes if o.status == "applied")
        stats.skipped = stats.total - stats.applied
        stats.fallback_required = True
        stats.fallback_reason = f"too_many_patch_failures({failures})"
        return chapter_text, stats

    if not resolved:
        stats.applied = 0
        stats.skipped = stats.total
        stats.fallback_required = True
        stats.fallback_reason = "no_patch_applied"
        return chapter_text, stats

    # 检查 span 重叠：若有重叠按起点升序冲突时只保留前者，后者标记 invalid
    resolved.sort(key=lambda x: x[0])
    final: list[tuple[int, int, str, PatchOutcome]] = []
    last_end = -1
    for entry in resolved:
        start, end, repl, outcome = entry
        if start < last_end:
            outcome.status = "skipped_invalid"
            outcome.detail = (outcome.detail + "; overlapping span dropped").lstrip("; ")
            stats.outcomes.append(outcome)
            continue
        final.append(entry)
        last_end = end

    # 从尾到头应用替换
    new_chapter = chapter_text
    for start, end, repl, outcome in reversed(final):
        new_chapter = new_chapter[:start] + repl + new_chapter[end:]
        stats.outcomes.append(outcome)

    stats.applied = sum(1 for o in stats.outcomes if o.status == "applied")
    stats.skipped = stats.total - stats.applied

    # 字数兜底
    word_count = len(new_chapter)
    if word_count < config.MIN_CHAPTER_WORDS:
        stats.fallback_required = True
        stats.fallback_reason = f"chapter_too_short_after_patch({word_count}<{config.MIN_CHAPTER_WORDS})"
        return chapter_text, stats

    return new_chapter, stats


__all__ = [
    "REPLACE_SPAN_TOOL",
    "INSERT_AFTER_TOOL",
    "DELETE_SPAN_TOOL",
    "PatchOutcome",
    "PatchStats",
    "ToolCallError",
    "MAX_PATCH_PLAN_LEN",
    "MAX_PATCH_FAILURES",
    "apply_patch_plan",
]
