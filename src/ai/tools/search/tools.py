"""Search tools: find files and content across the project, or inside one file."""

import os
import re
import shutil
import subprocess
from typing import Any, Dict, List, Optional, Tuple

from ai.tools.base import tool, resolve_path as _resolve_path, sanitize_output_path as _sanitize_output_path, ensure_list, get_project_root, project_relative


@tool
def smart_search(**kwargs) -> Dict[str, Any]:
    """
    Search the whole project (or one folder) for a word or regex, in file NAMES and file CONTENTS.
    Use it to find where something is defined or used. To search inside one known file use grep_file.

    Args:
        pattern (string): Word or regex, e.g. 'load_config' or 'class .*Manager'. Case-insensitive.
        path (string, optional): Folder to search, e.g. '@ROOT/src'. Default '@ROOT'.
        exclude_dirs (list, optional): Extra folder names to skip. Repeat the tag per folder. .git, node_modules, venv, dist, build are always skipped.
        page (int, optional): Results come 50 per page. Default 1.

    Returns:
        Dict[str, Any]: A dictionary containing the search results, including matched filenames,
        matched content, and pagination information. If the last content line indicates
        more results, the 'pagination' key will guide the next call.
    """
    import re
    import math
    
    try:
        full_path = _resolve_path(kwargs)
        raw_pattern = kwargs.get("pattern") or kwargs.get("search")

        if isinstance(raw_pattern, list):
            raw_pattern = raw_pattern[0] if raw_pattern else ""

        if not raw_pattern or not isinstance(raw_pattern, str):
            return {"status": "FAILED", "error": "No valid search pattern provided."}

        raw_exclude = kwargs.get("exclude_dirs", [])
        if not isinstance(raw_exclude, list):
            raw_exclude = [str(raw_exclude)]
            
        default_excludes = [".git", "node_modules", "venv", ".venv", "__pycache__", "dist", "build"]
        exclude_list = list(set(default_excludes + [str(e).strip() for e in raw_exclude if e]))

        def is_excluded(path_string: str) -> bool:
            """Checks if a given path string falls within any excluded directory."""
            normalized_path = "/" + path_string.replace(os.sep, "/").strip("/") + "/"
            for ex in exclude_list:
                clean_ex = ex.replace(os.sep, "/").strip("/")
                if f"/{clean_ex}/" in normalized_path:
                    return True
            return False

        try:
            page = int(kwargs.get("page", 1))
            page = max(1, page)
        except (ValueError, TypeError):
            page = 1
            
        PAGE_SIZE = 50
        start_idx = (page - 1) * PAGE_SIZE
        end_idx = start_idx + PAGE_SIZE

        pattern_str = raw_pattern
        if "*" in pattern_str and not any(c in pattern_str for c in "(|)"):
            pattern_str = pattern_str.replace("*", ".*")

        all_matched_filenames = []
        regex_compiled = None
        try:
            regex_compiled = re.compile(pattern_str, re.IGNORECASE)
        except re.error:
            pass

        literal_pattern = raw_pattern.lower().replace(".*", "").replace("*", "")

        for root, dirs, files in os.walk(full_path):
            dirs[:] = [d for d in dirs if not is_excluded(os.path.join(root, d))]
            for name in dirs + files:
                full_item_path = os.path.join(root, name)
                if not is_excluded(full_item_path):
                    match_found = False
                    if regex_compiled and regex_compiled.search(name):
                        match_found = True
                    elif literal_pattern in name.lower():
                        match_found = True
                    if match_found:
                        all_matched_filenames.append(_sanitize_output_path(full_item_path))

        entries = None
        if shutil.which("grep"):
            # --null: a NUL ends each file name, so a path may hold ':' (a Windows drive) or '-'.
            grep_cmd = ["grep", "-E", "-n", "-i", "-r", "-H", "-C", "1", "-I", "--null"]
            for ex in exclude_list:
                if "/" not in ex and "\\" not in ex:
                    grep_cmd.append(f"--exclude-dir={ex}")
            grep_cmd.extend([raw_pattern, full_path])
            # The files are read as UTF-8, whatever the locale (cp1252 on Windows).
            grep_res = subprocess.run(grep_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if grep_res.returncode <= 1:
                entries = _parse_grep_output(grep_res.stdout)
        if entries is None:
            # No grep (e.g. Windows) or it failed (an -E syntax error, an unknown option): in Python
            entries = _python_grep_entries(raw_pattern, full_path, is_excluded)

        # Only the path is rewritten ('@ROOT/...', '/'): the text is the file's, backslashes included.
        # The searched folder is under the root's real path (resolve_path): compare with that one.
        real_root = os.path.realpath(get_project_root())
        all_raw_lines = _format_grep_entries(_without_excluded(entries, is_excluded),
                                             lambda path: _display_path(path, real_root))

        total_file_matches = len(all_matched_filenames)
        total_content_matches = len(all_raw_lines)
        total_pages = max(1, math.ceil(max(total_file_matches, total_content_matches) / PAGE_SIZE))

        paginated_filenames = all_matched_filenames[start_idx:end_idx]
        paginated_content = all_raw_lines[start_idx:end_idx]

        if page < total_pages:
            paginated_content.append(f"... [End of Page {page}. Call tool again with page={page + 1} to see more] ...")

        return {
            "status": "SUCCESS",
            "pagination": {
                "current_page": page,
                "total_pages": total_pages,
                "total_filename_matches": total_file_matches,
                "total_content_matches": total_content_matches,
            },
            "matched_filenames": paginated_filenames,
            "matched_content": paginated_content
        }
    except Exception as e:
        return {"status": "FAILED", "error": str(e)}


# A grep result line is (path, line number, is a match, text); None stands for the '--' between groups.
GrepEntry = Optional[Tuple[str, int, bool, str]]

_GREP_LINE_NUMBER = re.compile(r"(\d+)([:-])")


def _parse_grep_output(stdout: str) -> List[GrepEntry]:
    """
    Parses the raw output from the external 'grep' command.

    The expected format is: "path\0N:text" for a match, "path\0N-text" for a context line,
    or "--" between groups. The NUL character (\0) is used to separate the path from the rest.

    Args:
        stdout: The raw string output from the grep command.

    Returns:
        List[GrepEntry]: A list of tuples representing the parsed grep entries.
    """
    entries: List[GrepEntry] = []
    for line in stdout.split("\n"):
        path, nul, rest = line.partition("\0")
        if not nul:
            if line == "--":
                entries.append(None)
            continue
        number = _GREP_LINE_NUMBER.match(rest)
        if number:
            entries.append((path, int(number.group(1)), number.group(2) == ":", rest[number.end():]))
    return entries


def _without_excluded(entries: List[GrepEntry], is_excluded) -> List[GrepEntry]:
    """
    Filters a list of grep entries to remove lines originating from excluded files and
    cleans up consecutive '--' markers.

    Args:
        entries: The list of raw grep entries.
        is_excluded: A callable function that determines if a path should be excluded.

    Returns:
        List[GrepEntry]: The filtered and cleaned list of entries.
    """
    kept: List[GrepEntry] = []
    for entry in entries:
        if entry is None:
            if kept and kept[-1] is not None:
                kept.append(None)
        elif not is_excluded(entry[0]):
            kept.append(entry)
    if kept and kept[-1] is None:
        kept.pop()
    return kept


def _format_grep_entries(entries: List[GrepEntry], show_path=lambda path: path) -> List[str]:
    """
    Converts internal GrepEntry tuples into the final display string format.

    Matches are formatted as: 'path:N:text'.
    Context lines are formatted as: 'path-N-text'.
    Group separators are formatted as: '--'.

    Args:
        entries: The list of GrepEntry tuples.
        show_path: A function to transform the raw path into the agent-friendly format.

    Returns:
        List[str]: A list of formatted strings ready for output.
    """
    lines = []
    for entry in entries:
        if entry is None:
            lines.append("--")
            continue
        path, number, is_match, text = entry
        sep = ":" if is_match else "-"
        lines.append(f"{show_path(path)}{sep}{number}{sep}{text}")
    return lines


def _display_path(path: str, root: str) -> str:
    """
    Converts an absolute file path into a project-relative path format suitable for the agent.

    Args:
        path: The absolute path of the file.
        root: The absolute path of the project root.

    Returns:
        str: The path formatted as '@ROOT/...' or '/' if it is the root itself.
    """
    relative = project_relative(path, root)
    if relative is None:
        return os.path.normpath(path).replace(os.sep, "/")
    return "@ROOT" if relative == "." else f"@ROOT/{relative}"


def _python_grep(pattern: str, root: str, is_excluded, context: int = 1) -> list:
    """
    Wrapper function to execute the Python-based file search logic, mimicking grep's output structure.

    Args:
        pattern: The search pattern.
        root: The starting directory for the search.
        is_excluded: The exclusion checker function.
        context: The number of surrounding lines to show.

    Returns:
        list: A list of formatted strings representing the search results.
    """
    return _format_grep_entries(_python_grep_entries(pattern, root, is_excluded, context))


def _python_grep_entries(pattern: str, root: str, is_excluded, context: int = 1) -> List[GrepEntry]:
    """
    Performs a recursive search for content matching the pattern using Python's re module.

    It simulates grep's behavior by collecting all matching lines and their context,
    handling file iteration, binary file skipping, and grouping markers.

    Args:
        pattern: The regex or plain text pattern to search for.
        root: The starting directory for the search.
        is_excluded: The exclusion checker function.
        context: The number of surrounding lines to show.

    Returns:
        List[GrepEntry]: A list of tuples representing the found entries.
    """
    try:
        regex = re.compile(pattern, re.IGNORECASE)
    except re.error:
        regex = re.compile(re.escape(pattern), re.IGNORECASE)

    if os.path.isfile(root):
        paths = [root]
    else:
        paths = []
        for directory, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if not is_excluded(os.path.join(directory, d)))
            paths += [os.path.join(directory, f) for f in sorted(files)]

    out: List[GrepEntry] = []
    for path in paths:
        if is_excluded(path):
            continue
        try:
            with open(path, "rb") as f:
                if b"\0" in f.read(8192):
                    continue
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
        except OSError:
            continue
        hits = [i for i, line in enumerate(lines) if regex.search(line)]
        if not hits:
            continue
        shown, last = set(hits), -2
        for i in hits:
            for j in range(max(0, i - context), min(len(lines), i + context + 1)):
                shown.add(j)
        for j in sorted(shown):
            if out and j > last + 1:  # new group (or new file)
                out.append(None)
            out.append((path, j + 1, j in hits, lines[j]))
            last = j
    return out


