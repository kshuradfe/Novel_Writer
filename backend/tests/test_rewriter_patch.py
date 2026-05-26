"""单测：rewriter.apply_patch_plan 的命中、降级与 fallback 路径。

使用 stub 客户端模拟 LLM tool_use 响应。
通过临时调低 ``config.MIN_CHAPTER_WORDS`` 让短文本也能跑过字数兜底。
"""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any

from backend import config
from backend.agents import rewriter
from backend.agents.rewriter import (
    MAX_PATCH_PLAN_LEN,
    apply_patch_plan,
)


def _tool_use_block(name: str, payload: dict[str, Any]) -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", name=name, input=payload)


def _make_response(content_blocks: list[Any]) -> SimpleNamespace:
    return SimpleNamespace(content=content_blocks, usage=SimpleNamespace(input_tokens=10, output_tokens=5))


class StubMessages:
    def __init__(self) -> None:
        self.queue: list[Any] = []
        self.calls: list[dict[str, Any]] = []
        self.raise_on_call: Exception | None = None

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.raise_on_call is not None:
            raise self.raise_on_call
        if not self.queue:
            raise AssertionError("StubMessages: no responses queued")
        return self.queue.pop(0)


class StubClient:
    def __init__(self) -> None:
        self.messages = StubMessages()


class _BaseTest(unittest.TestCase):
    def setUp(self) -> None:
        # 临时把字数下限调低，便于短文本测试；用例自身保证还原
        self._orig_min = config.MIN_CHAPTER_WORDS
        config.MIN_CHAPTER_WORDS = 1
        self.client = StubClient()
        # 默认走 claude，确保 supports_tools 返回 True
        self.model = "claude-3-5-sonnet"

    def tearDown(self) -> None:
        config.MIN_CHAPTER_WORDS = self._orig_min


class FallbackGuardsTests(_BaseTest):
    def test_empty_patch_plan_triggers_fallback(self) -> None:
        text = "原稿内容\n\n第二段。"
        new_text, stats = apply_patch_plan(
            text,
            [],
            client=self.client,
            model=self.model,
        )
        self.assertEqual(new_text, text)
        self.assertTrue(stats.fallback_required)
        self.assertEqual(stats.fallback_reason, "empty_patch_plan")
        self.assertEqual(self.client.messages.calls, [])

    def test_overlong_patch_plan_triggers_fallback(self) -> None:
        text = "段落一\n\n段落二"
        plan = [
            {"op": "replace", "anchor": {"type": "exact_text", "value": "x"}, "instruction": "改"}
            for _ in range(MAX_PATCH_PLAN_LEN + 1)
        ]
        _, stats = apply_patch_plan(text, plan, client=self.client, model=self.model)
        self.assertTrue(stats.fallback_required)
        self.assertIn("patch_plan_too_long", stats.fallback_reason)
        self.assertEqual(self.client.messages.calls, [])

    def test_unsupported_provider_triggers_fallback(self) -> None:
        plan = [
            {"op": "replace", "anchor": {"type": "exact_text", "value": "原稿"}, "instruction": "改"},
        ]
        _, stats = apply_patch_plan(
            "原稿内容",
            plan,
            client=self.client,
            model="gpt-4",  # 不支持 tools
        )
        self.assertTrue(stats.fallback_required)
        self.assertIn("provider_no_tools", stats.fallback_reason)


