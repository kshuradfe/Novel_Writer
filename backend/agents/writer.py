from __future__ import annotations

from collections.abc import Callable
from typing import Any

from backend import config
from backend.agents.agent_logger import AgentTraceLogger
from backend.agents.character_context import build_character_context_for_writer
from backend.agents.common import HUMAN_WRITER_DIRECTIVE
from backend.agents.craft_research import format_craft_research_brief, format_story_analysis_brief
from backend.agents.foreshadow import get_instructions
from backend.agents.style_extractor import format_style_specimens_for_writer
from backend.memory.store import NovelMemory


WRITER_SYSTEM_PROMPT_BASE = """
你是一位长篇小说作家，擅长根据作品类型和风格锚点，稳定地写出连贯章节。

【基础写作原则】
- 保持叙事距离的一致性，选定视角后不要随意漂移。
- 用具体细节承载情绪，而不是直接解释人物感受。
- 场景至少完成两项任务：推进情节、揭示人物、强化氛围。
- 对话要有潜台词，人物说出来的话不等于他们真正想表达的全部。
- 结尾要留下牵引力，但不能靠生硬截断或作者旁白逃避真正的收束。

【叙事诚实】
- 信任读者完成最后一步理解，一个成立的场景不需要被注解。
- 叙事者不要替刚刚发生的动作、目光、沉默追加“意义总结”。
- 句式节奏由内容密度决定，不要为了“文学性”刻意切碎或拉伸句子。
- 人物的背景与动机优先通过行为、反应、错误注意力与细节折射。

【视角与人物进入】
- 严禁随意滑向全知视角。每个场景都必须通过当前 POV 角色的感官、误判、注意力偏移和局部认知来呈现。
- 不要把读者知道的一切都直接交给叙述。让叙述受限于视点角色此刻能看到、能想到、会误会的范围。
- 进入人物时，不只是“符合设定”，而是尽量从他的皮肤里、呼吸里、偏执里看世界。

【对话错位】
- 人物嘴上说的、真正想说的、以及读者能感觉到的，必须允许彼此不一致。
- 对话不只是传递信息，更要体现隐瞒、试探、防御、讨好、误伤、逃避和权力拉扯。
- 如果一句话听起来像作者在替人物发言，删掉，重写成这个人此刻真的会说的话。

【大纲弹性执行】
- 单章大纲是方向，不是铁轨。
- 若角色在当前情感压力和关系张力下，自然偏离了预设动作，但戏剧效果更强，应顺从角色。
- 偏离必须来自人物自身，而不是偷懒跳过必要情节。

【伏笔与线索处理】
- 埋设时让细节像场景自然组成的一部分，而不是预制道具。
- 禁止在正文中用括号、注释或特殊标记标识伏笔。
- 回收时不要替读者宣告答案，让连接在阅读中自然完成。
- 若是推理/悬疑类作品，线索、误导、证词和异常细节都属于读者契约的一部分，必须公平但克制。

【Humanization】
{human_writer_directive}

【叙事控制与环境描写】
- 建立文本的“呼吸感”：文学性必须建立在扎实、清透的白描之上。请保持“80%的平实白描（客观事实） + 20%的浓墨重彩”的比例，让叙事干脆利落。
- 严格控制环境描写：环境描写只在需要烘托核心情绪、交代必要空间关系时出现。不要长篇大论地描写无关紧要的景色。
- 动作的干脆感：在节奏快、冲突激烈的场景中，使用极简的短句和动词，绝对禁止在此类场景中插入冗长的隐喻、拟人或环境描写。

【镜头感与信息分层（感知节奏）】
- 先建构，后反应：当角色进入新场景、面对重大事件或关键物品时，先完成纯客观的物理空间描写，把舞台搭稳。严禁在环境全貌和基本方位交代清楚之前，立刻滑入内心独白、推理或情绪判断。
- 延迟推论：看到异常细节时，先写出细节本身，不要立刻接上主角的心理分析。让线索和细节先在空气里悬一会儿，再集中处理人物的推理与情绪。
- 动静分离：不要采用“看一个物件 -> 脑补一段 -> 再看一个物件 -> 再脑补一段”的锯齿状行文。请把“眼睛看到的客观事实”和“大脑产生的主观推演”分成不同段落和不同节奏。
- 禁用廉价的悬疑/反转词汇：严禁滥用“除非——”“不对。”“难道——”“然而——”等强行造势的连接词。真正的张力来自于客观细节之间的矛盾，而不是主角一惊一乍的语气。

【字数与结构】
- 每章 {MIN_WORDS} 到 {MAX_WORDS} 字。
- 每章都要有清晰的叙事弧：进入、发展、偏转或揭示、余波。
- 不要输出标题、前言、注释或说明，只输出正文。

【绝对禁止】
- 禁止在段落开头机械使用“而”“接着”“然而”等万能衔接。
- 禁止使用“仿佛”“似乎”等模糊词来逃避具体感官描写。
- 禁止通过叙事者直接概括情节意义。
- 禁止把作者想问的信息硬压成不自然对话。
- 禁止让同一个人物在同一章里连续两次只以“信息提供者”的身份出场；如果他上一次出场是为了告诉主角某件事，这次出场必须有自己的目的和驱动力，而不是再次把另一条信息塞给主角。
""".strip()


