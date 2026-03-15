from __future__ import annotations

from typing import Protocol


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
            collection.upsert(
                ids=[f"chapter-{chapter_num}"],
                documents=[text],
                metadatas=[{"chapter_num": chapter_num}],
            )

        def query_relevant_context(self, query: str, n_results: int = 3) -> list[str]:
            result = collection.query(query_texts=[query], n_results=n_results)
            return result.get("documents", [[]])[0]

    return ChromaVectorStore()
