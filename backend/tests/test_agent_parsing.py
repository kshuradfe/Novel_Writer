from __future__ import annotations

import unittest

from backend.agents.character import update_characters
from backend.agents.character_context import (
    build_character_context_for_writer,
    build_relationship_snapshot_for_critic,
)
from backend.agents.common import parse_json_array, parse_json_block
from backend.memory.store import (
    Character,
    CharacterAgenda,
    CharacterKnowledge,
    CharacterRelation,
    NovelMemory,
)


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

    def test_update_characters_merges_partial_state_without_dropping_old_memory(self) -> None:
        memory = NovelMemory(
            characters=[
                Character(
                    name="祁晚舟",
                    traits=["冷静", "敏锐"],
                    background="推理作家",
                    arc="直面真相",
                    current_state="表面镇定",
                    relations=[
                        CharacterRelation(
                            target="唐雨",
                            surface="礼貌疏离",
                            underlying="对她有戒心",
                            last_interaction="第1章：晚餐试探",
                            trust_level="低",
                        )
                    ],
                    knowledge=CharacterKnowledge(
                        critical_secrets=["知道有人篡改了死亡时间"],
                        suspects=["唐雨"],
                        wrong_beliefs=["以为唐雨单独行动"],
                    ),
                    agenda=CharacterAgenda(
                        immediate="继续观察",
                        deferred="查清二十年前旧案",
                        concealed="不暴露自己已经怀疑唐雨",
                    ),
                    inner_voice="她刚才那句停顿太刻意了。",
                    physical_and_buffs="一夜未眠",
                )
            ]
        )
        client = FakeClient(
            [
                """
                [
                  {
                    "name": "祁晚舟",
                    "current_state": "开始把怀疑集中到唐雨身上，但还没有挑明。",
                    "relations": [
                      {
                        "target": "唐雨",
                        "surface": "试探性接近",
                        "underlying": "怀疑加深，但想继续观察她的破绽",
                        "last_interaction": "第2章：借着递茶试探她的反应",
                        "trust_level": "更低了"
                      }
                    ],
                    "agenda": {
                      "immediate": "",
                      "deferred": "查清二十年前旧案",
                      "concealed": "继续假装只是普通盘问"
                    }
                  }
                ]
                """
            ]
        )
        updates = update_characters(client, "祁晚舟借着递茶试探唐雨。", 2, memory)
        self.assertEqual(updates[0]["name"], "祁晚舟")
        char = memory.characters[0]
        self.assertEqual(char.current_state, "开始把怀疑集中到唐雨身上，但还没有挑明。")
        self.assertEqual(char.relations[0].last_interaction, "第2章：借着递茶试探她的反应")
        self.assertEqual(char.agenda.deferred, "查清二十年前旧案")
        self.assertEqual(char.knowledge.critical_secrets, ["知道有人篡改了死亡时间"])
        self.assertEqual(char.inner_voice, "她刚才那句停顿太刻意了。")

    def test_character_context_hides_npc_inner_intent_from_pov(self) -> None:
        characters = [
            Character(
                name="祁晚舟",
                traits=["冷静"],
                background="推理作家",
                arc="直面真相",
                current_state="怀疑加深",
                knowledge=CharacterKnowledge(
                    critical_secrets=["知道死者短信发送时间异常"],
                    wrong_beliefs=["以为沈默一定在撒谎"],
                ),
                agenda=CharacterAgenda(deferred="继续查旧案"),
                inner_voice="那条短信的时间有问题。",
            ),
            Character(
                name="唐雨",
                traits=["克制"],
                background="编辑",
                arc="复仇",
                current_state="表面平静",
                relations=[
                    CharacterRelation(
                        target="祁晚舟",
                        surface="恭敬配合",
                        underlying="提防他查到自己身上",
                        last_interaction="第2章：接受盘问",
                        trust_level="极低",
                    )
                ],
                agenda=CharacterAgenda(concealed="隐藏自己真正的身份"),
                inner_voice="他已经开始怀疑我了。",
            ),
        ]
        context = build_character_context_for_writer(characters, pov_name="祁晚舟")
        self.assertIn("内心独白：那条短信的时间有问题。", context)
        self.assertNotIn("隐藏自己真正的身份", context)
        self.assertIn("对祁晚舟表现出：恭敬配合", context)

    def test_relationship_snapshot_for_critic_keeps_directionality(self) -> None:
        characters = [
            Character(
                name="祁晚舟",
                traits=[],
                background="",
                arc="",
                current_state="",
                relations=[
                    CharacterRelation(
                        target="唐雨",
                        surface="试探",
                        underlying="怀疑她",
                        last_interaction="第2章：盘问",
                        trust_level="低",
                    )
                ],
            ),
            Character(
                name="唐雨",
                traits=[],
                background="",
                arc="",
                current_state="",
                relations=[
                    CharacterRelation(
                        target="祁晚舟",
                        surface="恭敬",
                        underlying="警惕他",
                        last_interaction="第2章：盘问",
                        trust_level="极低",
                    )
                ],
            ),
        ]
        snapshot = build_relationship_snapshot_for_critic(characters)
        self.assertIn("【祁晚舟 眼中的 唐雨】", snapshot)
        self.assertIn("【唐雨 眼中的 祁晚舟】", snapshot)


if __name__ == "__main__":
    unittest.main()
