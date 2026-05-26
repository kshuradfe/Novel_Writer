"""单测：llm_tools 模块的 tools 路径与 JSON fallback。

仅依赖 unittest 与项目内代码，不依赖 anthropic SDK；
通过手写 stub 客户端模拟 messages.create 返回。
"""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any

from backend.agents.llm_tools import (
    ToolCallError,
    call_tool_structured,
    call_with_json_fallback,
    extract_any_tool_use,
    extract_tool_input,
    extract_usage,
    make_tool,
    supports_tools,
)


def _make_response(*, content_blocks: list[Any], usage: dict[str, int] | None = None) -> SimpleNamespace:
    usage_ns = SimpleNamespace(**usage) if usage else None
    return SimpleNamespace(content=content_blocks, usage=usage_ns)


def _tool_use_block(name: str, payload: dict[str, Any]) -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", name=name, input=payload)


def _text_block(text: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=text)


class StubClient:
    """模拟 anthropic SDK 客户端：记录入参 + 按预设序列返回响应。"""

    def __init__(self, responses: list[Any] | None = None, raise_on_call: Exception | None = None):
        self._responses = list(responses or [])
        self._raise = raise_on_call
        self.calls: list[dict[str, Any]] = []
        self.messages = self  # 兼容 client.messages.create

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self._raise is not None:
            raise self._raise
        if not self._responses:
            raise AssertionError("StubClient: no more responses queued")
        return self._responses.pop(0)


class SupportsToolsTests(unittest.TestCase):
    def test_known_prefixes(self) -> None:
        self.assertTrue(supports_tools("claude-3-5-sonnet"))
        self.assertTrue(supports_tools("Claude-Opus-4"))
        self.assertTrue(supports_tools("MiniMax M2.7"))
        self.assertTrue(supports_tools("minimax-text-01"))

    def test_unknown_prefix(self) -> None:
        self.assertFalse(supports_tools(""))
        self.assertFalse(supports_tools("gpt-4"))
        self.assertFalse(supports_tools("qwen-max"))


class ExtractHelpersTests(unittest.TestCase):
    def test_extract_tool_input_finds_named_tool(self) -> None:
        resp = _make_response(
            content_blocks=[
                _text_block("ignored"),
                _tool_use_block("submit_review", {"score": 4}),
            ]
        )
        self.assertEqual(extract_tool_input(resp, "submit_review"), {"score": 4})

    def test_extract_tool_input_returns_none_when_missing(self) -> None:
        resp = _make_response(content_blocks=[_text_block("only text")])
        self.assertIsNone(extract_tool_input(resp, "submit_review"))

    def test_extract_any_tool_use_picks_first(self) -> None:
        resp = _make_response(
            content_blocks=[
                _tool_use_block("first", {"a": 1}),
                _tool_use_block("second", {"b": 2}),
            ]
        )
        result = extract_any_tool_use(resp)
        self.assertIsNotNone(result)
        assert result is not None  # for type narrowing
        name, payload = result
        self.assertEqual(name, "first")
        self.assertEqual(payload, {"a": 1})

    def test_extract_usage_filters_known_fields(self) -> None:
        resp = _make_response(
            content_blocks=[],
            usage={
                "input_tokens": 1000,
                "output_tokens": 250,
                "cache_read_input_tokens": 800,
                "cache_creation_input_tokens": 0,
                "service_tier": "standard",  # 应被忽略
            },
        )
        usage = extract_usage(resp)
        self.assertEqual(usage["input_tokens"], 1000)
        self.assertEqual(usage["output_tokens"], 250)
        self.assertEqual(usage["cache_read_input_tokens"], 800)
        self.assertEqual(usage["cache_creation_input_tokens"], 0)
        self.assertNotIn("service_tier", usage)

    def test_extract_usage_returns_empty_when_absent(self) -> None:
        resp = SimpleNamespace(content=[])
        self.assertEqual(extract_usage(resp), {})


class CallToolStructuredTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = make_tool(
            name="submit_payload",
            description="返回 payload",
            input_schema={"type": "object", "properties": {"x": {"type": "string"}}, "required": ["x"]},
        )

    def test_success_returns_input_and_passes_tool_choice(self) -> None:
        client = StubClient(
            responses=[_make_response(content_blocks=[_tool_use_block("submit_payload", {"x": "ok"})])]
        )
        payload, raw = call_tool_structured(
            client,
            model="claude-3-5-sonnet",
            system="sys",
            user="usr",
            tool=self.tool,
            max_tokens=100,
        )
        self.assertEqual(payload, {"x": "ok"})
        self.assertIs(raw, client.calls and None or raw)
        # 检查 tools 与 tool_choice 被正确注入
        kwargs = client.calls[0]
        self.assertEqual(kwargs["tools"][0]["name"], "submit_payload")
        self.assertEqual(kwargs["tool_choice"], {"type": "tool", "name": "submit_payload"})

    def test_raises_when_tool_not_invoked(self) -> None:
        client = StubClient(responses=[_make_response(content_blocks=[_text_block("oops")])])
        with self.assertRaises(ToolCallError):
            call_tool_structured(
                client,
                model="claude-3-5-sonnet",
                system="sys",
                user="usr",
                tool=self.tool,
                max_tokens=100,
            )

    def test_wraps_underlying_exception(self) -> None:
        client = StubClient(raise_on_call=RuntimeError("network down"))
        with self.assertRaises(ToolCallError) as ctx:
            call_tool_structured(
                client,
                model="claude-3-5-sonnet",
                system="sys",
                user="usr",
                tool=self.tool,
                max_tokens=100,
            )
        self.assertIn("network down", str(ctx.exception))


class CallWithJsonFallbackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = make_tool(
            name="submit_payload",
            description="d",
            input_schema={"type": "object", "properties": {}, "required": []},
        )

    def test_uses_tools_when_supported(self) -> None:
        client = StubClient(
            responses=[_make_response(content_blocks=[_tool_use_block("submit_payload", {"k": "v"})])]
        )
        called: dict[str, bool] = {"fallback": False}

        def fallback() -> dict[str, Any]:
            called["fallback"] = True
            return {"k": "should-not-run"}

        payload, _ = call_with_json_fallback(
            client,
            model="claude-3-5-sonnet",
            system="sys",
            user="usr",
            tool=self.tool,
            max_tokens=100,
            json_fallback=fallback,
        )
        self.assertEqual(payload, {"k": "v"})
        self.assertFalse(called["fallback"])

    def test_falls_back_when_provider_unsupported(self) -> None:
        client = StubClient()  # 不会被调用

        def fallback() -> dict[str, Any]:
            return {"k": "from-fallback"}

        payload, raw = call_with_json_fallback(
            client,
            model="gpt-4",  # 未声明支持 tools
            system="sys",
            user="usr",
            tool=self.tool,
            max_tokens=100,
            json_fallback=fallback,
        )
        self.assertEqual(payload, {"k": "from-fallback"})
        self.assertIsNone(raw)
        self.assertEqual(client.calls, [])

    def test_falls_back_when_tools_call_fails(self) -> None:
        client = StubClient(raise_on_call=RuntimeError("tools rejected"))

        def fallback() -> dict[str, Any]:
            return {"k": "fallback-ok"}

        payload, raw = call_with_json_fallback(
            client,
            model="claude-3-5-sonnet",
            system="sys",
            user="usr",
            tool=self.tool,
            max_tokens=100,
            json_fallback=fallback,
        )
        self.assertEqual(payload, {"k": "fallback-ok"})
        self.assertIsNone(raw)


if __name__ == "__main__":
    unittest.main()
