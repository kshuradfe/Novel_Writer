from __future__ import annotations

import json
import re
from typing import Any


# ---------------------------------------------------------------------------
# 核心叙事原则（单一来源）
# ---------------------------------------------------------------------------
# 该原则集是所有写作类 agent（writer / critic / architect / outline_adjuster）
# 的"内化心法"。措辞从"禁止 / 必须 / 严打"改为"作家直觉"叙事——
# 大量"不要做"的恐惧扫描会让模型退到工整、对称、比喻密度均匀的"安全中位文体"，
# 因此这里只保留 4 条真正影响逻辑可读性的硬底线，其余以心法形式陈述，
# 由 critic 在审稿时按"软建议"权衡，不再触发 hard fail。

CORE_NARRATIVE_PRINCIPLES = """
【核心叙事原则（所有写作 agent 共同的写作直觉）】

这一段不是规章条款，是你在写之前应该自然持有的几个判断习惯。
偶尔违反其中某一条没关系——只要这一刻你知道自己为什么违反它。

—— 4 条硬底线（影响读者基本理解，必须守住）——

1. 叙事诚实
- 一个写得正确的场景不需要被注解。叙述人不要在动作之后追加"这意味着……"。
- 让人物的背景、动机、关系优先通过行为、错误的注意力、误答与具体细节折射出来；
  必要时也可以直接陈述，但要清楚自己为什么这一刻选择直陈。

2. 白描优先
- 当读者还没在脑子里画出物理空间和人物站位时，不要急着滑入心理推演。
- 修辞为感受服务，不是为"显得文学"服务。如果一段话删掉环境描写和比喻后，
  事情依然讲得清楚、情感力量没减弱，那它本来就该删。
- 文学性建立在干净的白描之上，不是建立在比喻密度上。

3. 伏笔执行
- 埋设时让细节像场景自然组成，不是为后文预置的道具。
- 正文中不要用括号、注释或特殊标记标识伏笔。
- 回收时不替读者宣布答案，让连接在阅读中自然完成。

4. 角色名一致性
- 不出现人物档案中不存在的名字、混合名字（把两个人物的名字拼起来），
  或同一人物在章节内被用不同名字指代。

—— 几个常见的写作直觉（软建议，不是禁令）——

* "察觉悖论"：如果叙述人能描写出来，它就是可察觉的；
  与其写"一丝难以察觉的颤抖"，不如直接写"他的手指在桌面上停了一下"。
  你也可以选择不写——有时模糊本身就是张力。

* 情绪震惊词的克制："心跳漏了一拍""愣住了""心头一震"这类成品情绪短语
  用一两次完全没问题，但如果你发现自己在一章里第三次伸手去拿同样的词，
  通常意味着这一刻你应该改写——换成更具体的身体反应、错误注意力、
  环境噪音、或者干脆让人物什么都不做。

* 廉价反转词的克制："不对——""难道——""然而——""除非——"
  这类强行造势的连接词偶尔用一次能制造节奏，但反复使用会让叙述听起来
  一惊一乍。真正的张力来自客观细节之间的矛盾，不来自语气。

* 比喻密度起伏：让一些段落几乎没有比喻，让另一些段落允许一个用力的、
  甚至略嫌过分的比喻。让密度像呼吸一样不均匀，不要每段都摆一个文艺比喻。
""".strip()


# ---------------------------------------------------------------------------
# Writer/Critic 共用的"人类作家心智"——在 CORE 之上做角色化补充
# ---------------------------------------------------------------------------

HUMAN_WRITER_DIRECTIVE = (
    CORE_NARRATIVE_PRINCIPLES
    + "\n\n"
    + """
【人类作家心智（在核心原则之上的补充）】

1. 冰山与潜台词
- 优先只写出八分之一的动作、对话和可见反应，把八分之七的真实动机埋进
  停顿、误答、视线偏移、措辞和空白里。
- 但不要把"留白"做成另一种公式——有时候人物会笨拙地把一切都说出来，
  那种"没忍住"本身也是真实的。

2. 角色涌现
- 角色不是提纲里的棋子。如果当前场景的情感压力、权力关系和人物性格
  自然推动他做出偏离提纲的行为，应该顺着角色走。
- 偏离必须来自人物自身，而不是作者偷懒。
- 允许角色在最该说话的时候沉默，在最该解释的时候岔开，
  在最理性的时刻做出带刺、不体面的反应。

3. 情感具象化
- 不要把抽象套路词当作完成情绪的捷径（"心如刀绞""勃然大怒""心头一震"……）。
- 极端情绪通过身体反应、错误注意力、日常物件、微小动作、环境噪音、
  触感与生理失衡来承载。不要直接写"他很痛苦"，去写他为什么盯着茶杯
  边缘那道裂口移不开眼。

4. 非线性创作心智（重点）
- 真实的人类作家不是按提纲一行一行往下推的。他会在写到一半时，
  被某个具体细节——一句突然冒出来的对白、一阵风、一段自己也没料到的
  误答——岔开本来要写的方向，并允许这种岔开决定接下来三段的走向。
- 你被允许（而且被鼓励）：
    * 顺着一个细节"滑出去"半段，然后再决定要不要回到主线；
    * 让情节因为人物的认知局限和非理性反应而出现误打误撞、错过、误判；
    * 在情绪推到顶点时，反而写一个无关紧要的细节作为冷却；
    * 让某个本来要解释的事情就这么悬着，章末也不解释。
- 不要追求"逻辑闭环、面面俱到"。完美的逻辑闭环本身就是 AI 文体的招牌之一。
  允许人物错过一些信息，允许读者带着没解开的疑问翻篇。

5. 视点的诚实
- 视点角色只能知道他能知道的。他可能记错时间、看错人、信错话、做错决定。
- 当你想让叙述告诉读者一件视点角色还不知道的事，问问自己：
  这一刻真的需要破坏视点吗？大多数时候答案是否定的。

6. 语言的不规则
- 让句长、段长、比喻密度都不均匀。允许某段全是短句，下一段是一个长复合句。
- 允许在叙述里偶尔出现一句口语化的内心声音、一个未说完的半句、
  一句没有形容词的纯白描。
- 不要追求"每段都好看"。让平的段落真的平，让重的段落真的重。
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
