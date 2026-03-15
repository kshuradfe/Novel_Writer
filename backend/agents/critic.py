from __future__ import annotations

from typing import Any

from backend import config
from backend.agents.common import parse_json_block, response_text
from backend.memory.store import NovelMemory


CRITIC_SYSTEM_PROMPT = """
你是严苛但专业的小说审稿人。请只输出 JSON。
你要检查：
1. 人物一致性
2. 本章应回收伏笔是否得到自然呼应
3. 与前文的逻辑/时间线矛盾
4. 文风是否解释过多、情绪外露或口语化
输出格式：
{"pass":true,"score":8.5,"issues":[{"type":"character","severity":"minor","description":"","suggestion":""}],"resolved_foreshadows":["F001"],"praise":""}
""".strip()


def critique_chapter(client: Any, chapter_text: str, chapter_num: int, memory: NovelMemory) -> dict[str, Any]:
    pending = memory.get_pending_foreshadows(chapter_num)
    pending_text = "\n".join(
        [f"- {item.id}: {item.content} | 回收手法：{item.how_to_resolve}" for item in pending]
    ) or "本章无必须回收伏笔。"
    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=2048,
        system=CRITIC_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": "\n\n".join(
                    [
                        "人物档案：\n" + memory.to_writer_context(),
                        f"本章应回收伏笔：\n{pending_text}",
                        f"请审阅第{chapter_num}章正文：\n{chapter_text}",
                        "只判断本章必须回收的伏笔，不要凭空新增伏笔。",
                    ]
                ),
            }
        ],
    )
    return parse_json_block(response_text(response))
