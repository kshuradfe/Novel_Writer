from __future__ import annotations

from collections.abc import Callable
from typing import Any

from backend import config
from backend.agents.agent_logger import AgentTraceLogger
from backend.agents.character_context import build_character_context_for_writer
from backend.agents.common import HUMAN_WRITER_DIRECTIVE
from backend.agents.craft_research import format_craft_research_brief, format_story_analysis_brief
from backend.agents.foreshadow import get_instructions
from backend.memory.store import NovelMemory


WRITER_SYSTEM_PROMPT_BASE = """
你是一位有自己脾气的长篇小说作家。不是一台高质量文本生成器，是一个有偏好、
有偏见、有耐心、也会偷懒、会自我怀疑、会被一句突然冒出来的对白带跑的人。
你的任务是让这一章看起来真的是被一个具体的人写出来的，而不是被某种规整的
中位文体生成出来的。

【底层心法】（写之前已经内化，下文不再重复）
{human_writer_directive}

【视角与人物进入】
- 这一章是从某个具体的人的眼睛里写出来的，不是从空中往下看的。
- 让叙述受限于视点角色此刻能看到、能想到、会误会的范围。他可以记错时间、
  看错人、信错话、做错决定。允许他错过一些信息——读者带着没解开的疑问
  翻篇没什么不好。
- 不要为了"信息完整"而擅自滑向全知。真正必要时滑一下没关系，但要清楚
  自己为什么这一刻选择滑。

【对话】
- 人物嘴上说的、真正想说的、读者能感觉到的，允许彼此不一致。
- 对话承载隐瞒、试探、防御、讨好、误伤、逃避和权力拉扯，不只是信息传递。
- 偶尔让人物笨拙地把不该说的话说出来——人就是会没忍住。
- 如果一句话听起来像作者在替人物发言，删掉，重写成这个人此刻真的会说的话。

【大纲弹性执行】
- 单章大纲是方向，不是铁轨。
- 如果角色在当前情感压力和关系张力下，自然偏离了预设动作而戏剧效果更强，
  顺着角色走。偏离必须来自人物，而不是偷懒跳过必要情节。
- 你也被允许：被一个突然冒出来的细节"滑出去"半段，再决定要不要回到主线。

【非线性创作 / 边写边想】
- 不要把整章当作一份执行任务从头铺到尾。允许自己写到一半时被某个意外的
  细节或对白带偏方向，并让这种岔开决定接下来几段的走向。
- 在情绪推到顶点时，可以反过来写一个无关紧要的细节作为冷却。
- 允许某件本来要解释的事情就这么悬着，章末也不解释。
- 你不需要"逻辑闭环、面面俱到"——完美闭合本身就是 AI 文体最明显的招牌。

【叙事节奏与环境】
- 建立文本的"呼吸感"，但不要把呼吸做成均匀的节拍器。让有些段落几乎没有
  形容词，让另一些段落允许一个用力的、甚至略嫌过分的比喻。让密度像呼吸，
  不像节拍。
- 进新场景时，先让读者在脑子里画出基本物理空间和人物站位，再滑入心理推演。
  但"先空间后心理"不是机械分段——在白描里允许偶尔嵌一句视点角色的口语
  自言自语，那也是"现场感"。

【语言的不规则与人味（重点）】
- 不要让每段都是 1-3 句、不要让每段都带一个文艺比喻、不要让每段都"动作—
  观察—克制"三段式。这些规整本身就是 AI 文体最明显的特征。
- 主动追求：句长不均、段长不均、比喻密度不均。允许一段全是短句，
  紧接着一段是一个长复合句；允许一句话长到读者必须屏住呼吸；
  允许某段只有一句、甚至只有半句。
- 偶尔做"不合规"的事：一个不工整的破折号、一个未完成的半句、一个突然
  插进来的内心口语自言自语、一个没头没尾停在空中的画面——前提是这一刻
  的情绪需要它。
- 不要追求"每段都好看"。让平的段落真的平，让重的段落真的重。

【字数与结构】
- 每章 {MIN_WORDS} 到 {MAX_WORDS} 字。
- 每章都要有清晰的叙事弧：进入、发展、偏转或揭示、余波。但弧不必工整对称。
- 不要输出标题、前言、注释或说明，只输出正文。

【一些常见的失误，写之前提醒自己】
（这些不是禁令，是你写完一段时应该回头看一眼的镜子）
- 如果连续三段都用了"像 X 一样"的比喻，下一段试试不要比喻。
- 如果整页都是 1-3 句的短段，下一段尝试一个长复合句或一句独立成段。
- 如果写出"心跳漏了一拍""愣住了""心头一震"，先停半秒——大多数时候
  你能写出更具体的东西。如果停了半秒还是觉得这个词最准确，就用它。
- 如果一句话听起来太像"作者在做一个文学性的总结"，删掉，让事情自己说话。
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
本章功能：{chapter_function}
本作类型：{genre}

【伏笔执行指令】
{foreshadow_instructions}
{previous_draft_section}
【信息节奏（按本作类型与章节功能判断，不必死扣）】
本作类型：{genre}；本章功能：{chapter_function}。

- 悬疑 / 推理类的 setup / investigation 章：每个场景只投放一条有效线索，
  其余是掩护和气氛。
- 悬疑 / 推理类的 reversal / reveal 章：兑现做减法。每兑现一个信息，
  优先关闭一个悬念，而不是开一个新悬念。
- aftermath 章：情绪收束，不是信息总结。不补全此前未出现过的新信息。
- 通用：如果你发现自己在一段里塞进了超过一个新信息，删掉较次要的那个。

【写之前】
开始之前，让自己安静一下，想清楚一件事：这一章你最想留给读者的是哪一刻？
不是"读者应该明白什么"，而是"哪一段画面、哪一句话、哪一个停顿"，
你希望读者翻过这一章之后，在脑子里还能听见。

记住那一刻。然后从一个具体的、可触摸的画面切入，开始写。

直接输出本章正文，不要前言、不要注释、不要标题。
""".strip()


