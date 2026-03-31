from __future__ import annotations

from collections.abc import Callable
from typing import Any

from backend import config
from backend.agents.agent_logger import AgentTraceLogger
from backend.agents.refine_utils import apply_edits, parse_edits_from_json
from backend.memory.store import NovelMemory


REFINE_SYSTEM_PROMPT = """
你是一位精准的文本外科手术专家。你不是重新写作者，而是文字的修改者——你只做必要的改动，不做多余的操作。

【核心原则】
- 你不是从零创作，而是对已有文本进行 targeted edit（精准修改）
- 每次修改不超过 3-5 处。太多说明问题诊断不对，宁可分批处理
- 修改必须引用原文精确位置（行号、段落、或原文句子片段）
- 如果原文已经很好，明确写出"无需修改"
- 绝对不能重写整章、扩展章节长度、或大幅改动未要求改动的部分

【修改操作类型】
1. replace：用 new_text 替换 original_snippet 所在位置的内容
2. delete：删除 original_snippet 所在内容（new_text 留空）
3. insert_after：在 original_snippet 之后插入 new_text

【定位指南】
- location 使用"第X-Y行"格式指定行号范围，或"第X段"指定段落
- original_snippet 必须是原文的精确字符串（复制粘贴），用于确认位置
- 如果某行太长，可以用 snippet 的开头部分 + "......" + 结尾部分

【输出格式】
直接输出 JSON，不要有前言或解释：

{
  "edits": [
    {
      "operation": "replace",
      "location": "第2-3行",
      "original_snippet": "上一稿中的原文片段（精确复制）",
      "new_text": "替换后的新文本",
      "reason": "修改原因"
    }
  ],
  "summary": "本次修改了X处：..."
}

【如果原文无需修改】
{
  "edits": [],
  "summary": "经检查，原文已经符合要求，无需修改。"
}
""".strip()

REFINE_USER_TEMPLATE = """
【上一稿原文】
```
{previous_draft}
```

【Critic 发现的问题】（请逐条处理，不要忽略任何一条）
{rewrite_notes}

【AI 味修改要求】
{anti_ai_section}

【修改任务】
请仔细阅读上述原文，对照 Critic 的反馈，输出精准的修改指令。
只改需要改的地方，保持原文已经正确的部分不变。
""".strip()


def refine_chapter(
    client: Any,
    chapter_num: int,
    memory: NovelMemory,
    previous_draft: str,
    rewrite_notes: str,
    anti_ai_section: str,
    stream_callback: Callable[[str], None],
    logger: AgentTraceLogger | None = None,
) -> dict[str, Any]:
    """Refine an existing chapter draft based on critic feedback.

    Returns a dict with:
      - refined_text: str — the modified chapter text
      - edits_count: int — number of edits applied
      - summary: str — human-readable summary
      - raw_output: str — raw LLM output for logging
    """
    system_prompt = REFINE_SYSTEM_PROMPT

    user_prompt = REFINE_USER_TEMPLATE.format(
        previous_draft=previous_draft,
        rewrite_notes=rewrite_notes or "（无特定问题，请自行检查并改进）",
        anti_ai_section=anti_ai_section or "（无 AI 味修改要求）",
    )

    chunks: list[str] = []
    with client.messages.stream(
        model=config.MODEL_FAST,
        max_tokens=config.TOKEN_REFINE,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    ) as stream:
        for chunk in stream.text_stream:
            chunks.append(chunk)
            stream_callback(chunk)

    raw_output = "".join(chunks).strip()

    if logger is not None:
        logger.log_exchange(
            agent="refine",
            stage="refine_chapter",
            model=config.MODEL_FAST,
            system_prompt=system_prompt,
            user_content=user_prompt,
            output_text=raw_output,
            meta={"chapter_num": chapter_num},
        )

    # Parse the edits from LLM output
    edits, summary = parse_edits_from_json(raw_output)

    if not edits:
        return {
            "refined_text": previous_draft,
            "edits_count": 0,
            "summary": summary or "无需修改",
            "raw_output": raw_output,
        }

    # Apply edits to the draft
    refined_text, errors = apply_edits(previous_draft, edits)

    return {
        "refined_text": refined_text,
        "edits_count": len(edits),
        "summary": summary,
        "raw_output": raw_output,
        "errors": errors,
    }
