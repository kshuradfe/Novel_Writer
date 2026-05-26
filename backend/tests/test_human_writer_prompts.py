from __future__ import annotations

import unittest

from backend.agents.architect import ARCHITECT_SYSTEM_PROMPT, _normalize_blueprint, build_blueprint
from backend.agents.common import HUMAN_WRITER_DIRECTIVE, parse_json_block
from backend.agents.critic import CRITIC_SYSTEM_PROMPT
from backend.agents.writer import build_writer_prompts
from backend.main import _rewrite_notes
from backend.memory.store import NovelMemory


class _FakeResponse:
    def __init__(self, text: str) -> None:
        self.content = [type("Block", (), {"text": text})()]


class _FakeMessages:
    def __init__(self, payloads: list[str]) -> None:
        self._payloads = iter(payloads)

    def create(self, **kwargs):
        if "tools" in kwargs:
            raise RuntimeError("tools not supported in fake client")
        _ = kwargs
        return _FakeResponse(next(self._payloads))


class _FakeClient:
    def __init__(self, payloads: list[str]) -> None:
        self.messages = _FakeMessages(payloads)


class HumanWriterPromptTests(unittest.TestCase):
    def test_human_writer_directive_contains_restraint_and_clarity(self) -> None:
        self.assertIn("修辞的节制与白描", HUMAN_WRITER_DIRECTIVE)
        self.assertIn("拥抱白描", HUMAN_WRITER_DIRECTIVE)
        self.assertIn("环境描写降级", HUMAN_WRITER_DIRECTIVE)
        self.assertIn("清晰度绝对优先", HUMAN_WRITER_DIRECTIVE)
        self.assertIn("避免“察觉悖论”", HUMAN_WRITER_DIRECTIVE)

    def test_writer_system_prompt_includes_human_writer_directive(self) -> None:
        memory = NovelMemory(
            outline=[
                {
                    "chapter": 1,
                    "title": "开端",
                    "goal": "建立关系压力",
                    "key_event": "两人重逢",
                    "mood": "克制",
                    "chapter_function": "setup",
                }
            ]
        )
        system_prompt, user_prompt = build_writer_prompts(
            chapter_num=1,
            memory=memory,
            style_prompt="",
        )
        self.assertIn("冰山理论与潜台词", system_prompt)
        self.assertIn("对话错位", system_prompt)
        self.assertIn("大纲弹性执行", system_prompt)
        self.assertIn("叙事控制与环境描写", system_prompt)
        self.assertIn("80%的平实白描", system_prompt)
        self.assertIn("严格控制环境描写", system_prompt)
        self.assertIn("镜头感与信息分层", system_prompt)
        self.assertIn("先建构，后反应", system_prompt)
        self.assertIn("延迟推论", system_prompt)
        self.assertIn("动静分离", system_prompt)
        self.assertIn("禁止让同一个人物在同一章里连续两次只以“信息提供者”的身份出场", system_prompt)
        self.assertIn("本章功能：setup", user_prompt)
        self.assertIn("reveal 章：信息兑现必须做减法", user_prompt)
        self.assertIn("心跳漏了一拍", user_prompt)

    def test_critic_prompt_contains_no_over_explaining_and_outline_tolerance(self) -> None:
        self.assertIn("停止要求解释", CRITIC_SYSTEM_PROMPT)
        self.assertIn("偏纲容忍", CRITIC_SYSTEM_PROMPT)
        self.assertIn("outline_adjustment_note", CRITIC_SYSTEM_PROMPT)

    def test_critic_prompt_contains_restraint_and_name_rules(self) -> None:
        self.assertIn("严打“修辞过载”与“环境泛滥”", CRITIC_SYSTEM_PROMPT)
        self.assertIn("70% 的多余抒情和比喻降级为清晰、干脆的白描", CRITIC_SYSTEM_PROMPT)
        self.assertIn("删掉环境描写和比喻后", CRITIC_SYSTEM_PROMPT)
        self.assertIn("情绪震惊词", CRITIC_SYSTEM_PROMPT)
        self.assertIn("察觉悖论", CRITIC_SYSTEM_PROMPT)
        self.assertIn("角色名一致性", CRITIC_SYSTEM_PROMPT)
        self.assertIn("logic/major", CRITIC_SYSTEM_PROMPT)

    def test_architect_prompt_contains_elastic_node_and_character_memory_fields(self) -> None:
        self.assertIn("弹性", ARCHITECT_SYSTEM_PROMPT)
        self.assertIn("反高潮", ARCHITECT_SYSTEM_PROMPT)
        self.assertIn("emotional_goal", ARCHITECT_SYSTEM_PROMPT)
        self.assertIn("elasticity_note", ARCHITECT_SYSTEM_PROMPT)
        self.assertIn("relations", ARCHITECT_SYSTEM_PROMPT)
        self.assertIn("knowledge.critical_secrets", ARCHITECT_SYSTEM_PROMPT)
        self.assertIn("agenda.immediate", ARCHITECT_SYSTEM_PROMPT)
        self.assertIn("inner_voice", ARCHITECT_SYSTEM_PROMPT)
        self.assertIn("physical_and_buffs", ARCHITECT_SYSTEM_PROMPT)

    def test_critic_json_allows_outline_adjustment_note(self) -> None:
        payload = parse_json_block(
            """
            {
              "pass": true,
              "score": 8.2,
              "issues": [],
              "resolved_foreshadows": [],
              "unresolved_expected": [],
              "accidental_new_foreshadows": [],
              "anti_ai_rewrites": [],
              "cross_chapter_findings": [],
              "chapter_function_assessment": "fulfilled",
              "continuity_risk": "low",
              "outline_adjustment_note": "保留本章的意外和解，把下一章的目标改成关系余波，而不是立刻翻案。",
              "praise": "人物之间的错位感很强。"
            }
            """
        )
        self.assertIn("outline_adjustment_note", payload)
        self.assertIn("关系余波", payload["outline_adjustment_note"])

    def test_normalize_blueprint_keeps_new_outline_and_character_fields_backward_compatible(self) -> None:
        blueprint = {
            "title": "测试小说",
            "theme": "误解与真相",
            "genre": "悬疑",
            "outline": [
                {"chapter": 1, "title": "一", "goal": "", "key_event": "", "mood": ""},
                {"chapter": 2, "title": "二", "goal": "", "key_event": "", "mood": ""},
            ],
            "foreshadows": [],
            "characters": [
                {
                    "name": "林舟",
                    "traits": ["克制"],
                    "background": "记者",
                    "arc": "直面真相",
                    "current_state": "保持观察",
                }
            ],
        }
        normalized = _normalize_blueprint(blueprint, 2)
        self.assertEqual(normalized["outline"][0]["emotional_goal"], "")
        self.assertEqual(normalized["outline"][0]["elasticity_note"], "")
        self.assertEqual(normalized["outline"][0]["pov"], "")
        self.assertTrue(normalized["outline"][0]["chapter_function"])
        self.assertEqual(normalized["characters"][0]["relations"], [])
        self.assertEqual(normalized["characters"][0]["knowledge"]["critical_secrets"], [])
        self.assertEqual(normalized["characters"][0]["agenda"]["deferred"], "")
        self.assertEqual(normalized["characters"][0]["inner_voice"], "")
        self.assertEqual(normalized["characters"][0]["physical_and_buffs"], "")

    def test_rewrite_notes_prioritize_outline_adjustment(self) -> None:
        notes = _rewrite_notes(
            {
                "outline_adjustment_note": "保留本章的意外和解，把下一章改成关系余波，而不是立刻翻案。",
                "cross_chapter_findings": ["本章情绪兑现提前，但可转化为后续关系张力。"],
                "issues": [
                    {
                        "type": "style",
                        "severity": "minor",
                        "description": "个别句子偏直白。",
                        "suggestion": "压缩解释。",
                    }
                ],
            }
        ).splitlines()
        self.assertTrue(notes[0].startswith("- [outline_adjustment]"))

    def test_build_blueprint_retries_when_characters_are_missing(self) -> None:
        invalid_blueprint = """
        {
          "title": "孤岛",
          "theme": "秘密",
          "genre": "悬疑",
          "outline": [{"chapter": 1, "title": "头章", "goal": "开局", "key_event": "命案", "mood": "压抑"}],
          "foreshadows": [],
          "characters": []
        }
        """
        valid_blueprint = """
        {
          "title": "孤岛",
          "theme": "秘密",
          "genre": "悬疑",
          "outline": [{"chapter": 1, "title": "头章", "goal": "开局", "key_event": "命案", "mood": "压抑"}],
          "foreshadows": [],
          "characters": [
            {
              "name": "祁云舒",
              "traits": ["克制", "敏锐"],
              "background": "前警探顾问",
              "arc": "从旧案执念到重建判断",
              "current_state": "带着旧案阴影来到孤岛"
            }
          ]
        }
        """
        client = _FakeClient([invalid_blueprint, valid_blueprint])
        memory = NovelMemory()

        blueprint = build_blueprint(client, "孤岛命案", 1, memory)

        self.assertEqual(blueprint["characters"][0]["name"], "祁云舒")
        self.assertEqual(memory.characters[0].name, "祁云舒")


if __name__ == "__main__":
    unittest.main()
