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
        # tools 路径不支持时直接抛异常，让 summarizer 回落 JSON
        if "tools" in kwargs:
            raise RuntimeError("tools not supported in fake client")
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
            '"active_lies":["唐雨谎称自己只是听到声音后才去书房"],'
            '"opening_state":"众人刚被尖叫声惊醒，仍停留在走廊与书房门口。",'
            '"ending_state":"祁晚舟拿到短信，确认凶手对时间做了手脚，众人的不在场证明变得可疑。",'
            '"scene_transition":"无显式跳转",'
            '"continuity_flags":["祁晚舟已掌握凌晨2点47分短信线索"],'
            '"hanging_threads":["短信是谁发送的？"]}'
        )
        repaired = (
            '{"summary":"祁晚舟收到一条写着“开始了吗”的信息，并确认孤岛上每个人都在撒谎",'
            '"key_events":["发现死者短信","注意到众人证词互相遮掩"],'
            '"mood":"压抑中的试探",'
            '"suspicion_threads":["祁晚舟开始怀疑唐雨提前知道书房结构"],'
            '"active_lies":["唐雨谎称自己只是听到声音后才去书房"],'
            '"opening_state":"众人刚被尖叫声惊醒，仍停留在走廊与书房门口。",'
            '"ending_state":"祁晚舟拿到短信，确认凶手对时间做了手脚，众人的不在场证明变得可疑。",'
            '"scene_transition":"无显式跳转",'
            '"continuity_flags":["祁晚舟已掌握凌晨2点47分短信线索"],'
            '"hanging_threads":["短信是谁发送的？"]}'
        )
        client = FakeClient([invalid, repaired])

        summary = summarize_chapter(client, "正文", 2, "孤岛再审")

        self.assertEqual(summary.chapter_num, 2)
        self.assertIn("开始了吗", summary.summary)
        self.assertEqual(len(summary.key_events), 2)
        self.assertEqual(summary.mood, "压抑中的试探")
        self.assertEqual(summary.suspicion_threads[0], "祁晚舟开始怀疑唐雨提前知道书房结构")
        self.assertEqual(summary.active_lies[0], "唐雨谎称自己只是听到声音后才去书房")
        self.assertEqual(summary.opening_state, "众人刚被尖叫声惊醒，仍停留在走廊与书房门口。")
        self.assertIn("凶手对时间做了手脚", summary.ending_state)
        self.assertEqual(summary.scene_transition, "无显式跳转")
        self.assertEqual(summary.continuity_flags[0], "祁晚舟已掌握凌晨2点47分短信线索")
        self.assertEqual(summary.hanging_threads[0], "短信是谁发送的？")


if __name__ == "__main__":
    unittest.main()
