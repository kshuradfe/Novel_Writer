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
class CharacterRelation:
    target: str
    surface: str
    underlying: str
    last_interaction: str
    trust_level: str


@dataclass
class CharacterKnowledge:
    critical_secrets: list[str] = field(default_factory=list)
    suspects: list[str] = field(default_factory=list)
    wrong_beliefs: list[str] = field(default_factory=list)


@dataclass
class CharacterAgenda:
    immediate: str = ""
    deferred: str = ""
    concealed: str = ""


@dataclass
class Character:
    name: str
    traits: list[str]
    background: str
    arc: str
    current_state: str
    relations: list[CharacterRelation] = field(default_factory=list)
    knowledge: CharacterKnowledge = field(default_factory=CharacterKnowledge)
    agenda: CharacterAgenda = field(default_factory=CharacterAgenda)
    inner_voice: str = ""
    physical_and_buffs: str = ""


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


@dataclass
class ChapterStyle:
    """从单章正文中萃取的文体标本，供后续章节 Writer 参照。"""
    chapter_num: int
    rhythm_pattern: str = ""
    dialogue_samples: list[str] = field(default_factory=list)
    description_samples: list[str] = field(default_factory=list)
    character_voice_samples: dict[str, list[str]] = field(default_factory=dict)
    style_markers: list[str] = field(default_factory=list)
    best_moment: str = ""


def _coerce_list(value: Any) -> list[str]:
    if isinstance(value, list):
        cleaned: list[str] = []
        for item in value:
            text = str(item).strip()
            if text:
                cleaned.append(text)
        return cleaned
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _join_lines(items: list[str], title: str) -> str:
    if not items:
        return ""
    return title + "\n" + "\n".join(f"- {item}" for item in items)


def serialize_character(character: Character) -> dict[str, Any]:
    return asdict(character)