@tool
def grep_file(**kwargs) -> Dict[str, Any]:
    """
    Find lines in ONE file that match a regex or plain text, with line numbers and nearby lines.
    Use it to locate code in a big file instead of reading the whole file. To search many files,
    use smart_search. Before patch_file, copy the exact matched lines into its 'search' value.

    Args:
        path (string): The file to search, e.g. '@ROOT/src/app.py'.
        pattern (string): Regex or plain text, e.g. 'def load_' or 'TODO'.
        context (int, optional): Lines shown before and after each match. Default 2.
        ignore_case (bool, optional): 'true' or 'false'. Default 'true'.
        max_matches (int, optional): Stop after this many matches. Default 50.

    Returns:
        Dict[str, Any]: A dictionary containing the search results, including the path,
        total matches found, and the formatted output string. Returns 'No matches.' if nothing is found.
    """
    pattern = kwargs.get("pattern") or kwargs.get("search")
    if isinstance(pattern, list):
        pattern = pattern[0] if pattern else ""
    if not pattern:
        return {"status": "FAILED", "error": "No pattern provided."}
    try:
        full_path = _resolve_path(kwargs)
        if not os.path.isfile(full_path):
            return {"status": "FAILED", "error": f"No such file: '{kwargs.get('path')}'"}

        def as_int(name, default, low, high):
            """Safely converts a keyword argument to an integer within specified bounds."""
            try:
                return max(low, min(high, int(kwargs.get(name, default))))
            except (TypeError, ValueError):
                return default

        context = as_int("context", 2, 0, 20)
        max_matches = as_int("max_matches", 50, 1, 500)
        ignore_case = str(kwargs.get("ignore_case", "true")).strip().lower() not in ("false", "0", "no")
        flags = re.IGNORECASE if ignore_case else 0
        try:
            regex = re.compile(pattern, flags)
        except re.error:
            regex = re.compile(re.escape(pattern), flags)

        with open(full_path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()

        hits = [i for i, line in enumerate(lines) if regex.search(line)]
        shown = hits[:max_matches]
        shown_set = set(shown)
        out: List[str] = []
        last_printed = -2
        for i in shown:
            start, end = max(0, i - context), min(len(lines), i + context + 1)
            if out and start > last_printed + 1:
                out.append("--")
            for j in range(max(start, last_printed + 1), end):
                out.append(f"{j + 1}{':' if j in shown_set else '-'}{lines[j]}")
            last_printed = end - 1
        if len(hits) > max_matches:
            out.append(f"... {len(hits) - max_matches} more matches (raise max_matches to see them)")

        return {
            "status": "SUCCESS",
            "path": _sanitize_output_path(full_path),
            "total_matches": len(hits),
            "output": "\n".join(out) if out else "No matches.",
        }
    except Exception as e:
        return {"status": "FAILED", "error": str(e)}