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
MODEL_FAST = os.getenv("NOVEL_AGENT_MODEL_FAST", "claude-sonnet-4-5")

STYLE_PROMPT = """
你是一位文学功底深厚的作家，文笔风格融合余华的冷峻克制与东野圭吾的叙事节奏。
核心准则：
- 善用留白和细节暗示，绝不过度解释
- 对话简洁有力，动作描写精准到位
- 情绪必须通过场景传递，而非直接陈述人物感受
- 结构上：每章有明确的叙事弧，但结尾必须留有牵引力
""".strip()

MAX_CHAPTER_WORDS = int(os.getenv("NOVEL_AGENT_MAX_CHAPTER_WORDS", "2500"))
MIN_CHAPTER_WORDS = int(os.getenv("NOVEL_AGENT_MIN_CHAPTER_WORDS", "1500"))
MAX_CRITIC_RETRIES = int(os.getenv("NOVEL_AGENT_MAX_CRITIC_RETRIES", "2"))
RECENT_CONTEXT_CHAPTERS = int(os.getenv("NOVEL_AGENT_RECENT_CONTEXT_CHAPTERS", "3"))
VECTOR_CONTEXT_THRESHOLD = int(os.getenv("NOVEL_AGENT_VECTOR_CONTEXT_THRESHOLD", "20"))
ALLOW_ORIGINS = [
    origin.strip()
    for origin in os.getenv("NOVEL_AGENT_ALLOW_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]
SERVE_ALL_ORIGINS = os.getenv("NOVEL_AGENT_SERVE_ALL_ORIGINS", "").lower() in {"1", "true", "yes"}

STATE_VERSION = "1.0"