@dataclass
class NovelMemory:
    title: str = ""
    theme: str = ""
    genre: str = ""
    outline: list[dict[str, Any]] = field(default_factory=list)
    foreshadows: list[ForeshadowItem] = field(default_factory=list)
    characters: list[Character] = field(default_factory=list)
    chapters: list[ChapterSummary] = field(default_factory=list)
    style_samples: list[ChapterStyle] = field(default_factory=list)
    story_analysis: dict[str, Any] | None = None
    craft_research: dict[str, Any] | None = None
    unresolved_warnings: dict[int, list[dict[str, Any]]] = field(default_factory=dict)

    def add_chapter(self, chapter_summary: ChapterSummary) -> None:
        self.chapters = [item for item in self.chapters if item.chapter_num != chapter_summary.chapter_num]
        self.chapters.append(chapter_summary)
        self.chapters.sort(key=lambda item: item.chapter_num)

    def add_style_sample(self, style: ChapterStyle) -> None:
        """Add or replace a style sample for a chapter."""
        self.style_samples = [item for item in self.style_samples if item.chapter_num != style.chapter_num]
        self.style_samples.append(style)
        self.style_samples.sort(key=lambda item: item.chapter_num)

    def get_recent_style_samples(self, limit: int = 3) -> list[ChapterStyle]:
        """Get the most recent style samples for style injection."""
        if not self.style_samples:
            return []
        return self.style_samples[-limit:]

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

    def get_recent_context(self, n: int | None = None, max_chars: int = 1200) -> str:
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
        result = "\n\n".join(blocks)
        if len(result) <= max_chars:
            return result

        latest_block = blocks[-1] if blocks else ""
        if len(latest_block) >= max_chars:
            return latest_block[-max_chars:]

        truncated = result[-max_chars:]
        split_index = truncated.find("\n\n")
        if split_index != -1:
            candidate = truncated[split_index + 2 :]
            if candidate.strip():
                return candidate
        return truncated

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

    def to_macro_context(self) -> str:
        sections: list[str] = []

        if self.theme:
            sections.append(f"Theme: {self.theme}")
        if self.genre:
            sections.append(f"Genre: {self.genre}")

        if self.story_analysis:
            contract = _coerce_list(self.story_analysis.get("structural_promises"))
            focus = _coerce_list(self.story_analysis.get("craft_focus"))
            if contract:
                sections.append("Reader contract: " + "; ".join(contract))
            if focus:
                sections.append("Current craft focus: " + "; ".join(focus))

        sections.append("Recent chapters:\n" + self.get_recent_context())

        previous = self.chapters[-1] if self.chapters else None
        current_chapter_num = (previous.chapter_num + 1) if previous else 1
        current_outline = self.get_outline_for_chapter(current_chapter_num) or {}
        current_function = str(current_outline.get("chapter_function", "")).strip()
        if previous:
            if previous.ending_state:
                sections.append("Previous chapter ending state:\n" + previous.ending_state)
            if previous.continuity_flags:
                sections.append(_join_lines(previous.continuity_flags, "Continuity facts that must carry forward:"))
            if previous.hanging_threads:
                sections.append(_join_lines(previous.hanging_threads, "Unresolved hanging threads:"))

        pending_resolutions = self.get_pending_foreshadows(current_chapter_num)
        is_endgame = current_chapter_num >= len(self.outline) - 1 or current_function in {"reveal", "aftermath"}
        foreshadow_limit = 3 if is_endgame else 5
        hidden_pending = 0
        if len(pending_resolutions) > foreshadow_limit:
            original_count = len(pending_resolutions)
            pending_resolutions = sorted(
                pending_resolutions,
                key=lambda item: (item.resolve_chapter, item.planted_chapter, item.id),
            )[:foreshadow_limit]
            hidden_pending = original_count - len(pending_resolutions)
        if pending_resolutions:
            pending_block = (
                "Pending foreshadows to resolve:\n"
                + "\n".join(
                    f"- {item.id}: {item.content} | expected around chapter {item.resolve_chapter}"
                    for item in pending_resolutions
                )
            )
            if hidden_pending:
                pending_block += (
                    "\n"
                    f"- Endgame reduction note: {hidden_pending} additional overdue foreshadows are intentionally hidden here; "
                    "do not force all of them into the same chapter."
                )
            sections.append(pending_block)

        unresolved_lines: list[str] = []
        warning_chapters = [chapter_num for chapter_num in sorted(self.unresolved_warnings) if chapter_num < current_chapter_num]
        for chapter_num in warning_chapters[-2:]:
            issues = self.unresolved_warnings.get(chapter_num, [])
            for issue in issues:
                description = str(issue.get("description", "")).strip()
                suggestion = str(issue.get("suggestion", "")).strip()
                if not description:
                    continue
                if suggestion:
                    unresolved_lines.append(
                        f"- Chapter {chapter_num} unresolved major issue: {description}; writing note: {suggestion}"
                    )
                else:
                    unresolved_lines.append(f"- Chapter {chapter_num} unresolved major issue: {description}")
        if len(unresolved_lines) > 4:
            unresolved_lines = unresolved_lines[-4:]
        if unresolved_lines:
            sections.append("Outstanding major issues carried forward:\n" + "\n".join(unresolved_lines))

        return "\n\n".join(section for section in sections if section.strip())

    def to_writer_context(self) -> str:
        return self.to_macro_context()

    def add_unresolved_warning(self, chapter_num: int, issues: list[dict[str, Any]]) -> None:
        cleaned: list[dict[str, Any]] = []
        for issue in issues:
            if not isinstance(issue, dict):
                continue
            cleaned.append(
                {
                    "type": str(issue.get("type", "")),
                    "severity": str(issue.get("severity", "")),
                    "location": str(issue.get("location", "")),
                    "description": str(issue.get("description", "")),
                    "suggestion": str(issue.get("suggestion", "")),
                }
            )
        if cleaned:
            self.unresolved_warnings[int(chapter_num)] = cleaned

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
            "characters": [serialize_character(item) for item in self.characters],
            "chapters": [asdict(item) for item in self.chapters],
            "style_samples": [asdict(item) for item in self.style_samples],
            "story_analysis": self.story_analysis,
            "craft_research": self.craft_research,
            "unresolved_warnings": {
                str(chapter_num): issues for chapter_num, issues in self.unresolved_warnings.items()
            },
        }

    @classmethod
    def _foreshadow_from_dict(cls, item: dict[str, Any]) -> ForeshadowItem:
        return ForeshadowItem(
            id=str(item.get("id", "")),
            content=str(item.get("content", "")),
            planted_chapter=int(item.get("planted_chapter", 0)),
            resolve_chapter=int(item.get("resolve_chapter", 0)),
            how_to_plant=str(item.get("how_to_plant", "")),
            how_to_resolve=str(item.get("how_to_resolve", "")),
            resolved=bool(item.get("resolved", False)),
            resolve_note=str(item.get("resolve_note", "")),
        )

    @classmethod
    def _character_from_dict(cls, item: dict[str, Any]) -> Character:
        relations = [
            CharacterRelation(
                target=str(rel.get("target", "")),
                surface=str(rel.get("surface", "")),
                underlying=str(rel.get("underlying", "")),
                last_interaction=str(rel.get("last_interaction", "")),
                trust_level=str(rel.get("trust_level", "")),
            )
            for rel in item.get("relations", [])
            if isinstance(rel, dict)
        ]

        raw_knowledge = item.get("knowledge", {}) or {}
        knowledge = CharacterKnowledge(
            critical_secrets=_coerce_list(raw_knowledge.get("critical_secrets") or raw_knowledge.get("knows", [])),
            suspects=_coerce_list(raw_knowledge.get("suspects", [])),
            wrong_beliefs=_coerce_list(raw_knowledge.get("wrong_beliefs", [])),
        )

        raw_agenda = item.get("agenda", {}) or {}
        agenda = CharacterAgenda(
            immediate=str(raw_agenda.get("immediate", "")),
            deferred=str(raw_agenda.get("deferred", "")),
            concealed=str(raw_agenda.get("concealed", "")),
        )

        return Character(
            name=str(item.get("name", "")),
            traits=_coerce_list(item.get("traits", [])),
            background=str(item.get("background", "")),
            arc=str(item.get("arc", "")),
            current_state=str(item.get("current_state", "")),
            relations=relations,
            knowledge=knowledge,
            agenda=agenda,
            inner_voice=str(item.get("inner_voice", "")),
            physical_and_buffs=str(item.get("physical_and_buffs", "")),
        )

    @classmethod
    def _style_sample_from_dict(cls, item: dict[str, Any]) -> ChapterStyle:
        return ChapterStyle(
            chapter_num=int(item.get("chapter_num", 0)),
            rhythm_pattern=str(item.get("rhythm_pattern", "")),
            dialogue_samples=_coerce_list(item.get("dialogue_samples", [])),
            description_samples=_coerce_list(item.get("description_samples", [])),
            character_voice_samples={
                str(k): _coerce_list(v)
                for k, v in (item.get("character_voice_samples") or {}).items()
            },
            style_markers=_coerce_list(item.get("style_markers", [])),
            best_moment=str(item.get("best_moment", "")),
        )

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "NovelMemory":
        return cls(
            title=str(payload.get("title", "")),
            theme=str(payload.get("theme", "")),
            genre=str(payload.get("genre", "")),
            outline=list(payload.get("outline", [])),
            foreshadows=[cls._foreshadow_from_dict(item) for item in payload.get("foreshadows", [])],
            characters=[cls._character_from_dict(item) for item in payload.get("characters", [])],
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
            style_samples=[
                cls._style_sample_from_dict(item)
                for item in payload.get("style_samples", [])
            ],
            story_analysis=payload.get("story_analysis"),
            craft_research=payload.get("craft_research"),
            unresolved_warnings={
                int(chapter_num): [
                    {
                        "type": str(issue.get("type", "")),
                        "severity": str(issue.get("severity", "")),
                        "location": str(issue.get("location", "")),
                        "description": str(issue.get("description", "")),
                        "suggestion": str(issue.get("suggestion", "")),
                    }
                    for issue in issues
                    if isinstance(issue, dict)
                ]
                for chapter_num, issues in (payload.get("unresolved_warnings", {}) or {}).items()
            },
        )

    def save(self, path: str) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str) -> "NovelMemory":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(payload)
