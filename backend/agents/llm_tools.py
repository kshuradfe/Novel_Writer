"""Anthropic Tools 强结构化输出助手 + JSON 兜底路径。

设计目标：
- 提供 `call_tool_structured`：让支持 tools 的 provider 用 `tool_use` 强制结构化输出，避免 JSON 解析与修复路径。
- 提供 `call_with_json_fallback`：当 provider 不支持 tools 或调用失败时，自动回落到现有的 system+user JSON 提示+解析路径，与历史 agent 行为兼容。
- `supports_tools` 仅做静态模型能力声明，不在线探测，避免冷启动多一次 API 调用；如需在线探测，可在 RoutedClient 启动时缓存。

注意：本模块只依赖 anthropic SDK 的 messages.create 接口，不依赖 stream。
"""
from __future__ import annotations

from typing import Any, Callable

from backend.agents.common import parse_json_block, response_text


# ---------------------------------------------------------------------------
# Provider / model capability declaration
# ---------------------------------------------------------------------------

# 静态能力声明：写明哪些模型已知支持 Anthropic-style tools。
# - Anthropic 官方 claude-* 全部支持 tools
# - MiniMax 兼容端点已在其官方文档中明确支持 Anthropic Messages tools，
#   但部分自部署/中转节点可能不支持，因此默认值仅按"前缀匹配"声明。
# 调用方可以通过环境/配置在 RoutedClient 上覆盖该判断。
_TOOL_SUPPORTED_PREFIXES: tuple[str, ...] = (
    "claude",
    "minimax",
)


def supports_tools(model: str) -> bool:
    """根据模型名静态判断 provider 是否支持 Anthropic Tools。

    采用前缀匹配，不进行任何网络探测。如果未来需要按运行时探测结果覆盖，
    可由 RoutedClient 在启动时将结果写入模块级缓存。
    """
    normalized = (model or "").strip().lower()
    if not normalized:
        return False
    return any(normalized.startswith(prefix) for prefix in _TOOL_SUPPORTED_PREFIXES)


# ---------------------------------------------------------------------------
# Tool helpers
# ---------------------------------------------------------------------------


def make_tool(name: str, description: str, input_schema: dict[str, Any]) -> dict[str, Any]:
    """构造单个 tool 定义。"""
    return {
        "name": name,
        "description": description,
        "input_schema": input_schema,
    }


def extract_tool_input(response: Any, tool_name: str) -> dict[str, Any] | None:
    """从 Anthropic 响应中提取指定 tool 的 input 字典。

    返回 None 表示模型没有调用对应工具。
    """
    for block in getattr(response, "content", []) or []:
        block_type = getattr(block, "type", None)
        if block_type != "tool_use":
            continue
        if getattr(block, "name", None) != tool_name:
            continue
        tool_input = getattr(block, "input", None)
        if isinstance(tool_input, dict):
            return tool_input
    return None


def extract_any_tool_use(response: Any) -> tuple[str, dict[str, Any]] | None:
    """提取响应中第一个 tool_use 块（任意工具）。"""
    for block in getattr(response, "content", []) or []:
        if getattr(block, "type", None) != "tool_use":
            continue
        name = getattr(block, "name", "")
        tool_input = getattr(block, "input", None)
        if isinstance(tool_input, dict) and name:
            return name, tool_input
    return None


def extract_usage(response: Any) -> dict[str, int]:
    """从响应中提取 token 用量，缺失时返回空字典。"""
    usage = getattr(response, "usage", None)
    if usage is None:
        return {}
    result: dict[str, int] = {}
    for key in (
        "input_tokens",
        "output_tokens",
        "cache_creation_input_tokens",
        "cache_read_input_tokens",
    ):
        value = getattr(usage, key, None)
        if isinstance(value, int):
            result[key] = value
    return result


# ---------------------------------------------------------------------------
# Structured tool call with JSON fallback
# ---------------------------------------------------------------------------


class ToolCallError(RuntimeError):
    """tools 路径调用失败，调用方可以决定是否回落 JSON 路径。"""


def _apply_sampling(kwargs: dict[str, Any], temperature: float | None, top_p: float | None) -> None:
    """把可选采样参数注入到 kwargs。None 表示不传给 SDK，保持向后兼容。"""
    try:
        from backend import config as _config  # 延迟导入，避免循环
        enabled = getattr(_config, "ENABLE_SAMPLING_PARAMS", True)
    except Exception:  # pragma: no cover
        enabled = True
    if not enabled:
        return
    if temperature is not None:
        kwargs["temperature"] = float(temperature)
    if top_p is not None:
        kwargs["top_p"] = float(top_p)


