from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from backend import config
from backend.agents.agent_logger import AgentTraceLogger
from backend.agents.common import HUMAN_WRITER_DIRECTIVE, parse_json_block, response_text, strip_code_fences
from backend.memory.store import NovelMemory


@dataclass
class ChapterStyle:
    """文体标本：从单章正文中萃取的实际语言样本。"""
    chapter_num: int
    # 句式节奏
    rhythm_pattern: str  # 描述性，如"短促见长，关键处用超短句单独成段"
    # 对话腔调标本
    dialogue_samples: list[str] = field(default_factory=list)  # 3-5个最有代表性的对话句，原文
    # 描写方式标本
    description_samples: list[str] = field(default_factory=list)  # 3-5个环境/动作描写句，原文
    # 人物声音标本（按角色名索引）
    character_voice_samples: dict[str, list[str]] = field(default_factory=dict)
    # 这章反复出现的词/短语/句式结构
    style_markers: list[str] = field(default_factory=list)
    # 这章最成功的一个时刻（原文）
    best_moment: str = ""


STYLE_EXTRACTOR_SYSTEM_PROMPT = """
你是一位文体编辑，负责从已完成的小说章节中萃取这本书独有的语言基因。

【任务】
阅读本章正文，提取能代表本章文体特征的的实际文本标本。这些标本将提供给后续章节的 Writer 作为写作参照。

【提取要求】

1. 对话腔调标本（dialogue_samples）
选取3-5个最有代表性的对话句子，必须是原文摘录。
优先选：带有角色说话癖好的、有潜台词的、不寻常句式的。
禁止概括或转述，必须是原文。

2. 描写方式标本（description_samples）
选取3-5个最有代表性的环境或动作描写句，必须是原文。
优先选：有感官细节的、有画面感的、有独特观察角度的。
禁止概括，必须是原文。

3. 句式节奏（rhythm_pattern）
用一段话描述本章的句式节奏特征。例如：
- "中短句为主，关键情绪点用超短句单独成段"
- "舒展型描写，句内从句较多，节奏慢"
- "短促紧压，对话与动作交替，喘息感强"
注意：这是描述，不是规定风格。

4. 人物声音标本（character_voice_samples）
按角色名记录，每个角色列出2-3个属于这个角色特有的说话/反应方式。
如果有角色在特定情绪下的语言模式变化，也要记录。
格式：{{"角色名": ["原文句子1", "原文句子2"]}}

5. 文体标记词（style_markers）
列出本章反复出现的词/短语/句式结构（3-8个）。
这些是这个作者/这本书在写作时无意识地反复使用的语言习惯。

6. 最成功时刻（best_moment）
摘录本章中你认为最有文学效果的一段（几句话），必须是原文。
这一段的标准：读完后有东西留下来——不是信息，是感觉。

【输出格式】
只输出合法 JSON：
{{
  "rhythm_pattern": "",
  "dialogue_samples": [""],
  "description_samples": [""],
  "character_voice_samples": {{}},
  "style_markers": [""],
  "best_moment": ""
}}
""".strip()


STYLE_EXTRACTOR_SCHEMA_HINT = """
{
  "rhythm_pattern": "",
  "dialogue_samples": [""],
  "description_samples": [""],
  "character_voice_samples": {},
  "style_markers": [""],
  "best_moment": ""
}
""".strip()


def _repair_style_extractor_text(client: Any, invalid_text: str, logger: AgentTraceLogger | None = None) -> str:
    system_prompt = (
        "你是一个 JSON 修复器。"
        "请把用户提供的文体萃取结果修复为合法 JSON 对象。"
        "保留原有语义，不要补充解释，不要使用 Markdown，只输出 JSON。"
    )
    user_content = (
        "请把下面这段文体萃取输出修复成合法 JSON。\n"
        f"目标结构：\n{STYLE_EXTRACTOR_SCHEMA_HINT}\n\n"
        f"原始内容：\n{strip_code_fences(invalid_text)}"
    )
    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=config.TOKEN_CRITIC,
        system=system_prompt,
        messages=[{"role": "user", "content": user_content}],
    )
    output_text = response_text(response)
    if logger is not None:
        logger.log_exchange(
            agent="style_extractor",
            stage="repair",
            model=config.MODEL_STRONG,
            system_prompt=system_prompt,
            user_content=user_content,
            output_text=output_text,
        )
    return output_text


