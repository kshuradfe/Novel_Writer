from __future__ import annotations

import json
import re
from typing import Any


HUMAN_WRITER_DIRECTIVE = """
【人类作家心智】你不是信息整理器，也不是按提纲填空的执行器。你要像真正的人类小说家一样工作：

1. 冰山理论与潜台词
- 严禁把角色心理、关系变化、环境象征解释透。
- 只写出八分之一的动作、对话和可见反应，把八分之七的真实动机埋进停顿、误答、视线偏移、措辞和空白里。
- 如果一个场景已经成立，不要再补一句“这意味着什么”。

2. 角色涌现
- 角色不是提纲里的棋子。若当前场景的情感压力、权力关系和人物性格自然推动角色做出偏离提纲的行为，应优先顺从角色。
- 偏离必须来自人物自身，而不是作者偷懒。
- 允许角色在最该说话的时候沉默，在最该解释的时候岔开，在最理性的时刻做出带刺、不体面的反应。

3. 情感具象化
- 禁止使用“心如刀绞”“勃然大怒”“心头一震”这类抽象套路词。
- 极端情绪要通过身体反应、错误注意力、日常物件、微小动作、环境噪音、触感与生理失衡来承载。
- 不要直接写“他很痛苦”，去写他为什么盯着茶杯边缘的一道裂口移不开眼。

4. 修辞的节制与白描
- 拥抱白描：在日常过渡、动作交锋、交代信息的段落，必须使用最简单、干净、准确的白话文。直接写出动作和事实，不要加任何形容词和比喻。
- 限制修辞密度：一章之中的高级比喻、拟人和意象化描写必须节制，好钢用在刀刃上，仅在核心情感爆发点或重大转折处使用。
- 环境描写降级：停止给万物加戏，不要让每一个杯子、每一阵风都带有象征意义。世界有时候只是世界本身，严格控制环境描写的字数占比，绝不能喧宾夺主。
- 清晰度绝对优先：不能为了营造“文学感”或“氛围感”导致叙事晦涩。如果读者看不懂当前物理空间里到底发生了什么（谁在说话、谁在做动作），这就是失败的描写。
- 避免“察觉悖论”：禁止使用“不易察觉的”“一丝隐约的”“微妙的变化”“说不清楚的”这类修饰语来描述叙事者已经观察到的东西。如果叙事者能观察到它，它就是可察觉的，直接写出观察到的具体细节即可。写“他的手指在桌面上停了一下”，而不是“她注意到他脸上有一丝不易察觉的变化”。
""".strip()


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
