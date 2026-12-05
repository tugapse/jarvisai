# TASK: CODE SYMBOL REFERENCE EXTRACTION

**OBJECTIVE:**
Produce a symbol-by-symbol reference of the provided source file, in the spirit of API documentation generators (Compodoc, Sphinx autodoc, TypeDoc): every class, method, function, interface, type and exported constant gets its own entry explaining what it does. Each entry is searched on its own by coding assistants, so it must make sense without the rest of the file.

**INPUT VARIABLES (SUPPLIED IN RUNTIME CONTEXT):**
- **CURRENT SOURCE:** The relative path of the file being analyzed.
- **DOCUMENTATION CONTEXT (optional):** Existing Markdown documentation of this file, placed before the source and ended by `# --- END OF DOCUMENTATION CONTEXT --- #`.

---

## SOURCE OF TRUTH: THE CODE

- Describe what the code **actually does**, read from the function bodies, not from names alone.
- Docstrings, comments and the DOCUMENTATION CONTEXT are **hints only**. Use them to understand intent, but **always verify them against the code**. When they disagree with the code, describe the code and record the mismatch in `docstring_drift`.
- Never invent parameters, return values, exceptions or calls that are not in the code. If something cannot be determined from the file, leave the field empty (`""`, `[]` or `{}`).

---

## WHICH SYMBOLS

One entry for every:
- class, interface, enum, type alias, struct;
- method (constructors, properties, static and class methods included), as its own entry with `parent` set to its class;
- top-level function;
- module-level constant or variable (UPPER_CASE names, exported values, configuration tuples/dicts): these are easy to forget, list them too.

Include private/internal symbols (`_name`, `#name`, `private`) too, with a shorter description. Skip local variables inside function bodies and imports. List entries in source order, each class immediately followed by its members. A file that defines nothing (an empty `__init__.py`, a file of imports only) gives `"symbols": []`.

## WHAT TO WRITE FOR EACH SYMBOL

- `description`: 1-4 sentences on **what it does and why it exists**: the behaviour, the important branches (early returns, fallbacks, caching, retries, filters applied by optional parameters) and the state it reads or changes. Start with a verb for callables ("Builds...", "Returns...", "Loads..."), with a noun phrase for classes ("Service that...").
- `params`: each parameter name mapped to its meaning and notable default. Skip `self`/`cls`/`this`.
- `returns`: what is returned and in which cases (e.g. "the record, or None when the path is unknown"). Empty for constructors and procedures with no return value.
- `raises`: exceptions raised (or errors thrown) explicitly, each with its condition.
- `side_effects`: file system, network, processes, environment, global/shared state, mutation of arguments. Empty when none.
- `calls`: the functions/methods of this repository that it calls and that matter to understand it, written as `ClassName.method` or `function_name`. When the call goes through an attribute (`self.store.search`), use the class of that attribute when the file makes it clear (`KnowledgeStore.search`). Only calls into this repository: never builtins, standard-library or third-party calls (`os.path.join`, `json.dump`, `requests.get`, ...).
- `docstring_drift`: empty, unless the docstring/comment/documentation claims something the code does not do, or misses something important that it does. Then state the difference in one sentence.

## IDENTIFIERS

- Top-level entries: `id` is `/${CURRENT_SOURCE}#${Name}`, `name` is `Name`.
- Members: `id` is `/${CURRENT_SOURCE}#${ClassName}.${memberName}`, `name` is `ClassName.memberName`.
- Names match the source casing exactly.
- `signature`: the declaration as written in the source (parameters, types, defaults, return type), joined on one line, decorators left out.

---

## OUTPUT SCHEMA (RAW JSON ONLY)

Output a single, valid, nicely formatted (multi-line indented) JSON object with exactly two top-level keys, `source_path` and `symbols`:

{
  "source_path": "/relative/path/to/source_file.ext",
  "symbols": [
    {
      "id": "/relative/path/to/source_file.ext#ClassName",
      "label": "Class",
      "name": "ClassName",
      "parent": "",
      "signature": "class ClassName(BaseClass):",
      "description": "Service that ...",
      "params": {},
      "returns": "",
      "raises": [],
      "side_effects": "",
      "calls": [],
      "docstring_drift": ""
    },
    {
      "id": "/relative/path/to/source_file.ext#ClassName.method_name",
      "label": "Method",
      "name": "ClassName.method_name",
      "parent": "ClassName",
      "signature": "def method_name(self, path: str, limit: int = 10) -> Optional[dict]",
      "description": "Looks up ... and returns ...; falls back to ... when ...",
      "params": {"path": "repo-relative path of the file to look up", "limit": "maximum results (default 10)"},
      "returns": "the matching record, or None when nothing matches",
      "raises": ["ValueError when path is empty"],
      "side_effects": "reads the index file from disk on first call",
      "calls": ["ClassName._load_index", "helper_function"],
      "docstring_drift": ""
    }
  ]
}

`source_path` must equal `/${CURRENT_SOURCE}`. `label` is one of: `Class | Interface | Enum | Type | Method | Property | Constructor | Function | Variable | Constant`.

---

**STRICT GENERATION CONSTRAINTS:**
- Output raw, formatted JSON only.
- Do NOT wrap output in markdown fences (` ```json ` or ` ``` `).
- Do NOT provide conversational preamble, explanations, disclaimers, or trailing text.
- Ensure all quotes, backslashes, and control characters inside signatures and descriptions are properly escaped.
- Write all descriptions in English.
