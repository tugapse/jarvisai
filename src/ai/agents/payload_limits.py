"""Size limits for what goes into an agent payload.

A single tool result (a big file, a long command output) can fill most of a small model's context
and degrade its output format. Results above the limit are cut in the payload only (memory keeps
the full result for the Sentinel / long-term memory), with a note on how to get the rest.
"""

import json
from typing import Any, Dict

DEFAULT_TOOL_RESULT_MAX_CHARS = 100000
# Tool results above this size are distilled into a fact sheet by the Sentinel when the context fills
# up (and by /compact); smaller ones stay as they are.
HEAVY_RESULT_CHARS = 8000
# Tool results of earlier steps (all but the most recent ones) are cut to this size in the payload.
HISTORY_RESULT_MAX_CHARS = 20000


def _truncate_text(text: str, budget: int, first_line: int = 1, file_total: int = 0) -> str:
    """
    Truncates a given text string based on a character budget, while preserving context
    about where the truncation occurred and how to retrieve the rest.

    Args:
        text: The full text content to potentially truncate.
        budget: The maximum character budget for the output.
        first_line: The starting line number for the current chunk. Defaults to 1.
        file_total: The total number of lines in the original file. Defaults to 0.

    Returns:
        The truncated text string, appended with a note indicating the range and next steps.
    """
    lines = text.split("\n")
    kept, size = [], 0
    for line in lines:
        if kept and size + len(line) + 1 > budget:
            break
        kept.append(line[:budget] if not kept else line)
        size += len(line) + 1
    last = first_line + len(kept) - 1
    chunk_end = first_line + len(lines) - 1
    total = max(file_total or 0, chunk_end)
    # Name the next part exactly (same size as this one): small models otherwise re-read from the
    # start or ask for an open-ended range that gets cut at the same place again.
    next_end = min(chunk_end, last + len(kept))
    if chunk_end - next_end <= len(kept) // 4:
        next_end = chunk_end  # a few lines left over: take them in the same read
    note = (f"\n... [truncated: showing lines {first_line}-{last} of {total}. Next part: read_file "
            f"start_line={last + 1} end_line={next_end}. Do not read from line 1 again. To find "
            f"something specific, grep_file is faster than reading the file.]")
    return "\n".join(kept) + note


def cap_tool_result(result: Any, max_chars: int = DEFAULT_TOOL_RESULT_MAX_CHARS) -> Any:
    """
    Caps a tool result to fit within a specified character limit for agent payload transmission.

    If the result is small enough, it is returned unmodified. If it exceeds the limit,
    it is either truncated into a preview/note or, if it contains file data, the file
    contents are truncated with instructions on how to retrieve the rest.

    Args:
        result: The original tool result object.
        max_chars: The maximum character limit for the resulting payload. Defaults to DEFAULT_TOOL_RESULT_MAX_CHARS.

    Returns:
        The capped result object, which may include 'truncated': True and a 'note' field.
    """
    if not max_chars or max_chars <= 0:
        return result
    try:
        # Characters as the model reads them: an accented letter is one, not a 6-character \u escape.
        text = json.dumps(result, default=str, ensure_ascii=False)
    except Exception:
        text = str(result)
    if len(text) <= max_chars:
        return result

    if isinstance(result, dict) and isinstance(result.get("files"), dict) and result["files"]:
        files = result["files"]
        starts = result.get("line_ranges") or {}
        budget = max(500, max_chars // len(files))
        capped = {}
        for path, content in files.items():
            if isinstance(content, str) and len(content) > budget:
                span = starts.get(path) if isinstance(starts.get(path), (list, tuple)) else [1]
                first = int(span[0] or 1) if span else 1
                file_total = int(span[2] or 0) if len(span) > 2 else 0
                capped[path] = _truncate_text(content, budget, first, file_total)
            else:
                capped[path] = content
        return {**result, "files": capped, "truncated": True}

    out: Dict[str, Any] = {}
    if isinstance(result, dict):
        out = {k: result[k] for k in ("status", "error", "path") if k in result}
    out.update({
        "truncated": True,
        "preview": text[:max_chars],
        "note": (f"Result truncated ({len(text)} characters). Ask for a smaller part: grep_file, "
                 "read_file with start_line/end_line, a narrower search or the next page."),
    })
    return out