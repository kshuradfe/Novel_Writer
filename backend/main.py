from __future__ import annotations

import sys
import traceback
from dataclasses import asdict
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import config
from backend.agents.agent_logger import build_agent_trace_logger
from backend.agents.architect import build_blueprint
from backend.agents.character import update_characters
from backend.agents.continuity import (
    build_continuity_brief,
    build_retrieval_query,
    chapter_tail,
    format_continuity_brief,
    should_use_vector_context,
)
from backend.agents.craft_research import research_story_craft
from backend.agents.critic import critique_chapter
from backend.agents.outline_adjuster import adjust_future_outline
from backend.agents.review_context import build_chapter_review_context
from backend.agents.rewriter import (
    MAX_PATCH_FAILURES,
    MAX_PATCH_PLAN_LEN,
    PatchStats,
    apply_patch_plan,
)
from backend.agents.story_analyzer import analyze_story
from backend.agents.summarizer import summarize_chapter
from backend.agents.writer import write_chapter
from backend.memory.store import NovelMemory
from backend.memory.vector_store import build_vector_store
from backend.task_manager import TaskManager


def provider_for_model(model: str) -> str:
    normalized = model.strip().lower()
    if normalized.startswith("claude"):
        return "anthropic"
    if "minimax" in normalized:
        return "minimax"
    raise RuntimeError(f"Unsupported model provider for model: {model}")


class RoutedMessages:
    def __init__(self, provider_clients: dict[str, Any]) -> None:
        self.provider_clients = provider_clients

    def _client_for_model(self, model: str) -> Any:
        provider = provider_for_model(model)
        client = self.provider_clients.get(provider)
        if client is None:
            if provider == "minimax":
                raise RuntimeError("MINIMAX_API_KEY is not configured.")
            raise RuntimeError("ANTHROPIC_API_KEY is not configured.")
        return client

    def create(self, **kwargs: Any) -> Any:
        model = str(kwargs.get("model", "")).strip()
        client = self._client_for_model(model)
        return client.messages.create(**kwargs)

    def stream(self, **kwargs: Any) -> Any:
        model = str(kwargs.get("model", "")).strip()
        client = self._client_for_model(model)
        return client.messages.stream(**kwargs)


class RoutedClient:
    def __init__(self, provider_clients: dict[str, Any]) -> None:
        self.messages = RoutedMessages(provider_clients)
        self.provider_clients = provider_clients

    def supports_tools(self, model: str) -> bool:
        """Provider/模型能力声明。复用 llm_tools.supports_tools 静态判断。

        若需要在运行时按 provider 在线探测一次再缓存，可在此扩展。
        """
        from backend.agents.llm_tools import supports_tools as _supports

        return _supports(model)


def _build_provider_clients() -> dict[str, Any]:
    try:
        from anthropic import Anthropic
    except ImportError as exc:
        raise RuntimeError("anthropic package is not installed.") from exc

    provider_clients: dict[str, Any] = {}

    if config.ANTHROPIC_API_KEY:
        kwargs: dict[str, Any] = {"api_key": config.ANTHROPIC_API_KEY}
        if config.ANTHROPIC_BASE_URL:
            kwargs["base_url"] = config.ANTHROPIC_BASE_URL
        provider_clients["anthropic"] = Anthropic(**kwargs)

    if config.MINIMAX_API_KEY:
        kwargs = {"api_key": config.MINIMAX_API_KEY}
        if config.MINIMAX_BASE_URL:
            kwargs["base_url"] = config.MINIMAX_BASE_URL
        provider_clients["minimax"] = Anthropic(**kwargs)

    return provider_clients


def get_llm_client() -> Any:
    provider_clients = _build_provider_clients()
    required_providers = {provider_for_model(config.MODEL_STRONG), provider_for_model(config.MODEL_FAST)}
    missing = [provider for provider in required_providers if provider not in provider_clients]
    if missing:
        raise RuntimeError(f"Missing API credentials for provider(s): {', '.join(sorted(missing))}")
    return RoutedClient(provider_clients)


def _style_prompt(style_hint: str) -> str:
    base = config.STYLE_PROMPT
    if not style_hint.strip():
        return base
    return (
        base
        + "\n\n"
        + "【本作品的风格锚点】\n"
        + style_hint.strip()
        + "\n\n"
        + "注意：风格锚点定义创作方向，普适叙事准则是底线，两者同时生效，风格锚点不能凌驾于底线之上。"
    )


