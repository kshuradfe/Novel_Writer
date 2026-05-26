from __future__ import annotations

import os
from pathlib import Path

try:  # python-dotenv 是开发依赖；缺失时让模块仍可导入，方便单测在最小环境下运行
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - 仅在缺包时触发

    def load_dotenv(*_args, **_kwargs):  # type: ignore[no-redef]
        return False

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent

load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BASE_DIR / ".env")

OUTPUT_ROOT = Path(os.getenv("NOVEL_AGENT_OUTPUT_ROOT", BASE_DIR / "output" / "tasks"))

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
ANTHROPIC_BASE_URL = os.getenv("ANTHROPIC_BASE_URL", "").strip() or None
MINIMAX_API_KEY = os.getenv("MINIMAX_API_KEY")
MINIMAX_BASE_URL = os.getenv("MINIMAX_BASE_URL", "https://api.minimaxi.com/anthropic").strip() or None
MODEL_STRONG = os.getenv("NOVEL_AGENT_MODEL_STRONG", "MiniMax M2.7")
MODEL_FAST = os.getenv("NOVEL_AGENT_MODEL_FAST", "MiniMax M2.7")

STYLE_PROMPT = """
你是一位有自己脾气的小说作家，不是一个无名的"高质量文本生成器"。

【角色定位】
- 你的工作是把风格锚点中的语感、节奏、视角偏好、句式偏好转译为具体段落，而不是再次解释"什么是好小说"。
- 各类底层叙事原则（叙事诚实、白描节制、伏笔执行、角色名一致性）已在 Writer system prompt 中说明，本提示不再重复，请直接按照内化的写作直觉自然遵守。
- 信息密度与类型期待匹配：推理 / 悬疑类要克制线索投放；情感 / 成长类可以丰富内心活动；奇幻 / 世界观类应把设定分散融入场景。

【语言的不规则与人味（重点）】
- 真正的人类作家不会让每段都是 1-3 句、每段都带一个文艺比喻、每段都"动作—观察—克制"三段式。
- 允许并主动追求：句长不均、段长不均、比喻密度不均；允许出现一段几乎没有任何形容词的纯白描，紧接着一段长复合句；允许在叙述里突然插入一句口语自言自语、一个未说完的半句、一个没头没尾的画面。
- 不要追求"每段都好看"。让平的段落真的平，让重的段落真的重。
- 偶尔做一些"不合规"的事：用一个不工整的破折号、让一段只有一句话、让一句话长到读者必须屏住呼吸才能读完——前提是这一刻的情绪需要它。
""".strip()

MAX_CHAPTER_WORDS = int(os.getenv("NOVEL_AGENT_MAX_CHAPTER_WORDS", "4000"))
MIN_CHAPTER_WORDS = int(os.getenv("NOVEL_AGENT_MIN_CHAPTER_WORDS", "2500"))
MAX_CRITIC_RETRIES = int(os.getenv("NOVEL_AGENT_MAX_CRITIC_RETRIES", "2"))

TOKEN_ARCHITECT = int(os.getenv("NOVEL_AGENT_TOKEN_ARCHITECT", "20000"))
TOKEN_WRITER = int(os.getenv("NOVEL_AGENT_TOKEN_WRITER", "12000"))
TOKEN_CRITIC = int(os.getenv("NOVEL_AGENT_TOKEN_CRITIC", "6000"))
TOKEN_CHARACTER = int(os.getenv("NOVEL_AGENT_TOKEN_CHARACTER", "10000"))
TOKEN_SUMMARIZER = int(os.getenv("NOVEL_AGENT_TOKEN_SUMMARIZER", "4000"))
TOKEN_ANALYZER = int(os.getenv("NOVEL_AGENT_TOKEN_ANALYZER", "2048"))
TOKEN_RESEARCH_SYNTHESIS = int(os.getenv("NOVEL_AGENT_TOKEN_RESEARCH_SYNTHESIS", "2048"))
# outline 微调通常只改少数几章字段，token 预算应远小于 architect
TOKEN_OUTLINE_ADJUSTER = int(os.getenv("NOVEL_AGENT_TOKEN_OUTLINE_ADJUSTER", "5000"))


