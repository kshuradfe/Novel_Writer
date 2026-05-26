from __future__ import annotations

import unittest

from backend.memory.vector_store import (
    MAX_CHUNK_CHARS,
    chunk_chapter_text,
    format_snippet,
)


class ChunkChapterTextTests(unittest.TestCase):
    def test_returns_empty_for_blank_text(self) -> None:
        self.assertEqual(chunk_chapter_text(""), [])
        self.assertEqual(chunk_chapter_text("   \n\n  "), [])

    def test_short_paragraphs_are_aggregated_until_limit(self) -> None:
        paragraphs = ["一段开场。" * 5, "第二段，紧接着推进。" * 5, "第三段，新的视角。" * 5]
        text = "\n\n".join(paragraphs)
        chunks = chunk_chapter_text(text, max_chars=120)

        self.assertGreaterEqual(len(chunks), 2, "短段落应当按预算聚合为多个 chunk")
        for chunk in chunks:
            self.assertLessEqual(len(chunk["text"]), 120 + 20, "聚合后单 chunk 不应远超 max_chars")
            self.assertIn("paragraph_index", chunk)
            self.assertIn("is_dialogue", chunk)

        indexes = [chunk["paragraph_index"] for chunk in chunks]
        self.assertEqual(indexes, sorted(indexes), "paragraph_index 应单调递增")

    def test_long_paragraph_is_soft_split_by_sentence_punctuation(self) -> None:
        long_paragraph = "他走在巷子里。" * 200  # ~1400 字，远超默认上限
        chunks = chunk_chapter_text(long_paragraph)

        self.assertGreater(len(chunks), 1, "超长段落必须被软切")
        for chunk in chunks:
            self.assertLessEqual(
                len(chunk["text"]),
                MAX_CHUNK_CHARS + 40,
                "软切后单 chunk 应贴近 MAX_CHUNK_CHARS",
            )

    def test_dialogue_flag_detected_from_quotes(self) -> None:
        text = "他低声说：“别动。”\n\n场景安静下来，没有人说话。"
        chunks = chunk_chapter_text(text, max_chars=80)
        # 在 max_chars=80 下两段会拆成多个 chunk
        any_dialogue = any(chunk["is_dialogue"] for chunk in chunks)
        self.assertTrue(any_dialogue, "含中文双引号的段落应被标记为 is_dialogue=True")

    def test_format_snippet_attaches_chapter_label(self) -> None:
        snippet = format_snippet(7, 2, "他抬头看着远方。")
        self.assertTrue(snippet.startswith("[第7章·片段3]"))
        self.assertIn("他抬头看着远方。", snippet)


if __name__ == "__main__":
    unittest.main()
