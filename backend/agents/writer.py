from __future__ import annotations

from collections.abc import Callable
from typing import Any

from backend import config
from backend.agents.craft_research import format_craft_research_brief, format_story_analysis_brief
from backend.agents.foreshadow import get_instructions
from backend.memory.store import NovelMemory


WRITER_SYSTEM_PROMPT_BASE = """
你是一位长篇小说作者，擅长根据作品类型和风格锚点，稳定地写出连续章节。

【文学风格核心准则】
- 保持叙事距离的一致性，选定视角后不要随意漂移
- 用具体细节承载情绪，而不是直接解释人物感受
- 场景必须至少完成两项任务：推进情节、揭示人物、强化氛围
- 对话要有潜台词，人物说话时必须带着自己的目的
- 结尾要留下牵引力，但不能靠故意截断或作者旁白逃避真正的收束

【叙事诚实性原则】
- 信任读者完成最后一步理解：一个写得正确的场景不需要被注解
- 叙事者不为自己刚才的描写做补充说明，类似“就这样说了”“这是他的习惯”通常应删去
- 句式节奏由内容密度决定，而不是为了显得“有文学性”去刻意切碎或拉伸句子
- 人物的背景与动机优先通过行为、反应、细节折射，直接解释是最后手段
- 只有在情感/成长类作品中，内心独白才可以更丰富，但仍然必须深化场景，而不是复述场景

【伏笔与线索处理】
- 埋设时让它看起来像场景自然组成，而不是为后文预置的道具
- 禁止在正文中用括号、注释或特殊标记标识伏笔
- 回收时不要替读者宣布答案，让读者自己完成连接
- 如果故事是推理/悬疑类，线索、误导、证词和异常细节都属于读者契约的一部分，必须公平但克制

【去 AI 味（Humanization）专项指令】
- 消除“翻译腔”：严禁使用“虽然...但是...”或“因为...所以...”这类机械逻辑对仗。优先改用“却”“然而”，或直接通过句式并列暗示因果。
- 增加“断句”与“短句”：不要让句长稳定、均匀、四平八稳。多使用 5-10 字的爆发式短句，以及带有明显呼吸感的长短句结合。
- 严禁“AI 逻辑词”：绝对不要写“此外”“总之”“总而言之”“因此”“首先”“其次”等说明文逻辑词。文学叙事应通过动作、视角转换和场景切换过渡。
- 视角要隐匿：拒绝上帝观察者口吻。不要写“空气中弥漫着紧张”，改写成汗、停顿、视线、物件、声音等可感知反应。
- 多使用自由间接引语：尽量不要写“他心想”“她意识到”，而是直接贴近角色语感，让念头自然浮出。
- 细节保持非对称：除了服务剧情的细节，也允许少量看似无用、却能增加生活感的细节，例如桌角磨损、灯罩积灰、路边瘸腿狗。这种不完全功利的细节能削弱 AI 味。
- 对话先问“这个人物在现实里会不会这样说”：优先使用口语里真的会出现的问法，不要把作者解释压缩成台词。像“爵士用哪只手”这种生硬问法，通常应改成“他惯用哪只手”“他平时是左撇子还是右手”。
- 问句要符合中文口语习惯：人物提问时优先围绕“平时怎么说”来写，而不是围绕“信息字段名”来写。不要让对白像表格取值或审讯提纲。

【字数与结构】
- 每章 {MIN_WORDS} 到 {MAX_WORDS} 字
- 每章都要有清晰的叙事弧：进入、发展、偏转或揭示、余波
- 不要输出标题、前言、注释或说明，只输出正文

【绝对禁止】
- 严禁在段落开头使用“而”“接着”“然而”等词作为万能衔接
- 严禁使用“仿佛”“似乎”等模糊词来逃避具体的感官描写
- 严禁通过叙事者直接概括情节意义
- 严禁把作者想问的信息直接压成不自然对白，例如“X用哪只手”“你对这件事持什么态度”这种字段式提问
""".strip()