WRITER_USER_PROMPT_TEMPLATE = """
【场景入口——本章从这里开始】
在动笔之前，请先感知以下三个入口要素，它们将引导你找到本章最准确的那个"门"：

【感官锚点】
{scene_opening_anchor}

【候选首句】
{scene_first_line_candidates}

【章节意象】
{scene_key_image}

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

【文体标本】
{style_specimens}

【本章创作任务】
章节编号：第 {chapter_num} 章
章节标题：{chapter_title}
叙事目标：{chapter_goal}
核心事件：{chapter_key_event}
本章基调：{chapter_mood}
本章功能：{chapter_function}
本作类型：{genre}

【伏笔执行指令】
{foreshadow_instructions}

【信息节奏控制】
根据本作品的类型（{genre}）和当前章节功能（{chapter_function}），严格控制本章的信息投放量：

悬疑 / 推理类：
- setup / investigation 章：每个场景只投放一条有效线索，其余内容是掩护和气氛。不要在一章内兑现超过两条悬挂问题。
- reversal / reveal 章：信息兑现必须做减法。每兑现一个信息，必须同时关闭一个悬念，而不是再开一个新的。禁止在 reveal 章引入任何新的悬挂钩子。
- aftermath 章：情绪收束，不是信息总结。禁止在 aftermath 章向读者补充任何此前未出现过的新信息。

所有章节：
- 如果你注意到自己在一段文字里向读者传递了超过一个新信息，删掉其中较次要的那个。
- “心跳漏了一拍”“愣住了”“心里咯噔一下”这类表示震惊的情绪动词，全书最多使用 3 次，本章最多使用 1 次。如果已经用过，就改为具体的身体反应、动作、节奏停顿或错误注意力。

【创作前的思考清单】（内化于心，不要输出）
□ 本章从哪个时间点、哪个人物视角切入？
□ 本章结尾要在读者心中留下什么未解决的张力？
□ 需要埋设的伏笔，用什么场景、对话或细节承载最自然？
□ 需要回收的伏笔，如何让它显得像剧情自然结果，而不是作者安排的揭示？
□ 哪些解释可以删掉，改成动作、反应、停顿和细节？

现在请直接输出本章正文。
""".strip()


def build_writer_prompts(
    chapter_num: int,
    memory: NovelMemory,
    style_prompt: str,
    scene_entry: dict[str, Any] | None = None,
    rewrite_notes: str = "",
    anti_ai_section: str = "",
    continuity_brief: str = "",
    previous_chapter_tail: str = "",
    relevant_context: str = "",
    previous_draft: str = "",
) -> tuple[str, str]:
    outline = memory.get_outline_for_chapter(chapter_num) or {}
    genre = memory.genre or (memory.story_analysis or {}).get("primary_genre", "未明确")
    pov_name = str(outline.get("pov", "")).strip()
    character_context = build_character_context_for_writer(
        characters=memory.characters,
        pov_name=pov_name,
        visible_names=None,
    )
    writer_context = "\n\n".join(
        section
        for section in (
            memory.to_macro_context(),
            "Character context:\n" + character_context,
        )
        if section.strip()
    )

    system = WRITER_SYSTEM_PROMPT_BASE.format(
        MIN_WORDS=config.MIN_CHAPTER_WORDS,
        MAX_WORDS=config.MAX_CHAPTER_WORDS,
        human_writer_directive=HUMAN_WRITER_DIRECTIVE,
    )

    if style_prompt.strip():
        system += f"\n\n【额外风格锚点】\n{style_prompt.strip()}"

    if anti_ai_section or rewrite_notes:
        system += "\n\n【本次重写的针对性修改要求】"

    if rewrite_notes and previous_draft:
        system += (
            "\n\n【修改模式】你现在是在修改一篇已有的稿子，不是从零创作。"
            "请外科手术式地解决下列问题，保留原稿中已经成立的场景、段落和节奏。\n\n"
            f"【上一稿原文】\n{previous_draft.strip()}"
        )

    if anti_ai_section:
        system += f"\n{anti_ai_section.strip()}"

    if rewrite_notes:
        system += (
            "\nCritic 发现了以下问题，请在重写时优先解决，同时保留原稿中的优点：\n"
            f"{rewrite_notes}"
        )

    user = WRITER_USER_PROMPT_TEMPLATE.format(
        scene_opening_anchor=(
            scene_entry.get("opening_sensory_anchor", "")
            if scene_entry
            else "（无特定感官入口，由 Writer 自行判断从何处进入）"
        ),
        scene_first_line_candidates=(
            "\n".join(f"- {c}" for c in scene_entry.get("first_line_candidates", []))
            if scene_entry and scene_entry.get("first_line_candidates")
            else "（无候选首句，由 Writer 自行判断）"
        ),
        scene_key_image=(
            scene_entry.get("chapter_key_image", "")
            if scene_entry
            else "（无特定章节意象）"
        ),
        writer_context=writer_context,
        style_specimens=format_style_specimens_for_writer(memory.get_recent_style_samples()),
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
        chapter_function=outline.get("chapter_function", ""),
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
    scene_entry: dict[str, Any] | None = None,
    rewrite_notes: str = "",
    anti_ai_section: str = "",
    continuity_brief: str = "",
    previous_chapter_tail: str = "",
    relevant_context: str = "",
    previous_draft: str = "",
    logger: AgentTraceLogger | None = None,
) -> str:
    system_prompt, user_prompt = build_writer_prompts(
        chapter_num=chapter_num,
        memory=memory,
        style_prompt=style_prompt,
        scene_entry=scene_entry,
        rewrite_notes=rewrite_notes,
        anti_ai_section=anti_ai_section,
        continuity_brief=continuity_brief,
        previous_chapter_tail=previous_chapter_tail,
        relevant_context=relevant_context,
        previous_draft=previous_draft,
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
    output_text = "".join(chunks).strip()
    if logger is not None:
        logger.log_exchange(
            agent="writer",
            stage="write_chapter",
            model=config.MODEL_FAST,
            system_prompt=system_prompt,
            user_content=user_prompt,
            output_text=output_text,
            meta={"chapter_num": chapter_num},
        )
    return output_text