def call_tool_structured(
    client: Any,
    *,
    model: str,
    system: str,
    user: str,
    tool: dict[str, Any],
    max_tokens: int,
    extra_tools: list[dict[str, Any]] | None = None,
    force_tool: bool = True,
    temperature: float | None = None,
    top_p: float | None = None,
) -> tuple[dict[str, Any], Any]:
    """以 tools 模式发起一次调用，强制模型调用指定 tool 并返回其 input。

    Returns:
        (tool_input_dict, raw_response)

    Raises:
        ToolCallError: 模型未调用预期 tool 或解析失败。
    """
    tools_payload = [tool] + list(extra_tools or [])
    kwargs: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
        "tools": tools_payload,
    }
    if force_tool:
        kwargs["tool_choice"] = {"type": "tool", "name": tool["name"]}
    _apply_sampling(kwargs, temperature, top_p)

    try:
        response = client.messages.create(**kwargs)
    except TypeError as exc:
        # provider/SDK 不接受 temperature 或 top_p：回落一次，去掉这些参数重试
        if "temperature" in kwargs or "top_p" in kwargs:
            kwargs.pop("temperature", None)
            kwargs.pop("top_p", None)
            try:
                response = client.messages.create(**kwargs)
            except Exception as exc2:  # noqa: BLE001
                raise ToolCallError(f"tools call failed: {exc2}") from exc2
        else:
            raise ToolCallError(f"tools call failed: {exc}") from exc
    except Exception as exc:  # noqa: BLE001
        raise ToolCallError(f"tools call failed: {exc}") from exc

    tool_input = extract_tool_input(response, tool["name"])
    if tool_input is None:
        raise ToolCallError(f"model did not invoke tool '{tool['name']}'.")
    return tool_input, response


def call_with_json_fallback(
    client: Any,
    *,
    model: str,
    system: str,
    user: str,
    tool: dict[str, Any],
    max_tokens: int,
    json_fallback: Callable[[], dict[str, Any]],
) -> tuple[dict[str, Any], Any | None]:
    """优先 tools 路径；当 provider 不支持或失败时，回落到调用方提供的 JSON 兜底。

    Args:
        json_fallback: 一个无参可调用，返回与 tool input_schema 等价的 dict。
            调用方负责在该函数里处理 system+user 的纯文本 JSON 提示与解析。

    Returns:
        (parsed_dict, raw_response_or_None)
    """
    if supports_tools(model):
        try:
            return call_tool_structured(
                client,
                model=model,
                system=system,
                user=user,
                tool=tool,
                max_tokens=max_tokens,
            )
        except ToolCallError:
            # tools 不可用或被 provider 拒绝，回落 JSON
            pass

    return json_fallback(), None


# ---------------------------------------------------------------------------
# 辅助：纯文本 JSON 兜底的便捷封装
# ---------------------------------------------------------------------------


def call_json_via_text(
    client: Any,
    *,
    model: str,
    system: str,
    user: str,
    max_tokens: int,
    temperature: float | None = None,
    top_p: float | None = None,
) -> tuple[dict[str, Any], Any]:
    """以纯文本方式让模型输出 JSON 对象，并复用 common.parse_json_block 解析。

    上层若需要进一步修复，可自行在外层捕获异常并发起 repair 调用。
    """
    response = create_message(
        client,
        model=model,
        system=system,
        user=user,
        max_tokens=max_tokens,
        temperature=temperature,
        top_p=top_p,
    )
    raw_text = response_text(response)
    return parse_json_block(raw_text), response


def create_message(
    client: Any,
    *,
    model: str,
    system: str,
    user: str,
    max_tokens: int,
    temperature: float | None = None,
    top_p: float | None = None,
) -> Any:
    """对 client.messages.create 的统一封装：注入采样参数 + provider 不支持时自动降级。

    返回原始 response 对象。供各 agent 在不需要 tools 强制结构化时使用，
    避免在每个 agent 重复 try/except 处理 temperature/top_p 兼容性。
    """
    kwargs: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    _apply_sampling(kwargs, temperature, top_p)
    try:
        return client.messages.create(**kwargs)
    except TypeError:
        if "temperature" in kwargs or "top_p" in kwargs:
            kwargs.pop("temperature", None)
            kwargs.pop("top_p", None)
            return client.messages.create(**kwargs)
        raise
