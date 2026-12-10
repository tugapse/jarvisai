# 12. Localization

JARVIS shows its interface (CLI help, messages, the agent chat) in the user's language. The
texts live in catalogs, one per source file and language, and the code looks them up by key.
`ai localize` keeps those catalogs and the code in step: it finds the user-facing strings,
translates them and puts the lookups in the code. It isn't tied to JARVIS: any project can use it
through a profile.

## Which language is shown

The first match wins:

1. the `JARVIS_LOCALE` environment variable (`JARVIS_LOCALE=en-EN ai agent --help`);
2. the `LOCALE` setting in `~/Ai/config.json` (see [Configuration](08-configuration.md#settings-reference));
3. the machine's language: `LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, `LANG` on Linux and macOS, the
   user's UI language on Windows;
4. `en-EN`, the source language.

A language without a catalog takes another one of the same language (`en-US` → `en-EN`); with
none, the next rule applies, with a warning. A key missing in the chosen language is shown in
`en-EN`.

## Catalogs

`assets/locales/<lang>/<namespace path>.lang`. The namespace is the source file's path inside
`src/ai` (`cli/memory.py` → `cli/memory.lang`, keys `cli.memory.*`). The format:

```
// a comment
@[help.model]
Model config to use

@[error.agent_not_found]
Agent {name} not found.
Check the name with: ai agent --list
```

A value runs until the next `@[key]`, without its edge whitespace. Placeholders are named
(`{name}`, `{size:.1f}`). The tool keeps leading and trailing spaces or line breaks in the code
(`"\n" + _t("status.done")`), so the catalog never needs them.

Each localized module has a small helper, added by the tool:

```python
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"cli.memory.{key}", **kwargs)
```

and uses it where the literal was: `func.error(_t("error.agent_not_found", name=agent))`.

## What is not localized

Text that a model reads stays in English: agent prompts, tool docstrings and results, messages
added to an agent's memory, parser errors sent back to the agent. Translating it would mix
languages in the model's input. For JARVIS, `tools/**` and the agent core are excluded in the
profile. The same goes for logs (`func.log`, `func.debug`), command lines (`ai knowledge build`),
regular expressions and protocol text.

Some files can't use the helper and are left out on their own: those the locale service itself
imports when it loads (an import cycle), and standalone scripts (a `__main__` block, no import
from the project), which may run without the project on the path.

## `ai localize`

| Command | What it does | Model |
|---------|--------------|-------|
| `ai localize status` | Files and keys per step, translations per language | no |
| `ai localize extract` | Finds the user-facing strings and adds them to the source catalog (`en-EN`) | yes |
| `ai localize check` | What to review: failed files, rejected strings, texts that look like model prompts, missing or broken translations | no |
| `ai localize ignore FILE KEY...` | Drops strings that aren't user-facing; they are never proposed again | no |
| `ai localize revert FILE KEY...` | Puts the literal back for keys already in the code that must not be translated (protocol tokens, text a model reads, values the code compares), then ignores them. `check` lists such lookups | no |
| `ai localize inject` | Replaces the strings in the code with lookups (`--dry-run --diff` to look first) | only for leftovers |
| `ai localize translate --to pt-PT` | Translates the keys missing in a language | yes |

Common options: `--mode missing|changed|all` (default `changed`), `--files cli/memory.py,cli/*`,
`--max N`, `--model`. `extract --reset` redoes a file from scratch.

How it works:

- **extract**: for Python the tool lists the file's string literals as numbered candidates
  (docstrings, logs and strings that can't be text are left out) and the model only picks the
  user-facing ones and names their keys. The text, the code to replace and the placeholders come
  from the code, never from the model, so nothing is paraphrased. Existing keys are never
  overwritten. A string gone from the code takes its key out of every catalog.
- **inject**: each extracted literal found in the file is replaced by its lookup; the model only
  helps with the rare literal it can't place. The result must compile and use only catalog keys,
  and a file changed since extract is refused (extract it again).
- **translate**: batches of up to 40 keys per call. A translation is rejected when its
  placeholders, `%` tokens or markup differ from the source, when it uses a word of the
  profile's `avoid` list, or when it doesn't fit the format. Running translate again also redoes
  the translations the checks now reject. Answers the user types back (`(y/n)`, `type 'yes'`)
  stay as the code compares them.

Day to day, after changing the code:

```bash
ai localize extract                 # new or changed files only
ai localize check
ai localize inject --dry-run --diff
ai localize inject
ai localize translate
```

A file already injected is re-extracted cheaply: the keys its code uses are kept and only new
literals are looked at (no model call when there are none).

## The profile

`.agents/locale.json` in the project. JARVIS's own profile is the reference; the fields:

| Field | Meaning |
|-------|---------|
| `source_lang`, `languages` | The language of the code's strings, and the languages to translate to |
| `src`, `ext`, `exclude` | Which files: a folder, extensions, glob patterns to leave out |
| `catalog.dir` | Where the catalogs go (one folder per language) |
| `catalog.namespace_overrides` | A file whose namespace isn't its path (`cli/__init__.py` → `cli.main`) |
| `state_dir` | The tool's state (`state.json`, one extraction per file, prompt overrides); default `.agents/locale`, kept in git |
| `key_style` | How keys are named, given to the model |
| `accessor` | The lookup expression, with and without arguments |
| `helper` | How to detect, import and define the helper; `{namespace}` is filled per file |
| `rules.extract` | Project rules for the model ("func.error messages are shown to the user") |
| `rules.skip_patterns` | Texts never asked about (regular expressions, whole text) |
| `rules.skip_calls` | Calls whose strings are never candidates (`func.log`, `create_message`) |
| `glossary`, `language_notes` | Terms kept as they are; vocabulary per language (pt-PT: ficheiro, ecrã, utilizador) |
| `avoid` | Per language, words (or regexes) a translation must not use, and what to write instead (pt-PT: `padrão` → `predefinição`, `diretório` → `pasta`, gerunds). Checked, not just asked: such a translation is rejected and redone |

The prompts are generic and filled from the profile. To change one, put a copy in
`.agents/locale/prompts/<name>.md` (the project) or `~/Ai/user/task/localize/<name>.md` (all
projects); the shipped ones are in `assets/templates/user/task/localize/`.

Set `JARVIS_LOCALIZE_DEBUG=1` to keep each model call in `~/Ai/logs/localize/`.

## Other languages

Python files are read through their syntax tree. C-like sources (Rust, TypeScript/JavaScript, C#,
Java, Go, Kotlin, C/C++...) go through a scanner that skips comments, knows raw and verbatim
strings, and turns `${expr}` (JS/TS) and `$"{expr}"` (C#) into placeholders. Other files fall back
to a copy mode where the model quotes each string (no placeholders).

The project brings its own lookup at run time (JARVIS's is `LocaleService`). A Rust example, from
`git-repo-rs`: `src/i18n.rs` reads the same `.lang` catalogs, embedded by `build.rs`, and the
profile tells the tool how its code looks:

```json
{
  "src": "src", "ext": ["rs"], "exclude": ["i18n.rs"],
  "catalog": {"dir": "assets/locales"},
  "accessor": {
    "plain": "_t(\"{key}\")",
    "with_args": "_tf(\"{key}\", &[{args}])",
    "arg": "(\"{name}\", ({expr}).to_string())",
    "edges": "&format!(\"{lead}{}{trail}\", {lookup})"
  },
  "helper": {"detect": "fn _t(", "import": "mod i18n;", "code": "fn _t(key: &str) -> &'static str { ... }"},
  "rules": {
    "format_calls": [{"names": ["println!", "eprintln!", "format!"], "wrap": "\"{lead}{}{trail}\", {lookup}"}]
  },
  "checks": {"inject": "cargo check --quiet"}
}
```

- `rules.format_calls`: calls whose first argument is a format string. The literal and its
  arguments become one string with named placeholders, and `wrap` replaces them:
  `println!("Total: {}", count)` → `println!("{}", _tf("status.total", &[("count", (count).to_string())]))`.
  `arg` chooses which argument is the format string (1 for `write!(f, ...)`).
- `accessor.edges`: how kept leading/trailing whitespace is joined to a lookup, for languages
  without `"a" + b` (default: Python's).
- `helper.after`: a regular expression for the lines the helper goes after (default: the leading
  `use`/`import`/`using` lines).
- `checks.inject`: a command run in the project after each injected file; when it fails the
  file is put back and the error shown.

## Known limits

- Rust is the only format-call style so far (`{}`, `{0}`, `{name}`, `{:?}`); C# `string.Format`
  and `printf` strings are offered as plain text.
- Only the `.lang` catalog format.
- Plurals built in code (`_plural(n, "file")`) stay English inside a translated sentence.
- Colour codes pass through as placeholders (`{GREY}… {count} more{RESET}`).
