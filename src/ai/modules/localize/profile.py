"""
The localization profile of a project: ``<project>/.agents/locale.json``.

It holds everything that is specific to one project, so the tool and its prompts stay generic:
which sources to scan, where the catalogs live, how a lookup is written in the code (accessor,
helper, import), extra extraction rules, glossary and notes per language.
"""

import fnmatch
import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.localize.profile.{key}", **kwargs)


PROFILE_FILE = os.path.join(".agents", "locale.json")
DEFAULT_STATE_DIR = os.path.join(".agents", "locale")
DEFAULT_SOURCE_LANG = "en-EN"
DEFAULT_KEY_STYLE = ("group.name in lowercase snake_case, grouped by role: help.*, group.*, label.*, "
                     "status.*, question.*, error.*, warn.* (e.g. help.model, error.agent_not_found)")


class ProfileError(Exception):
    pass


@dataclass
class LocaleProfile:
    project: str
    name: str = "generic"
    source_lang: str = DEFAULT_SOURCE_LANG
    languages: List[str] = field(default_factory=list)
    src: str = "."
    ext: List[str] = field(default_factory=lambda: ["py"])
    exclude: List[str] = field(default_factory=list)
    catalog_dir: str = "locales"
    namespace_overrides: Dict[str, str] = field(default_factory=dict)
    namespace_rules: List[List[str]] = field(default_factory=list)   # [regex, replacement] on the path
    key_style: str = DEFAULT_KEY_STYLE
    accessor_plain: str = 't("{key}")'
    accessor_with_args: str = 't("{key}", {args})'
    accessor_arg: str = "{name}={expr}"
    helper_detect: str = ""
    helper_import: str = ""
    helper_code: str = ""
    extract_rules: List[str] = field(default_factory=list)
    skip_patterns: List[str] = field(default_factory=list)   # regexes: texts never asked about
    skip_calls: List[str] = field(default_factory=list)      # strings inside these calls (logs, LLM messages)
    format_calls: List[Dict[str, Any]] = field(default_factory=list)   # C-like: println!("{} files", n)...
    accessor_edges: str = ""          # joins kept edge whitespace: {lead} {lookup} {trail}; default Python
    helper_after: str = ""            # regex: the helper goes after the last leading line matching it
    check_inject: str = ""            # command run in the project after a file is injected (cargo check)
    glossary: List[str] = field(default_factory=list)
    language_notes: Dict[str, str] = field(default_factory=dict)
    avoid: Dict[str, Dict[str, str]] = field(default_factory=dict)   # per language: word/regex -> use instead
    state_dir: str = DEFAULT_STATE_DIR   # state, extractions and prompt overrides (relative to the project)
    # templates (Angular HTML): their lookups need the helper and a member in the component's code
    template_ext: List[str] = field(default_factory=list)
    template_companion: str = "{stem}.ts"      # the code file next to a template ({stem}: name without ext)
    template_member: str = ""                  # added to the companion's class: protected readonly t = t;
    template_member_detect: str = ""
    template_attributes: List[str] = field(default_factory=list)   # text attributes; default html_literals'

    # ------------------------------------------------------------------ loading
    @classmethod
    def load(cls, project: str) -> "LocaleProfile":
        path = os.path.join(project, PROFILE_FILE)
        if not os.path.isfile(path):
            raise ProfileError(_t("error.no_profile", path=path))
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            raise ProfileError(_t("error.read_failure", path=path, e=e)) from e
        return cls.from_dict(project, data)

    @classmethod
    def from_dict(cls, project: str, data: Dict[str, Any]) -> "LocaleProfile":
        catalog = data.get("catalog") or {}
        accessor = data.get("accessor") or {}
        helper = data.get("helper") or {}
        templates = data.get("templates") or {}
        defaults = cls(project=project)
        return cls(
            project=os.path.abspath(project),
            name=str(data.get("profile") or defaults.name),
            source_lang=str(data.get("source_lang") or defaults.source_lang),
            languages=[str(x) for x in data.get("languages") or []],
            src=str(data.get("src") or defaults.src),
            ext=[str(x).lstrip(".").lower() for x in data.get("ext") or defaults.ext],
            exclude=[str(x) for x in data.get("exclude") or []],
            catalog_dir=str(catalog.get("dir") or defaults.catalog_dir),
            namespace_overrides={str(k): str(v) for k, v in (catalog.get("namespace_overrides") or {}).items()},
            namespace_rules=[[str(r[0]), str(r[1])] for r in catalog.get("namespace_rules") or []
                             if isinstance(r, list) and len(r) == 2],
            key_style=str(data.get("key_style") or defaults.key_style),
            accessor_plain=str(accessor.get("plain") or defaults.accessor_plain),
            accessor_with_args=str(accessor.get("with_args") or defaults.accessor_with_args),
            accessor_arg=str(accessor.get("arg") or defaults.accessor_arg),
            helper_detect=str(helper.get("detect") or ""),
            helper_import=str(helper.get("import") or ""),
            helper_code=str(helper.get("code") or ""),
            extract_rules=[str(x) for x in (data.get("rules") or {}).get("extract") or []],
            skip_patterns=[str(x) for x in (data.get("rules") or {}).get("skip_patterns") or []],
            skip_calls=[str(x) for x in (data.get("rules") or {}).get("skip_calls") or []],
            avoid={str(lang): {str(w): str(i) for w, i in (words or {}).items()}
                   for lang, words in (data.get("avoid") or {}).items() if isinstance(words, dict)},
            format_calls=[dict(x) for x in (data.get("rules") or {}).get("format_calls") or [] if isinstance(x, dict)],
            accessor_edges=str(accessor.get("edges") or ""),
            helper_after=str(helper.get("after") or ""),
            check_inject=str((data.get("checks") or {}).get("inject") or ""),
            glossary=[str(x) for x in data.get("glossary") or []],
            language_notes={str(k): str(v) for k, v in (data.get("language_notes") or {}).items()},
            state_dir=str(data.get("state_dir") or DEFAULT_STATE_DIR),
            template_ext=[str(x).lstrip(".").lower() for x in templates.get("ext") or []],
            template_companion=str(templates.get("companion") or defaults.template_companion),
            template_member=str(templates.get("member") or ""),
            template_member_detect=str(templates.get("member_detect") or templates.get("member") or ""),
            template_attributes=[str(x) for x in templates.get("attributes") or []],
        )

    # ------------------------------------------------------------------ paths
    @property
    def source_root(self) -> str:
        return os.path.normpath(os.path.join(self.project, self.src))

    def state_path(self, *parts: str) -> str:
        return os.path.join(self.project, self.state_dir, *parts)

    def wanted(self, rel: str) -> bool:
        """A source file (relative to the source root) the tool works on."""
        if os.path.splitext(rel)[1].lstrip(".").lower() not in self.ext:
            return False
        return not any(fnmatch.fnmatch(rel, pattern) for pattern in self.exclude)

    def namespace(self, rel: str) -> str:
        """'cli/memory.py' -> 'cli.memory'; 'modules/knowledge/__init__.py' -> 'modules.knowledge'.
        ``namespace_rules`` rewrite the path without its extension first, in order
        (``["^components/", ""]``, ``["-", "_"]``...), so a template and its code share one."""
        if rel in self.namespace_overrides:
            return self.namespace_overrides[rel]
        path = os.path.splitext(rel.replace("\\", "/"))[0]
        for pattern, replacement in self.namespace_rules:
            path = re.sub(pattern, replacement, path)
        parts = [p for p in path.split("/") if p]
        if len(parts) > 1 and parts[-1] == "__init__":
            parts = parts[:-1]
        return ".".join(parts)

    def catalog_path(self, namespace: str, lang: Optional[str] = None) -> str:
        return os.path.join(self.project, self.catalog_dir, lang or self.source_lang,
                            *namespace.split(".")) + ".lang"

    # ------------------------------------------------------------------ code
    def accessor(self, key: str, placeholders: Optional[Dict[str, str]] = None) -> str:
        """The lookup expression: _t("help.model") or _t("error.x", agent=agent_name)."""
        if not placeholders:
            return self.accessor_plain.replace("{key}", key)
        args = ", ".join(self.accessor_arg.replace("{name}", name).replace("{expr}", expr)
                         for name, expr in placeholders.items())
        return self.accessor_with_args.replace("{key}", key).replace("{args}", args)

    def accessor_description(self) -> str:
        return (f"- No placeholders: `{self.accessor('group.key')}`\n"
                f"- With placeholders: `{self.accessor('group.key', {'name': 'expression'})}`")

    def helper_for(self, namespace: str) -> str:
        return self.helper_code.replace("{namespace}", namespace)

    def import_for(self, rel: str) -> str:
        """The helper's import for the file ``rel``: ``{rel:src/i18n/i18n}`` becomes that path
        (from the project root) relative to the file, as an ES module path (``../../i18n/i18n``)."""
        def relative(match: "re.Match[str]") -> str:
            here = os.path.dirname(os.path.join(self.source_root, rel))
            path = os.path.relpath(os.path.join(self.project, match.group(1)), here).replace(os.sep, "/")
            return path if path.startswith(".") else "./" + path
        return re.sub(r"\{rel:([^}]+)\}", relative, self.helper_import)

    def is_template(self, rel: str) -> bool:
        return os.path.splitext(rel)[1].lstrip(".").lower() in self.template_ext

    def companion(self, rel: str) -> str:
        """The code file of a template: 'chat/x.component.html' -> 'chat/x.component.ts'."""
        folder, name = os.path.split(rel)
        stem = os.path.splitext(name)[0]
        return os.path.join(folder, self.template_companion.replace("{stem}", stem)).replace(os.sep, "/")

    def accessor_calls(self) -> List[str]:
        """The names of the lookup calls (``_t`` for ``_t("{key}")``): their strings are keys, not text."""
        names = []
        for template in (self.accessor_plain, self.accessor_with_args):
            match = re.match(r"\s*([A-Za-z_][\w.]*)\s*\(", template or "")
            if match and match.group(1) not in names:
                names.append(match.group(1))
        return names

    def has_helper(self, source: str) -> bool:
        return bool(self.helper_detect) and self.helper_detect in source
