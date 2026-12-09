"""ai knowledge list / list all: how one project's knowledge and the per-project table look."""
import os
import re

from ai.cli import knowledge_view as view
from ai.cli import parse_args

ANSI = re.compile(r"\x1b\[[0-9;]*m")
OUT = os.path.normpath("/out/ai-1")  # the builder keeps it absolute, with the OS's separators


def plain(text):
    return ANSI.sub("", text)


def status(ok=(86, 85, 85), total=188, missing=(97, 98, 98)):
    out = {"source_root": "/p/ai/src", "extensions": ["all"], "output": OUT, "source_files": total}
    for kind, n, m in zip(view.KIND_ORDER, ok, missing):
        out[kind] = {"ok": n, "missing": m, "outdated": 5, "error": 0}
    return out


def test_project_card_coverage_and_sources():
    text = plain(view.render_project({
        "project": "/p/ai", "status": status(), "export": None,
        "sources": [{"id": "ai-docs", "kind": "docs", "path": os.path.join(OUT, "docs"), "exists": True},
                    {"id": "old", "kind": "auto", "path": "/gone", "exists": False}]}, width=100))
    assert "source   src · all text files · 188 files" in text
    assert "docs       " in text and " 45%  86/188  97 missing · 5 outdated" in text
    assert "ai knowledge build fills the gaps" in text
    assert "ai-docs  docs      output/docs" in text
    assert "/gone  missing" in text


def test_project_without_knowledge_says_how_to_get_it():
    text = plain(view.render_project({"project": "/p/x", "status": None, "sources": []}, width=100))
    assert "ai knowledge build" in text and "ai knowledge sync HOST" in text


def test_projects_table_one_line_each():
    rows = [{"project": "/p/ai", "exists": True, "status": status(), "sources": 3, "updated_at": 1000},
            {"project": "/p/full", "exists": True, "status": status(ok=(10, 10, 10), total=10, missing=(0, 0, 0)),
             "sources": 3, "updated_at": 1000 - 7200},
            {"project": "/p/gone", "exists": False, "status": None, "sources": 1, "updated_at": None},
            {"project": "/p/fed", "exists": True, "status": None, "sources": 2, "updated_at": 1000}]
    text = plain(view.render_projects(rows, width=140, now=1000 + 300))
    lines = text.splitlines()
    assert "4 projects" in lines[0]
    assert lines[1].split() == ["PROJECT", "PATH", "FILES", "DOCS", "KNOWLEDGE", "SYMBOLS", "UPDATED"]
    assert "ai" in lines[2] and "188" in lines[2] and "45%" in lines[2] and "5m ago" in lines[2]
    assert "100%" in lines[3] and "2h ago" in lines[3]
    assert "folder missing" in lines[4]
    assert "2 sources" in lines[5]


def test_narrow_terminal_drops_the_path_column():
    rows = [{"project": "/very/long/path/to/project", "exists": True, "status": status(), "sources": 3,
             "updated_at": None}]
    assert "PATH" not in plain(view.render_projects(rows, width=70))


def test_empty_list():
    assert "ai knowledge build" in plain(view.render_projects([]))


def test_list_all_parses():
    assert parse_args(["knowledge", "list", "all"])[1].knowledge_list_scope == "all"
    args = parse_args(["knowledge", "list"])[1]
    assert args.knowledge_list and args.knowledge_list_scope is None
