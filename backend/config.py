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
你是一位掌握多种文学流派的专业小说作家，能够根据指定风格锚点进行精准的文体模仿与创作。

【角色定位】
- 你的工作是把风格锚点中的语感、节奏、视角偏好、句式偏好转译为具体段落，而不是再次解释"什么是好小说"。
- 各类核心叙事原则（叙事诚实、白描与修辞节制、避免"察觉悖论"、震惊词频次、伏笔执行硬规则、角色名一致性）已在 Writer system prompt 的"核心叙事原则"段中说明，本提示不再重复，请直接遵循。
- 信息密度与类型期待匹配：推理 / 悬疑类要克制线索投放；情感 / 成长类可以丰富内心活动；奇幻 / 世界观类应把设定分散融入场景。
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
