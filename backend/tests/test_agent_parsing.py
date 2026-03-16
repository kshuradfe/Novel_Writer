from __future__ import annotations

import unittest

from backend.agents.character import update_characters
from backend.agents.common import parse_json_array, parse_json_block
from backend.memory.store import Character, NovelMemory


class FakeResponse:
    def __init__(self, text: str) -> None:
        self.content = [type("Block", (), {"text": text})()]


class FakeMessages:
    def __init__(self, payloads: list[str]) -> None:
        self._payloads = iter(payloads)

    def create(self, **kwargs):
        _ = kwargs
        return FakeResponse(next(self._payloads))


class FakeClient:
    def __init__(self, payloads: list[str]) -> None:
        self.messages = FakeMessages(payloads)


class AgentParsingTests(unittest.TestCase):
    def test_parse_json_array_accepts_code_fenced_array(self) -> None:
        payload = """```json
        [{"name":"祁晚舟","current_state":"开始怀疑所有人的证词都经过设计"}]
        ```"""
        parsed = parse_json_array(payload)
        self.assertEqual(parsed[0]["name"], "祁晚舟")

    def test_parse_json_block_repairs_inner_quotes_in_string_value(self) -> None:
        payload = """
        {
          "pass": true,
          "score": 8.0,
          "issues": [
            {
              "type": "style",
              "severity": "minor",
              "description": "结尾心理描写过于直白，尤其是"某个位置留下了一点笔尖的痕迹"这句，削弱了含蓄感。",
              "suggestion": "改得更克制一些。"
            }
          ],
          "resolved_foreshadows": ["F001"]
        }
        """
        parsed = parse_json_block(payload)
        self.assertEqual(parsed["issues"][0]["type"], "style")
        self.assertIn("某个位置留下了一点笔尖的痕迹", parsed["issues"][0]["description"])

    def test_update_characters_returns_empty_list_on_blank_response(self) -> None:
        memory = NovelMemory(
            characters=[
                Character(
                    name="祁晚舟",
                    traits=["冷静", "敏锐"],
                    background="推理作家",
                    arc="直面真相",
                    current_state="保持观察",
                )
            ]
        )
        client = FakeClient([""])
        updates = update_characters(client, "这一章里祁晚舟只是安静观察众人。", 1, memory)
        self.assertEqual(updates, [])
        self.assertEqual(memory.characters[0].current_state, "保持观察")


if __name__ == "__main__":
    unittest.main()
