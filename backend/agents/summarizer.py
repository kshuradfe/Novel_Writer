from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.common import parse_json_block, response_text
from backend.memory.store import ChapterSummary


SUMMARIZER_SYSTEM_PROMPT = """
你是一位专业的文学档案员，负责为长篇小说的每一章生成精确的叙事摘要。
这份摘要将被后续章节的 Writer Agent 作为“近期剧情上下文”使用，
因此它必须捕捉对后续创作最有价值的信息，而不仅仅是复述情节。

【摘要的核心价值】
一份好的章节摘要应该让下一章的作者能够：
1. 准确把握当前的叙事张力和悬而未决的问题
2. 了解每个人物此刻的动机和心理状态
3. 知道哪些信息已经被读者知晓，哪些还在隐藏
4. 感受到本章建立的情绪基调，以便做好承接

【摘要撰写标准】
- summary（100字以内）：必须包含：①本章核心事件，②关键的信息披露或转折，③章末悬挂的张力
  * 禁止：流水账式的情节罗列
  * 要求：抓住叙事推进的核心动力

- key_events（最多3条）：每条是一个具体的、对后续有影响的事件
  * 好的 key_event：“林舟在旧档案中发现父亲签名的秘密报告”
  * 差的 key_event：“林舟查阅了档案”

- mood（一个词或短语）：本章的情绪基调，直接影响下章的叙事衔接
  * 好的示例：“压抑中的隐忍”“表面平静下的惶恐”“冷静外壳包裹着愤怒”
  * 差的示例：“悲伤”“紧张”（太宽泛）

【输出格式】
只输出合法 JSON，不含任何额外文字：
{"summary": "", "key_events": ["", "", ""], "mood": ""}
""".strip()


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