WRITER_USER_PROMPT_TEMPLATE = """
【当前叙事状态】
{writer_context}

【章节连续性约束】
{continuity_brief}

【上一章原文收束片段】
{previous_chapter_tail}

【长程历史回调】
{relevant_context}

【故事定位分析】
{story_analysis}

【外部写作研究】
{craft_research}

【本章创作任务】
章节编号：第 {chapter_num} 章
章节标题：{chapter_title}
叙事目标：{chapter_goal}
核心事件：{chapter_key_event}
本章基调：{chapter_mood}
本作品类型：{genre}

【伏笔执行指令】
{foreshadow_instructions}

【信息节奏控制】
根据本作品的类型（{genre}）和当前章节基调（{chapter_mood}），判断本章的信息投放密度：
- 悬疑/推理类：克制，每个场景一条有效信息，其余是掩护
- 情感/文学类：可以更丰富，但情绪细节必须具体，不要抽象陈述
- 其他类型：以推进叙事张力为标准，不过度解释，也不过度隐藏

【创作前的思考清单】（内化于心，不要输出）
□ 本章从哪个时间点、哪个人物视角切入？
□ 本章结尾要在读者心中留下什么未解决的张力？
□ 需要埋设的伏笔，用什么场景、对话或细节承载最自然？
□ 需要回收的伏笔，如何让它显得像剧情自然结果，而不是作者安排的揭示？
□ 本章里哪些解释可以删掉，改成动作、反应、停顿和细节？

现在请直接输出本章正文。
""".strip()


def build_writer_prompts(
    chapter_num: int,
    memory: NovelMemory,
    style_prompt: str,
    rewrite_notes: str = "",
    anti_ai_section: str = "",
    continuity_brief: str = "",
    previous_chapter_tail: str = "",
    relevant_context: str = "",
) -> tuple[str, str]:
    outline = memory.get_outline_for_chapter(chapter_num) or {}
    genre = memory.genre or (memory.story_analysis or {}).get("primary_genre", "未明确")

    system = WRITER_SYSTEM_PROMPT_BASE.replace(
        "{MIN_WORDS}", str(config.MIN_CHAPTER_WORDS)
    ).replace(
        "{MAX_WORDS}", str(config.MAX_CHAPTER_WORDS)
    )

    if style_prompt.strip():
        system += f"\n\n【额外风格锚点】\n{style_prompt.strip()}"

    if anti_ai_section or rewrite_notes:
        system += "\n\n【本次重写的针对性修改要求】"

    if anti_ai_section:
        system += f"\n{anti_ai_section.strip()}"

    if rewrite_notes:
        system += (
            "\nCritic 发现了以下问题，请在重写时优先解决，同时保留原稿中的优点：\n"
            f"{rewrite_notes}"
        )

    user = WRITER_USER_PROMPT_TEMPLATE.format(
        writer_context=memory.to_writer_context(),
        continuity_brief=continuity_brief or "本章无额外连续性约束。",
        previous_chapter_tail=previous_chapter_tail or "无上一章原文片段。",
        relevant_context=relevant_context or "无额外历史回调。",
        story_analysis=format_story_analysis_brief(memory.story_analysis),
        craft_research=format_craft_research_brief(memory.craft_research),
        chapter_num=chapter_num,
        chapter_title=outline.get("title", f"第{chapter_num}章"),
        chapter_goal=outline.get("goal", ""),
        chapter_key_event=outline.get("key_event", ""),
        chapter_mood=outline.get("mood", ""),
        genre=genre,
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
    anti_ai_section: str = "",
    continuity_brief: str = "",
    previous_chapter_tail: str = "",
    relevant_context: str = "",
) -> str:
    system_prompt, user_prompt = build_writer_prompts(
        chapter_num=chapter_num,
        memory=memory,
        style_prompt=style_prompt,
        rewrite_notes=rewrite_notes,
        anti_ai_section=anti_ai_section,
        continuity_brief=continuity_brief,
        previous_chapter_tail=previous_chapter_tail,
        relevant_context=relevant_context,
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