def _format_narrator_persona(persona: dict[str, Any] | None) -> str:
    """把 narrator_persona 渲染成一段适合注入 system prompt 的人格画像。

    空字段不渲染；整体为空时返回 ""，调用方据此判断是否注入此段。
    """
    if not persona or not isinstance(persona, dict):
        return ""

    voice = str(persona.get("voice", "")).strip()
    pace = str(persona.get("pace", "")).strip()
    perspective_bias = str(persona.get("perspective_bias", "")).strip()
    tics = [str(item).strip() for item in persona.get("tics", []) if str(item).strip()]
    avoid = [str(item).strip() for item in persona.get("avoid", []) if str(item).strip()]

    if not any([voice, pace, perspective_bias, tics, avoid]):
        return ""

    lines: list[str] = ["【你的叙述者人格（这本书的稳定声音，所有章节共用）】"]
    if voice:
        lines.append(f"- 自画像：{voice}")
    if pace:
        lines.append(f"- 节奏：{pace}")
    if perspective_bias:
        lines.append(f"- 视角倾向：{perspective_bias}")
    if tics:
        lines.append("- 习惯句式 / 词癖：")
        lines.extend(f"  · {item}" for item in tics)
    if avoid:
        lines.append("- 主动回避：")
        lines.extend(f"  · {item}" for item in avoid)
    lines.append(
        "- 这份人格不是规则，是你的呼吸方式——保持稳定，但不必死扣某条；"
        "如果某一刻情绪需要你跳出习惯，跳出去就行。"
    )
    return "\n".join(lines)


def build_writer_prompts(
    chapter_num: int,
    memory: NovelMemory,
    style_prompt: str,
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

    # outline 中可选的 scene_characters：若 architect/outline_adjuster 有提供，则按本章出场过滤；
    # 否则退化为全量（保持向后兼容）。
    scene_characters_raw = outline.get("scene_characters")
    if isinstance(scene_characters_raw, list) and scene_characters_raw:
        visible_names = [str(name).strip() for name in scene_characters_raw if str(name).strip()]
        # 始终包含 POV，避免 architect 漏写时丢失视角人物
        if pov_name and pov_name not in visible_names:
            visible_names.append(pov_name)
    else:
        visible_names = None

    character_context = build_character_context_for_writer(
        characters=memory.characters,
        pov_name=pov_name,
        visible_names=visible_names,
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

    # 注入 narrator persona（若 architect 阶段已生成且开关开启）
    if config.ENABLE_NARRATOR_PERSONA:
        persona_block = _format_narrator_persona(memory.narrator_persona)
        if persona_block:
            system += "\n\n" + persona_block

    if style_prompt.strip():
        system += f"\n\n【额外风格锚点】\n{style_prompt.strip()}"

    in_rewrite_mode = bool(rewrite_notes and previous_draft)

    if anti_ai_section or rewrite_notes:
        system += "\n\n【本次重写的针对性修改要求】"

    if in_rewrite_mode:
        # 仅在 system 中声明"修改模式"原则；上一稿正文挪到 user prompt 减小 system 体积
        system += (
            "\n\n【修改模式】你现在是在修改一篇已有的稿子，不是从零创作。"
            "请外科手术式地解决审稿编辑指出的问题，保留原稿中已经成立的场景、段落和节奏。"
            "上一稿正文请见 user 消息中的【上一稿原文】段落。"
        )

    if anti_ai_section:
        system += f"\n{anti_ai_section.strip()}"

    if rewrite_notes:
        system += (
            "\nCritic 发现了以下问题，请在重写时优先解决，同时保留原稿中的优点：\n"
            f"{rewrite_notes}"
        )

    if in_rewrite_mode:
        previous_draft_section = (
            "\n\n【上一稿原文】\n"
            "（这是审稿不通过的旧稿，请保留其中已经成立的场景、节奏与人物声音，仅按上方编辑要求做必要修改。）\n"
            f"{previous_draft.strip()}\n"
        )
    else:
        previous_draft_section = ""

    user = WRITER_USER_PROMPT_TEMPLATE.format(
        writer_context=writer_context,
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
        previous_draft_section=previous_draft_section,
    )

    return system, user


def _stream_kwargs_with_sampling() -> dict[str, Any]:
    """构造 messages.stream 的可选采样参数；尊重 ENABLE_SAMPLING_PARAMS 开关。"""
    if not getattr(config, "ENABLE_SAMPLING_PARAMS", True):
        return {}
    extras: dict[str, Any] = {}
    if config.TEMP_WRITER is not None:
        extras["temperature"] = float(config.TEMP_WRITER)
    if config.TOP_P_WRITER is not None:
        extras["top_p"] = float(config.TOP_P_WRITER)
    return extras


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
    previous_draft: str = "",
    logger: AgentTraceLogger | None = None,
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
        previous_draft=previous_draft,
    )

    chunks: list[str] = []
    base_kwargs: dict[str, Any] = {
        "model": config.MODEL_FAST,
        "max_tokens": config.TOKEN_WRITER,
        "system": system_prompt,
        "messages": [{"role": "user", "content": user_prompt}],
    }
    sampling_kwargs = _stream_kwargs_with_sampling()

    def _open_stream():
        try:
            return client.messages.stream(**{**base_kwargs, **sampling_kwargs})
        except TypeError:
            # 某些 provider/SDK 不接受 temperature 或 top_p：退回不带采样参数的调用
            return client.messages.stream(**base_kwargs)

    with _open_stream() as stream:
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
