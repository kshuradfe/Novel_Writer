from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from backend import config


@dataclass
class ForeshadowItem:
    id: str
    content: str
    planted_chapter: int
    resolve_chapter: int
    how_to_plant: str
    how_to_resolve: str
    resolved: bool = False
    resolve_note: str = ""


@dataclass
class Character:
    name: str
    traits: list[str]
    background: str
    arc: str
    current_state: str


@dataclass
class ChapterSummary:
    chapter_num: int
    title: str
    summary: str
    key_events: list[str]
    mood: str
    suspicion_threads: list[str] = field(default_factory=list)
    active_lies: list[str] = field(default_factory=list)
    opening_state: str = ""
    ending_state: str = ""
    scene_transition: str = ""
    continuity_flags: list[str] = field(default_factory=list)
    hanging_threads: list[str] = field(default_factory=list)


def _coerce_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


@dataclass
class NovelMemory:
    title: str = ""
    theme: str = ""
    genre: str = ""
    outline: list[dict[str, Any]] = field(default_factory=list)
    foreshadows: list[ForeshadowItem] = field(default_factory=list)
    characters: list[Character] = field(default_factory=list)
    chapters: list[ChapterSummary] = field(default_factory=list)
    story_analysis: dict[str, Any] | None = None
    craft_research: dict[str, Any] | None = None

    def add_chapter(self, chapter_summary: ChapterSummary) -> None:
        self.chapters = [item for item in self.chapters if item.chapter_num != chapter_summary.chapter_num]
        self.chapters.append(chapter_summary)
        self.chapters.sort(key=lambda item: item.chapter_num)

    def get_pending_foreshadows(self, chapter_num: int) -> list[ForeshadowItem]:
        return [
            item
            for item in self.foreshadows
            if not item.resolved and item.resolve_chapter <= chapter_num
        ]

    def get_foreshadows_to_plant(self, chapter_num: int) -> list[ForeshadowItem]:
        return [item for item in self.foreshadows if item.planted_chapter == chapter_num]

    def mark_foreshadow_resolved(self, fid: str, note: str) -> None:
        for item in self.foreshadows:
            if item.id == fid:
                item.resolved = True
                item.resolve_note = note
                return

    def get_recent_context(self, n: int | None = None) -> str:
        limit = n or config.RECENT_CONTEXT_CHAPTERS
        recent = self.chapters[-limit:]
        if not recent:
            return "暂无已完成章节。"

        blocks: list[str] = []
        for chapter in recent:
            lines = [
                f"第{chapter.chapter_num}章《{chapter.title}》",
                f"摘要：{chapter.summary}",
            ]
            if chapter.opening_state:
                lines.append(f"开场状态：{chapter.opening_state}")
            if chapter.ending_state:
                lines.append(f"收束状态：{chapter.ending_state}")
            if chapter.key_events:
                lines.append("关键事件：" + "；".join(chapter.key_events))
            if chapter.suspicion_threads:
                lines.append("怀疑关系：" + "；".join(chapter.suspicion_threads))
            if chapter.active_lies:
                lines.append("谎言与隐瞒：" + "；".join(chapter.active_lies))
            if chapter.scene_transition:
                lines.append(f"转场记录：{chapter.scene_transition}")
            if chapter.continuity_flags:
                lines.append("下一章必须承接：" + "；".join(chapter.continuity_flags))
            if chapter.hanging_threads:
                lines.append("悬挂问题：" + "；".join(chapter.hanging_threads))
            if chapter.mood:
                lines.append(f"基调：{chapter.mood}")
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks)

    def get_outline_for_chapter(self, chapter_num: int) -> dict[str, Any] | None:
        for item in self.outline:
            if int(item.get("chapter", 0)) == chapter_num:
                return item
        return None

    def get_chapter_function(self, chapter_num: int) -> str:
        outline = self.get_outline_for_chapter(chapter_num) or {}
        return str(outline.get("chapter_function", "")).strip()

    def get_chapter_summary(self, chapter_num: int) -> ChapterSummary | None:
        for item in self.chapters:
            if item.chapter_num == chapter_num:
                return item
        return None

    def get_previous_chapter_summary(self, chapter_num: int) -> ChapterSummary | None:
        if chapter_num <= 1:
            return None
        return self.get_chapter_summary(chapter_num - 1)

    def get_recent_chapter_summaries_before(self, chapter_num: int, limit: int = 3) -> list[ChapterSummary]:
        previous = [item for item in self.chapters if item.chapter_num < chapter_num]
        return previous[-limit:]

    def to_writer_context(self) -> str:
        sections: list[str] = []

        if self.theme:
            sections.append(f"全书主题：{self.theme}")
        if self.genre:
            sections.append(f"作品类型：{self.genre}")

        if self.story_analysis:
            contract = _coerce_list(self.story_analysis.get("structural_promises"))
            focus = _coerce_list(self.story_analysis.get("craft_focus"))
            if contract:
                sections.append("读者契约：" + "；".join(contract))
            if focus:
                sections.append("当前写作重点：" + "；".join(focus))

        if self.characters:
            character_lines = []
            for character in self.characters:
                trait_text = "、".join(character.traits)
                character_lines.append(
                    f"- {character.name} | 特征：{trait_text} | 当前状态：{character.current_state}"
                )
            sections.append("人物状态：\n" + "\n".join(character_lines))

        sections.append("近期剧情：\n" + self.get_recent_context())

        previous = self.get_previous_chapter_summary(len(self.chapters) + 1)
        if previous:
            if previous.ending_state:
                sections.append("上一章结束状态：\n" + previous.ending_state)
            if previous.continuity_flags:
                sections.append(
                    "当前必须承接的连续性事实：\n"
                    + "\n".join([f"- {item}" for item in previous.continuity_flags])
                )
            if previous.hanging_threads:
                sections.append(
                    "未兑现的悬挂问题：\n"
                    + "\n".join([f"- {item}" for item in previous.hanging_threads])
                )

        pending_resolutions = self.get_pending_foreshadows(len(self.chapters) + 1)
        if pending_resolutions:
            sections.append(
                "待回收伏笔：\n"
                + "\n".join(
                    [
                        f"- {item.id}: {item.content} | 预计在第{item.resolve_chapter}章回收"
                        for item in pending_resolutions
                    ]
                )
            )

        return "\n\n".join(section for section in sections if section.strip())

    def get_stats(self) -> dict[str, int]:
        total_foreshadows = len(self.foreshadows)
        resolved = sum(1 for item in self.foreshadows if item.resolved)
        return {
            "total_chapters": len(self.outline),
            "completed_chapters": len(self.chapters),
            "total_foreshadows": total_foreshadows,
            "resolved_foreshadows": resolved,
            "pending_foreshadows": total_foreshadows - resolved,
            "characters": len(self.characters),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": config.STATE_VERSION,
            "title": self.title,
            "theme": self.theme,
            "genre": self.genre,
            "outline": self.outline,
            "foreshadows": [asdict(item) for item in self.foreshadows],
            "characters": [asdict(item) for item in self.characters],
            "chapters": [asdict(item) for item in self.chapters],
            "story_analysis": self.story_analysis,
            "craft_research": self.craft_research,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "NovelMemory":
        return cls(
            title=str(payload.get("title", "")),
            theme=str(payload.get("theme", "")),
            genre=str(payload.get("genre", "")),
            outline=list(payload.get("outline", [])),
            foreshadows=[
                ForeshadowItem(**item) for item in payload.get("foreshadows", [])
            ],
            characters=[
                Character(**item) for item in payload.get("characters", [])
            ],
            chapters=[
                ChapterSummary(
                    chapter_num=int(item.get("chapter_num", 0)),
                    title=str(item.get("title", "")),
                    summary=str(item.get("summary", "")),
                    key_events=_coerce_list(item.get("key_events", [])),
                    mood=str(item.get("mood", "")),
                    suspicion_threads=_coerce_list(item.get("suspicion_threads", [])),
                    active_lies=_coerce_list(item.get("active_lies", [])),
                    opening_state=str(item.get("opening_state", "")),
                    ending_state=str(item.get("ending_state", "")),
                    scene_transition=str(item.get("scene_transition", "")),
                    continuity_flags=_coerce_list(item.get("continuity_flags", [])),
                    hanging_threads=_coerce_list(item.get("hanging_threads", [])),
                )
                for item in payload.get("chapters", [])
            ],
            story_analysis=payload.get("story_analysis"),
            craft_research=payload.get("craft_research"),
        )

    def save(self, path: str) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str) -> "NovelMemory":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(payload)
