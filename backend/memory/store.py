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
    story_analysis: dict[str, Any] | None = None
    craft_research: dict[str, Any] | None = None
    narrator_persona: dict[str, Any] | None = None
    unresolved_warnings: dict[int, list[dict[str, Any]]] = field(default_factory=dict)

    def add_chapter(self, chapter_summary: ChapterSummary) -> None:
        self.chapters = [item for item in self.chapters if item.chapter_num != chapter_summary.chapter_num]
        self.chapters.append(chapter_summary)
        self.chapters.sort(key=lambda item: item.chapter_num)
        # 新章落地后顺手做一次 TTL 衰减，避免 unresolved_warnings / 旧章 continuity_flags 缓慢膨胀
        self.prune_unresolved_warnings(chapter_summary.chapter_num)
        self._decay_old_continuity_flags(chapter_summary)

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
        """生成最近 N 章的紧凑回顾。

        关键原则：**最新一章的 ending_state 与 continuity_flags 必须保留**——
        这两个字段直接喂给下一章 writer / critic / continuity，是连续性的硬事实。
        旧实现使用末段字符截断（`result[-max_chars:]`），在长 summary 场景下会
        把最新章的关键字段切掉，所以这里改为按字段优先级、按预算自上而下填入。
        """
        limit = n or config.RECENT_CONTEXT_CHAPTERS
        recent = self.chapters[-limit:]
        if not recent:
            return "暂无已完成章节。"

        if max_chars <= 0:
            return ""

        full_blocks = [self._format_chapter_block(chapter, compact=False) for chapter in recent]
        full_text = "\n\n".join(full_blocks)
        if len(full_text) <= max_chars:
            return full_text

        # 预算紧张时：最新章用完整块，更早章只保留摘要级关键字段，
        # 按"最新优先"逐章塞入直到撑满预算。
        latest = recent[-1]
        latest_block = self._format_chapter_block(latest, compact=False)
        if len(latest_block) >= max_chars:
            # 最新章本身就超预算 → 只保留连续性最关键的字段拼装
            return self._format_chapter_block(latest, compact=True)[:max_chars]

        included = [latest_block]
        used = len(latest_block)
        # 倒序填入更早章节的紧凑块
        for chapter in reversed(recent[:-1]):
            block = self._format_chapter_block(chapter, compact=True)
            if not block:
                continue
            # +2 为 "\n\n" 分隔符
            if used + len(block) + 2 > max_chars:
                continue
            included.insert(0, block)
            used += len(block) + 2

        return "\n\n".join(included)

    @staticmethod
    def _format_chapter_block(chapter: ChapterSummary, *, compact: bool) -> str:
        """渲染单章块。compact=True 时只保留对下一章续写最关键的字段。"""
        if compact:
            lines = [f"第{chapter.chapter_num}章《{chapter.title}》"]
            if chapter.ending_state:
                lines.append(f"收束状态：{chapter.ending_state}")
            if chapter.continuity_flags:
                lines.append("下一章必须承接：" + "；".join(chapter.continuity_flags))
            if chapter.hanging_threads:
                lines.append("悬挂问题：" + "；".join(chapter.hanging_threads))
            return "\n".join(lines)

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
        return "\n".join(lines)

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

    def clear_unresolved_warning(self, chapter_num: int) -> None:
        """Critic 通过 patch 关闭某章遗留问题时显式清除该章的 warning。"""
        self.unresolved_warnings.pop(int(chapter_num), None)

    def prune_unresolved_warnings(self, current_chapter: int, ttl: int | None = None) -> int:
        """按 TTL 衰减 / 淘汰陈旧的 unresolved_warnings。

        策略：
        - 距离 current_chapter 超过 ttl 章未关闭 → 直接淘汰（被认为已自然解决或不再相关）
        - 距离超过 ttl // 2 章 → severity 自动从 major / critical 降级为 minor
        返回被清理（淘汰 + 降级）的条目数量。
        """
        ttl_value = ttl if ttl is not None else getattr(config, "UNRESOLVED_WARNING_TTL", 5)
        if ttl_value <= 0:
            return 0
        downgrade_after = max(1, ttl_value // 2)
        affected = 0
        stale_chapters: list[int] = []
        for chapter_num, issues in list(self.unresolved_warnings.items()):
            age = current_chapter - int(chapter_num)
            if age <= 0:
                continue
            if age > ttl_value:
                stale_chapters.append(chapter_num)
                affected += len(issues)
                continue
            if age >= downgrade_after:
                for issue in issues:
                    severity = str(issue.get("severity", "")).strip().lower()
                    if severity in {"major", "critical", "blocker"}:
                        issue["severity"] = "minor"
                        affected += 1
        for chapter_num in stale_chapters:
            self.unresolved_warnings.pop(chapter_num, None)
        return affected

    def _decay_old_continuity_flags(self, latest_chapter: ChapterSummary, ttl: int | None = None) -> None:
        """在新章写入后衰减更早章节的 continuity_flags：
        若该 flag 超过 TTL 章仍未在后续 summary / ending_state / flags / threads 中被引用，
        则视为已消化并淘汰。

        引用判定策略（粗粒度但抗噪）：
        - 把 flag 文本按中英文标点切碎，对每个片段取前 2 字作为 key（去除空白）
        - 任一 key 在 haystack（后续章节关键字段拼接而成）中出现即视为仍被引用
        - 选择 2-gram 而非整段精确匹配，是为了允许后续章节用不同句式提及同一事件
        """
        ttl_value = ttl if ttl is not None else getattr(config, "CONTINUITY_FLAG_TTL", 3)
        if ttl_value <= 0:
            return
        for chapter in self.chapters:
            if chapter is latest_chapter:
                continue
            age = latest_chapter.chapter_num - chapter.chapter_num
            if age < ttl_value or not chapter.continuity_flags:
                continue
            haystack_chapters = [
                item
                for item in self.chapters
                if chapter.chapter_num < item.chapter_num <= latest_chapter.chapter_num
            ]
            haystack = "\n".join(
                "\n".join(
                    [
                        item.summary,
                        item.ending_state,
                        "；".join(item.continuity_flags),
                        "；".join(item.hanging_threads),
                    ]
                )
                for item in haystack_chapters
            )
            kept: list[str] = []
            for flag in chapter.continuity_flags:
                if not flag.strip():
                    continue
                if self._flag_still_referenced(flag, haystack):
                    kept.append(flag)
            chapter.continuity_flags = kept

    @staticmethod
    def _flag_still_referenced(flag: str, haystack: str) -> bool:
        """判断 flag 是否仍被 haystack 引用：取多个 2-gram 候选，任一命中即视为引用。"""
        if not haystack:
            return False
        # 标点（中英文常见）切碎
        seps = "，。；！？、：,.;!?:\n\r\t 　/—-·"
        candidates: list[str] = []
        buf = []
        for ch in flag:
            if ch in seps:
                if buf:
                    candidates.append("".join(buf))
                    buf = []
            else:
                buf.append(ch)
        if buf:
            candidates.append("".join(buf))
        # 整段也作为候选
        candidates.append(flag.strip())

        keys: set[str] = set()
        for fragment in candidates:
            text = fragment.strip()
            if len(text) >= 2:
                keys.add(text[:2])
                # 同时取尾部 2 字，提高匹配率
                keys.add(text[-2:])
        for key in keys:
            if key and key in haystack:
                return True
        return False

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
            "story_analysis": self.story_analysis,
            "craft_research": self.craft_research,
            "narrator_persona": self.narrator_persona,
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
            story_analysis=payload.get("story_analysis"),
            craft_research=payload.get("craft_research"),
            narrator_persona=payload.get("narrator_persona") if isinstance(payload.get("narrator_persona"), dict) else None,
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
