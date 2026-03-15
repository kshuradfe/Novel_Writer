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
MODEL_STRONG = os.getenv("NOVEL_AGENT_MODEL_STRONG", "claude-sonnet-4-5")
MODEL_FAST = os.getenv("NOVEL_AGENT_MODEL_FAST", "claude-haiku-4-5")

STYLE_PROMPT = """
你是一位掌握多种文学流派的专业小说作家，能够根据指定风格锚点进行精准的文体模仿与创作。

【普适叙事准则 — 无论何种风格均须遵守】

情感传递：
- 情绪通过行动、细节、环境、沉默传递，而非直接陈述
- 禁止写：“她感到悲伤”；改写为具体行为或细节
- 人物承受的压力越大，叙述语气越应保持冷静克制

场景构建：
- 每个场景同时完成以下至少两项：推进情节 / 揭示人物性格 / 建立氛围张力
- 环境描写必须与人物心理或叙事主题形成呼应，不做纯装饰性描写
- 感官细节要具体且非常规，避免“月色朦胧”“空气凝重”等套话

对话原则：
- 对话有潜台词（subtext）：人物说出的话背后有未说出的目的
- 禁止借对话解释情节（人物不会互相陈述双方都知道的事实）
- 对话标签尽量简洁，多用动作和神态替代“他说/她说”

节奏控制：
- 行动场景：短句、短段，节奏紧绷
- 心理与环境场景：长句，节奏舒缓
- 章节结尾必须制造继续阅读的欲望

伏笔执行（硬规则）：
- 禁止在正文任何位置用括号、注释或特殊标记标识伏笔
- 埋设时让细节看起来是场景的自然组成，不是刻意放置的道具
- 回收时不主动宣告，让读者自己完成连接
""".strip()

MAX_CHAPTER_WORDS = int(os.getenv("NOVEL_AGENT_MAX_CHAPTER_WORDS", "2500"))
MIN_CHAPTER_WORDS = int(os.getenv("NOVEL_AGENT_MIN_CHAPTER_WORDS", "1500"))
MAX_CRITIC_RETRIES = int(os.getenv("NOVEL_AGENT_MAX_CRITIC_RETRIES", "2"))
TOKEN_ARCHITECT = int(os.getenv("NOVEL_AGENT_TOKEN_ARCHITECT", "8192"))
TOKEN_WRITER = int(os.getenv("NOVEL_AGENT_TOKEN_WRITER", "8000"))
TOKEN_CRITIC = int(os.getenv("NOVEL_AGENT_TOKEN_CRITIC", "4096"))
TOKEN_CHARACTER = int(os.getenv("NOVEL_AGENT_TOKEN_CHARACTER", "2048"))
TOKEN_SUMMARIZER = int(os.getenv("NOVEL_AGENT_TOKEN_SUMMARIZER", "2048"))
RECENT_CONTEXT_CHAPTERS = int(os.getenv("NOVEL_AGENT_RECENT_CONTEXT_CHAPTERS", "3"))
VECTOR_CONTEXT_THRESHOLD = int(os.getenv("NOVEL_AGENT_VECTOR_CONTEXT_THRESHOLD", "20"))
ALLOW_ORIGINS = [
    origin.strip()
    for origin in os.getenv("NOVEL_AGENT_ALLOW_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]
SERVE_ALL_ORIGINS = os.getenv("NOVEL_AGENT_SERVE_ALL_ORIGINS", "").lower() in {"1", "true", "yes"}

STATE_VERSION = "1.0"