class AnchorLocateTests(_BaseTest):
    def test_anchor_not_found_marks_skipped_no_match(self) -> None:
        text = "第一段\n\n第二段"
        plan = [
            {"op": "replace", "anchor": {"type": "exact_text", "value": "不存在的片段"}, "instruction": "改"},
        ]
        _, stats = apply_patch_plan(text, plan, client=self.client, model=self.model)
        # 单条且唯一一条失败 → no_patch_applied fallback
        self.assertTrue(stats.fallback_required)
        self.assertEqual(stats.fallback_reason, "no_patch_applied")
        self.assertEqual(stats.outcomes[0].status, "skipped_no_match")

    def test_paragraph_index_anchor(self) -> None:
        text = "段一句子\n\n段二句子\n\n段三句子"
        # 模型对段一返回 replacement
        self.client.messages.queue = [
            _make_response([_tool_use_block("replace_span", {"new_text": "替换后的段一"})]),
        ]
        plan = [
            {
                "op": "replace",
                "anchor": {"type": "paragraph_index", "value": "0"},
                "instruction": "用更白描的方式重写",
            }
        ]
        new_text, stats = apply_patch_plan(text, plan, client=self.client, model=self.model)
        self.assertFalse(stats.fallback_required)
        self.assertIn("替换后的段一", new_text)
        self.assertIn("段二句子", new_text)
        self.assertNotIn("段一句子", new_text)


class SuccessfulPatchTests(_BaseTest):
    def test_single_replace_applies_correctly(self) -> None:
        text = "前文。这里是要替换的句子。后文。"
        self.client.messages.queue = [
            _make_response([_tool_use_block("replace_span", {"new_text": "改写后的句子。"})]),
        ]
        plan = [
            {
                "op": "replace",
                "anchor": {"type": "exact_text", "value": "这里是要替换的句子。"},
                "instruction": "去掉冗余形容词",
                "linked_issue": "issue-1",
            }
        ]
        new_text, stats = apply_patch_plan(text, plan, client=self.client, model=self.model)
        self.assertEqual(new_text, "前文。改写后的句子。后文。")
        self.assertEqual(stats.applied, 1)
        self.assertFalse(stats.fallback_required)
        self.assertEqual(stats.outcomes[0].status, "applied")
        self.assertEqual(stats.outcomes[0].linked_issue, "issue-1")

    def test_insert_after_appends_new_text(self) -> None:
        text = "句一。句二。"
        self.client.messages.queue = [
            _make_response([_tool_use_block("insert_after", {"new_text": "插入的桥接句。"})]),
        ]
        plan = [
            {
                "op": "insert_after",
                "anchor": {"type": "exact_text", "value": "句一。"},
                "instruction": "桥接到下一段",
            }
        ]
        new_text, stats = apply_patch_plan(text, plan, client=self.client, model=self.model)
        self.assertEqual(new_text, "句一。插入的桥接句。句二。")
        self.assertFalse(stats.fallback_required)

    def test_delete_with_confirm_removes_span(self) -> None:
        text = "保留一。要删除的句子。保留二。"
        self.client.messages.queue = [
            _make_response([_tool_use_block("delete_span", {"confirm": True})]),
        ]
        plan = [
            {
                "op": "delete",
                "anchor": {"type": "exact_text", "value": "要删除的句子。"},
                "instruction": "删除冗余句",
            }
        ]
        new_text, stats = apply_patch_plan(text, plan, client=self.client, model=self.model)
        self.assertEqual(new_text, "保留一。保留二。")
        self.assertEqual(stats.applied, 1)

    def test_delete_without_confirm_marks_skipped(self) -> None:
        text = "保留一。要删除的句子。保留二。"
        self.client.messages.queue = [
            _make_response([_tool_use_block("delete_span", {"confirm": False})]),
        ]
        plan = [
            {
                "op": "delete",
                "anchor": {"type": "exact_text", "value": "要删除的句子。"},
                "instruction": "删除",
            }
        ]
        new_text, stats = apply_patch_plan(text, plan, client=self.client, model=self.model)
        # confirm=False → 视为 LLM 失败，应当 fallback（仅一条且失败）
        self.assertTrue(stats.fallback_required)
        self.assertEqual(stats.outcomes[0].status, "skipped_llm_failed")
        self.assertEqual(new_text, text)

    def test_two_independent_patches_apply_in_reverse_order(self) -> None:
        text = "AAA-marker1-BBB-marker2-CCC"
        self.client.messages.queue = [
            _make_response([_tool_use_block("replace_span", {"new_text": "X1"})]),
            _make_response([_tool_use_block("replace_span", {"new_text": "X2"})]),
        ]
        plan = [
            {
                "op": "replace",
                "anchor": {"type": "exact_text", "value": "marker1"},
                "instruction": "改 1",
            },
            {
                "op": "replace",
                "anchor": {"type": "exact_text", "value": "marker2"},
                "instruction": "改 2",
            },
        ]
        new_text, stats = apply_patch_plan(text, plan, client=self.client, model=self.model)
        self.assertEqual(new_text, "AAA-X1-BBB-X2-CCC")
        self.assertEqual(stats.applied, 2)
        self.assertFalse(stats.fallback_required)


