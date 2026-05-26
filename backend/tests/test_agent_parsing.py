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
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        # 模拟 provider 不支持 Anthropic tools：tools 路径直接抛异常，
        # 让 agent 内部回落到 JSON 路径，避免占用 payload 队列。
        if "tools" in kwargs:
            raise RuntimeError("tools not supported in fake client")
        return FakeResponse(next(self._payloads))


class FakeClient:
    def __init__(self, payloads: list[str]) -> None:
        self.messages = FakeMessages(payloads)


class AgentParsingTests(unittest.TestCase):
    def test_parse_json_array_accepts_code_fenced_array(self) -> None:
        payload = """```json
        [{"name":"Annie","current_state":"Starts doubting every testimony"}]
        ```"""
        parsed = parse_json_array(payload)
        self.assertEqual(parsed[0]["name"], "Annie")

    def test_parse_json_block_repairs_common_json_damage(self) -> None:
        payload = """
        {
          "pass": true,
          "score": 8.0,
          "issues": [
            {
              "type": "style",
              "severity": "minor",
              "description": "The ending becomes too explicit.",
              "suggestion": "Rewrite with more restraint.",
            }
          ],
          "resolved_foreshadows": ["F001"]
        }
        """
        parsed = parse_json_block(payload)
        self.assertEqual(parsed["issues"][0]["type"], "style")
        self.assertEqual(parsed["resolved_foreshadows"], ["F001"])

    def test_update_characters_returns_empty_list_on_blank_response(self) -> None:
        memory = NovelMemory(
            characters=[
                Character(
                    name="Qi Wanzhou",
                    traits=["calm", "sharp"],
                    background="Mystery writer",
                    arc="Faces truth",
                    current_state="Watching quietly",
                )
            ]
        )
        client = FakeClient([""])
        updates = update_characters(client, "Qi Wanzhou only observes this chapter.", 1, memory)
        self.assertEqual(updates, [])
        self.assertEqual(memory.characters[0].current_state, "Watching quietly")

    def test_update_characters_merges_partial_state_without_dropping_old_memory(self) -> None:
        memory = NovelMemory(
            characters=[
                Character(
                    name="Qi Wanzhou",
                    traits=["calm", "sharp"],
                    background="Mystery writer",
                    arc="Faces truth",
                    current_state="Looks steady on the surface",
                    relations=[
                        CharacterRelation(
                            target="Tang Yu",
                            surface="polite distance",
                            underlying="guarded suspicion",
                            last_interaction="Chapter 1: quiet probing over dinner",
                            trust_level="low",
                        )
                    ],
                    knowledge=CharacterKnowledge(
                        critical_secrets=["Knows someone tampered with the death time"],
                        suspects=["Tang Yu"],
                        wrong_beliefs=["Believes Tang Yu acted alone"],
                    ),
                    agenda=CharacterAgenda(
                        immediate="Keep watching",
                        deferred="Uncover the old case from twenty years ago",
                        concealed="Hide his suspicion of Tang Yu",
                    ),
                    inner_voice="That pause in her sentence was too deliberate.",
                    physical_and_buffs="Has not slept all night",
                )
            ]
        )
        client = FakeClient(
            [
                """
                [
                  {
                    "name": "Qi Wanzhou",
                    "current_state": "He is focusing his suspicion more tightly on Tang Yu, but still refuses to expose it openly.",
                    "relations": [
                      {
                        "target": "Tang Yu",
                        "surface": "probing closeness",
                        "underlying": "deeper suspicion, while still wanting to observe more cracks",
                        "last_interaction": "Chapter 2: tested her reaction while handing over tea",
                        "trust_level": "even lower"
                      }
                    ],
                    "agenda": {
                      "immediate": "",
                      "deferred": "Uncover the old case from twenty years ago",
                      "concealed": "Keep pretending this is ordinary questioning"
                    }
                  }
                ]
                """
            ]
        )
        updates = update_characters(client, "Qi Wanzhou tests Tang Yu while pouring tea.", 2, memory)
        self.assertEqual(updates[0]["name"], "Qi Wanzhou")
        char = memory.characters[0]
        self.assertEqual(char.relations[0].last_interaction, "Chapter 2: tested her reaction while handing over tea")
        self.assertEqual(char.agenda.deferred, "Uncover the old case from twenty years ago")
        self.assertEqual(char.knowledge.critical_secrets, ["Knows someone tampered with the death time"])
        self.assertEqual(char.inner_voice, "That pause in her sentence was too deliberate.")

    def test_update_characters_filters_serialized_old_states_when_visible_names_are_given(self) -> None:
        memory = NovelMemory(
            characters=[
                Character(name="Qi Wanzhou", traits=["calm"], background="Writer", arc="Faces truth", current_state="Observing"),
                Character(name="Tang Yu", traits=["restrained"], background="Editor", arc="Revenge", current_state="Hiding intent"),
            ]
        )
        client = FakeClient(['[{"name":"Qi Wanzhou","current_state":"Still observing"}]'])
        update_characters(
            client,
            "Qi Wanzhou appears alone in this chapter.",
            3,
            memory,
            visible_names=["Qi Wanzhou"],
        )
        payload = str(client.messages.calls[0]["messages"][0]["content"])
        self.assertIn("Qi Wanzhou", payload)
        self.assertNotIn("Tang Yu 的当前状态", payload)

    def test_update_characters_compacts_lists_and_prevents_append_only_memory(self) -> None:
        memory = NovelMemory(
            characters=[
                Character(
                    name="Tang Yu",
                    traits=["restrained"],
                    background="Editor",
                    arc="Revenge",
                    current_state="Still hiding the larger plan",
                    knowledge=CharacterKnowledge(
                        critical_secrets=[
                            "Knows where the ledger is hidden",
                            "Knows where the ledger is hidden",
                            "Understands why Lin Moxuan feared the old archive",
                            "Knows the backup key is missing",
                            "Knows who sent the midnight message",
                            "Knows the sealed photo was moved",
                        ],
                        suspects=[
                            "Qi Wanzhou",
                            "Qi Wanzhou",
                            "Shen Mo",
                            "Old Meng",
                            "Su Li",
                        ],
                        wrong_beliefs=[
                            "Believes Qi Wanzhou has already seen the diary",
                            "Believes Qi Wanzhou has already seen the diary",
                            "Knows who sent the midnight message",
                            "Believes Shen Mo will stay silent forever",
                            "Believes Su Li still trusts Lin Moxuan",
                        ],
                    ),
                    agenda=CharacterAgenda(
                        immediate="Move the ledger before dawn",
                        deferred="Move the ledger before dawn",
                        concealed="Hide her real identity",
                    ),
                )
            ]
        )
        client = FakeClient(
            [
                """
                [
                  {
                    "name": "Tang Yu",
                    "current_state": "She is still outwardly calm, but her choices have narrowed and she is prioritizing the ledger over every other risk.",
                    "knowledge": {
                      "critical_secrets": [
                        "Knows where the ledger is hidden",
                        "Knows where the ledger is hidden",
                        "Knows the backup key is missing",
                        "Knows who sent the midnight message",
                        "Knows the sealed photo was moved",
                        "Knows who destroyed the receipt"
                      ],
                      "suspects": [
                        "Qi Wanzhou",
                        "Qi Wanzhou",
                        "Shen Mo",
                        "Su Li",
                        "Old Meng",
                        "Hong Tang"
                      ],
                      "wrong_beliefs": [
                        "Believes Qi Wanzhou has already seen the diary",
                        "Knows who sent the midnight message",
                        "Believes Shen Mo will stay silent forever",
                        "Believes Su Li still trusts Lin Moxuan",
                        "Believes Hong Tang does not suspect her"
                      ]
                    },
                    "agenda": {
                      "immediate": "Move the ledger before dawn",
                      "deferred": "Move the ledger before dawn",
                      "concealed": "Hide her real identity"
                    }
                  }
                ]
                """
            ]
        )

        update_characters(client, "Tang Yu spends the chapter protecting the ledger.", 4, memory)

        char = memory.characters[0]
        self.assertEqual(
            char.knowledge.critical_secrets,
            [
                "Knows where the ledger is hidden",
                "Knows the backup key is missing",
                "Knows who sent the midnight message",
                "Knows the sealed photo was moved",
            ],
        )
        self.assertEqual(
            char.knowledge.suspects,
            ["Qi Wanzhou", "Shen Mo", "Su Li", "Old Meng"],
        )
        self.assertNotIn("Knows who sent the midnight message", char.knowledge.wrong_beliefs)
        self.assertEqual(
            char.knowledge.wrong_beliefs,
            [
                "Believes Qi Wanzhou has already seen the diary",
                "Believes Shen Mo will stay silent forever",
                "Believes Su Li still trusts Lin Moxuan",
                "Believes Hong Tang does not suspect her",
            ],
        )
        self.assertEqual(char.agenda.immediate, "")
        self.assertEqual(char.agenda.deferred, "Move the ledger before dawn")

    def test_update_characters_can_clear_outdated_wrong_beliefs(self) -> None:
        memory = NovelMemory(
            characters=[
                Character(
                    name="Qi Wanzhou",
                    traits=["calm", "sharp"],
                    background="Mystery writer",
                    arc="Faces truth",
                    current_state="Watching quietly",
                    knowledge=CharacterKnowledge(
                        wrong_beliefs=[
                            "Believes Tang Yu acted alone",
                            "Believes the diary is still in the study",
                        ]
                    ),
                )
            ]
        )
        client = FakeClient(
            [
                """
                [
                  {
                    "name": "Qi Wanzhou",
                    "current_state": "He has stopped trusting his first theory and is now rebuilding the case around the missing diary.",
                    "knowledge": {
                      "critical_secrets": ["Knows the diary was moved before dawn"],
                      "wrong_beliefs": []
                    }
                  }
                ]
                """
            ]
        )

        update_characters(client, "Qi Wanzhou realizes the diary was moved before dawn.", 5, memory)

        char = memory.characters[0]
        self.assertEqual(char.knowledge.wrong_beliefs, [])
        self.assertEqual(char.knowledge.critical_secrets, ["Knows the diary was moved before dawn"])

    def test_character_context_hides_npc_concealed_intent_but_keeps_immediate_drive(self) -> None:
        characters = [
            Character(
                name="Qi Wanzhou",
                traits=["calm"],
                background="Writer",
                arc="Faces truth",
                current_state="Suspicion deepens",
                knowledge=CharacterKnowledge(
                    critical_secrets=["He knows the timestamp on the text message is wrong"],
                    wrong_beliefs=["He thinks Shen Mo must be lying"],
                ),
                agenda=CharacterAgenda(deferred="Keep digging into the old case"),
                inner_voice="That text message time is wrong.",
            ),
            Character(
                name="Tang Yu",
                traits=["restrained"],
                background="Editor",
                arc="Revenge",
                current_state="Looks calm on the surface",
                relations=[
                    CharacterRelation(
                        target="Qi Wanzhou",
                        surface="respectful cooperation",
                        underlying="guarding against him",
                        last_interaction="Chapter 2: answered his questions",
                        trust_level="very low",
                    )
                ],
                agenda=CharacterAgenda(
                    immediate="Keep Qi Wanzhou focused on the wrong question",
                    concealed="Hide her real identity",
                ),
                inner_voice="He has started suspecting me.",
            ),
        ]
        context = build_character_context_for_writer(characters, pov_name="Qi Wanzhou")
        self.assertIn("内心独白：That text message time is wrong.", context)
        self.assertNotIn("Hide her real identity", context)
        self.assertIn("对Qi Wanzhou表现出：respectful cooperation", context)
        self.assertIn("此刻自己想做的事：Keep Qi Wanzhou focused on the wrong question", context)

    def test_relationship_snapshot_for_critic_keeps_directionality(self) -> None:
        characters = [
            Character(
                name="Qi Wanzhou",
                traits=[],
                background="",
                arc="",
                current_state="",
                relations=[
                    CharacterRelation(
                        target="Tang Yu",
                        surface="probing",
                        underlying="suspects her",
                        last_interaction="Chapter 2: questioning",
                        trust_level="low",
                    )
                ],
            ),
            Character(
                name="Tang Yu",
                traits=[],
                background="",
                arc="",
                current_state="",
                relations=[
                    CharacterRelation(
                        target="Qi Wanzhou",
                        surface="respectful",
                        underlying="wary of him",
                        last_interaction="Chapter 2: questioning",
                        trust_level="very low",
                    )
                ],
            ),
        ]
        snapshot = build_relationship_snapshot_for_critic(characters)
        self.assertIn("【Qi Wanzhou 眼中的 Tang Yu】", snapshot)
        self.assertIn("【Tang Yu 眼中的 Qi Wanzhou】", snapshot)


if __name__ == "__main__":
    unittest.main()
