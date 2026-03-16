from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backend import config


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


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
        existing = {chapter.chapter_num: chapter for chapter in self.chapters}
        existing[chapter_summary.chapter_num] = chapter_summary
        self.chapters = sorted(existing.values(), key=lambda chapter: chapter.chapter_num)

    def get_pending_foreshadows(self, chapter_num: int) -> list[ForeshadowItem]:
        return [
            item
            for item in self.foreshadows
            if item.resolve_chapter == chapter_num and not item.resolved
        ]

    def get_foreshadows_to_plant(self, chapter_num: int) -> list[ForeshadowItem]:
        return [item for item in self.foreshadows if item.planted_chapter == chapter_num]

    def mark_foreshadow_resolved(self, fid: str, note: str) -> None:
        for item in self.foreshadows:
            if item.id == fid:
                item.resolved = True
                item.resolve_note = note
                break

    def get_recent_context(self, n: int = config.RECENT_CONTEXT_CHAPTERS) -> str:
        recent = self.chapters[-n:]
        if not recent:
            return "暂无已完成章节。"

        lines: list[str] = []
        for chapter in recent:
            events = "；".join(chapter.key_events)
            line = f"第{chapter.chapter_num}章《{chapter.title}》[{chapter.mood}]：{chapter.summary}"
            if events:
                line += f" 关键事件：{events}"
            lines.append(line)
        return "\n".join(lines)

    def to_writer_context(self) -> str:
        character_lines = []
        for character in self.characters:
            traits = "、".join(character.traits)
            character_lines.append(
                f"- {character.name} | 特征：{traits} | 背景：{character.background} | 弧线：{character.arc} | 当前状态：{character.current_state}"
            )

        unresolved = [item for item in self.foreshadows if not item.resolved]
        foreshadow_lines = []
        for item in sorted(unresolved, key=lambda entry: (entry.resolve_chapter, entry.planted_chapter, entry.id)):
            foreshadow_lines.append(
                f"- {item.id}：{item.content}（埋设：第{item.planted_chapter}章，回收：第{item.resolve_chapter}章）"
            )

        sections = [
            f"标题：{self.title or '待定'}",
            f"主题：{self.theme or '未设定'}",
            f"类型：{self.genre or '未设定'}",
            "人物状态：\n" + ("\n".join(character_lines) if character_lines else "暂无人物信息。"),
            "近期剧情：\n" + self.get_recent_context(),
            "待处理伏笔：\n" + ("\n".join(foreshadow_lines) if foreshadow_lines else "暂无待回收伏笔。"),
        ]

        if self.story_analysis:
            sections.append(
                "创作定位：\n"
                + f"- 主类型：{self.story_analysis.get('primary_genre', '')}\n"
                + f"- 形式：{self.story_analysis.get('novel_form', '')}\n"
                + f"- 读者契约：{self.story_analysis.get('reader_contract', '')}"
            )

        if self.craft_research:
            must_haves = self.craft_research.get("must_haves", [])
            pitfalls = self.craft_research.get("pitfalls", [])
            sections.append(
                "写作提醒：\n"
                + ("- 必须做到：\n" + "\n".join(f"  * {item}" for item in must_haves) if must_haves else "- 必须做到：暂无")
                + "\n"
                + ("- 重点避坑：\n" + "\n".join(f"  * {item}" for item in pitfalls) if pitfalls else "- 重点避坑：暂无")
            )

        return "\n\n".join(sections)

    def get_stats(self) -> dict[str, int]:
        resolved = sum(1 for item in self.foreshadows if item.resolved)
        total = len(self.foreshadows)
        return {
            "total_chapters": len(self.outline),
            "completed_chapters": len(self.chapters),
            "total_foreshadows": total,
            "resolved_foreshadows": resolved,
            "pending_foreshadows": total - resolved,
            "characters": len(self.characters),
        }

    def get_outline_for_chapter(self, chapter_num: int) -> dict[str, Any] | None:
        for item in self.outline:
            if int(item.get("chapter", 0)) == chapter_num:
                return item
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": config.STATE_VERSION,
            "saved_at": _utc_now(),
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
            title=payload.get("title", ""),
            theme=payload.get("theme", ""),
            genre=payload.get("genre", ""),
            outline=list(payload.get("outline", [])),
            foreshadows=[ForeshadowItem(**item) for item in payload.get("foreshadows", [])],
            characters=[Character(**item) for item in payload.get("characters", [])],
            chapters=[ChapterSummary(**item) for item in payload.get("chapters", [])],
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
