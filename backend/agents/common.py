from __future__ import annotations

import json
import re
from typing import Any


# ---------------------------------------------------------------------------
# 核心叙事原则（单一来源）
# ---------------------------------------------------------------------------
# 该原则集是所有写作类 agent（writer / critic / architect / outline_adjuster）
# 必须共同遵守的"底线"。各 agent 自身的 system prompt 只在此基础上做"差异化补充"，
# 不要再重复以下任何一条。这样可以避免同一规则在 LLM 输入中出现 3-5 次而稀释注意力。

CORE_NARRATIVE_PRINCIPLES = """
【核心叙事原则（所有 agent 共同遵守）】

1. 叙事诚实（信任读者）
- 一个写得正确的场景不需要被注解。叙事者不要为刚发生的动作、目光、沉默追加“意义总结”。
- 句式节奏由内容密度决定，不要为了“文学性”刻意切碎或拉伸句子。
- 人物的背景、动机、关系优先通过行为、反应、错误注意力与细节折射，而非直接陈述或心理回放。

2. 修辞的节制与白描
- 拥抱白描：日常过渡、动作交锋、信息交代必须使用最简单、干净、准确的白话文，直接写动作和事实，避免堆叠形容词与比喻。
- 环境描写降级：环境只在需要烘托核心情绪、交代必要空间关系时出现；不要让每一个杯子、每一阵风都带象征意义。
- 文学性建立在扎实白描之上：建议比例约“80% 平实白描 + 20% 浓墨重彩”，重彩留给核心情绪点或重大转折。
- 清晰度绝对优先：不能为营造“文学感”导致叙事晦涩；如果读者画不出当前物理空间和人物站位，就是失败的描写。

3. 避免“察觉悖论”
- 禁止使用“不易察觉的”“一丝隐约的”“微妙的变化”“说不清楚的”这类修饰语来描述叙事者已经观察到的东西。
- 如果叙事者能写出来，它就是可察觉的；直接写出具体动作或细节，例如“他的手指在桌面上停了一下”。

4. 情绪震惊词频次硬规则
- “心跳漏了一拍”“愣住了”“心里咯噔”“愣了一下”“愣了片刻”“惊了一下”这类情绪震惊词，全书最多 3 次、本章最多 1 次。
- 超出额度时改为具体的身体反应、动作停顿、错误注意力或环境噪音承载情绪。

5. 伏笔执行硬规则
- 埋设时让细节像场景自然组成，不是为后文预置的道具。
- 禁止在正文中使用括号、注释或特殊标记标识伏笔。
- 回收时不要替读者宣布答案，让连接在阅读中自然完成。

6. 角色名一致性
- 不得出现人物档案中不存在的名字、混合名字（把两个人物的名字拼在一起），或同一人物在章节内被用不同名字指代。
""".strip()


# ---------------------------------------------------------------------------
# Writer/Critic 共用的"人类作家心智"——在 CORE 之上做角色化补充
# ---------------------------------------------------------------------------

HUMAN_WRITER_DIRECTIVE = (
    CORE_NARRATIVE_PRINCIPLES
    + "\n\n"
    + """
【人类作家心智（在核心原则之上的补充）】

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

（其余如修辞节制与白描、避免“察觉悖论”等，详见上方“核心叙事原则”，不再重复。）
""".strip()
)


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
