from __future__ import annotations

import unittest

from backend.agents.summarizer import summarize_chapter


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


class SummarizerTests(unittest.TestCase):
    def test_summarizer_repairs_invalid_json_and_returns_state_memory(self) -> None:
        invalid = (
            '{"summary":"祁晚舟收到一条写着 "开始了吗" 的信息，并确认孤岛上每个人都在撒谎",'
            '"key_events":["发现死者短信","注意到众人证词互相遮掩"],'
            '"mood":"压抑中的试探",'
            '"suspicion_threads":["祁晚舟开始怀疑唐雨提前知道书房结构"],'
            '"active_lies":["唐雨谎称自己只是听到声音后才去书房"]}'
        )
        repaired = (
            '{"summary":"祁晚舟收到一条写着“开始了吗”的信息，并确认孤岛上每个人都在撒谎",'
            '"key_events":["发现死者短信","注意到众人证词互相遮掩"],'
            '"mood":"压抑中的试探",'
            '"suspicion_threads":["祁晚舟开始怀疑唐雨提前知道书房结构"],'
            '"active_lies":["唐雨谎称自己只是听到声音后才去书房"]}'
        )
        client = FakeClient([invalid, repaired])

        summary = summarize_chapter(client, "正文", 2, "孤岛再审")

        self.assertEqual(summary.chapter_num, 2)
        self.assertIn("开始了吗", summary.summary)
        self.assertEqual(len(summary.key_events), 2)
        self.assertEqual(summary.mood, "压抑中的试探")
        self.assertEqual(summary.suspicion_threads[0], "祁晚舟开始怀疑唐雨提前知道书房结构")
        self.assertEqual(summary.active_lies[0], "唐雨谎称自己只是听到声音后才去书房")


if __name__ == "__main__":
    unittest.main()
