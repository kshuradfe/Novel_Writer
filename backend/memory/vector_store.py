from __future__ import annotations

import re
from typing import Iterable, Protocol


# 单个 chunk 的最大长度（字符数）。注入 prompt 时的"snippet ≤ 400 字"约束的源头。
MAX_CHUNK_CHARS: int = 400
# 触发软切的阈值：单段超过该字符数则按句号/分号/感叹号/问号/换行做软切。
SOFT_SPLIT_HINT: int = MAX_CHUNK_CHARS
# 用于在切分超长段落时识别句末的标点（中英文）。
_SENTENCE_END = re.compile(r"(?<=[。！？!?；;])")


def _looks_like_dialogue(paragraph: str) -> bool:
    """启发式判断段落是否含对话：中英文双引号、单引号或冒号引号。"""

    return any(token in paragraph for token in ("“", "”", "「", "」", "\"", "'", "：“", ": \""))


def _soft_split_long_paragraph(paragraph: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    """把超长段落按句末标点软切成多个片段，单片尽量贴近 max_chars 但不超过它太多。"""

    paragraph = paragraph.strip()
    if len(paragraph) <= max_chars:
        return [paragraph] if paragraph else []

    sentences = [seg for seg in _SENTENCE_END.split(paragraph) if seg.strip()]
    if not sentences:
        # 极端情况下没有句末标点，退化成定长硬切。
        return [paragraph[i : i + max_chars] for i in range(0, len(paragraph), max_chars)]

    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for sentence in sentences:
        sentence_len = len(sentence)
        if current_len + sentence_len > max_chars and current:
            chunks.append("".join(current).strip())
            current = [sentence]
            current_len = sentence_len
        else:
            current.append(sentence)
            current_len += sentence_len
    if current:
        chunks.append("".join(current).strip())
    return [chunk for chunk in chunks if chunk]


def chunk_chapter_text(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[dict[str, object]]:
    """把整章正文切分为段落级 chunk，返回带元数据的列表。

    切分策略：
    1. 按 ``\\n\\n`` 切成段落
    2. 连续聚合相邻短段落，直到累加长度逼近 ``max_chars``
    3. 单段超过 ``max_chars`` 时，按句末标点做软切
    每条记录包含 ``text``、``paragraph_index``、``is_dialogue``。
    """

    if not text or not text.strip():
        return []

    paragraphs = [seg.strip() for seg in re.split(r"\n{2,}", text) if seg.strip()]
    chunks: list[dict[str, object]] = []
    paragraph_index = 0
    buffer: list[str] = []
    buffer_len = 0
    buffer_dialogue = False

    def flush() -> None:
        nonlocal buffer, buffer_len, buffer_dialogue, paragraph_index
        if not buffer:
            return
        merged = "\n\n".join(buffer).strip()
        if merged:
            chunks.append(
                {
                    "text": merged,
                    "paragraph_index": paragraph_index,
                    "is_dialogue": buffer_dialogue,
                }
            )
            paragraph_index += 1
        buffer = []
        buffer_len = 0
        buffer_dialogue = False

    for paragraph in paragraphs:
        if len(paragraph) > max_chars:
            flush()
            for piece in _soft_split_long_paragraph(paragraph, max_chars=max_chars):
                chunks.append(
                    {
                        "text": piece,
                        "paragraph_index": paragraph_index,
                        "is_dialogue": _looks_like_dialogue(piece),
                    }
                )
                paragraph_index += 1
            continue

        if buffer_len + len(paragraph) + 2 > max_chars and buffer:
            flush()
        buffer.append(paragraph)
        buffer_len += len(paragraph) + 2
        buffer_dialogue = buffer_dialogue or _looks_like_dialogue(paragraph)

    flush()
    return chunks


def format_snippet(chapter_num: int, paragraph_index: int, text: str) -> str:
    """统一在 snippet 前加章节·段落标签，方便注入 prompt 时溯源。"""

    return f"[第{chapter_num}章·片段{paragraph_index + 1}] {text}"


class VectorStore(Protocol):
    def add_chapter(self, chapter_num: int, text: str) -> None:
        ...

    def query_relevant_context(self, query: str, n_results: int = 3) -> list[str]:
        ...


class NoopVectorStore:
    def add_chapter(self, chapter_num: int, text: str) -> None:
        _ = chapter_num, text

    def query_relevant_context(self, query: str, n_results: int = 3) -> list[str]:
        _ = query, n_results
        return []


def _truncate_to_limit(snippet: str, limit: int = MAX_CHUNK_CHARS) -> str:
    """安全截断到 ``limit`` 字符，超长尾部追加省略号。"""

    if len(snippet) <= limit:
        return snippet
    return snippet[: max(0, limit - 1)].rstrip() + "…"


def build_vector_store(enabled: bool = False) -> VectorStore:
    if not enabled:
        return NoopVectorStore()

    try:
        import chromadb  # type: ignore
    except ImportError:
        return NoopVectorStore()

    client = chromadb.Client()
    collection = client.get_or_create_collection("novel_agent")

    class ChromaVectorStore:
        def add_chapter(self, chapter_num: int, text: str) -> None:
            chunks = chunk_chapter_text(text)
            if not chunks:
                return
            ids: list[str] = []
            documents: list[str] = []
            metadatas: list[dict[str, object]] = []
            for chunk in chunks:
                paragraph_index = int(chunk["paragraph_index"])  # type: ignore[arg-type]
                ids.append(f"chapter-{chapter_num}-p{paragraph_index}")
                documents.append(str(chunk["text"]))
                metadatas.append(
                    {
                        "chapter_num": chapter_num,
                        "paragraph_index": paragraph_index,
                        "is_dialogue": bool(chunk["is_dialogue"]),
                    }
                )
            # 先清掉该章旧的 chunk 再写入，避免重写章节后留下幽灵切片。
            try:
                collection.delete(where={"chapter_num": chapter_num})
            except Exception:  # noqa: BLE001 - 不同 chroma 版本 where 兼容性可能不同
                pass
            collection.upsert(ids=ids, documents=documents, metadatas=metadatas)

        def query_relevant_context(self, query: str, n_results: int = 3) -> list[str]:
            result = collection.query(query_texts=[query], n_results=n_results)
            documents = result.get("documents", [[]])[0]
            metadatas = result.get("metadatas", [[]])[0]
            snippets: list[str] = []
            for doc, meta in zip(documents, metadatas):
                if not doc:
                    continue
                meta = meta or {}
                chapter_num = int(meta.get("chapter_num", 0) or 0)
                paragraph_index = int(meta.get("paragraph_index", 0) or 0)
                snippet = _truncate_to_limit(str(doc).strip())
                if chapter_num > 0:
                    snippets.append(format_snippet(chapter_num, paragraph_index, snippet))
                else:
                    snippets.append(snippet)
            return snippets

    return ChromaVectorStore()


__all__: Iterable[str] = (
    "MAX_CHUNK_CHARS",
    "VectorStore",
    "NoopVectorStore",
    "build_vector_store",
    "chunk_chapter_text",
    "format_snippet",
)
