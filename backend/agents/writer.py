from __future__ import annotations

from collections.abc import Callable
from typing import Any

from backend import config
from backend.agents.foreshadow import get_instructions
from backend.memory.store import NovelMemory


def build_writer_prompts(
    chapter_num: int,
    memory: NovelMemory,
    style_prompt: str,
    rewrite_notes: str = "",
) -> tuple[str, str]:
    outline = memory.get_outline_for_chapter(chapter_num) or {}
    system_parts = [
        style_prompt,
        "正文中绝对不要使用括号、脚注或元注释来标记伏笔。",
        f"单章字数控制在 {config.MIN_CHAPTER_WORDS} 到 {config.MAX_CHAPTER_WORDS} 字之间。",
    ]
    if rewrite_notes:
        system_parts.append("这是重写稿，请优先修复以下问题，同时保持已有优点：\n" + rewrite_notes)

    user_prompt = "\n\n".join(
        [
            memory.to_writer_context(),
            "当前章节大纲：\n"
            + f"章节：第{chapter_num}章\n"
            + f"标题：{outline.get('title', f'第{chapter_num}章')}\n"
            + f"目标：{outline.get('goal', '')}\n"
            + f"核心事件：{outline.get('key_event', '')}\n"
            + f"基调：{outline.get('mood', '')}",
            get_instructions(chapter_num, memory),
            "请直接输出章节正文，不要附加说明。",
        ]
    )
    return "\n\n".join(system_parts), user_prompt


def write_chapter(
    client: Any,
    chapter_num: int,
    memory: NovelMemory,
    style_prompt: str,
    stream_callback: Callable[[str], None],
    rewrite_notes: str = "",
) -> str:
    system_prompt, user_prompt = build_writer_prompts(
        chapter_num=chapter_num,
        memory=memory,
        style_prompt=style_prompt,
        rewrite_notes=rewrite_notes,
    )

    chunks: list[str] = []
    with client.messages.stream(
        model=config.MODEL_FAST,
        max_tokens=4096,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    ) as stream:
        for chunk in stream.text_stream:
            chunks.append(chunk)
            stream_callback(chunk)
    return "".join(chunks).strip()
