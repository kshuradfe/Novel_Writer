from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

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

【叙事诚实性原则】
这些原则适用于所有文学风格，但具体执行方式由风格锚点决定：
- 信任读者完成最后一步理解：一个写得正确的场景不需要被注解
- 叙事者不为自己刚才的行为或描写做补充说明
- 句式节奏由内容密度决定，而非追求文体感本身
- 人物的背景和动机优先通过行为、反应、细节折射
- 信息密度与类型期待匹配：推理/悬疑类要克制线索投放，情感/成长类可以丰富内心活动，奇幻/世界观类应把设定分散融入场景

【普适叙事准则】
- 情绪通过行动、细节、环境和沉默传递，而非直接陈述
- 每个场景至少同时完成两件事：推进情节、揭示人物、建立氛围
- 对话必须带有潜台词，避免通过人物之口解释双方都知道的事实
- 行动场景用更紧的节奏，心理与环境场景用更舒展的节奏
- 章节结尾要留下继续阅读的张力，但不要用刻意的悬浮句逃避真正的收束

【伏笔执行硬规则】
- 禁止在正文中用括号、注释或特殊标记标识伏笔
- 埋设时让细节看起来像场景自然组成，而不是为后文预置的道具
- 回收时不要替读者宣布答案，让读者自己完成连接
""".strip()

MAX_CHAPTER_WORDS = int(os.getenv("NOVEL_AGENT_MAX_CHAPTER_WORDS", "4000"))
MIN_CHAPTER_WORDS = int(os.getenv("NOVEL_AGENT_MIN_CHAPTER_WORDS", "2500"))
MAX_CRITIC_RETRIES = int(os.getenv("NOVEL_AGENT_MAX_CRITIC_RETRIES", "2"))

TOKEN_ARCHITECT = int(os.getenv("NOVEL_AGENT_TOKEN_ARCHITECT", "20000"))
TOKEN_WRITER = int(os.getenv("NOVEL_AGENT_TOKEN_WRITER", "12000"))
TOKEN_CRITIC = int(os.getenv("NOVEL_AGENT_TOKEN_CRITIC", "6000"))
TOKEN_CHARACTER = int(os.getenv("NOVEL_AGENT_TOKEN_CHARACTER", "10000"))
TOKEN_SUMMARIZER = int(os.getenv("NOVEL_AGENT_TOKEN_SUMMARIZER", "4000"))
TOKEN_REFINE = int(os.getenv("NOVEL_AGENT_TOKEN_REFINE", "8000"))
TOKEN_ANALYZER = int(os.getenv("NOVEL_AGENT_TOKEN_ANALYZER", "2048"))
TOKEN_RESEARCH_SYNTHESIS = int(os.getenv("NOVEL_AGENT_TOKEN_RESEARCH_SYNTHESIS", "2048"))
ENABLE_AGENT_TEXT_LOG = os.getenv("NOVEL_AGENT_ENABLE_AGENT_TEXT_LOG", "0").lower() in {"1", "true", "yes"}
AGENT_TEXT_LOG_FILENAME = os.getenv("NOVEL_AGENT_AGENT_TEXT_LOG_FILENAME", "agent_trace.jsonl").strip() or "agent_trace.jsonl"

RECENT_CONTEXT_CHAPTERS = int(os.getenv("NOVEL_AGENT_RECENT_CONTEXT_CHAPTERS", "3"))
VECTOR_CONTEXT_THRESHOLD = int(os.getenv("NOVEL_AGENT_VECTOR_CONTEXT_THRESHOLD", "20"))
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