def _is_cross_chapter_issue(issue: dict[str, Any]) -> bool:
    joined = " ".join(str(issue.get(key, "")) for key in ("location", "description", "suggestion"))
    keywords = ["上一章", "前3章", "前3", "与第", "章节功能", "重复前章", "兑现过早", "漂移"]
    return any(keyword in joined for keyword in keywords)


def _rewrite_notes(review: dict[str, Any]) -> str:
    lines: list[str] = []

    outline_adjustment_note = str(review.get("outline_adjustment_note", "")).strip()
    if outline_adjustment_note:
        lines.append(f"- [outline_adjustment] {outline_adjustment_note}")

    cross_findings = review.get("cross_chapter_findings", [])
    if isinstance(cross_findings, list):
        for finding in cross_findings:
            finding_text = str(finding).strip()
            if finding_text:
                lines.append(f"- [cross_chapter] {finding_text}")

    issues = list(review.get("issues", []))
    issues.sort(key=lambda item: (0 if _is_cross_chapter_issue(item) else 1, item.get("type", "")))

    for issue in issues:
        lines.append(
            f"- [{issue.get('type', 'issue')}/{issue.get('severity', 'minor')}] "
            f"{issue.get('description', '')}；建议：{issue.get('suggestion', '')}"
        )
    return "\n".join(lines)


def _anti_ai_rewrite_section(review: dict[str, Any]) -> str:
    anti_ai = review.get("anti_ai_rewrites", [])
    if not anti_ai:
        return ""

    rewrite_instructions = "\n".join(
        [
            f"- [{item.get('location', '未知位置')}] "
            f"{item.get('problem', 'AI痕迹问题')} → "
            f"{item.get('rewrite_instruction', '请按审稿意见重写该处')}"
            for item in anti_ai
        ]
    )
    return (
        "【AI味修改指令——逐条执行，不可跳过】\n"
        "以下问题由审稿编辑标注，必须在重写时逐条处理：\n"
        f"{rewrite_instructions}"
    )


# ---------------------------------------------------------------------------
# Rewriter / patch decision
# ---------------------------------------------------------------------------

# 当 critic 评分低于该阈值时，跳过局部 patch，直接整章重写。
_PATCH_SCORE_THRESHOLD: float = 4.0


def _should_attempt_patch(review: dict[str, Any]) -> tuple[bool, str]:
    """根据 critic 输出决定是否尝试 patch 路径。

    返回 (should_patch, reason)。reason 仅用于日志/事件。
    """
    try:
        score = float(review.get("score", 0) or 0)
    except (TypeError, ValueError):
        score = 0.0
    if score < _PATCH_SCORE_THRESHOLD:
        return False, f"score_below_threshold({score}<{_PATCH_SCORE_THRESHOLD})"

    patch_plan = review.get("patch_plan") or []
    if not isinstance(patch_plan, list) or not patch_plan:
        return False, "empty_patch_plan"
    if len(patch_plan) > MAX_PATCH_PLAN_LEN:
        return False, f"patch_plan_too_long({len(patch_plan)}>{MAX_PATCH_PLAN_LEN})"

    return True, "ok"


def _prime_vector_store(task_manager: TaskManager, task_id: str, memory: NovelMemory, vector_store: Any) -> None:
    for chapter in memory.chapters:
        try:
            text = task_manager.read_chapter_text(task_id, chapter.chapter_num)
        except FileNotFoundError:
            continue
        vector_store.add_chapter(chapter.chapter_num, text)


