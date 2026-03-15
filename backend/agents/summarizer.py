from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.common import parse_json_block, response_text, strip_code_fences
from backend.memory.store import ChapterSummary


SUMMARIZER_SYSTEM_PROMPT = """
你是一位专业的文学档案员，负责为长篇小说的每一章生成精确的叙事摘要。
这份摘要将被后续章节的 Writer Agent 作为“近期剧情上下文”使用，
因此它必须捕捉对后续创作最有价值的信息，而不仅仅是复述情节。

【摘要的核心价值】
一份好的章节摘要应该让下一章的作者能够：
1. 准确把握当前的叙事张力和悬而未决的问题
2. 了解关键人物此刻的动机和心理状态
3. 知道哪些信息已经被读者知晓，哪些仍然被隐藏
4. 感受到本章建立的情绪基调，以便自然承接下一章

【摘要撰写标准】
- summary（100字以内）：必须包含本章核心事件、关键转折，以及章末仍在悬挂的张力
- key_events（最多3条）：每条都必须是会影响后续章节的具体事件
- mood（一个词或短语）：描述本章基调，避免空泛词汇

【输出要求】
只输出合法 JSON，不要输出 Markdown、注释或额外说明：
{"summary": "", "key_events": ["", "", ""], "mood": ""}
""".strip()


SUMMARY_SCHEMA_HINT = """
{"summary": "", "key_events": ["", "", ""], "mood": ""}
""".strip()


def _repair_summary_text(client: Any, invalid_text: str) -> str:
    response = client.messages.create(
        model=config.MODEL_FAST,
        max_tokens=config.TOKEN_SUMMARIZER,
        system=(
            "你是 JSON 修复器。"
            "请将用户提供的章节摘要修复为一个合法 JSON 对象。"
            "保留原有语义，不要添加说明，不要使用 Markdown，只输出 JSON。"
        ),
        messages=[
            {
                "role": "user",
                "content": (
                    "请把下面这段摘要输出修复成合法 JSON。\n"
                    f"目标结构：{SUMMARY_SCHEMA_HINT}\n\n"
                    f"原始内容：\n{strip_code_fences(invalid_text)}"
                ),
            }
        ],
    )
    return response_text(response)


def _coerce_key_events(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()][:3]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def summarize_chapter(
    client: Any,
    chapter_text: str,
    chapter_num: int,
    chapter_title: str,
) -> ChapterSummary:
    response = client.messages.create(
        model=config.MODEL_FAST,
        max_tokens=config.TOKEN_SUMMARIZER,
        system=SUMMARIZER_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": (
                    f"请为第 {chapter_num} 章《{chapter_title}》生成摘要。\n\n"
                    f"章节正文：\n{chapter_text}"
                ),
            }
        ],
    )

    raw_text = response_text(response)
    try:
        payload = parse_json_block(raw_text)
    except Exception:
        repaired_text = _repair_summary_text(client, raw_text)
        try:
            payload = parse_json_block(repaired_text)
        except Exception as repair_exc:
            snippet = strip_code_fences(raw_text).strip()[:2000]
            raise RuntimeError(
                "Failed to parse summarizer JSON response.\n"
                f"Original response snippet:\n{snippet}"
            ) from repair_exc

    summary = str(payload.get("summary", "")).strip()[:100]
    key_events = _coerce_key_events(payload.get("key_events", []))
    mood = str(payload.get("mood", "")).strip()

    return ChapterSummary(
        chapter_num=chapter_num,
        title=chapter_title,
        summary=summary,
        key_events=key_events,
        mood=mood,
    )
