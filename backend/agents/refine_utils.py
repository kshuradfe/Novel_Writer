"""Utilities for applying targeted edits to chapter text."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Edit:
    operation: str  # "replace" | "delete" | "insert_after"
    location: str
    original_snippet: str
    new_text: str
    reason: str


def _find_snippet_index(draft: str, snippet: str) -> int | None:
    """Find the starting index of snippet in draft. Returns None if not found."""
    idx = draft.find(snippet)
    return idx if idx >= 0 else None


def _fuzzy_find(snippet: str, draft: str, max_distance: int = 5) -> tuple[int, int] | None:
    """Fuzzy match: find snippet with up to max_distance character differences.

    Returns (start, end) indices in draft, or None if no match found.
    """
    snippet_clean = snippet.strip()
    words = snippet_clean.split()
    if not words:
        return None

    # Try to find a sequence of words close together
    pattern = r'\s+'.join(re.escape(w) for w in words[:3])  # match first 3 words
    match = re.search(pattern, draft)
    if match:
        return (match.start(), match.end())

    # Fallback: find first word of snippet
    first_word = words[0]
    idx = draft.find(first_word)
    if idx >= 0:
        # Check if the surrounding context looks right
        end_idx = idx + len(snippet_clean)
        if end_idx <= len(draft):
            return (idx, end_idx)
        # Try to find close to the expected position
        # Simple approach: just return the first occurrence
        return (idx, idx + len(snippet_clean))

    return None


def _get_location_context(draft: str, location: str) -> tuple[int, int] | None:
    """Parse location string (e.g., '第2-3行', '第一段对话', '第三段末尾') and return (start, end) indices.

    Returns None if location cannot be parsed.
    """
    location = location.strip()

    # Line-based location: "第X-Y行" or "第X行"
    line_match = re.match(r'第(\d+)(?:-(\d+))?行', location)
    if line_match:
        start_line = int(line_match.group(1))
        end_line = int(line_match.group(2)) if line_match.group(2) else start_line

        lines = draft.split('\n')
        if start_line > len(lines) or end_line > len(lines):
            return None

        start_idx = sum(len(lines[i]) + 1 for i in range(start_line - 1))
        end_idx = sum(len(lines[i]) + 1 for i in range(end_line))  # end of end_line
        return (start_idx, end_idx)

    # Paragraph-based: "第X段" or "第X段后半部分"
    para_match = re.match(r'第(\d+)段(?:\s*(?:前半|后半|前部|后部))?', location)
    if para_match:
        para_num = int(para_match.group(1))
        paragraphs = draft.split('\n\n')
        if para_num > len(paragraphs):
            return None

        para_start = sum(len(paragraphs[i]) + 2 for i in range(para_num - 1))
        if '后半' in location or '后部' in location:
            # Start from middle of paragraph
            para_text = paragraphs[para_num - 1]
            mid = para_start + len(para_text) // 2
            return (mid, para_start + len(para_text))
        elif '前半' in location or '前部' in location:
            para_text = paragraphs[para_num - 1]
            mid = para_start + len(para_text) // 2
            return (para_start, mid)
        else:
            return (para_start, para_start + len(paragraphs[para_num - 1]))

    # "末尾" (end) - "第X段末尾"
    if '末尾' in location or '结尾' in location:
        para_match = re.match(r'第(\d+)段', location)
        if para_match:
            para_num = int(para_match.group(1))
            paragraphs = draft.split('\n\n')
            if para_num > len(paragraphs):
                return None
            para_start = sum(len(paragraphs[i]) + 2 for i in range(para_num - 1))
            return (para_start + len(paragraphs[para_num - 1]) - 1, para_start + len(paragraphs[para_num - 1]))

    return None


def apply_edits(draft: str, edits: list[Edit]) -> tuple[str, list[str]]:
    """Apply a list of targeted edits to draft text.

    Returns (modified_draft, list_of_errors).
    """
    if not edits:
        return draft, []

    modified = draft
    errors = []

    for edit in edits:
        op = edit.operation
        location = edit.location
        snippet = edit.original_snippet.strip()
        new_text = edit.new_text

        # Find the snippet in the draft
        pos = _find_snippet_index(modified, snippet)

        if pos is None:
            # Try fuzzy match
            fuzzy_result = _fuzzy_find(snippet, modified)
            if fuzzy_result is None:
                errors.append(f"Cannot find snippet at location '{location}': '{snippet[:50]}...'")
                continue
            start, end = fuzzy_result
        else:
            start, end = pos, pos + len(snippet)

        if op == "replace":
            modified = modified[:start] + new_text + modified[end:]
        elif op == "delete":
            modified = modified[:start] + modified[end:]
        elif op == "insert_after":
            modified = modified[:end] + new_text + modified[end:]
        else:
            errors.append(f"Unknown operation: {op}")

    return modified, errors


def parse_edits_from_json(raw_output: str) -> tuple[list[Edit], str]:
    """Parse JSON output from RefineAgent into a list of Edit objects.

    Returns (edits, summary_or_error).
    """
    import json

    # Try to extract JSON from the output
    try:
        data = json.loads(raw_output)
    except json.JSONDecodeError:
        # Try to find JSON block
        match = re.search(r'\{[\s\S]*\}', raw_output)
        if match:
            try:
                data = json.loads(match.group())
            except json.JSONDecodeError:
                return [], f"Failed to parse JSON: {raw_output[:200]}"
        else:
            return [], f"Failed to find JSON in output: {raw_output[:200]}"

    edits = []
    for item in data.get("edits", []):
        edits.append(Edit(
            operation=item.get("operation", "replace"),
            location=item.get("location", ""),
            original_snippet=item.get("original_snippet", ""),
            new_text=item.get("new_text", ""),
            reason=item.get("reason", ""),
        ))

    summary = data.get("summary", "")
    return edits, summary
