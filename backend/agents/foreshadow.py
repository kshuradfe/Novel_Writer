from __future__ import annotations

from backend.memory.store import NovelMemory


def get_instructions(chapter_num: int, memory: NovelMemory, guidance_mode: str = "instruction") -> str:
    if guidance_mode != "instruction":
        raise ValueError(f"Unsupported foreshadow guidance mode: {guidance_mode}")

    to_plant = memory.get_foreshadows_to_plant(chapter_num)
    to_resolve = memory.get_pending_foreshadows(chapter_num)

    parts = [f"第{chapter_num}章伏笔指令："]
    if to_plant:
        parts.append("本章需埋设的伏笔：")
        for item in to_plant:
            parts.append(f"- {item.id}：{item.content}；埋设手法：{item.how_to_plant}")
    else:
        parts.append("本章没有必须新埋设的伏笔。")

    if to_resolve:
        parts.append("本章需回收的伏笔：")
        for item in to_resolve:
            parts.append(f"- {item.id}：{item.content}；回收手法：{item.how_to_resolve}")
    else:
        parts.append("本章没有必须回收的伏笔。")

    parts.append("所有伏笔必须自然融入叙事，不得在正文中显式标注、解释或破坏前文的含蓄感。")
    return "\n".join(parts)
