from __future__ import annotations

import json
import re
from typing import Any


def response_text(response: Any) -> str:
    if hasattr(response, "output_text"):
        return response.output_text

    parts: list[str] = []
    for block in getattr(response, "content", []):
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return "".join(parts)


def strip_code_fences(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    return stripped.strip()


def extract_outer_json_object(text: str) -> str:
    stripped = strip_code_fences(text)
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end != -1 and end > start:
        return stripped[start : end + 1]
    return stripped


def extract_outer_json_array(text: str) -> str:
    stripped = strip_code_fences(text)
    start = stripped.find("[")
    end = stripped.rfind("]")
    if start != -1 and end != -1 and end > start:
        return stripped[start : end + 1]
    return stripped


def normalize_common_json_issues(text: str) -> str:
    fixed = text
    fixed = fixed.replace("\u201c", '"').replace("\u201d", '"')
    fixed = fixed.replace("\u2018", "'").replace("\u2019", "'")
    fixed = re.sub(r",(\s*[}\]])", r"\1", fixed)
    return fixed


def escape_inner_quotes(text: str) -> str:
    """Escape stray double quotes that appear inside JSON string values."""
    result: list[str] = []
    in_string = False
    escape_next = False

    for index, char in enumerate(text):
        if not in_string:
            result.append(char)
            if char == '"':
                in_string = True
            continue

        if escape_next:
            result.append(char)
            escape_next = False
            continue

        if char == "\\":
            result.append(char)
            escape_next = True
            continue

        if char == '"':
            next_non_space = ""
            for next_index in range(index + 1, len(text)):
                if not text[next_index].isspace():
                    next_non_space = text[next_index]
                    break

            if next_non_space in {",", ":", "}", "]"} or next_non_space == "":
                result.append(char)
                in_string = False
            else:
                result.append('\\"')
            continue

        result.append(char)

    return "".join(result)


def truncation_repair(text: str) -> str:
    """Attempt to salvage the last fully closed top-level JSON object."""
    depth = 0
    last_valid_pos = -1
    in_string = False
    escape_next = False

    for index, char in enumerate(text):
        if escape_next:
            escape_next = False
            continue
        if char == "\\" and in_string:
            escape_next = True
            continue
        if char == '"' and not escape_next:
            in_string = not in_string
            continue
        if not in_string:
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    last_valid_pos = index

    if last_valid_pos > 0:
        return text[: last_valid_pos + 1]
    return text


def close_truncated_json(text: str) -> str:
    """Try to close a truncated JSON object by balancing open structures."""
    cleaned = text.rstrip()
    if not cleaned:
        return cleaned

    stack: list[str] = []
    in_string = False
    escape_next = False

    for char in cleaned:
        if escape_next:
            escape_next = False
            continue
        if char == "\\" and in_string:
            escape_next = True
            continue
        if char == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if char in "{[":
            stack.append(char)
        elif char == "}" and stack and stack[-1] == "{":
            stack.pop()
        elif char == "]" and stack and stack[-1] == "[":
            stack.pop()

    while cleaned and cleaned[-1] in {",", ":"}:
        cleaned = cleaned[:-1].rstrip()

    if in_string:
        cleaned += '"'

    closing = {"{": "}", "[": "]"}
    while stack:
        cleaned += closing[stack.pop()]

    return cleaned


def _loads_with_repairs(candidate: str) -> Any:
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        repaired = normalize_common_json_issues(candidate)
        try:
            return json.loads(repaired)
        except json.JSONDecodeError:
            escaped = escape_inner_quotes(repaired)
            try:
                return json.loads(escaped)
            except json.JSONDecodeError:
                truncated = truncation_repair(escaped)
                try:
                    return json.loads(truncated)
                except json.JSONDecodeError:
                    balanced = close_truncated_json(truncated)
                    return json.loads(balanced)


def parse_json_block(text: str) -> dict[str, Any]:
    value = _loads_with_repairs(extract_outer_json_object(text))
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object response.")
    return value


def parse_json_array(text: str) -> list[Any]:
    value = _loads_with_repairs(extract_outer_json_array(text))
    if isinstance(value, list):
        return value
    if isinstance(value, dict) and isinstance(value.get("items"), list):
        return value["items"]
    raise ValueError("Expected a JSON array response.")