class FailureModeTests(_BaseTest):
    def test_llm_returns_no_tool_use_marks_failure(self) -> None:
        text = "前。要改。后。"
        # 模型只返回纯文本，没有 tool_use
        self.client.messages.queue = [
            _make_response([SimpleNamespace(type="text", text="ignored")]),
        ]
        plan = [
            {
                "op": "replace",
                "anchor": {"type": "exact_text", "value": "要改。"},
                "instruction": "改",
            }
        ]
        new_text, stats = apply_patch_plan(text, plan, client=self.client, model=self.model)
        self.assertTrue(stats.fallback_required)
        self.assertEqual(stats.outcomes[0].status, "skipped_llm_failed")
        self.assertEqual(new_text, text)

    def test_chapter_too_short_after_patch_falls_back(self) -> None:
        # 临时拉高字数下限，让 patch 后文本不足
        config.MIN_CHAPTER_WORDS = 200
        text = "前。要替换的句子。后。"
        self.client.messages.queue = [
            _make_response([_tool_use_block("replace_span", {"new_text": "短"})]),
        ]
        plan = [
            {
                "op": "replace",
                "anchor": {"type": "exact_text", "value": "要替换的句子。"},
                "instruction": "改",
            }
        ]
        new_text, stats = apply_patch_plan(text, plan, client=self.client, model=self.model)
        self.assertTrue(stats.fallback_required)
        self.assertIn("chapter_too_short_after_patch", stats.fallback_reason)
        # fallback 时返回原稿
        self.assertEqual(new_text, text)

    def test_invalid_op_marks_skipped_invalid(self) -> None:
        text = "保留。改。保留二。"
        plan = [
            {
                "op": "rewrite_all",  # 非法 op
                "anchor": {"type": "exact_text", "value": "改。"},
                "instruction": "x",
            }
        ]
        new_text, stats = apply_patch_plan(text, plan, client=self.client, model=self.model)
        self.assertTrue(stats.fallback_required)
        self.assertEqual(stats.outcomes[0].status, "skipped_invalid")
        self.assertEqual(new_text, text)


class TooManyFailuresTests(_BaseTest):
    def test_failures_above_threshold_short_circuit(self) -> None:
        text = "段一\n\n段二\n\n段三\n\n段四"
        # 全部 anchor 都不存在 → MAX_PATCH_FAILURES=3 触发早停
        plan = [
            {"op": "replace", "anchor": {"type": "exact_text", "value": f"missing-{i}"}, "instruction": "x"}
            for i in range(rewriter.MAX_PATCH_FAILURES + 1)
        ]
        _, stats = apply_patch_plan(text, plan, client=self.client, model=self.model)
        self.assertTrue(stats.fallback_required)
        # 早停后 reason 形如 too_many_patch_failures(N)；具体 N 取决于 break 位置
        self.assertTrue(
            stats.fallback_reason.startswith("too_many_patch_failures")
            or stats.fallback_reason == "no_patch_applied",
            f"unexpected fallback_reason: {stats.fallback_reason}",
        )


if __name__ == "__main__":
    unittest.main()