def _apply_outline_adjustment(
    client: Any,
    task_manager: TaskManager,
    task_id: str,
    memory: NovelMemory,
    current_chapter: int,
    review: dict[str, Any],
    chapter_text: str,
    chapter_summary: str,
    logger: Any | None = None,
) -> None:
    adjustment_note = str(review.get("outline_adjustment_note", "")).strip()
    raw_outline_patch = review.get("outline_patch") or []
    outline_patch = [item for item in raw_outline_patch if isinstance(item, dict)]

    # 仅在 patch 或 note 非空时才调用 outline_adjuster；这两者都空时 critic 没有提出调整意图。
    if not outline_patch and not adjustment_note:
        return

    updated_future_outline = adjust_future_outline(
        client=client,
        memory=memory,
        current_chapter=current_chapter,
        adjustment_note=adjustment_note,
        chapter_text=chapter_text,
        chapter_summary=chapter_summary,
        outline_patch=outline_patch,
        logger=logger,
    )
    if not updated_future_outline:
        return

    future_by_chapter = {int(item["chapter"]): item for item in updated_future_outline}
    merged_outline: list[dict[str, Any]] = []
    for item in memory.outline:
        chapter = int(item.get("chapter", 0))
        merged_outline.append(future_by_chapter.get(chapter, item))

    memory.outline = merged_outline
    task_manager.persist_memory(task_id, memory)
    task_manager.save_blueprint(
        task_id,
        {
            "title": memory.title,
            "theme": memory.theme,
            "genre": memory.genre,
            "outline": memory.outline,
            "foreshadows": [asdict(item) for item in memory.foreshadows],
            "characters": [asdict(item) for item in memory.characters],
        },
    )


def _repair_recent_continuity_memory(
    client: Any,
    task_manager: TaskManager,
    task_id: str,
    memory: NovelMemory,
    chapters_back: int = 3,
    logger: Any | None = None,
) -> None:
    recent = memory.chapters[-chapters_back:]
    for chapter in recent:
        if chapter.ending_state and chapter.continuity_flags:
            continue
        try:
            chapter_text = task_manager.read_chapter_text(task_id, chapter.chapter_num)
        except FileNotFoundError:
            continue
        refreshed = summarize_chapter(client, chapter_text, chapter.chapter_num, chapter.title, logger=logger)
        memory.add_chapter(refreshed)


