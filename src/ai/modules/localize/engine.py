"""
LocalizeEngine: the three steps of ``ai localize``, one model call per file (extract, inject) or
per batch of keys (translate), with a state file so a run can stop and resume.

- extract: source file -> strings in the source language, copied verbatim and checked against
  the file; new keys are appended to the file's catalog (never overwriting a key), and the
  extraction (with each string's ``source``) is kept for inject.
- inject: replaces the extracted strings by lookups; only on files unchanged since extract.
- translate: source catalogs -> each target language, missing keys only, in batches.

State: ``<project>/.agents/locale/state.json``; extractions: ``.agents/locale/extract/<rel>.json``.
Files that already have the lookup helper (localized by hand) are adopted: left as they are.
"""

import difflib
import hashlib
import json
import os
import re
import threading
import time
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from ai.modules.localize import extract as ex
from ai.modules.localize import inject as inj
from ai.modules.localize import prompts
from ai.modules.localize import translate as tr
from ai.modules.localize.clike_literals import JS_LIKE
from ai.modules.localize.profile import LocaleProfile
from ai.services.lang_format import format_lang, parse_lang
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """Retrieves a localized string from the LocaleService."""
    return LocaleService.get_instance().get(f"modules.localize.engine.{key}", **kwargs)


LLMCall = Callable[[List[Dict[str, str]], str], str]
STEPS = ("extract", "inject", "translate")
MODES = ("missing", "changed", "all")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
TRANSLATE_BATCH_KEYS = 40
TRANSLATE_SPLIT_MIN_KEYS = 4      # a batch the model fails whole is split in halves down to this size
DONE = ("ok", "adopted", "empty")


def _sha_text(text: str) -> str:
    """Calculates the SHA256 hash of the given text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


_LOOSE_KEY_RE = re.compile(r"^\s*@?\[?([A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+)\]?\s*$")


class AnswerError(Exception):
    """Custom exception raised when the model's output does not conform to the expected language format."""
    pass


def parse_answer(text: str, loose: bool = False) -> Dict[str, str]:
    """
    Parses the model's language answer string into a dictionary of key -> value pairs.

    If ``loose`` is False, it uses the standard language parser. If the text lacks a clear
    key structure, it attempts to parse it using a loose regex matching keys prefixed with @[...].

    :param text: The raw string output from the LLM.
    :param loose: If True, attempts to parse keys even if they don't strictly follow the
                   standard format (useful for non-key values).
    :raises AnswerError: If the text is present but cannot be parsed into any valid entries.
    :return: A dictionary mapping keys to their translated values.
    """
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    entries = {} if loose else parse_lang(text)
    if not entries and text.strip():
        loose = "\n".join(f"@[{m.group(1)}]" if (m := _LOOSE_KEY_RE.match(line)) else line
                          for line in text.splitlines())
        entries = parse_lang(loose)
        if not entries:
            raise AnswerError(_t("error.answer_not_in_lang_format"))
    return entries


def _comment(text: str) -> str:
    """Converts a string into a block of single-line comments."""
    return "\n".join("// " + line for line in str(text).split("\n"))