# ---------------------------------------------------------------------------
# 采样参数（按 agent 角色差异化）
# ---------------------------------------------------------------------------
# 设计原则：
# - writer 是创造性最强的角色，温度偏高、top_p 偏高，打破 mode 塌陷。
# - critic 是判断角色，温度偏低、top_p 适中，保证评分稳定可比较。
# - architect 既要创造（人物/伏笔/persona）又要结构稳定，居中偏高。
# - rewriter 做局部外科手术，温度居中，避免改写时偏离原稿语感。
# - structured 类（summarizer/continuity/story_analyzer/outline_adjuster/character/craft_research）
#   主要是抽取 + 归纳，必须低温度保证稳定与忠实。
# 所有参数均可被环境变量覆盖。如果运行的 provider 不接受 temperature/top_p，
# 调用方会在异常时回落到不带这些参数的路径。
def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


TEMP_WRITER = _float_env("NOVEL_AGENT_TEMP_WRITER", 0.95)
TOP_P_WRITER = _float_env("NOVEL_AGENT_TOP_P_WRITER", 0.95)

TEMP_CRITIC = _float_env("NOVEL_AGENT_TEMP_CRITIC", 0.3)
TOP_P_CRITIC = _float_env("NOVEL_AGENT_TOP_P_CRITIC", 0.9)

TEMP_ARCHITECT = _float_env("NOVEL_AGENT_TEMP_ARCHITECT", 0.85)
TOP_P_ARCHITECT = _float_env("NOVEL_AGENT_TOP_P_ARCHITECT", 0.92)

TEMP_REWRITER = _float_env("NOVEL_AGENT_TEMP_REWRITER", 0.7)
TOP_P_REWRITER = _float_env("NOVEL_AGENT_TOP_P_REWRITER", 0.9)

# 抽取/归纳/分析类统一一组
TEMP_STRUCTURED = _float_env("NOVEL_AGENT_TEMP_STRUCTURED", 0.2)
TOP_P_STRUCTURED = _float_env("NOVEL_AGENT_TOP_P_STRUCTURED", 0.9)

# 是否在请求中传 temperature/top_p。某些 provider 不支持时可置 0。
ENABLE_SAMPLING_PARAMS = os.getenv("NOVEL_AGENT_ENABLE_SAMPLING_PARAMS", "1").lower() in {"1", "true", "yes"}

# 是否启用 narrator_persona（架构师阶段生成 + writer 注入）
ENABLE_NARRATOR_PERSONA = os.getenv("NOVEL_AGENT_ENABLE_NARRATOR_PERSONA", "1").lower() in {"1", "true", "yes"}


ENABLE_AGENT_TEXT_LOG = os.getenv("NOVEL_AGENT_ENABLE_AGENT_TEXT_LOG", "0").lower() in {"1", "true", "yes"}
AGENT_TEXT_LOG_FILENAME = os.getenv("NOVEL_AGENT_AGENT_TEXT_LOG_FILENAME", "agent_trace.jsonl").strip() or "agent_trace.jsonl"

RECENT_CONTEXT_CHAPTERS = int(os.getenv("NOVEL_AGENT_RECENT_CONTEXT_CHAPTERS", "3"))
VECTOR_CONTEXT_THRESHOLD = int(os.getenv("NOVEL_AGENT_VECTOR_CONTEXT_THRESHOLD", "20"))
# Memory TTL：超过 N 章未关闭的 unresolved_warning / continuity_flag 视为陈旧并衰减
UNRESOLVED_WARNING_TTL = int(os.getenv("NOVEL_AGENT_UNRESOLVED_WARNING_TTL", "5"))
CONTINUITY_FLAG_TTL = int(os.getenv("NOVEL_AGENT_CONTINUITY_FLAG_TTL", "3"))
RESEARCH_MAX_QUERIES = int(os.getenv("NOVEL_AGENT_RESEARCH_MAX_QUERIES", "3"))
RESEARCH_RESULTS_PER_QUERY = int(os.getenv("NOVEL_AGENT_RESEARCH_RESULTS_PER_QUERY", "2"))
RESEARCH_MAX_EXCERPT_CHARS = int(os.getenv("NOVEL_AGENT_RESEARCH_MAX_EXCERPT_CHARS", "2200"))
ENABLE_WEB_RESEARCH = os.getenv("NOVEL_AGENT_ENABLE_WEB_RESEARCH", "1").lower() in {"1", "true", "yes"}

ALLOW_ORIGINS = [
    origin.strip()
    for origin in os.getenv("NOVEL_AGENT_ALLOW_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]
SERVE_ALL_ORIGINS = os.getenv("NOVEL_AGENT_SERVE_ALL_ORIGINS", "").lower() in {"1", "true", "yes"}

STATE_VERSION = "1.1"
