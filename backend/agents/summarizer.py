from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.common import parse_json_block, response_text
from backend.memory.store import ChapterSummary


SUMMARIZER_SYSTEM_PROMPT = """
你负责为章节生成精炼摘要。只输出 JSON。
格式：
{"summary":"","key_events":[""],"mood":""}
要求：
- summary 在 100 字以内
- key_events 最多 3 条
- mood 用一个词或一个短语
""".strip()


def summarize_chapter(
    client: Any,
    chapter_text: str,
    chapter_num: int,
    chapter_title: str,
) -> ChapterSummary:
    response = client.messages.create(
        model=config.MODEL_FAST,
        max_tokens=1024,
        system=SUMMARIZER_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": f"请为第{chapter_num}章《{chapter_title}》生成摘要：\n{chapter_text}",
            }
        ],
    )
    payload = parse_json_block(response_text(response))
    return ChapterSummary(
        chapter_num=chapter_num,
        title=chapter_title,
        summary=payload.get("summary", "")[:100],
        key_events=list(payload.get("key_events", []))[:3],
        mood=payload.get("mood", ""),
    )