class LocalizeEngine:
    """
    Manages the entire localization workflow: extraction, injection, and translation.

    This engine maintains state across runs using state files to allow operations to be
    stopped and resumed. It coordinates file scanning, model interaction, and catalog
    management based on a provided LocaleProfile.
    """
    def __init__(self, profile: LocaleProfile, llm_call: Optional[LLMCall] = None,
                 on_progress: Optional[Callable[[Dict[str, Any]], None]] = None,
                 cancel_event: Optional[threading.Event] = None, max_retries: int = 1):
        """
        Initializes the LocalizeEngine.

        :param profile: The LocaleProfile containing project configuration (paths, languages, etc.).
        :param llm_call: A callable function representing the interface to the LLM service.
        :param on_progress: A callback function invoked during the process to report progress.
        :param cancel_event: A threading.Event used to signal cancellation during long operations.
        :param max_retries: The maximum number of times to retry a failed LLM call.
        """
        self.profile = profile
        self.llm_call = llm_call
        self.on_progress = on_progress or (lambda event: None)
        self.cancel_event = cancel_event or threading.Event()
        self.max_retries = max_retries
        self._state: Optional[Dict[str, Any]] = None

    # ------------------------------------------------------------------ state
    @property
    def state(self) -> Dict[str, Any]:
        """
        Accesses or loads the global state dictionary from the state file.

        Initializes default structures for 'extract', 'inject', and 'ignored' if the state file
        is missing or incomplete.

        :return: The current state dictionary.
        """
        if self._state is None:
            try:
                with open(self.profile.state_path("state.json"), "r", encoding="utf-8") as f:
                    self._state = json.load(f)
            except (OSError, ValueError):
                self._state = {}
            for step in STEPS:
                self._state.setdefault(step, {})
            self._state.setdefault("ignored", {})
        return self._state

    def save_state(self) -> None:
        """
        Persists the current state dictionary to the state file, using a temporary file
        for atomic writing.
        """
        path = self.profile.state_path("state.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=1, ensure_ascii=False, sort_keys=True)
        os.replace(tmp, path)

    def _extraction_path(self, rel: str) -> str:
        """Generates the full path for a specific file's extraction JSON."""
        return self.profile.state_path("extract", rel + ".json")

    def load_extraction(self, rel: str) -> Optional[Dict[str, Any]]:
        """
        Loads the extraction data for a given relative file path.

        :param rel: The relative path of the file.
        :return: The extraction dictionary, or None if the file does not exist.
        """
        try:
            with open(self._extraction_path(rel), "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    # ------------------------------------------------------------------ files
    def scan(self) -> List[str]:
        """
        Scans the source directory to find all relevant files that need processing.

        It excludes files in specified directories (like .git, node_modules), helper dependencies,
        and standalone scripts.

        :return: A sorted list of relative paths of files to process.
        """
        root = self.profile.source_root
        blocked = inj.helper_dependencies(self.profile)
        out = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
            for name in filenames:
                rel = os.path.relpath(os.path.join(dirpath, name), root).replace(os.sep, "/")
                if self.profile.wanted(rel) and rel not in blocked:
                    if name.endswith(".py") and inj.standalone_script(self.profile, _read_or_empty(os.path.join(dirpath, name))):
                        continue
                    out.append(rel)
        return sorted(out)

    def read(self, rel: str) -> str:
        """
        Reads the entire content of a file given its relative path.

        :param rel: The relative path of the file.
        :return: The file content as a string.
        :raises OSError: If the file cannot be read.
        """
        with open(os.path.join(self.profile.source_root, rel), "r", encoding="utf-8") as f:
            return f.read()

    def write(self, rel: str, code: str) -> None:
        """
        Writes content to a file given its relative path.

        :param rel: The relative path of the file.
        :param code: The content to write.
        """
        with open(os.path.join(self.profile.source_root, rel), "w", encoding="utf-8") as f:
            f.write(code)

    def status(self, step: str, rel: str) -> str:
        """
        Determines the current status of a file for a specific localization step.

        :param step: The step to check ('extract', 'inject').
        :param rel: The relative path of the file.
        :return: A string indicating the status ('missing', 'outdated', 'ok', 'not needed', 'error').
        """
        entry = self.state[step].get(rel)
        if step == "inject":
            extracted = self.status("extract", rel)
            if extracted in ("empty", "adopted"):
                return "not needed"        # no strings, or localized by hand (a state value, not translated)
        if not entry:
            return "missing"
        if entry.get("status") == "error":
            return "error"
        try:
            current = _sha_text(self.read(rel))
        except OSError:
            return "missing"
        return entry["status"] if entry.get("sha") == current else "outdated"

    def plan(self, step: str, mode: str = "changed", files: Optional[Iterable[str]] = None,
             force: bool = False) -> List[str]:
        """
        Generates a list of files that need to be processed for the given step based on the mode.

        :param step: The localization step ('extract' or 'inject').
        :param mode: The selection mode ('missing', 'changed', 'all').
        :param files: An optional list of specific files to target.
        :param force: If True, forces processing regardless of status.
        :return: A list of relative paths of files to process.
        :raises ValueError: If an unknown mode is provided.
        """
        if files:
            import fnmatch
            patterns = [f.replace("\\", "/") for f in files]
            selected = [rel for rel in self.scan() if any(rel == p or fnmatch.fnmatch(rel, p) for p in patterns)]
            if step == "inject":
                selected = [rel for rel in selected if self.status("extract", rel) == "ok"]
            return selected
        mode = (mode or "changed").lower()
        if mode not in MODES:
            raise ValueError(_t("error.unknown_mode", mode=mode, MODES=', '.join(MODES)))
        todo = ("missing", "error") if mode == "missing" else ("missing", "error", "outdated")
        out = []
        for rel in self.scan():
            st = self.status(step, rel)
            if force or mode == "all" or st in todo:
                if step == "inject" and self.status("extract", rel) != "ok":
                    continue
                out.append(rel)
        return out

    # ------------------------------------------------------------------ llm
    def _ask(self, messages: List[Dict[str, str]], system: str, loose: bool = False) -> Dict[str, str]:
        """
        Sends a set of messages to the configured LLM and parses the response.

        :param messages: The list of message dictionaries to send to the model.
        :param system: The system prompt to guide the model's behavior.
        :param loose: Whether to use loose parsing for the model's output.
        :raises RuntimeError: If no LLM call function is provided.
        :return: A dictionary of key-value pairs parsed from the model's text response.
        """
        if self.llm_call is None:
            raise RuntimeError(_t("error.no_model_available"))
        text = self.llm_call(messages, system)
        if os.environ.get("JARVIS_LOCALIZE_DEBUG"):
            path = os.path.join(_debug_dir(), f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 10**6}.txt")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(messages[-1]["content"][:300] + "\n\n===== OUTPUT =====\n" + text)
        return parse_answer(text, loose)

    @staticmethod
    def _messages(system: str, *user: str) -> List[Dict[str, str]]:
        """
        Constructs the standard list of messages for an LLM call, starting with the system prompt.

        :param system: The system instruction.
        :param user: Variable number of user prompts.
        :return: A list of message dictionaries.
        """
        from ai.chat.chat import ChatRoles
        from ai.core.llms.base_llm import BaseModel
        return [BaseModel.create_message(ChatRoles.SYSTEM, system)] + \
               [BaseModel.create_message(ChatRoles.USER, text) for text in user]

    @staticmethod
    def _followup(messages: List[Dict[str, str]], text: str) -> List[Dict[str, str]]:
        """
        Appends a follow-up instruction to an existing message history.

        :param messages: The current message history.
        :param text: The follow-up instruction text.
        :return: The updated message history.
        """
        from ai.chat.chat import ChatRoles
        from ai.core.llms.base_llm import BaseModel
        return messages + [BaseModel.create_message(ChatRoles.USER, text)]

    # ------------------------------------------------------------------ extract
    def reset_file(self, rel: str) -> int:
        """
        Resets the extraction state for a file.

        This removes all keys extracted from the file's catalogs (in all languages) that were
        added by the last extraction, allowing the file to be extracted from scratch. Keys
        written by hand are preserved.

        :param rel: The relative path of the file.
        :return: The count of keys removed from the catalogs.
        """
        previous = self.load_extraction(rel)
        if not previous:
            return 0
        keys = {s["key"] for s in previous.get("strings", [])} - self._keys_elsewhere(rel, previous["namespace"])
        removed = self._remove_keys(previous["namespace"], keys)
        os.remove(self._extraction_path(rel))
        _remove_empty_dirs(os.path.dirname(self._extraction_path(rel)), self.profile.state_path("extract"))
        self.state["extract"].pop(rel, None)
        self.save_state()
        return removed

    def ignore(self, rel: str, keys: Iterable[str]) -> Dict[str, Any]:
        """
        Marks specific extracted strings as ignored for a file.

        This removes the specified keys from the catalogs (all languages) and the extraction
        record, preventing them from being proposed again. It raises an error if any key
        is already in use by the code or if the extraction record is missing.

        :param rel: The relative path of the file.
        :param keys: An iterable of keys to ignore.
        :return: A dictionary containing the keys that were dropped and any keys that were unknown.
        :raises ValueError: If the extraction is not found or if keys are already in the code.
        """
        extraction = self.load_extraction(rel)
        if not extraction:
            raise ValueError(_t("error.extraction_not_found", rel=rel))
        wanted = set(keys)
        in_code = sorted(wanted & set(inj.used_keys(self.profile, self.read(rel))))
        if in_code:
            raise ValueError(_t("error.keys_in_code", rel=rel, keys=", ".join(in_code)))
        strings = extraction.get("strings", [])
        dropped = [s for s in strings if s["key"] in wanted]
        unknown = sorted(wanted - {s["key"] for s in dropped})
        if dropped:
            self._remove_keys(extraction["namespace"], wanted & {s["key"] for s in dropped})
            extraction["strings"] = [s for s in strings if s["key"] not in wanted]
            with open(self._extraction_path(rel), "w", encoding="utf-8") as f:
                json.dump(extraction, f, indent=1, ensure_ascii=False)
            ignored = self.state["ignored"].setdefault(rel, [])
            ignored.extend(s["source"] for s in dropped if s["source"] not in ignored)
            entry = self.state["extract"].get(rel)
            if entry:
                entry["keys"] = len(extraction["strings"])
            self.save_state()
        return {"dropped": [s["key"] for s in dropped], "unknown": unknown}

    def revert(self, rel: str, keys: Iterable[str]) -> Dict[str, Any]:
        """
        Reverts localization for specified keys in a file.

        This replaces the injected lookups with the original source text in the code.
        The keys are then marked as ignored. This works even for files that were previously
        adopted (localized by hand).

        :param rel: The relative path of the file.
        :param keys: An iterable of keys to revert.
        :return: A dictionary detailing which keys were reverted and which were unknown.
        :raises ValueError: If code validation fails after reversion.
        """
        code = original = self.read(rel)
        wanted = list(dict.fromkeys(keys))
        extraction = self.load_extraction(rel) or {}
        items = {d["key"]: ex.Item.from_dict(d) for d in extraction.get("strings", [])}
        namespace = extraction.get("namespace") or self._helper_namespace(code) or self.profile.namespace(rel)
        texts = parse_lang(_read_or_empty(self.profile.catalog_path(namespace)))
        reverted, unknown, sources = [], [], []
        for key in wanted:
            item = items.get(key)
            expr = inj.lookup_expression(self.profile, item) if item else None
            if expr and expr in code:
                code = code.replace(expr, item.source)
                reverted.append(key)
                sources.append(item.source)
                continue
            if rel.endswith(".py") and key in texts:
                code, written = inj.revert_python(self.profile, code, key, texts[key])
                if written:
                    reverted.append(key)
                    sources += written
                    continue
            unknown.append(key)
        if not reverted:
            return {"reverted": [], "unknown": unknown}
        error = inj.check_code(self.profile, code, rel, texts.keys(), original=original)
        if error:
            raise ValueError(error)
        self.write(rel, code)
        failure = self._check_after_inject()
        if failure:
            self.write(rel, original)
            raise ValueError(failure)
        self._remove_keys(namespace, reverted)
        sha = _sha_text(code)
        if extraction:
            extraction["strings"] = [s for s in extraction.get("strings", []) if s["key"] not in reverted]
            extraction["sha"] = sha
            with open(self._extraction_path(rel), "w", encoding="utf-8") as f:
                json.dump(extraction, f, indent=1, ensure_ascii=False)
        for step in ("extract", "inject"):
            entry = self.state[step].get(rel)
            if entry and entry.get("sha") == _sha_text(original):
                entry["sha"] = sha                  # still up to date: only the reverted keys left
                if "keys" in entry and extraction:
                    entry["keys"] = len(extraction["strings"])
        ignored = self.state["ignored"].setdefault(rel, [])
        ignored.extend(s for s in sources if s not in ignored)
        self.save_state()
        return {"reverted": reverted, "unknown": unknown}

    def _helper_namespace(self, code: str) -> Optional[str]:
        """
        Attempts to determine the namespace used by the file's own helper function.

        This is used when the file is not explicitly linked to a namespace via its path.

        :param code: The content of the file.
        :return: The determined namespace string, or None if it cannot be found.
        """
        template = next((line for line in self.profile.helper_code.splitlines() if "{namespace}" in line), "")
        if not template:
            return None
        before, after = template.strip().split("{namespace}", 1)
        # 'const tr = scoped(\'' -> const\s*tr\s*=\s*scoped\s*\(\s*['"] (spacing and quotes may differ)
        tokens = [r"[\"']" if tok in "\"'" else re.escape(tok) for tok in re.findall(r"\w+|[^\w\s]", before)]
        closing = after.strip()[:1]
        pattern = r"\s*".join(tokens) + r"([\w.\-]+)" + (r"[\"']" if closing in "\"'" and closing else re.escape(closing))
        match = re.search(pattern, code)
        return match.group(1) if match else None

    def _imported_accessor(self, rel: str, code: str) -> Optional[str]:
        """
        Determines the source file path from which the current file imports an accessor.

        This is relevant when the file uses imports like ``import { tr } from './x.utils'``.

        :param rel: The relative path of the current file.
        :param code: The content of the current file.
        :return: The relative path of the imported file, or None.
        """
        if os.path.splitext(rel)[1].lstrip(".").lower() not in JS_LIKE:
            return None
        names = set(self.profile.accessor_calls())
        for match in _ES_IMPORT.finditer(code):
            imported = {part.strip().split(" as ")[-1].strip() for part in match.group(1).split(",")}
            if not names & imported:
                continue
            base = os.path.normpath(os.path.join(os.path.dirname(rel), match.group(2))).replace(os.sep, "/")
            for candidate in [base] + [f"{base}.{ext}" for ext in sorted(JS_LIKE)] + \
                    [f"{base}/index.{ext}" for ext in sorted(JS_LIKE)]:
                if os.path.isfile(os.path.join(self.profile.source_root, candidate)):
                    return candidate
        return None

    def lookup_namespace(self, rel: str, code: Optional[str] = None, _depth: int = 0) -> Optional[str]:
        """
        Recursively determines the effective namespace for a given file.

        It checks the file's own helper, then its companion template, and finally any
        module it imports an accessor from.

        :param rel: The relative path of the file.
        :param code: The content of the file (optional, defaults to reading from disk).
        :param _depth: Internal counter to prevent infinite recursion.
        :return: The resolved namespace string, or None.
        """
        if _depth > 4:
            return None
        if code is None:
            try:
                code = self.read(rel)
            except OSError:
                return None
        namespace = self._helper_namespace(code) if self.profile.has_helper(code) else None
        if namespace:
            return namespace
        if self.profile.is_template(rel):
            return self.lookup_namespace(self.profile.companion(rel), _depth=_depth + 1)
        source = self._imported_accessor(rel, code)
        return self.lookup_namespace(source, _depth=_depth + 1) if source else None

    def _stale(self, rel: str, code: str, namespace: str, candidates: set) -> set:
        """
        Identifies keys from a set of candidates that are no longer used in the code.

        A key is kept if the file uses it, or if it is referenced elsewhere in the same
        namespace, or if it is a prefix of a key that is still used.

        :param rel: The relative path of the file being analyzed.
        :param code: The content of the file.
        :param namespace: The namespace context.
        :param candidates: The set of keys to check for staleness.
        :return: A set of stale keys that should be removed from the catalogs.
        """
        if not candidates:
            return set()
        keep = self._used_or_named(rel, code)
        stale = candidates - keep
        if stale:
            keep = keep | self._keys_elsewhere(rel, namespace)
            prefixes = tuple(k for k in keep if k.endswith("."))
            stale = {k for k in stale - keep if not (prefixes and k.startswith(prefixes))}
        return stale

    def _keys_elsewhere(self, rel: str, namespace: str, in_code: bool = True) -> set:
        """
        Collects keys that are kept in the specified namespace by other files.

        :param rel: The current file being processed.
        :param namespace: The namespace context.
        :param in_code: If True, also includes keys used by other files in their code.
        :return: A set of keys kept by other files.
        """
        keys = set()
        for other in self.state["extract"]:
            if other == rel:
                continue
            data = self.load_extraction(other)
            if data and data.get("namespace") == namespace:
                keys |= {s["key"] for s in data.get("strings", [])}
        return keys | self._keys_in_use(namespace, skip=rel) if in_code else keys

    def _keys_in_use(self, namespace: str, skip: str = "") -> set:
        """
        Collects all keys looked up in the given namespace by every file in the project,
        excluding the specified file.

        :param namespace: The namespace context.
        :param skip: The file to exclude from the scan.
        :return: A set of keys used across the project.
        """
        keys = set()
        for other in self.scan():
            if other == skip:
                continue
            try:
                code = self.read(other)
            except OSError:
                continue
            used = self._used_or_named(other, code)
            # A data file might hold keys that other files read, so they count everywhere
            if used and self.lookup_namespace(other, code) in (namespace, None):
                keys |= used
        return keys

    def _used_or_named(self, rel: str, code: str) -> set:
        """
        Determines the set of keys that are either explicitly looked up in the code
        or appear as string literals shaped like keys (e.g., in data definitions).

        :param rel: The relative path of the file.
        :param code: The content of the file.
        :return: A set of keys that must be preserved.
        """
        keys = set(inj.used_keys(self.profile, code))
        if os.path.splitext(rel)[1].lstrip(".").lower() in JS_LIKE | {"py"}:
            keys |= set(_KEY_LITERAL.findall(code))
        return keys

    def _companion_injected(self, rel: str) -> bool:
        """
        Checks if the current file is the code component of a template that has been
        previously injected by this tool.

        :param rel: The relative path of the file.
        :return: True if the file is a companion component, False otherwise.
        """
        for ext in self.profile.template_ext:
            for template, entry in self.state["inject"].items():
                if entry.get("status") == "ok" and os.path.splitext(template)[1].lstrip(".") == ext \
                        and self.profile.companion(template) == rel:
                    return True
        return False

    def _remove_keys(self, namespace: str, keys: Iterable[str]) -> int:
        """
        Removes specified keys from all catalogs belonging to a given namespace across all languages.

        :param namespace: The namespace to modify.
        :param keys: An iterable of keys to remove.
        :return: The total count of entries removed across all languages.
        """
        keys = set(keys)
        removed = 0
        if not keys:
            return 0
        for lang in [self.profile.source_lang] + list(self.profile.languages):
            path = self.profile.catalog_path(namespace, lang)
            entries = parse_lang(_read_or_empty(path))
            kept = [(k, v) for k, v in entries.items() if k not in keys]
            removed += len(entries) - len(kept)
            if len(kept) != len(entries):
                if kept:
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(format_lang(kept))
                else:
                    os.remove(path)
                    _remove_empty_dirs(os.path.dirname(path), os.path.join(self.profile.project, self.profile.catalog_dir))
        return removed

    def prune(self) -> List[str]:
        """
        Removes state and catalog entries for files that are no longer present in the project.

        This runs before extraction to clean up state related to deleted or moved files.

        :return: A list of relative paths that were pruned.
        """
        wanted = set(self.scan())
        gone = sorted(rel for rel in set(self.state["extract"]) | set(self.state["inject"]) if rel not in wanted)
        for rel in gone:
            if self.load_extraction(rel):
                self.reset_file(rel)
            for step in ("extract", "inject"):
                self.state[step].pop(rel, None)
            self.state["ignored"].pop(rel, None)
        if gone:
            self.save_state()
        return gone

    def extract_file(self, rel: str, force: bool = False, reset: bool = False) -> Dict[str, Any]:
        """
        Extracts string literals from a source file and updates the catalogs.

        This is the core extraction logic, involving scanning code for literals, querying the LLM
        for translations, and updating the state and catalogs accordingly.

        :param rel: The relative path of the file to extract from.
        :param force: Forces extraction even if the file content hasn't changed.
        :param reset: Resets the extraction state before processing.
        :return: A dictionary containing the extraction results (status, keys, etc.).
        """
        if reset:
            self.reset_file(rel)
        code = self.read(rel)
        sha = _sha_text(code)
        # Determine the correct namespace for this file's lookups
        namespace = self.lookup_namespace(rel, code) or self.profile.namespace(rel)
        ext = os.path.splitext(rel)[1].lstrip(".").lower()
        entry: Dict[str, Any] = {"sha": sha, "at": time.time(), "namespace": namespace}

        previous = self.load_extraction(rel) or {}
        previous_namespace = previous.get("namespace") or namespace
        # Check if the file was previously injected or if the current state indicates injection
        injected = bool(previous.get("injected")) or self.state["inject"].get(rel, {}).get("status") == "ok"
        used = set(inj.used_keys(self.profile, code)) if injected else set()
        kept = {d["key"]: ex.Item.from_dict(d) for d in previous.get("strings", []) if d["key"] in used}

        literals = candidates = None
        try:
            literals = ex.index_literals(self.profile, code, ext)
        except SyntaxError:
            literals = None
        if literals is not None:
            from ai.modules.localize import python_literals as pl
            ignored = set(self.state["ignored"].get(rel, []))
            candidates = [c for c in pl.candidates(literals, self.profile.skip_patterns) if c.source not in ignored]
        no_candidates = (candidates is not None and not candidates) or not ex.has_candidates(code, ext)
        if self.profile.has_helper(code) and not injected and not force and not self._companion_injected(rel):
            entry.update(status="adopted")          # localized by hand
        elif no_candidates and injected:
            stale = self._stale(rel, code, previous_namespace, {d["key"] for d in previous.get("strings", [])} - used)
            if stale:
                self._remove_keys(previous_namespace, stale)
            self._save_extraction(rel, namespace, sha, kept, injected=True)
            entry.update(status="ok", keys=len(kept), added=0, removed=len(stale), rejected=[])
        elif no_candidates:
            entry.update(status="empty", keys=0)
        else:
            catalog_file = self.profile.catalog_path(namespace)
            existing = parse_lang(_read_or_empty(catalog_file))
            system = prompts.system_prompt(self.profile)
            # If the namespace is shared, only this file's own keys are considered for new entries
            elsewhere = self._keys_elsewhere(rel, namespace, in_code=False)
            shown = {k: v for k, v in existing.items() if k not in elsewhere}
            context = (f"CURRENT SOURCE: {rel}\nNAMESPACE: {namespace}\n\n"
                       f"EXISTING KEYS (already taken in this namespace: reuse one only for exactly the same text; "
                       f"any other text gets a new key that names what it is, never one of these):\n"
                       f"{format_lang(shown.items()) if shown else '(none)'}")
            parts = [prompts.task(self.profile, "extract" if candidates else "extract-text"), context,
                     f"Source file {rel}:\n```\n{code}\n```"]
            if candidates:
                parts.append("CANDIDATES:\n" + _candidate_list(candidates))
            messages = self._messages(system, *parts)
            accepted: Dict[str, ex.Item] = {}
            rejected: List[Dict[str, str]] = []
            error = None
            for attempt in range(self.max_retries + 1):
                try:
                    raw = ex.parse_answer(self._ask(messages, system, loose=bool(candidates)))
                except Exception as e:
                    error = _t("error.model_call_failed", e=e)
                    break
                # Collect accepted/rejected items, allowing for re-prompting on rejection
                accepted, rejected = ex.collect(raw, code, existing, accepted, literals, candidates,
                                                rename_taken=attempt == self.max_retries)
                if not rejected:
                    break
                messages = self._followup(messages, (
                    "These entries were rejected:\n" +
                    "\n".join(f"- @[{r['key']}]: {r['reason']}" for r in rejected) +
                    "\nAnswer with ONLY these entries again, corrected, in the same .lang format (the others "
                    "are kept). Leave out those that are not user-facing."))
            if candidates and not error:
                accepted = self._sweep(rel, code, system, context, existing, accepted, literals, candidates)
            if error and not accepted:
                entry.update(status="error", error=error)
            else:
                accepted = {**kept, **accepted}
                ex.add_repeats(accepted, candidates)
                stale = self._stale(rel, code, previous_namespace,
                                    {s["key"] for s in previous.get("strings", [])} - set(accepted))
                if stale:      # strings gone from the code since the last extraction
                    self._remove_keys(previous_namespace, stale)
                    existing = parse_lang(_read_or_empty(catalog_file))
                new = [(k, i.text) for k, i in accepted.items() if k not in existing]
                if new:
                    _append_catalog(catalog_file, new)
                self._save_extraction(rel, namespace, sha, accepted, injected=injected and len(accepted) == len(kept))
                entry.update(status="ok", keys=len(accepted), added=len(new), removed=len(stale),
                             rejected=rejected)
        self.state["extract"][rel] = entry
        self.save_state()
        return entry

    def _sweep(self, rel: str, code: str, system: str, context: str, existing: Dict[str, str],
               accepted: Dict[str, ex.Item], literals, candidates) -> Dict[str, ex.Item]:
        """
        Performs a secondary, focused LLM query to catch candidates missed in the initial extraction pass.

        This is useful when the initial model response is too broad and skips some user-facing strings.

        :param rel: The relative path of the file.
        :param code: The content of the file.
        :param system: The system prompt.
        :param context: Contextual information about existing keys.
        :param existing: The current state of the catalog.
        :param accepted: Items accepted in the first pass.
        :param literals: The original list of all candidates.
        :param candidates: The list of candidates left out in the first pass.
        :return: The updated dictionary of accepted items.
        """
        ex.add_repeats(accepted, candidates)
        taken = {i.source for i in accepted.values()} | {s for i in accepted.values() for s in i.also}
        leftovers = [c for c in candidates if c.source not in taken]
        if not leftovers:
            return accepted
        messages = self._messages(
            system, prompts.task(self.profile, "extract"), context,
            f"Source file {rel}:\n```\n{code}\n```",
            "A first pass over this file picked some strings already. CANDIDATES lists only the ones it "
            "left out: pick those a person using the program reads, nothing for the others.\n\n"
            "CANDIDATES:\n" + _candidate_list(leftovers))
        try:
            raw = ex.parse_answer(self._ask(messages, system, loose=True))
        except Exception:
            return accepted
        accepted, _ = ex.collect(raw, code, existing, accepted, literals, leftovers)
        return accepted

    def _save_extraction(self, rel: str, namespace: str, sha: str, items: Dict[str, ex.Item],
                         injected: bool = False) -> None:
        """
        Saves or updates the extraction metadata for a file.

        If ``injected`` is True, it also updates the corresponding injection state if it was previously successful.

        :param rel: The relative path of the file.
        :param namespace: The namespace associated with the extraction.
        :param sha: The current SHA hash of the file content.
        :param items: The dictionary of extracted items.
        :param injected: Flag indicating if the file is already fully injected.
        """
        path = self._extraction_path(rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = {"file": rel, "namespace": namespace, "sha": sha, "strings": [i.to_dict() for i in items.values()]}
        if injected:
            data["injected"] = True
            inject_entry = self.state["inject"].get(rel)
            if inject_entry and inject_entry.get("status") == "ok":
                inject_entry["sha"] = sha            # nothing new to inject: still up to date
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, ensure_ascii=False)

    # ------------------------------------------------------------------ inject
    def inject_file(self, rel: str, dry_run: bool = False) -> Dict[str, Any]:
        """
        Injects localized strings into the source code based on the extraction data.

        This function checks if the file has changed since extraction, resolves namespaces,
        and applies lookups. If the model is needed (for leftovers), it calls the LLM.

        :param rel: The relative path of the file.
        :param dry_run: If True, performs all checks and generates diffs but does not write to disk.
        :return: A dictionary containing the injection results (status, diff, etc.).
        """
        code = self.read(rel)
        extraction = self.load_extraction(rel)
        entry: Dict[str, Any] = {"at": time.time()}
        if not extraction or extraction.get("sha") != _sha_text(code):
            entry.update(status="error", error=_t("status.changed_since_extract"))
            return self._finish_inject(rel, entry, dry_run)
        namespace = extraction["namespace"]
        items = [ex.Item.from_dict(d) for d in extraction.get("strings", [])]
        if not items:
            entry.update(status="ok", applied=0, sha=_sha_text(code))
            return self._finish_inject(rel, entry, dry_run)
        resolves = self.lookup_namespace(rel, code)
        if resolves and resolves != namespace:
            entry.update(status="error", error=_t("status.changed_since_extract_2", resolves=resolves, namespace=namespace))
            return self._finish_inject(rel, entry, dry_run)
        keys = parse_lang(_read_or_empty(self.profile.catalog_path(namespace))).keys()
        ext = os.path.splitext(rel)[1].lstrip(".").lower()
        early: List[str] = []
        if ext in JS_LIKE:
            # module-level constants run before the texts load: their literals stay, for a hand fix
            early = [i.key for i in inj.module_level_items(code, items)]
            items_to_apply = [i for i in items if i.key not in early]
        else:
            items_to_apply = items

        inline = ex.inline_templates(code) if self.profile.template_ext and ext in JS_LIKE else []
        if self.profile.is_template(rel) or inline:
            shadow = inj.template_shadows(self.profile, code if not inline else
                                          "\n".join(code[a:b] for a, b in inline))
            if shadow:
                entry.update(status="error", error=f"the template declares '{shadow}', which hides the lookup "
                                                     f"'{shadow}(...)' there: rename it, extract and inject again")
                return self._finish_inject(rel, entry, dry_run)
        result = inj.deterministic(self.profile, code, items_to_apply, ext=ext)
        new_code, problems, skipped = result.code, [], []
        if result.leftovers:
            new_code, problems, skipped = self._inject_with_model(rel, new_code, result.leftovers)
        template = self.profile.is_template(rel)
        companion = companion_code = new_companion = None
        if template and new_code != code:
            companion = self.profile.companion(rel)
            try:
                companion_code = self.read(companion)
            except OSError:
                entry.update(status="error", error=f"no {companion} for the template's helper")
                return self._finish_inject(rel, entry, dry_run)
            # A companion whose lookups resolve already keeps them
            new_companion = inj.add_member(self.profile, companion_code if resolves else inj.insert_helper(
                self.profile, companion_code, namespace, rel=companion))
        elif new_code != code:
            if not resolves:            # an imported accessor needs no helper of its own
                new_code = inj.insert_helper(self.profile, new_code, namespace, rel=rel)
            if any(inj.used_keys(self.profile, new_code[a:b]) for a, b in ex.inline_templates(new_code)):
                new_code = inj.add_member(self.profile, new_code)    # its inline template calls the helper
        error = inj.check_code(self.profile, new_code, rel, keys, original=code)
        if error:
            entry.update(status="error", error=error)
            return self._finish_inject(rel, entry, dry_run)
        missing = sorted({i.key for i in items} - set(inj.used_keys(self.profile, new_code)))
        entry.update(status="ok", applied=len(items) - len(missing), missing=missing,
                     deterministic=len(result.applied), model=len(result.leftovers),
                     problems=problems + [f"skipped {k}" for k in skipped] +
                     [f"{k}: in a module-level constant, which runs before the texts load; "
                      f"move it into a function or class and inject again" for k in early])
        entry["diff"] = "".join(difflib.unified_diff(code.splitlines(True), new_code.splitlines(True),
                                                     f"a/{rel}", f"b/{rel}"))
        if new_companion is not None and new_companion != companion_code:
            entry["diff"] += "".join(difflib.unified_diff(companion_code.splitlines(True), new_companion.splitlines(True),
                                                          f"a/{companion}", f"b/{companion}"))
        if not dry_run:
            self.write(rel, new_code)
            if new_companion is not None and new_companion != companion_code:
                self.write(companion, new_companion)
            failure = self._check_after_inject()
            if failure:
                self.write(rel, code)               # the project must keep building: put it back
                if new_companion is not None and new_companion != companion_code:
                    self.write(companion, companion_code)
                entry.update(status="error", error=failure)
                return self._finish_inject(rel, entry, dry_run)
            if new_companion is not None and new_companion != companion_code:
                self._carry_sha(companion, _sha_text(companion_code), _sha_text(new_companion))
            entry["sha"] = _sha_text(new_code)
            # the remaining literals were seen by extract: the injected file is up to date for it
            extract_entry = self.state["extract"].get(rel)
            if extract_entry:
                extract_entry["sha"] = entry["sha"]
            self._update_extraction_sha(rel, entry["sha"])
        return self._finish_inject(rel, entry, dry_run)

    def _check_after_inject(self) -> Optional[str]:
        """
        Executes the project's specified injection check command (e.g., build/test).

        This verifies that the code changes introduced by injection do not break the project.

        :return: An error message string if the check fails, or None if successful.
        """
        command = self.profile.check_inject
        if not command:
            return None
        import subprocess
        try:
            done = subprocess.run(command, shell=True, cwd=self.profile.project, capture_output=True,
                                  text=True, timeout=300, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return f"'{command}' took too long"
        if done.returncode == 0:
            return None
        output = (done.stderr or "") + (done.stdout or "")
        lines = [line for line in output.splitlines() if line.strip()]
        errors = [line for line in lines if "error" in line.lower()]
        return f"'{command}' failed: " + " | ".join((errors or lines)[:6])[:600]

    def _carry_sha(self, rel: str, old: str, new: str) -> None:
        """
        Updates the SHA hashes in extraction and state records when one file's change
        affects another file's state (e.g., a template's helper code changes).

        :param rel: The relative path of the affected file.
        :param old: The previous SHA hash.
        :param new: The new SHA hash.
        """
        data = self.load_extraction(rel)
        if data and data.get("sha") == old:
            data["sha"] = new
            with open(self._extraction_path(rel), "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1, ensure_ascii=False)
        for step in ("extract", "inject"):
            entry = self.state[step].get(rel)
            if entry and entry.get("sha") == old:
                entry["sha"] = new
        self.save_state()

    def _update_extraction_sha(self, rel: str, sha: str) -> None:
        """
        Updates the SHA hash and marks the extraction as injected for a file.

        :param rel: The relative path of the file.
        :param sha: The new SHA hash.
        """
        data = self.load_extraction(rel)
        if data:
            data["sha"], data["injected"] = sha, True
            with open(self._extraction_path(rel), "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1, ensure_ascii=False)

    def _finish_inject(self, rel: str, entry: Dict[str, Any], dry_run: bool) -> Dict[str, Any]:
        """
        Finalizes the injection entry, saving state if not in dry run mode.

        :param rel: The relative path of the file.
        :param entry: The results dictionary from the injection attempt.
        :param dry_run: Whether the operation is a dry run.
        :return: The finalized entry dictionary.
        """
        if not dry_run:
            self.state["inject"][rel] = {k: v for k, v in entry.items() if k != "diff"}
            self.save_state()
        return entry

    def _inject_with_model(self, rel: str, code: str, leftovers: List[ex.Item]) -> Tuple[str, List[str], List[str]]:
        """
        Uses the LLM to inject translations for remaining, unhandled literals.

        If the model fails, it attempts to split the batch into halves and re-process.

        :param rel: The relative path of the file.
        :param code: The current code content.
        :param leftovers: The list of items that need translation.
        :return: A tuple containing (new_code, problems, skipped_keys).
        """
        system = prompts.system_prompt(self.profile)
        blocks = []
        for item in leftovers:
            comments = [f"// source: {line}" for line in item.source.split("\n")]
            comments += [f"// {name} = {expr}" for name, expr in item.placeholders.items()]
            blocks.append(f"@[{item.key}]\n" + "\n".join(comments) + "\n" + _as_value(item.text))
        messages = self._messages(system, prompts.task(self.profile, "inject"),
                                  "STRINGS:\n" + "\n\n".join(blocks),
                                  f"Source file {rel}:\n```\n{code}\n```")
        try:
            answer = self._ask(messages, system)
        except Exception as e:
            return code, [_t("error.model_call_failed", e=e)], [i.key for i in leftovers]
        edits = []
        for key, value in answer.items():
            if key.startswith("old."):
                number = key[4:]
                edits.append({"old": value, "new": answer.get(f"new.{number}")})
        new_code, problems = inj.apply_edits(code, edits)
        return new_code, problems, []

    # ------------------------------------------------------------------ translate
    def source_catalogs(self) -> Dict[str, Dict[str, str]]:
        """
        Scans the catalog directory to build a map of all source catalogs.

        :return: A dictionary mapping namespace strings to their language catalogs ({key: text}).
        """
        root = os.path.join(self.profile.project, self.profile.catalog_dir, self.profile.source_lang)
        out: Dict[str, Dict[str, str]] = {}
        for dirpath, _, filenames in os.walk(root):
            for name in sorted(filenames):
                if name.endswith(".lang"):
                    path = os.path.join(dirpath, name)
                    namespace = os.path.splitext(os.path.relpath(path, root))[0].replace(os.sep, ".")
                    out[namespace] = parse_lang(_read_or_empty(path))
        return out

    def translate_plan(self, lang: str, namespaces: Optional[Iterable[str]] = None) -> Dict[str, Dict[str, str]]:
        """
        Generates a translation plan for a specific target language.

        It identifies keys present in the source catalog but missing in the target catalog,
        or keys where the existing translation fails checks (e.g., placeholders mismatch).

        :param lang: The target language code.
        :param namespaces: Optional list of namespaces to focus on.
        :return: A dictionary mapping namespace to a dictionary of {key: source_text} that needs translation.
        """
        wanted = set(namespaces) if namespaces else None
        plan = {}
        for namespace, entries in sorted(self.source_catalogs().items()):
            if wanted is not None and namespace not in wanted:
                continue
            target = parse_lang(_read_or_empty(self.profile.catalog_path(namespace, lang)))
            avoid = self.profile.avoid.get(lang)
            missing = {k: v for k, v in entries.items()
                       if k not in target or tr.check_translation(k, v, target[k], avoid)}
            if missing:
                plan[namespace] = missing
        return plan

    @staticmethod
    def batches(plan: Dict[str, Dict[str, str]], size: int = TRANSLATE_BATCH_KEYS) -> List[Dict[str, str]]:
        """
        Splits the translation plan into manageable batches.

        Batches are grouped by size, ensuring that a single catalog is not split across
        multiple batches unless necessary due to batch size constraints.

        :param plan: The dictionary of namespaces and missing keys.
        :param size: The maximum number of key-value pairs per batch.
        :return: A list where each element is a batch dictionary {full_key: source_text}.
        """
        out, current = [], {}
        for namespace, entries in plan.items():
            full = {f"{namespace}.{k}": v for k, v in entries.items()}
            if current and len(current) + len(full) > size:
                out.append(current)
                current = {}
            for key, text in full.items():
                current[key] = text
                if len(current) >= size:
                    out.append(current)
                    current = {}
        if current:
            out.append(current)
        return out

    def translate_batch(self, lang: str, batch: Dict[str, str], namespaces: Iterable[str]) -> Dict[str, Any]:
        """
        Submits a single batch of keys to the LLM for translation.

        Updates the target language catalogs with accepted translations and records the status.

        :param lang: The target language code.
        :param batch: The batch of {full_key: source_text} to translate.
        :param namespaces: The list of namespaces involved in this batch.
        :return: A dictionary summarizing the batch result (translated count, rejected list, error).
        """
        accepted, rejected, error = self._translate_or_split(lang, batch)
        by_namespace: Dict[str, List[Tuple[str, str]]] = {}
        known = sorted(namespaces, key=len, reverse=True)
        for full_key, text in accepted.items():
            namespace = next(n for n in known if full_key.startswith(n + "."))
            by_namespace.setdefault(namespace, []).append((full_key[len(namespace) + 1:], text))
        for namespace, entries in by_namespace.items():
            _merge_catalog(self.profile.catalog_path(namespace, lang), entries)
            self.state["translate"].setdefault(lang, {})[namespace] = {"at": time.time(), "status": "ok"}
        self.save_state()
        return {"translated": len(accepted), "rejected": rejected, "error": error}

    def _translate_or_split(self, lang: str, batch: Dict[str, str]
                            ) -> Tuple[Dict[str, str], List[Dict[str, str]], Optional[str]]:
        """
        Attempts to translate a batch. If the model fails to translate any item, it recursively
        splits the batch into halves and attempts translation on each half.

        :param lang: The target language.
        :param batch: The batch of keys to translate.
        :return: A tuple of (accepted_translations, rejected_items, error_message).
        """
        accepted, rejected, error = self._translate_keys(lang, batch)
        if accepted or error or len(batch) < 2 * TRANSLATE_SPLIT_MIN_KEYS or self.cancel_event.is_set():
            return accepted, rejected, error
        keys = list(batch)
        half = len(keys) // 2
        accepted, rejected = {}, []
        for part in (keys[:half], keys[half:]):
            ok, bad, error = self._translate_or_split(lang, {k: batch[k] for k in part})
            accepted.update(ok)
            rejected.extend(bad)
            if error:
                break
        return accepted, rejected, error

    def _translate_keys(self, lang: str, batch: Dict[str, str]
                        ) -> Tuple[Dict[str, str], List[Dict[str, str]], Optional[str]]:
        """
        Sends the batch to the LLM for translation and handles iterative re-prompting on rejections.

        :param lang: The target language.
        :param batch: The batch of keys to translate.
        :return: A tuple of (accepted_translations, rejected_items, error_message).
        """
        system = prompts.system_prompt(self.profile)
        messages = self._messages(system, prompts.task(self.profile, "translate", lang),
                                  "CATALOG:\n" + format_lang(batch.items()))
        accepted: Dict[str, str] = {}
        rejected: List[Dict[str, str]] = []
        error = None
        pending = dict(batch)
        for attempt in range(self.max_retries + 1):
            try:
                data = self._ask(messages, system)
            except Exception as e:
                error = _t("error.model_call_failed", e=e)
                break
            ok, rejected = tr.collect(pending, data, self.profile.avoid.get(lang))
            accepted.update(ok)
            pending = {r["key"]: batch[r["key"]] for r in rejected}
            if not pending:
                break
            messages = self._followup(messages, "These translations were rejected:\n" +
                                      "\n".join(f"- @[{r['key']}]: {r['reason']}" for r in rejected) +
                                      "\n\nTranslate them again, whole (every line of each value):\n" +
                                      "\n\n".join(f"@[{k}]\n// {v.count(chr(10)) + 1} lines\n{_as_value(v)}"
                                                   for k, v in pending.items()))
        return accepted, rejected, error

    # ------------------------------------------------------------------ runs
    def run(self, step: str, mode: str = "changed", files: Optional[Iterable[str]] = None,
            max_files: Optional[int] = None, force: bool = False, dry_run: bool = False,
            languages: Optional[List[str]] = None, reset: bool = False) -> Dict[str, Any]:
        """
        Executes the main localization workflow step.

        This is the primary entry point for running extraction, injection, or translation.

        :param step: The step to execute ('extract', 'inject', or 'translate').
        :param mode: Selection mode for 'extract'/'inject' ('missing', 'changed', 'all').
        :param files: Optional list of specific files to process.
        :param max_files: Limits the number of files processed in 'extract'/'inject'.
        :param force: Forces processing regardless of status.
        :param dry_run: If True, performs operations without writing changes to disk.
        :param languages: List of target languages for the 'translate' step.
        :param reset: If True, resets the extraction state for the current file.
        :return: A summary dictionary of the run results.
        """
        started = time.time()
        if step == "translate":
            return self._run_translate(languages or self.profile.languages, files, started)
        pruned = self.prune() if step == "extract" else []
        queue = self.plan(step, mode, files, force or reset)
        if max_files and max_files > 0:
            queue = queue[:max_files]
        results = []
        for index, rel in enumerate(queue, start=1):
            if self.cancel_event.is_set():
                break
            self.on_progress({"event": "start", "step": step, "file": rel, "index": index, "total": len(queue)})
            t0 = time.time()
            try:
                entry = self.extract_file(rel, force, reset) if step == "extract" else self.inject_file(rel, dry_run)
            except Exception as e:
                entry = {"status": "error", "error": f"{type(e).__name__}: {e}"}
            entry = {**entry, "file": rel, "seconds": round(time.time() - t0, 1)}
            results.append(entry)
            self.on_progress({"event": "done", "step": step, "index": index, "total": len(queue), **entry})
        return {"step": step, "results": results, "seconds": round(time.time() - started, 1),
                "cancelled": self.cancel_event.is_set(), "pruned": pruned}

    def _run_translate(self, languages: List[str], files: Optional[Iterable[str]], started: float) -> Dict[str, Any]:
        """
        Orchestrates the translation process across all specified languages.

        It first generates a plan, then batches the plan, and executes translation for each batch.

        :param languages: List of target languages to translate into.
        :param files: Optional list of files to restrict translation scope to.
        :param started: The starting timestamp for overall timing.
        :return: A summary dictionary of the translation run.
        """
        namespaces = [self.profile.namespace(f) for f in files] if files else None
        results = []
        for lang in languages:
            plan = self.translate_plan(lang, namespaces)
            batches = self.batches(plan)
            for index, batch in enumerate(batches, start=1):
                if self.cancel_event.is_set():
                    break
                label = ", ".join(sorted({n for n in plan if any(k.startswith(n + ".") for k in batch)}))
                self.on_progress({"event": "start", "step": "translate", "file": f"{lang}: {label}",
                                  "index": index, "total": len(batches)})
                t0 = time.time()
                entry = self.translate_batch(lang, batch, plan.keys())
                entry = {**entry, "file": f"{lang}: {label}", "keys": len(batch), "seconds": round(time.time() - t0, 1),
                         "status": "error" if entry["error"] and not entry["translated"] else "ok"}
                results.append(entry)
                self.on_progress({"event": "done", "step": "translate", "index": index, "total": len(batches), **entry})
        return {"step": "translate", "results": results, "seconds": round(time.time() - started, 1),
                "cancelled": self.cancel_event.is_set()}

    def check(self) -> Dict[str, Any]:
        """
        Performs a comprehensive quality check on the current state of the localization project.

        It reports files with extraction errors, rejected strings, suspicious text (prompts, protocols, length),
        and provides a detailed report on missing keys and translation mismatches per language.

        :return: A dictionary containing lists of failures, rejections, suspicious items, language statistics, and total key count.
        """
        failed, rejected, suspicious = [], [], []
        for rel, entry in sorted(self.state["extract"].items()):
            if entry.get("status") == "error":
                failed.append({"file": rel, "error": entry.get("error")})
            for r in entry.get("rejected") or []:
                rejected.append({"file": rel, **r})
        catalogs = self.source_catalogs()
        owners = self._key_owners()
        for namespace, entries in sorted(catalogs.items()):
            for key, text in entries.items():
                reason = _suspicious(text)
                if reason:
                    suspicious.append({"key": f"{namespace}.{key}", "reason": reason, "text": text[:200],
                                       "file": owners.get((namespace, key)), "local_key": key,
                                       "action": "ignore"})
        for rel in self.scan():
            ext = os.path.splitext(rel)[1].lstrip(".").lower()
            if ext != "py" and ext not in JS_LIKE and not self.profile.is_template(rel):
                continue
            code = self.read(rel)
            uses = inj.data_uses(self.profile, code) if ext == "py" else inj.data_uses_clike(self.profile, code)
            if not uses:
                continue
            namespace = (self.load_extraction(rel) or {}).get("namespace") or self._helper_namespace(code) \
                or self.profile.namespace(rel)
            for key, how in uses:
                text = catalogs.get(namespace, {}).get(key, "")
                suspicious.append({"key": f"{namespace}.{key}", "reason": how, "text": text[:200],
                                   "file": rel, "local_key": key, "action": "revert"})
        languages = {}
        for lang in self.profile.languages:
            missing = 0
            orphans, mismatched = [], []
            for namespace, source in catalogs.items():
                target = parse_lang(_read_or_empty(self.profile.catalog_path(namespace, lang)))
                missing += sum(1 for key in source if key not in target)
                for key, text in target.items():
                    if key not in source:
                        orphans.append(f"{namespace}.{key}")
                    else:
                        error = tr.check_translation(key, source[key], text, self.profile.avoid.get(lang))
                        if error:
                            mismatched.append({"key": f"{namespace}.{key}", "reason": error})
            languages[lang] = {"missing": missing, "orphans": orphans, "mismatched": mismatched}
        return {"failed": failed, "rejected": rejected, "suspicious": suspicious, "languages": languages,
                "keys": sum(len(v) for v in catalogs.values())}

    def _key_owners(self) -> Dict[Tuple[str, str], str]:
        """
        Maps a (namespace, key) pair to the relative file path that originally extracted it.

        :return: A dictionary mapping (namespace, key) tuples to file paths.
        """
        owners: Dict[Tuple[str, str], str] = {}
        for rel in sorted(self.state["extract"]):
            extraction = self.load_extraction(rel) or {}
            namespace = extraction.get("namespace") or self.profile.namespace(rel)
            for item in extraction.get("strings") or []:
                owners.setdefault((namespace, item.get("key")), rel)
        return owners

    def summary(self) -> Dict[str, Any]:
        """
        Provides a high-level summary of the entire localization project state.

        Includes counts of files in various states, total keys, and translation progress per language.

        :return: A summary dictionary.
        """
        files = self.scan()
        counts: Dict[str, Dict[str, int]] = {}
        for step in ("extract", "inject"):
            c: Dict[str, int] = {}
            for rel in files:
                st = self.status(step, rel)
                c[st] = c.get(st, 0) + 1
            counts[step] = c
        catalogs = self.source_catalogs()
        total = sum(len(v) for v in catalogs.values())
        languages = {}
        for lang in self.profile.languages:
            missing = sum(len(v) for v in self.translate_plan(lang).values())
            languages[lang] = {"translated": total - missing, "missing": missing}
        return {"files": len(files), "steps": counts, "keys": total, "catalogs": len(catalogs),
                "languages": languages, "source_lang": self.profile.source_lang}

    # ------------------------------------------------------------------ export
    def export(self, out: Optional[str] = None, languages: Optional[Iterable[str]] = None, single: bool = False,
               nested: bool = False, fallback: bool = False) -> Dict[str, Any]:
        """
        Exports the current state of all catalogs into a structured output format (e.g., JSON).

        :param out: The output directory path (relative to project root if not absolute).
        :param languages: Optional list of languages to include in the export.
        :param single: If True, exports all catalogs into a single file structure.
        :param nested: If True, exports catalogs in a nested directory structure.
        :param fallback: If True, includes keys that might be missing in the target language.
        :return: A dictionary detailing the exported files and language statistics.
        """
        from ai.modules.localize import export as xp
        root = os.path.join(self.profile.project, self.profile.catalog_dir)
        source = self.profile.source_lang
        if languages:
            chosen = list(dict.fromkeys(languages))
            unknown = [lang for lang in chosen if lang != source and not os.path.isdir(os.path.join(root, lang))]
            if unknown:
                raise ValueError(_t("error.extraction_not_found_2", unknown=', '.join(unknown), catalog_dir=self.profile.catalog_dir))
        else:
            chosen = list(dict.fromkeys([source] + list(self.profile.languages) + xp.languages_on_disk(root)))
        result = xp.build(root, source, chosen, fallback=fallback)
        target = os.path.join(self.profile.project, out or xp.DEFAULT_OUT)
        paths = xp.write(result, target, single=single, nested=nested)
        project = os.path.abspath(self.profile.project)
        shown = [os.path.relpath(p, project) if os.path.abspath(p).startswith(project + os.sep) else p for p in paths]
        return {"files": shown,
                "languages": {lang: {"keys": len(info["texts"]), "missing": len(info["missing"]),
                                     "orphans": len(info["orphans"])} for lang, info in result.items()},
                "fallback": fallback}


# a string literal shaped like a key: 'group.name'
_KEY_LITERAL = re.compile(r"""['"`]([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+)['"`]""")
# import { a, tr } from './x' (also "import type {...}"); group 1: the names, group 2: a relative path
_ES_IMPORT = re.compile(r"import\s+(?:type\s+)?\{([^}]*)\}\s*from\s*['\"](\.{1,2}/[^'\"]+)['\"]")


def _candidate_list(candidates) -> str:
    """
    Formats a list of candidate literals into a string suitable for LLM input.

    Each candidate is represented with metadata comments indicating its line number,
    usage context, and any associated placeholders.

    :param candidates: A list of candidate literal objects.
    :return: A formatted string block.
    """
    from ai.modules.localize import python_literals as pl
    blocks = []
    for number, literal in enumerate(candidates, start=1):
        text, placeholders = pl.render(literal, {})
        where = f"// line {literal.line}" + (f", in {literal.function}()" if literal.function else "")
        comments = [where] + ([f"// used in: {literal.usage}"] if literal.usage else [])
        comments += [f"// {name} = {expr}" for name, expr in placeholders.items()]
        blocks.append(f"@[{number}]\n" + "\n".join(comments) + "\n" + _as_value(text))
    return "\n\n".join(blocks)


def _as_value(text: str) -> str:
    """
    Formats text content to be safely represented as a value in a .lang file.

    Lines that look like comments or keys are indented to prevent them from being
    mistaken for structural elements.

    :param text: The raw text content.
    :return: The formatted string.
    """
    lines = []
    for line in text.strip("\n").split("\n"):
        stripped = line.strip()
        lines.append(" " + line if stripped.startswith("//") or (stripped.startswith("@[") and stripped.endswith("]")) else line)
    return "\n".join(lines) or '""'


_PROMPT_HINTS = re.compile(r"^(/no_think\s+)?(you are an?|you're an?|you will (be given|receive))\s|/no_think|\boutput only\b|\b(respond|reply) (only )?(with|in)\b"
                           r"|\bjson\b.*\bschema\b", re.IGNORECASE)
LONG_TEXT_LINES = 20


_PROTOCOL = re.compile(r"^(data|event|id|retry):|^Bearer\b|^Authorization$|____@|^[\w{}@.\-]+\.(png|jpe?g|json|log|md|txt|lang|py)$")


def _suspicious(text: str) -> Optional[str]:
    """
    Analyzes text content to determine if it is likely not user-facing (e.g., a prompt,
    a protocol token, or excessively long).

    :param text: The text content to check.
    :return: A warning message string if suspicious, or None.
    """
    if _PROMPT_HINTS.search(text):
        return _t("warn.looks_like_model_prompt")
    if text.startswith(":"):
        return _t("warn.looks_like_model_prompt_2")
    if _PROTOCOL.search(text):
        return _t("warn.protocol_token")
    if text.count("\n") + 1 > LONG_TEXT_LINES:
        return _t("warn.text_too_long", LONG_TEXT_LINES=LONG_TEXT_LINES)
    return None


def _debug_dir() -> str:
    """
    Determines the directory path for saving raw model answers when debugging is enabled.

    This directory is outside the project scope to prevent contamination.

    :return: The absolute path to the debug log directory.
    """
    root = os.environ.get("AI_ASSISTANT_DIRECTORY") or os.path.join(os.path.expanduser("~"), "Ai")
    return os.path.join(root, "logs", "localize")


def _remove_empty_dirs(folder: str, stop: str) -> None:
    """
    Recursively removes empty directories starting from 'folder' up to, but not including, 'stop'.

    :param folder: The directory to start cleaning from.
    :param stop: The directory that must be preserved.
    """
    stop = os.path.abspath(stop)
    folder = os.path.abspath(folder)
    while folder.startswith(stop + os.sep) and os.path.isdir(folder) and not os.listdir(folder):
        os.rmdir(folder)
        folder = os.path.dirname(folder)


def _read_or_empty(path: str) -> str:
    """
    Safely reads the content of a file, returning an empty string if the file does not exist or cannot be read.

    :param path: The file path.
    :return: The file content or an empty string.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def _merge_catalog(path: str, entries: List[Tuple[str, str]]) -> None:
    """
    Merges new entries into an existing language catalog.

    New keys are appended, and existing keys are overwritten with the new text.

    :param path: The path to the target catalog file.
    :param entries: A list of (key, text) tuples to merge.
    """
    current = parse_lang(_read_or_empty(path))
    if not any(key in current for key, _ in entries):
        _append_catalog(path, entries)
        return
    current.update(dict(entries))
    with open(path, "w", encoding="utf-8") as f:
        f.write(format_lang(current.items()))


def _append_catalog(path: str, entries: List[Tuple[str, str]]) -> None:
    """
    Appends new entries to a catalog file while preserving existing content and comments.

    :param path: The path to the catalog file.
    :param entries: A list of (key, text) tuples to append.
    """
    if not entries:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    current = _read_or_empty(path)
    text = format_lang(entries)
    if current.strip():
        text = current.rstrip("\n") + "\n\n" + text
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)