def generate_novel(
    task_manager: TaskManager,
    task_id: str,
    premise: str,
    num_chapters: int,
    style_hint: str = "",
    resume: bool = False,
    llm_client: Any | None = None,
    web_research_enabled: bool | None = None,
) -> None:
    client = llm_client or get_llm_client()
    style_prompt = _style_prompt(style_hint)
    use_web_research = config.ENABLE_WEB_RESEARCH if web_research_enabled is None else web_research_enabled
    logger = build_agent_trace_logger(task_manager.task_dir(task_id))

    try:
        memory = task_manager.load_memory(task_id) if resume else None
        if memory is None:
            memory = NovelMemory()

            task_manager.emit(task_id, "analysis_start")
            analysis = analyze_story(client, premise, num_chapters, style_hint, logger=logger)
            memory.story_analysis = analysis
            task_manager.save_story_analysis(task_id, analysis)
            task_manager.persist_memory(task_id, memory)
            task_manager.emit(task_id, "analysis_done", {"story_analysis": analysis})

            task_manager.emit(task_id, "research_start")
            craft_research, notes = research_story_craft(client, analysis, use_web=use_web_research, logger=logger)
            notes_path = task_manager.save_research_notes(task_id, notes)
            memory.craft_research = craft_research
            task_manager.persist_memory(task_id, memory)
            task_manager.emit(
                task_id,
                "research_done",
                {
                    "story_analysis": analysis,
                    "craft_research": craft_research,
                    "research_notes_path": str(notes_path),
                },
            )

            task_manager.emit(task_id, "architect_start")
            blueprint = build_blueprint(
                client,
                premise,
                num_chapters,
                memory,
                story_analysis=memory.story_analysis,
                craft_research=memory.craft_research,
                logger=logger,
            )
            task_manager.save_blueprint(task_id, blueprint)
            task_manager.persist_memory(task_id, memory)
            task_manager.emit(
                task_id,
                "architect_done",
                {
                    "title": memory.title,
                    "genre": memory.genre,
                    "foreshadows": [asdict(item) for item in memory.foreshadows],
                    "characters": [asdict(item) for item in memory.characters],
                    "total_chapters": len(memory.outline),
                    "stats": memory.get_stats(),
                    "story_analysis": memory.story_analysis,
                    "craft_research": memory.craft_research,
                },
            )
        else:
            task_manager.update_snapshot(
                task_id,
                status="running",
                phase="writing",
                current_agent="Writer",
                title=memory.title,
                genre=memory.genre,
                foreshadows=[asdict(item) for item in memory.foreshadows],
                characters=[asdict(item) for item in memory.characters],
                stats=memory.get_stats(),
                story_analysis=memory.story_analysis,
                craft_research=memory.craft_research,
            )

        planned_total_chapters = len(memory.outline) or num_chapters
        vector_store = build_vector_store(enabled=should_use_vector_context(memory, planned_total_chapters))

        if resume and memory.chapters:
            _repair_recent_continuity_memory(client, task_manager, task_id, memory, logger=logger)
            task_manager.persist_memory(task_id, memory)
            _prime_vector_store(task_manager, task_id, memory, vector_store)

        snapshot = task_manager.get_snapshot(task_id)
        start_chapter = snapshot.get("last_completed_chapter", 0) + 1
        total_chapters = planned_total_chapters

        for chapter_num in range(start_chapter, total_chapters + 1):
            rewrite_notes = ""
            anti_ai_section = ""
            previous_draft = ""
            previous_review: dict[str, Any] | None = None
            for attempt in range(config.MAX_CRITIC_RETRIES + 1):
                outline = memory.get_outline_for_chapter(chapter_num) or {}
                pov_name = str(outline.get("pov", "")).strip()
                previous_tail = ""
                if chapter_num > 1:
                    try:
                        previous_tail = chapter_tail(task_manager.read_chapter_text(task_id, chapter_num - 1))
                    except FileNotFoundError:
                        previous_tail = ""

                retrieval_query = build_retrieval_query(memory, chapter_num)
                relevant_contexts = vector_store.query_relevant_context(retrieval_query, n_results=3)
                continuity_brief = build_continuity_brief(
                    memory=memory,
                    chapter_num=chapter_num,
                    previous_chapter_tail=previous_tail,
                    relevant_contexts=relevant_contexts,
                )
                continuity_text = format_continuity_brief(continuity_brief)
                relevant_context_text = (
                    "\n\n".join(
                        f"相关历史片段 {index}：\n{snippet}"
                        for index, snippet in enumerate(relevant_contexts[:3], start=1)
                        if snippet.strip()
                    )
                    or "无额外历史回调。"
                )
                review_context = build_chapter_review_context(
                    task_manager=task_manager,
                    task_id=task_id,
                    memory=memory,
                    chapter_num=chapter_num,
                    total_chapters=total_chapters,
                    relevant_contexts=relevant_contexts,
                )

                # ---------------------------------------------------------
                # Decide writing strategy: patch-first vs full rewrite
                # ---------------------------------------------------------
                patch_stats: PatchStats | None = None
                used_patch_path = False
                if attempt > 0 and previous_review is not None and previous_draft:
                    should_patch, patch_reason = _should_attempt_patch(previous_review)
                    if should_patch:
                        task_manager.emit(
                            task_id,
                            "rewriting",
                            {
                                "chapter": chapter_num,
                                "attempt": attempt + 1,
                                "mode": "patch",
                                "patch_count": len(previous_review.get("patch_plan") or []),
                            },
                        )
                        patched_text, patch_stats = apply_patch_plan(
                            previous_draft,
                            list(previous_review.get("patch_plan") or []),
                            client=client,
                            model=config.MODEL_STRONG,
                            chapter_num=chapter_num,
                            logger=logger,
                        )
                        if not patch_stats.fallback_required:
                            chapter_text = patched_text
                            used_patch_path = True
                            task_manager.emit(
                                task_id,
                                "patch_applied",
                                {
                                    "chapter": chapter_num,
                                    "attempt": attempt + 1,
                                    "stats": patch_stats.to_dict(),
                                },
                            )
                        else:
                            task_manager.emit(
                                task_id,
                                "patch_fallback",
                                {
                                    "chapter": chapter_num,
                                    "attempt": attempt + 1,
                                    "reason": patch_stats.fallback_reason,
                                    "stats": patch_stats.to_dict(),
                                },
                            )
                    else:
                        task_manager.emit(
                            task_id,
                            "patch_fallback",
                            {
                                "chapter": chapter_num,
                                "attempt": attempt + 1,
                                "reason": patch_reason,
                            },
                        )

                if not used_patch_path:
                    task_manager.emit(
                        task_id,
                        "writing_start",
                        {
                            "chapter": chapter_num,
                            "total": total_chapters,
                            "attempt": attempt + 1,
                            "mode": "full_rewrite" if attempt > 0 else "first_draft",
                        },
                    )
                    chapter_text = write_chapter(
                        client=client,
                        chapter_num=chapter_num,
                        memory=memory,
                        style_prompt=style_prompt,
                        stream_callback=lambda token, task_id=task_id: task_manager.emit(
                            task_id, "writing_token", {"token": token}
                        ),
                        rewrite_notes=rewrite_notes,
                        anti_ai_section=anti_ai_section,
                        continuity_brief=continuity_text,
                        previous_chapter_tail=previous_tail,
                        relevant_context=relevant_context_text,
                        previous_draft=previous_draft if attempt > 0 else "",
                        logger=logger,
                    )

                task_manager.emit(task_id, "critic_start", {"chapter": chapter_num})
                review = critique_chapter(
                    client,
                    chapter_text,
                    chapter_num,
                    memory,
                    previous_chapter_tail=previous_tail,
                    continuity_brief=continuity_text,
                    review_context=review_context,
                    logger=logger,
                )
                task_manager.emit(task_id, "critic_done", {"review": review, "chapter": chapter_num})

                if review.get("pass") or attempt == config.MAX_CRITIC_RETRIES:
                    forced = not review.get("pass") and attempt == config.MAX_CRITIC_RETRIES
                    major_issues = [
                        issue
                        for issue in review.get("issues", [])
                        if str(issue.get("severity", "")).lower() == "major"
                    ]
                    if forced and major_issues:
                        memory.add_unresolved_warning(chapter_num, major_issues)
                    for fid in review.get("resolved_foreshadows", []):
                        memory.mark_foreshadow_resolved(fid, f"第{chapter_num}章")

                    character_updates = update_characters(
                        client,
                        chapter_text,
                        chapter_num,
                        memory,
                        pov_name=pov_name,
                        logger=logger,
                    )
                    outline = memory.get_outline_for_chapter(chapter_num) or {}
                    chapter_title = outline.get("title", f"第{chapter_num}章")
                    summary = summarize_chapter(client, chapter_text, chapter_num, chapter_title, logger=logger)
                    memory.add_chapter(summary)
                    _apply_outline_adjustment(
                        client=client,
                        task_manager=task_manager,
                        task_id=task_id,
                        memory=memory,
                        current_chapter=chapter_num,
                        review=review,
                        chapter_text=chapter_text,
                        chapter_summary=summary.summary,
                        logger=logger,
                    )
                    task_manager.save_chapter_text(task_id, chapter_num, chapter_text)
                    task_manager.persist_memory(task_id, memory)
                    vector_store.add_chapter(chapter_num, chapter_text)

                    task_manager.emit(
                        task_id,
                        "chapter_done",
                        {
                            "chapter": chapter_num,
                            "title": chapter_title,
                            "score": review.get("score", 0),
                            "resolved_foreshadows": review.get("resolved_foreshadows", []),
                            "characters": [asdict(item) for item in memory.characters],
                            "foreshadows": [asdict(item) for item in memory.foreshadows],
                            "mood": summary.mood,
                            "stats": memory.get_stats(),
                            "character_updates": character_updates,
                            "story_analysis": memory.story_analysis,
                            "craft_research": memory.craft_research,
                        },
                    )
                    break

                rewrite_notes = _rewrite_notes(review)
                anti_ai_section = _anti_ai_rewrite_section(review)
                previous_draft = chapter_text
                previous_review = review
                task_manager.emit(
                    task_id,
                    "rewriting",
                    {
                        "chapter": chapter_num,
                        "attempt": attempt + 1,
                        "issues": review.get("issues", []),
                        "patch_plan_len": len(review.get("patch_plan") or []),
                    },
                )

        export_path = task_manager.build_export(task_id)
        task_manager.emit(
            task_id,
            "novel_complete",
            {
                "stats": memory.get_stats(),
                "export_url": f"/api/export/{task_id}",
                "export_path": str(export_path),
                "story_analysis": memory.story_analysis,
                "craft_research": memory.craft_research,
            },
        )
    except Exception as exc:
        message = f"{exc}\n{traceback.format_exc()}"
        task_manager.emit(task_id, "error", {"message": message})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.run:app", host="0.0.0.0", port=8000, reload=False)
