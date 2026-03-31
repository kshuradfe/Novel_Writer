from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.main import generate_novel
from backend.memory.store import ChapterSummary, Character, NovelMemory
from backend.task_manager import TaskManager


class FakeResponse:
    def __init__(self, text: str) -> None:
        self.content = [type("Block", (), {"text": text})()]


class FakeStream:
    def __init__(self, chunks: list[str]) -> None:
        self.text_stream = chunks

    def __enter__(self) -> "FakeStream":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


class FakeMessages:
    def __init__(self, create_payloads: list[str], stream_payloads: list[list[str]]) -> None:
        self._create_payloads = iter(create_payloads)
        self._stream_payloads = iter(stream_payloads)

    def create(self, **kwargs):
        _ = kwargs
        return FakeResponse(next(self._create_payloads))

    def stream(self, **kwargs):
        _ = kwargs
        return FakeStream(next(self._stream_payloads))


class FakeClient:
    def __init__(self, create_payloads: list[str], stream_payloads: list[list[str]]) -> None:
        self.messages = FakeMessages(create_payloads, stream_payloads)


class GenerationTests(unittest.TestCase):
    def test_generate_novel_runs_end_to_end_with_analysis_and_rewrite(self) -> None:
        analysis = json.dumps(
            {
                "primary_genre": "悬疑推理",
                "subgenres": ["本格推理", "心理悬疑"],
                "novel_form": "暴风雪山庄式长篇推理",
                "narrative_mode": "近距离第三人称调查视角",
                "reader_contract": "前期立下的密室与线索必须在后文公平兑现",
                "information_rhythm": "每场戏一条有效线索，其余内容负责遮掩与加压",
                "structural_promises": ["密室谜题必须解释", "人物证词必须彼此牵制"],
                "craft_focus": ["公平投放线索", "避免作者替读者解释"],
                "risks": ["后半段被主题压过推理逻辑"],
                "search_queries": ["how to write a fair play mystery novel"],
            },
            ensure_ascii=False,
        )
        blueprint = json.dumps(
            {
                "title": "雾港",
                "theme": "记忆与真相",
                "genre": "悬疑",
                "outline": [
                    {
                        "chapter": 1,
                        "title": "潮湿归途",
                        "goal": "主角回到故乡",
                        "key_event": "发现旧火灾线索",
                        "mood": "压抑",
                    }
                ],
                "foreshadows": [
                    {
                        "id": "F001",
                        "content": "被雨水浸透的工牌",
                        "planted_chapter": 1,
                        "resolve_chapter": 1,
                        "how_to_plant": "主角在旧抽屉里看到",
                        "how_to_resolve": "确认工牌属于死者",
                    }
                ],
                "characters": [
                    {
                        "name": "林舟",
                        "traits": ["克制", "敏锐", "执拗"],
                        "background": "调查记者",
                        "arc": "从回避真相到直面真相",
                        "current_state": "带着疤痕回乡",
                    }
                ],
            },
            ensure_ascii=False,
        )
        critic_fail = json.dumps(
            {
                "pass": False,
                "score": 6.2,
                "issues": [
                    {
                        "type": "foreshadow",
                        "severity": "major",
                        "description": "工牌出现但未完成呼应。",
                        "suggestion": "让主角确认工牌归属并形成情节牵引。",
                    }
                ],
                "resolved_foreshadows": [],
                "praise": "",
            },
            ensure_ascii=False,
        )
        critic_pass = json.dumps(
            {
                "pass": True,
                "score": 8.9,
                "issues": [],
                "resolved_foreshadows": ["F001"],
                "praise": "结尾留下的追查牵引自然有效。",
            },
            ensure_ascii=False,
        )
        character_update = '[{"name":"林舟","current_state":"确认工牌与旧案有关，决定继续追查"}]'
        summary = json.dumps(
            {
                "summary": "林舟回乡后在旧屋里找到浸湿工牌，并确认它与当年火灾死者有关，决定继续追查。",
                "key_events": ["回到故乡", "发现工牌", "决定追查旧案"],
                "mood": "压抑",
                "opening_state": "林舟刚回到旧屋，开始重新检查当年遗物。",
                "ending_state": "林舟确认工牌属于死者，决定继续追查旧案。",
                "scene_transition": "无显式跳转",
                "continuity_flags": ["林舟已确认工牌属于死者"],
                "hanging_threads": ["旧案背后还有谁在隐瞒？"],
            },
            ensure_ascii=False,
        )

        # RefineAgent returns JSON with edits for surgical modifications
        refine_result = json.dumps(
            {
                "edits": [
                    {
                        "operation": "replace",
                        "location": "第1段",
                        "original_snippet": "初稿段落。",
                        "new_text": "重写后段落，确认工牌属于死者。",
                        "reason": "需要明确工牌与死者的关系",
                    }
                ],
                "summary": "本次修改了1处：替换第1段以明确工牌归属。",
            },
            ensure_ascii=False,
        )
        client = FakeClient(
            create_payloads=[
                analysis,
                blueprint,
                json.dumps(
                    {
                        "opening_sensory_anchor": "抽屉里那块湿软的触感。",
                        "first_line_candidates": [
                            "抽屉卡住了。",
                            "林舟拉开抽屉时，手指碰到了一块软的东西。",
                            "旧家具的味道先迎上来，然后才是那块湿软的触感。",
                        ],
                        "chapter_key_image": "林舟低头看着手中浸透水的旧工牌。",
                    },
                    ensure_ascii=False,
                ),
                critic_fail,
                critic_pass,
                character_update,
                summary,
            ],
            # stream_payloads: [write attempt 0, refine attempt 1, write fallback, refine attempt 2]
            stream_payloads=[
                ["初稿段落。"],
                [refine_result],  # RefineAgent returns JSON edits
                ["确认工牌属于死者。"],  # fallback write result
                ["第二次重写后段落。"],
            ],
        )

        with tempfile.TemporaryDirectory() as tempdir:
            manager = TaskManager(output_root=Path(tempdir))
            task_id = manager.create_task("一个记者回乡调查旧案。", 1, "")
            with patch("backend.main.config.MAX_CRITIC_RETRIES", 1):
                generate_novel(
                    task_manager=manager,
                    task_id=task_id,
                    premise="一个记者回乡调查旧案。",
                    num_chapters=1,
                    llm_client=client,
                    web_research_enabled=False,
                )

            snapshot = manager.get_snapshot(task_id)
            self.assertEqual(snapshot["status"], "done")
            self.assertEqual(snapshot["completed_chapters"][0]["title"], "潮湿归途")
            self.assertEqual(snapshot["foreshadows"][0]["resolved"], True)
            self.assertEqual(snapshot["story_analysis"]["primary_genre"], "悬疑推理")
            self.assertTrue((Path(tempdir) / task_id / "story_analysis.json").exists())
            self.assertTrue((Path(tempdir) / task_id / "craft_research.txt").exists())
            chapter_text = manager.read_chapter_text(task_id, 1)
            self.assertIn("确认工牌属于死者", chapter_text)
            event_types = [event["type"] for event in manager.get_record(task_id).recent_events]
            self.assertIn("analysis_done", event_types)
            self.assertIn("research_done", event_types)
            self.assertIn("rewriting", event_types)

    def test_generate_novel_queries_vector_context_for_long_resume(self) -> None:
        critic_pass = json.dumps(
            {
                "pass": True,
                "score": 8.0,
                "issues": [],
                "resolved_foreshadows": [],
                "unresolved_expected": [],
                "accidental_new_foreshadows": [],
                "anti_ai_rewrites": [],
                "praise": "",
            },
            ensure_ascii=False,
        )
        character_update = '[{"name":"陈邪","current_state":"突破后仍保持警惕，准备进入下一处对峙。"}]'
        summary = json.dumps(
            {
                "summary": "陈邪带着刚突破后的余势进入遗迹外围的新对峙。",
                "key_events": ["进入遗迹外围", "三方对峙成形"],
                "mood": "压迫",
                "opening_state": "陈邪刚结束突破，仍与同伴处在上一场战斗余波中。",
                "ending_state": "三方势力形成对峙，陈邪已站到遗迹外围的僵局中心。",
                "scene_transition": "从上一场战斗现场转入遗迹外围，需要明确桥接。",
                "continuity_flags": ["陈邪刚突破金丹初期", "苏落雪仍在消化陈邪突破带来的震动"],
                "hanging_threads": ["两人是如何从突破现场抵达遗迹外围的？"],
            },
            ensure_ascii=False,
        )

        client = FakeClient(
            create_payloads=[
                json.dumps(
                    {
                        "opening_sensory_anchor": "苏落雪手指无意识地摩挲着袖口的旧绣纹。",
                        "first_line_candidates": [
                            "苏落雪先停了手。",
                            "遗迹入口的石壁上，苔藓沿着裂缝长成了一条暗线。",
                            "陈邪的金丹气息还没完全收敛，在两人之间形成了一层看不见的热浪。",
                        ],
                        "chapter_key_image": "苏落雪站在遗迹入口，光从她身后透过来，把她的轮廓切成一道暗影。",
                    },
                    ensure_ascii=False,
                ),
                critic_pass,
                character_update,
                summary,
            ],
            stream_payloads=[["第25章正文。"]],
        )

        class FakeVectorStore:
            def __init__(self) -> None:
                self.added: list[int] = []
                self.queries: list[str] = []

            def add_chapter(self, chapter_num: int, text: str) -> None:
                _ = text
                self.added.append(chapter_num)

            def query_relevant_context(self, query: str, n_results: int = 3) -> list[str]:
                _ = n_results
                self.queries.append(query)
                return ["第12章中叶辰曾在遗迹外围与暗渊阁交手。"]

        fake_vector_store = FakeVectorStore()

        with tempfile.TemporaryDirectory() as tempdir:
            manager = TaskManager(output_root=Path(tempdir))
            task_id = manager.create_task("玄幻长篇", 25, "")
            memory = NovelMemory(
                title="长篇玄幻",
                theme="代价与成长",
                genre="玄幻",
                outline=[
                    {
                        "chapter": index,
                        "title": f"第{index}章",
                        "goal": "推进对峙",
                        "key_event": "局势升级",
                        "mood": "压迫",
                    }
                    for index in range(1, 26)
                ],
                characters=[
                    Character(
                        name="陈邪",
                        traits=["冷静", "强硬"],
                        background="宗门弃徒",
                        arc="从孤行到承担同伴命运",
                        current_state="刚突破金丹初期",
                    )
                ],
                chapters=[
                    ChapterSummary(
                        chapter_num=24,
                        title="第24章",
                        summary="陈邪在战后余波中强行破境。",
                        key_events=["陈邪突破金丹初期"],
                        mood="激烈",
                        ending_state="陈邪刚突破金丹初期，苏落雪跟在他身侧，二人准备继续深入遗迹。",
                        continuity_flags=["陈邪刚突破金丹初期"],
                        hanging_threads=["他们如何从战后现场转入遗迹外围？"],
                    )
                ],
            )
            manager.persist_memory(task_id, memory)
            manager.save_chapter_text(task_id, 24, "陈邪起身。苏落雪沉默片刻，跟了上去。")
            manager.update_snapshot(task_id, last_completed_chapter=24, title="长篇玄幻", genre="玄幻")

            with patch("backend.main.build_vector_store", return_value=fake_vector_store):
                generate_novel(
                    task_manager=manager,
                    task_id=task_id,
                    premise="玄幻长篇",
                    num_chapters=25,
                    resume=True,
                    llm_client=client,
                    web_research_enabled=False,
                )

            self.assertGreaterEqual(len(fake_vector_store.queries), 1)
            self.assertIn("陈邪刚突破金丹初期", fake_vector_store.queries[0])
            self.assertIn(24, fake_vector_store.added)
            self.assertIn(25, fake_vector_store.added)


if __name__ == "__main__":
    unittest.main()