def extract_chapter_style(
    client: Any,
    chapter_num: int,
    chapter_text: str,
    logger: AgentTraceLogger | None = None,
) -> ChapterStyle:
    """
    Extract ChapterStyle from the given chapter text.
    Called immediately after a chapter passes review and is finalized.
    """
    system_prompt = STYLE_EXTRACTOR_SYSTEM_PROMPT.format(human_writer_directive=HUMAN_WRITER_DIRECTIVE)
    user_content = f"请萃取以下正文的文体特征：\n\n{chapter_text}"

    response = client.messages.create(
        model=config.MODEL_STRONG,
        max_tokens=config.TOKEN_CRITIC,
        system=system_prompt,
        messages=[{"role": "user", "content": user_content}],
    )

    raw_text = response_text(response)
    if logger is not None:
        logger.log_exchange(
            agent="style_extractor",
            stage="extract",
            model=config.MODEL_STRONG,
            system_prompt=system_prompt,
            user_content=user_content,
            output_text=raw_text,
            meta={"chapter_num": chapter_num},
        )

    try:
        result = parse_json_block(raw_text)
    except Exception:
        repaired_text = _repair_style_extractor_text(client, raw_text, logger)
        try:
            result = parse_json_block(repaired_text)
        except Exception as repair_exc:
            # Non-fatal: return empty style rather than crashing
            snippet = strip_code_fences(raw_text).strip()[:300]
            if logger is not None:
                logger.log_exchange(
                    agent="style_extractor",
                    stage="extract_failed",
                    model=config.MODEL_STRONG,
                    system_prompt=system_prompt,
                    user_content=user_content,
                    output_text=f"Style extraction failed: {repair_exc}\nSnippet: {snippet}",
                    meta={"chapter_num": chapter_num},
                )
            return ChapterStyle(chapter_num=chapter_num, rhythm_pattern="")

    rhythm = str(result.get("rhythm_pattern", "")).strip()

    dialogue_raw = result.get("dialogue_samples", [])
    dialogue_samples: list[str] = []
    if isinstance(dialogue_raw, list):
        dialogue_samples = [str(s).strip() for s in dialogue_raw if str(s).strip()]

    desc_raw = result.get("description_samples", [])
    description_samples: list[str] = []
    if isinstance(desc_raw, list):
        description_samples = [str(s).strip() for s in desc_raw if str(s).strip()]

    voice_raw = result.get("character_voice_samples", {})
    character_voice_samples: dict[str, list[str]] = {}
    if isinstance(voice_raw, dict):
        for name, samples in voice_raw.items():
            if isinstance(samples, list):
                character_voice_samples[str(name)] = [str(s).strip() for s in samples if str(s).strip()]

    markers_raw = result.get("style_markers", [])
    style_markers: list[str] = []
    if isinstance(markers_raw, list):
        style_markers = [str(m).strip() for m in markers_raw if str(m).strip()]

    best_moment = str(result.get("best_moment", "")).strip()

    return ChapterStyle(
        chapter_num=chapter_num,
        rhythm_pattern=rhythm,
        dialogue_samples=dialogue_samples,
        description_samples=description_samples,
        character_voice_samples=character_voice_samples,
        style_markers=style_markers,
        best_moment=best_moment,
    )


def format_style_specimens_for_writer(
    recent_styles: list[ChapterStyle],
    max_chapters: int = 3,
) -> str:
    """
    Format recent ChapterStyle specimens into a prose block for the Writer prompt.
    Shows actual quoted sentences from the book's own prose as style reference.
    """
    if not recent_styles:
        return ""

    chapters_to_show = recent_styles[-max_chapters:]
    blocks: list[str] = ["【本书已建立的文体标本】"]

    for style in chapters_to_show:
        blocks.append(f"\n—— 第{style.chapter_num}章文体标本 ——")

        if style.rhythm_pattern:
            blocks.append(f"句式节奏：{style.rhythm_pattern}")

        if style.dialogue_samples:
            blocks.append("对话腔调标本：")
            for sample in style.dialogue_samples:
                blocks.append(f"  「{sample}」")

        if style.description_samples:
            blocks.append("描写方式标本：")
            for sample in style.description_samples:
                blocks.append(f"  「{sample}」")

        if style.character_voice_samples:
            blocks.append("人物声音标本：")
            for name, samples in style.character_voice_samples.items():
                blocks.append(f"  [{name}]")
                for sample in samples:
                    blocks.append(f"    「{sample}」")

        if style.best_moment:
            blocks.append(f"本章最成功时刻：")
            blocks.append(f"  「{style.best_moment}」")

    return "\n".join(blocks)
