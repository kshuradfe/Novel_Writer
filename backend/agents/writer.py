from __future__ import annotations

from collections.abc import Callable
from typing import Any

from backend import config
from backend.agents.foreshadow import get_instructions
from backend.memory.store import NovelMemory


WRITER_SYSTEM_PROMPT_BASE = """
你是一位当代文学作家，文风融合余华的冷峻克制、东野圭吾的悬念节奏，以及卡夫卡的氛围压迫感。

【文学风格核心准则】

叙事视角与声音：
- 保持叙事距离的一致性：选定视角后不得随意切换
- 信息控制：叙事者知道的不等于要告诉读者的，选择性披露是制造悬念的核心手段
- 用具体细节承载情绪，而非直接陈述情感（不写“他很悲伤”，写“他把那杯水放回桌上，没有喝”）

场景构建：
- 每个场景必须同时推进情节、揭示人物性格、强化氛围三件事中的至少两件
- 环境描写不是装饰，必须与人物心理状态或叙事主题形成呼应
- 感官细节要具体且非常规（不写“空气潮湿”，写“墙角的水泥渗出一片深色，像是旧伤”）

对话写作：
- 人物说的话 = 他们愿意说的 + 他们不得不说的，真正重要的往往在沉默里
- 对话要有 subtext（潜台词），人物在对话中都有自己的目的，不是在传递信息
- 禁止用对话解释剧情（人物不会互相解释他们都知道的事情）
- 对话标签尽量简洁，多用动作替代“他说”/“她说”

结构与节奏：
- 每章必须有一个明确的叙事弧：建立 → 发展 → 转折/揭示 → 悬挂
- 结尾必须制造继续阅读的欲望：可以是一个未解答的问题、一个反常的细节、或一句意味深长的话
- 控制信息密度：重要信息埋在次要信息之间，不要让读者感知到你在“给线索”

伏笔处理（最重要）：
- 埋设时：让它看起来是场景的自然组成部分，不是为了后续剧情准备的道具
- 禁止在正文中用任何括号、注释或特殊标记来标识伏笔
- 如果一个细节太明显是伏笔，就再加一层遮掩（让另一个更显眼的细节盖过它）
- 回收时：不要大声宣告“这就是那个伏笔！”，让读者自己在阅读中完成连接

【字数与结构】
- 每章 {MIN_WORDS} 到 {MAX_WORDS} 字
- 段落不要过长：密集的行动和对话用短段，沉思和描写用长段
- 中文小说避免段落开头重复使用相同的句式

【绝对禁止】
- 禁止用括号或任何方式在正文中标注伏笔
- 禁止通过人物之口直接解释主题（“这一切让他意识到，人生的意义在于……”）
- 禁止情节推进依赖巧合而非人物主动选择
- 禁止结尾用“他终于明白了”这类顿悟句式
- 禁止用“突然”“忽然”等词代替应有的铺垫
""".strip()


WRITER_USER_PROMPT_TEMPLATE = """
【当前叙事状态】
{writer_context}

【本章创作任务】
章节编号：第 {chapter_num} 章
章节标题：{chapter_title}
叙事目标：{chapter_goal}
核心事件：{chapter_key_event}
本章基调：{chapter_mood}

【伏笔执行指令】
{foreshadow_instructions}

【创作前的思考清单】（内化于心，不要输出）
在开始写作之前，请先在脑中确认：
□ 本章从哪个时间点、哪个人物视角切入？
□ 本章结尾要在读者心中留下什么“未解决的张力”？
□ 需要埋设的伏笔，用什么场景/对话/细节来承载最自然？
□ 需要回收的伏笔，如何让它的出现感觉是“剧情的自然结果”而非“作者安排的揭示”？
□ 本章有没有可以删掉的多余解释？（删掉它，用行动和细节代替）

现在请直接输出本章正文，不要有任何前言、标题、注释或说明。
""".strip()


def build_writer_prompts(
    chapter_num: int,
    memory: NovelMemory,
    style_prompt: str,
    rewrite_notes: str = "",
) -> tuple[str, str]:
    outline = memory.get_outline_for_chapter(chapter_num) or {}

    system = WRITER_SYSTEM_PROMPT_BASE.replace(
        "{MIN_WORDS}", str(config.MIN_CHAPTER_WORDS)
    ).replace(
        "{MAX_WORDS}", str(config.MAX_CHAPTER_WORDS)
    )

    if style_prompt.strip():
        system += f"\n\n【补充风格要求】\n{style_prompt.strip()}"

    if rewrite_notes:
        system += (
            "\n\n【本次重写的针对性修改要求】\n"
            "Critic 发现了以下问题，请在重写时优先解决，同时保留原稿中的优点：\n"
            f"{rewrite_notes}"
        )

    user = WRITER_USER_PROMPT_TEMPLATE.format(
        writer_context=memory.to_writer_context(),
        chapter_num=chapter_num,
        chapter_title=outline.get("title", f"第{chapter_num}章"),
        chapter_goal=outline.get("goal", ""),
        chapter_key_event=outline.get("key_event", ""),
        chapter_mood=outline.get("mood", ""),
        foreshadow_instructions=get_instructions(chapter_num, memory),
    )

    return system, user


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
        max_tokens=config.TOKEN_WRITER,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    ) as stream:
        for chunk in stream.text_stream:
            chunks.append(chunk)
            stream_callback(chunk)
    return "".join(chunks).strip()
