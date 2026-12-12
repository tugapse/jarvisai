# 12. Localization

JARVIS shows its interface (CLI help, messages, the agent chat, the web UI) in the user's
language. The texts live in catalogs, one per source file and language, and the code looks them
up by key. `ai localize` keeps those catalogs and the code in step: it finds the user-facing
strings, translates them and puts the lookups in the code. It works for any project that has a
profile, not only JARVIS.

> This page grows with the feature. Last update: v3.39.0 (December 2026).

> **Built for JARVIS first.** `ai localize` was made for the JARVIS CLI and server (Python) and
> its web client, jarvis-web (Angular): its scanners, prompts and checks are tuned on that code.
> Other projects can use it through a profile (it has been run on a Rust CLI, git-repo-rs, and
> an Angular editor, omega-editor), but expect less of it there: more strings to review by hand,
> more hand fixes after inject, and a lookup runtime the project has to write itself. See
> [Using it in another project](#using-it-in-another-project).

- [Quick start](#quick-start)
- [Which language is shown](#which-language-is-shown)
- [Concepts](#concepts)
- [Day-to-day workflow](#day-to-day-workflow)
- [The commands](#the-commands)
- [Reading the check report](#reading-the-check-report)
- [What is not localized](#what-is-not-localized)
- [The profile](#the-profile)
- [Using it in another project](#using-it-in-another-project)
- [Other languages](#other-languages)
- [Troubleshooting](#troubleshooting)
- [Known limits](#known-limits)
- [Code map](#code-map)

---

## Quick start

You changed some code in a project that already has a profile (`.agents/locale.json`), JARVIS
included. From the project's root:

```bash
ai localize status                  # where things stand
ai localize extract                 # new or changed files: find their user-facing strings
ai localize check                   # review what the model picked, fix what it lists
ai localize inject --dry-run --diff # look at the code changes first
ai localize inject                  # put the lookups in the code
ai localize translate               # translate the new keys into every profile language
```

Then build, run the tests, look at the program in another language
(`JARVIS_LOCALE=pt-PT ai --help`) and commit code and catalogs together.

`extract`, `inject` and `translate` call a model (the default one, or `--model NAME`); `status`,
`check`, `ignore`, `revert` and `export` don't. Each step only takes the files that need it, so
running the whole sequence after a small change costs a few model calls.

> Working on JARVIS itself, run the checkout with `ai-dev localize ...`: the installed `ai` is a
> copy of the last release and would localize with yesterday's tool.

## Which language is shown

The first match wins:

1. the `JARVIS_LOCALE` environment variable (`JARVIS_LOCALE=en-EN ai agent --help`);
2. the `LOCALE` setting in `~/Ai/config.json` (see [Configuration](08-configuration.md#settings-reference));
3. the machine's language: `LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, `LANG` on Linux and macOS, the
   user's UI language on Windows;
4. `en-EN`, the source language.

A language without a catalog takes another one of the same language (`en-US` → `en-EN`); with
none, the next rule applies, with a warning. A key missing in the chosen language is shown in
`en-EN`, so a half-translated catalog never shows raw keys.

The server answers each request in the language its `Accept-Language` header asks for, so a web
UI or a CLI in Portuguese gets Portuguese errors from a server set to English (see
[Server](07-server.md#the-language-of-each-answer)). The web UI's own texts come from
`GET /api/v1/locale`.

## Concepts

### Catalogs and the `.lang` format

A catalog is a text file per source file and language:
`<catalog dir>/<lang>/<namespace path>.lang`. In JARVIS, `assets/locales/en-EN/cli/memory.lang`
holds the texts of `src/ai/cli/memory.py`, and `assets/locales/pt-PT/cli/memory.lang` their
translations.

```
// a comment
@[help.model]
Model config to use

@[error.agent_not_found]
Agent {name} not found.
Check the name with: ai agent --list
```

The rules:

- `@[key]` starts an entry; the value runs until the next `@[key]`, without its first and last
  blank lines and its edge whitespace. A value may span several lines.
- A line starting with `//` is a comment, so no value line may start with `//`.
- Placeholders are named (`{name}`, `{size:.1f}`), never positional. When a value has
  placeholders, literal braces are doubled (`{{` / `}}`).
- Leading and trailing spaces and line breaks stay in the code (`"\n" + _t("status.done")`), so
  the catalog never needs them.

The **source catalog** is the one in the source language (`en-EN`): extract writes it, from the
code. The **target catalogs** (`pt-PT`...) are only written by translate (or by hand).

### Namespaces and keys

Each source file has a **namespace**, its path inside `src` with dots: `cli/memory.py` →
`cli.memory`. A **key** inside it names one text by its role: `help.model`, `error.not_found`,
`status.saving`, `question.overwrite`. The full key is both: `cli.memory.help.model`.

The profile can change how a path becomes a namespace (`namespace_overrides`, `namespace_rules`),
for example so an Angular template and its component (`chat/x.component.html`, `chat/x.component.ts`)
share one catalog, `chat.x`. Files sharing a namespace share keys: the same text used in both
gets one key.

### The helper and the lookup

Each localized file gets a small **helper** bound to its namespace, added by inject, and every
string becomes a **lookup** through it. In Python:

```python
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"cli.memory.{key}", **kwargs)

...
func.error(_t("error.agent_not_found", name=agent))
```

How the helper and the lookup look is up to the project's profile (`helper`, `accessor`):
`tr('button.save')` in TypeScript, `_tf("status.total", &[("count", ...)])` in Rust.

A file whose helper was written by hand (before the tool, or for a special case) is **adopted**:
extract and inject leave it as it is.

### State

The tool remembers what it did in the profile's `state_dir` (default `.agents/locale/`, kept in
git):

- `state.json`: per step and file, the file's content hash at that time, its status and counts.
- `extract/<file>.json`: one per source file, the strings extract found: key, text, the exact
  code it replaces, placeholders. Inject works from these.
- `prompts/`: optional prompt overrides (see [Prompts](#prompts)).

Because the hash is kept, the tool knows which files changed since each step. `ai localize
status` shows it:

```
Localization: 173 source files, 1263 keys in 120 catalogs (en-EN)
  extract   adopted 5, empty 38, missing 1, ok 126, outdated 3
  inject    missing 1, not needed 43, ok 126, outdated 3
  pt-PT     1263 translated, 0 missing
```

| Status | Meaning |
|--------|---------|
| `missing` | Never done for this file (a new file) |
| `ok` | Done, and the file has not changed since |
| `outdated` | Done, but the file changed since: run the step again |
| `error` | The last run failed (model error, build check failed) |
| `empty` | Extract found nothing for the user to read |
| `adopted` | Localized by hand: left alone |
| `not needed` | Inject has nothing to do (an empty or adopted file) |

## Day-to-day workflow

### After changing the code

```bash
ai localize extract                 # only missing, outdated and failed files
ai localize check                   # review; ignore what is not for the user
ai localize inject                  # only files whose extraction is newer
ai localize translate               # only the missing keys
```

A file already injected is re-extracted cheaply: the keys its code already uses are kept, and
only new literals go to the model (no model call at all when there are none). A string removed
from the code takes its key out of every catalog.

Commit the code, the catalogs and `.agents/locale/` together: the state must match the code it
describes.

### Before a release

```bash
ai localize status                  # nothing missing or outdated?
ai localize check                   # nothing to fix? (exit code 0)
```

`check` exits with 2 when something needs fixing (failed files, suspicious texts, broken or
orphan translations), so it can run in a script.

### Bringing a whole project in (the first time)

One step at a time over all the files, with a review between steps:

1. **Pilot.** `ai localize extract --max 5`, read the five source catalogs and the
   extractions. Adjust the profile's `rules.extract`, `skip_calls` and `skip_patterns` until
   the model picks the right strings. `extract --reset --files X` redoes a file.
2. **Extract all.** `ai localize extract`, then `ai localize check` and a sample review of the
   catalogs. `ignore` what is not for the user. Commit the source catalogs and the state.
3. **Inject.** `ai localize inject --dry-run --diff` for a look, then folder by folder
   (`--files cli/*`), with the tests (and `checks.inject`, the build) after each. Commit per
   folder.
4. **Translate.** `ai localize translate`, `check`, read the target catalogs, add the words the
   model got wrong to the profile's `avoid` list and run translate again. Commit.

## The commands

| Command | What it does | Model |
|---------|--------------|-------|
| `status` | Files per step and status, keys, translations per language | no |
| `extract` | Finds the user-facing strings and adds them to the source catalog | yes |
| `check` | What to fix, grouped by file, with the command that fixes it | no |
| `ignore FILE KEY...` | Drops extracted strings that are not for the user; they are never proposed again | no |
| `revert FILE KEY...` | Puts the literal back for keys already in the code that must not be translated, then ignores them | no |
| `inject` | Replaces the strings in the code with lookups | only for leftovers |
| `translate` | Translates the keys missing in each language | yes |
| `export` | Writes the catalogs as JSON | no |

### Choosing files: `--mode`, `--files`, `--max`, `--force`

`extract`, `inject` and `translate` share these options:

| Option | Takes |
|--------|-------|
| `--mode missing` | Files never done, and failed ones |
| `--mode changed` (default) | Those, and files changed since the step (`outdated`) |
| `--mode all` | Every file |
| `--files cli/memory.py,cli/*` | Only these files, comma separated, relative to the profile's `src`; patterns allowed. Overrides `--mode`. For translate: only the catalogs of these source files |
| `--max N` | Stops after N files |
| `--force` (extract) | Also files that are up to date or adopted |
| `--model NAME` | The model config to use |

### `extract`

For each file, the tool asks the model which of its strings a person reads, and adds them to the
source catalog.

- **Python and C-like files** (classification): the tool lists the file's string literals as
  numbered **candidates** (docstrings, logs, the `skip_calls` and `skip_patterns`, and strings that
  can't be text are left out) and the model only answers with a key and a number. The text, the
  code to replace and the placeholders come from the code, never from the model, so nothing is
  paraphrased.
- **Templates** (Angular HTML) go through their own scanner, the same way (see
  [Angular templates](#angular-templates)).
- **Other files** fall back to a copy mode where the model quotes each string; the tool keeps
  only the quotes it finds in the file.

After the first answer, the tool asks once more about the candidates the model left out, in a
short list: in a long one models skip strings a person reads.

Each answer is checked. An entry that fails a check goes back to the model with the reason, a few
times; what still fails is **rejected** and reported (the string stays as it is in the code).
A key another text already holds is asked for again, and gets a suffix (`button.save_2`) on the
last try. Existing keys are never overwritten, so a hand-edited source text survives.

`--reset` first removes the keys the file's last extraction added (from every language), then
extracts from scratch: the way to redo a file the model got badly wrong.

### `check`

Reads the state and the catalogs, never the model, and lists what needs a decision. See
[Reading the check report](#reading-the-check-report).

### `ignore FILE KEY...`

```bash
ai localize ignore cli/agent.py system.prompt status.ok
```

For strings extract picked that are not for the user (a model prompt, a protocol token, a file
name): their keys leave every catalog and the file's extraction, and the tool remembers the
literals so they are never proposed again. Only for keys not yet in the code: once a file is
injected, use `revert`.

### `revert FILE KEY...`

```bash
ai localize revert modules/server/sse.py status.done_marker
```

For lookups that should never have been made: text the code compares (`if answer == _t(...)`),
searches with, uses as a path, a storage key or a URL, or that a model reads. The code gets its
literal back (the original source when the lookup is still the one inject wrote, else the
source-language text), then the keys are ignored as above. Works on adopted files too.
`check` lists the lookups it finds used as data, with the command ready.

### `inject`

```bash
ai localize inject --dry-run --diff   # print the changes, write nothing
ai localize inject --files cli/*      # one folder
```

Each extracted literal found exactly once in the file is replaced by its lookup, and the helper
(and its import) is added when the file has none. The model only helps with the rare literal it
can't place. The result must parse, use only catalog keys, and pass the profile's
`checks.inject` command (the project's build); when it fails, the file is put back and the error
shown.

Inject refuses a file changed since its extraction: extract it again first. Some files are left
out on their own: those the lookup runtime itself imports (an import cycle), and standalone
scripts (a `__main__` block with no project import), which may run without the project on the
path.

### `translate`

```bash
ai localize translate                       # every profile language
ai localize translate --to pt-PT,es-ES      # these languages
ai localize translate --files cli/memory.py # only that file's catalog
```

Missing keys go in batches of up to 40 per call, several small catalogs together, with the
profile's glossary and language notes. A translation is rejected (and asked for again) when:

- its placeholders or formatting tokens (`%s`, `%(name)s`, `[bold]` markup tags) differ from the source;
- it uses a word of the profile's `avoid` list for that language;
- it has a different number of lines than the source;
- it breaks the `.lang` format (a line starting with `//`, a line ending with spaces).

A batch the model fails as a whole is split and retried. Answers the user types back (`(y/n)`,
`type 'yes'`) stay as the code compares them.

Running translate again also redoes the translations the checks now reject: after adding a word
to `avoid`, `translate` fixes the existing translations that use it.

### `export`

Writes the catalogs as JSON, for a program that reads its texts some other way:

```bash
ai localize export --out public/i18n                    # public/i18n/en-EN.json, pt-PT.json, ...
ai localize export --out i18n.json --single             # {"en-EN": {...}, "pt-PT": {...}}
ai localize export --out public/i18n --nested           # {"cli": {"memory": {"help": {...}}}}
ai localize export --to pt-PT --fallback                # missing keys take the en-EN text
```

The default output is `.agents/locale/export/<lang>.json`, each a flat object from full key to
text (`{"cli.memory.help.list": "List the memories"}`), in the source catalog's order. `--to`
picks languages (default: the source, the profile's `languages` and any other language folder).
Without `--fallback`, a key missing in a language is left out, so the program's own fallback
applies; a key the source no longer has is always left out. Values keep `{name}` placeholders and
`{{` / `}}` braces: the program fills them (i18next reads `{{name}}`, so set its
`interpolation.prefix`/`suffix` to `{`/`}`). `--nested` refuses a catalog where a key is also the
start of another (`a.b` and `a.b.c`).

## Reading the check report

`ai localize check` starts with one line of totals, then lists what to fix, most urgent first,
grouped by file. Each group ends with the command that fixes it, ready to copy:

```
Check: 1347 keys · 1 to revert · 2 suspicious · 9 rejected · pt-PT 4 missing

⏺ Injected but used as data (1)
  The code compares, searches or stores these texts, so they must stay literals: revert them.

  app/editor/shortcuts.ts (1)
    key.enter                           Enter · the code compares it
    $ ai localize revert app/editor/shortcuts.ts key.enter

⏺ Suspicious: may not be text for the user (2)
  Drop each text that is not for the user (a model prompt, a protocol token) with the command
  under its file; keep the rest.

  app/ai/assistant.ts (2)
    prompt.system                       You are a helpful assistant… · looks like a model prompt
    status.data_prefix                  data: · looks like a protocol token, a header or a file name
    $ ai localize ignore app/ai/assistant.ts prompt.system status.data_prefix

⏺ pt-PT: keys not translated yet (4)
    $ ai localize translate --to pt-PT

⏺ Rejected while extracting (9)
  For information: these strings stay as they are in the code. Extract the file again only to
  retry them.

  editor/sound-mixer/sound-mixer.ts (2)
    filename.wav                        · unknown candidate number 31
    error.save_failed                   · a line ends with spaces
    $ ai localize extract --files editor/sound-mixer/sound-mixer.ts --force
```

The sections, in the order they appear:

| Section | What it is | What to do |
|---------|------------|------------|
| **Failed files** | Extract failed for the file (a model error) | Run the command shown: `extract --files X --force` |
| **Injected but used as data** | A lookup the code compares, searches with, or uses as a key, a selector or a URL: translating it would break the program | `revert` (command shown) |
| **Suspicious** | A text that looks like a model prompt (`You are a…`, `Output only JSON`), a protocol token (`data:`, `Bearer`), a file name, or is longer than 20 lines | Read each one. Not for the user: `ignore` (command shown, remove the keys you keep). For the user: leave it |
| **`<lang>`: translations to fix** | A translation whose placeholders, tokens or words no longer pass the checks (the source changed, or a word was added to `avoid`) | `translate --to <lang>` redoes them |
| **`<lang>`: keys with no source** | Keys of a target catalog that the source catalog no longer has | Nothing: translate drops them |
| **`<lang>`: keys not translated yet** | New keys | `translate --to <lang>` |
| **Rejected while extracting** | Answers of the model that failed the checks after the retries | Usually nothing: the string stays as code. Retry with the command shown if it is a string a person reads |

A file with no extraction holding the key (a key added to a catalog by hand) shows under
`(no extraction holds these keys)`, without a command.

The common rejection reasons:

| Reason | Meaning |
|--------|---------|
| `unknown candidate number N` | The model answered with a number not in the list |
| `invalid key '2' (use group.name)` | The model gave a bare number or a key without a group |
| `the key is taken by another text` | The key already names a different text; on the last try it gets a suffix instead |
| `no string literal in the file has this text` | The model's quote is not in the file (paraphrased, or a template string with `${}`). A text already injected is skipped, not rejected |
| `a line ends with spaces` | The text breaks the `.lang` rules |

## What is not localized

Text that a model reads stays in English: agent prompts, tool docstrings and results, messages
added to an agent's memory, parser errors sent back to the agent. Translating it would mix
languages in the model's input. For JARVIS, `tools/**` and the agent core (parser, connector,
memory, tool catalog, payload limits, sentinel, enricher) are excluded in the profile, and model
prompts in other files are dropped with `ignore`.

The same goes for logs (`func.log`, `func.debug`), command lines (`ai knowledge build`), regular
expressions, protocol text, image prompts, internal state values (`"not needed"` above is one)
and code written into new files. The rule of thumb: if a person reads it on the screen, it is
localized; if a program or a model reads it, it is not.

## The profile

`.agents/locale.json` in the project. JARVIS's own profile is the reference. A trimmed version:

```json
{
  "profile": "jarvis",
  "source_lang": "en-EN",
  "languages": ["pt-PT"],
  "src": "src/ai",
  "ext": ["py"],
  "exclude": ["tools/**", "agents/response_parser.py", "**/__pycache__/**"],
  "catalog": {
    "dir": "assets/locales",
    "namespace_overrides": {"cli/__init__.py": "cli.main", "agents/agent_orchestrator.py": "orchestrator"}
  },
  "accessor": {"plain": "_t(\"{key}\")", "with_args": "_t(\"{key}\", {args})", "arg": "{name}={expr}"},
  "helper": {
    "detect": "def _t(",
    "import": "from ai.services.locale_service import LocaleService",
    "code": "def _t(key: str, /, **kwargs: object) -> str:\n    return LocaleService.get_instance().get(f\"{namespace}.{key}\", **kwargs)"
  },
  "rules": {
    "extract": ["Do not extract func.log or func.debug messages: they are logs. func.error and func.out messages are always shown to the user: extract them."],
    "skip_patterns": ["ai( [\\w-]+)*( --?[\\w-]+)*"],
    "skip_calls": ["func.log", "func.debug", "create_message"]
  },
  "glossary": ["JARVIS", "Brain Server", "MCP", "pipeline"],
  "language_notes": {"pt-PT": "European Portuguese (Portugal), never Brazilian: 'ficheiro' not 'arquivo'..."},
  "avoid": {"pt-PT": {"padrão": "'predefinição'/'predefinido' (or rephrase)", "diretório": "'pasta'"}}
}
```

Every field:

| Field | Meaning |
|-------|---------|
| `profile` | A name, for messages |
| `source_lang` | The language of the code's strings (default `en-EN`) |
| `languages` | The languages to translate to |
| `src` | The source folder, relative to the project |
| `ext` | Extensions to scan (default `["py"]`) |
| `exclude` | Glob patterns, relative to `src`, to leave out |
| `catalog.dir` | Where the catalogs go, one folder per language (default `locales`) |
| `catalog.namespace_overrides` | A file whose namespace isn't its path (`cli/__init__.py` → `cli.main`) |
| `catalog.namespace_rules` | `[regex, replacement]` pairs applied in order to the path without its extension, so a template and its code share a namespace (`components/chat/empty-state/empty-state.component` → `chat.empty_state`) |
| `state_dir` | The tool's state; default `.agents/locale`. Never inside `catalog.dir`: every folder there is read as a language |
| `key_style` | How keys are named, given to the model |
| `accessor.plain`, `accessor.with_args`, `accessor.arg` | The lookup expression without and with placeholders, and one argument (`{key}`, `{args}`, `{name}`, `{expr}`) |
| `accessor.edges` | How kept leading/trailing whitespace is joined to a lookup (default: Python's `"\n" + ...`) |
| `helper.detect` | Text whose presence means the file has its helper |
| `helper.import`, `helper.code` | The helper's import and definition; `{namespace}` is filled per file, and `{rel:src/i18n/i18n}` in `import` becomes that path relative to the file (`../../i18n/i18n`) |
| `helper.after` | A regex for the leading lines the helper goes after (default: the `use`/`import`/`using` lines) |
| `templates.ext` | Template extensions (`["html"]`) |
| `templates.companion` | A template's code file (default `{stem}.ts`) |
| `templates.member` | Added to the component class so its template sees the helper (`protected readonly t = t;`) |
| `templates.attributes` | Text attributes to scan (default: `title`, `placeholder`, `aria-label`, `alt`, `label`...) |
| `rules.extract` | Project rules for the model ("func.error messages are shown to the user") |
| `rules.skip_patterns` | Texts never asked about (regular expressions, whole text) |
| `rules.skip_calls` | Calls whose strings are never candidates (logging, storage, DOM and HTTP calls) |
| `rules.format_calls` | C-like: calls whose first argument is a format string (see [Other languages](#other-languages)) |
| `checks.inject` | A command run in the project after each injected file (the build) |
| `glossary` | Terms kept as they are in every language |
| `language_notes` | Vocabulary and tone per language, given to the model |
| `avoid` | Per language, words (or regexes) a translation must not use, and what to write instead. Checked, not just asked: such a translation is rejected and redone |

Models ignore language notes often enough that anything that matters goes in `avoid` as well:
it is the only list the tool enforces.

### Prompts

The prompts (`extract`, `extract-text`, `inject`, `translate`) are generic and filled from the
profile. To change one, put a copy in `.agents/locale/prompts/<name>.md` (this project) or
`~/Ai/user/task/localize/<name>.md` (all projects); the shipped ones are in
`assets/templates/user/task/localize/`.

Set `JARVIS_LOCALIZE_DEBUG=1` to keep each model answer in `~/Ai/logs/localize/`.

## Using it in another project

The tool finds the texts, keeps the catalogs, translates them and edits the code. It does not
ship anything that runs inside the other program. Before a first `extract`, the project needs:

1. **A lookup at run time.** A function from a full key (`namespace.group.name`) to the text in
   the current language, falling back to the source language and then to the key itself, which
   fills `{name}` placeholders and reads `{{` / `}}` as braces. To read the `.lang` files as
   they are, see [the format](#catalogs-and-the-lang-format): it takes a few lines to parse.
2. **A way for the catalogs to reach the program.** The simplest is
   `ai localize export --out <assets folder>`, run after each `translate`: the program then needs
   only a JSON reader, or an i18n library that takes JSON. Other ways in use: git-repo-rs embeds
   the `.lang` files at build time (`build.rs` writes `include_str!` entries, `src/i18n.rs`
   parses them); jarvis-web asks its server (`GET /api/v1/locale`).
3. **Texts loaded before they are read.** A web app loads them before it starts (before
   `bootstrapApplication`), and no lookup may run at module level (top-level constants): inject
   leaves those for a hand fix.
4. **A language choice.** For a CLI: an environment variable, then the system language. For a web
   app: the choice stored in the browser, then the browser's languages, then a default, and a
   visible picker (a select that stores the choice and reloads the page).
5. **A per-file helper.** Each file gets a short function bound to its namespace, so a lookup
   reads `tr('button.save')`. Its code, its import and the lookup syntax go in the profile
   (`helper`, `accessor`). Choose a name the code does not use already: omega-editor uses `tr`,
   because `t` is time and interpolation in its 3D code.
6. **A profile**: sources and excludes (generated files, the runtime, tests, API models),
   catalog folder and `namespace_rules`, `rules.extract` for the model (what is and is not shown
   to the user in *this* project), `skip_calls`, `skip_patterns` for project-specific junk, a
   `glossary`, `language_notes` and `avoid` words, and `checks.inject`, the build that must keep
   passing. The check runs with the environment `ai localize` was started in: start it with the
   right toolchain on `PATH` (for example after `nvm use 22`).

The lookup an Angular project needs to offer, as omega-editor writes it (`src/i18n/i18n.ts`):

```ts
export function scoped(namespace: string): (key: string, params?: Record<string, unknown>) => string;
export async function loadLocale(urlOf: (path: string) => string): Promise<void>;  // before bootstrap
export function chooseLocale(lang: string): void;   // store the choice, reload the page
```

and the parts of its profile that differ from jarvis-web's:

```json
{
  "catalog": {"dir": "locales", "namespace_rules": [["/components/", "/"], ["\\.(component|service)$", ""],
                                                     ["([^/]+)/\\1$", "\\1"], ["-", "_"]]},
  "accessor": {"plain": "tr('{key}')", "with_args": "tr('{key}', { {args} })", "arg": "{name}: {expr}"},
  "helper": {"detect": "= scoped(", "import": "import { scoped } from '{rel:src/i18n/i18n}';",
             "code": "const tr = scoped('{namespace}');"},
  "templates": {"ext": ["html"], "member": "protected readonly tr = tr;"},
  "rules": {"skip_patterns": ["(?:float|int|vec\\d?|mat\\d?)\\s+\\w+\\s*\\(.*\\)"]}
}
```

Then follow [Bringing a whole project in](#bringing-a-whole-project-in-the-first-time), and look
at the running app after each round. Things to expect by hand in a new project:

- strings that are data, not text: folder names the program creates, enum values, entity and
  class names, file names, colours and code written into new files;
- lookups in module-level constants, which inject leaves where they are;
- plurals built in code (`item${n > 1 ? 's' : ''}`), which reach the catalog as a placeholder
  (`item{s}`) and may need a hand-written translation;
- a text cut in pieces by inline markup (`Type <b>{name}</b> to confirm`).

## Other languages

Python files are read through their syntax tree. C-like sources (Rust, TypeScript/JavaScript, C#,
Java, Go, Kotlin, C/C++...) go through a scanner that skips comments, knows raw and verbatim
strings, and turns `${expr}` (JS/TS) and `$"{expr}"` (C#) into placeholders. A string followed by
`+ operand + ...` (`'Paired as ' + name + ' here'`) is one text with placeholders. A string that
is compared (`event.key === 'Enter'`, `case 'idle':`) is a value, never a candidate. Other files
fall back to copy mode (no placeholders).

### Rust

From git-repo-rs: `src/i18n.rs` reads the same `.lang` catalogs, embedded by `build.rs`, and the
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

`rules.format_calls` lists the calls whose first argument is a format string. The literal and its
arguments become one string with named placeholders, and `wrap` replaces them:
`println!("Total: {}", count)` → `println!("{}", _tf("status.total", &[("count", (count).to_string())]))`.
`arg` chooses which argument is the format string (1 for `write!(f, ...)`).

### Angular templates

HTML templates go through their own scanner. It offers:

- text between tags, cut at every tag, comment and control-flow block (`@if (...) {`, `} @else {`,
  `@for`, `@switch`, `@defer`, `@let`); interpolations inside a text become placeholders
  (`Hello {{ user.name }}` → `{{ t('status.hello', { name: user.name }) }}`), and whitespace runs
  read as one space;
- the static text attributes (`templates.attributes`), which become bindings:
  `[title]="t('title.save')"`, `[attr.aria-label]="..."` for dashed names;
- strings inside interpolations with no text around them (`{{ busy ? 'Processing' : 'Ready' }}`)
  and inside property bindings, but not pipe arguments (`date:'MMM d'`), event handlers,
  structural directives or class/style bindings.

Lookups replace each text where the scanner found it, so nothing else in the template changes.
A template that declares a variable with the accessor's name (`@for (t of tools; ...)`) is
refused: rename the variable, extract and inject again. A template has no helper of its own:
injecting it adds the helper to its companion code file (`x.component.html` → `x.component.ts`)
and `templates.member` to the component class, and the two files share one catalog.

An inline template (`template: \`...\`` in a `.ts` file of a profile with `templates`) is scanned
as a template too; the member goes in the file's own class. One built with `${}` is code, left to
the C-like scanner. A bare template text (`Cancel`) is only replaced inside the template, never
where the same letters appear in the code (`onCancel()`).

The jarvis-web profile:

```json
{
  "src": "src", "ext": ["ts", "html"], "exclude": ["*.spec.ts", "i18n/*", "main.ts", "index.html"],
  "catalog": {"dir": "public/locales", "namespace_rules": [
    ["^components/", ""], ["\\.(component|service|logic)$", ""], ["([^/]+)/\\1$", "\\1"], ["-", "_"]]},
  "accessor": {"plain": "t('{key}')", "with_args": "t('{key}', { {args} })", "arg": "{name}: {expr}"},
  "helper": {"detect": "= scoped(", "import": "import { scoped } from '{rel:src/i18n/i18n}';",
             "code": "const t = scoped('{namespace}');"},
  "templates": {"ext": ["html"], "member": "protected readonly t = t;"},
  "checks": {"inject": "npx ng build --configuration development"}
}
```

In TypeScript, a lookup in a top-level constant (`const LABELS = ['Open', ...]`) would run when
the module is imported, before the texts are loaded: inject leaves such literals alone and says
so, to be moved into a function by hand.

## Troubleshooting

**"No profile" error.** Run `ai localize` from the project's root, where `.agents/locale.json`
is.

**Extract picked a string that is not for the user.** Before inject: `ai localize ignore FILE
KEY`. After inject: `ai localize revert FILE KEY`. When it keeps happening for one kind of string,
add a rule to the profile: `skip_calls` for a call (a logger), `skip_patterns` for a shape of
text, `rules.extract` for a sentence the model should follow.

**Extract missed a string a person reads.** `ai localize extract --files X --force` asks again.
If the string is built in a way the scanner can't read as one text (a plural built in code, a text
cut by markup), localize it by hand: add the key to the source catalog and write the lookup.

**Inject says the file changed since extract.** The code changed after the extraction (or you
edited it by hand): `ai localize extract --files X`, then inject.

**Inject put the file back: the build failed.** The error from `checks.inject` is shown under
the file. Usually a lookup in a place that can't take one (a module-level constant, a type
position, a decorator argument): leave that literal, or move it into a function, and inject
again. In TypeScript, check the toolchain is the one the project builds with (`nvm use`).

**A translation keeps a word you don't want.** Add it to `avoid` for that language and run
`ai localize translate`: the existing translations that use it are redone.

**A translation broke a placeholder.** `check` lists it under "translations to fix";
`ai localize translate --to <lang>` redoes it.

**A suspicious text is fine.** Leave it: the check is a heuristic and only asks you to look.

**The model's raw answers.** `JARVIS_LOCALIZE_DEBUG=1 ai localize extract --files X` keeps them
in `~/Ai/logs/localize/`, never in the project.

**Starting a file over.** `ai localize extract --reset --files X` removes the keys its last
extraction added, in every language, and extracts again.

## Known limits

- Rust is the only format-call style so far (`{}`, `{0}`, `{name}`, `{:?}`); C# `string.Format`
  and `printf` strings are offered as plain text.
- Only the `.lang` catalog format (and JSON through `export`).
- Templates: a text with inline markup (`Click <b>here</b> to go`) is cut into pieces at the
  tags; strings inside a parenthesized pipe expression are offered whole.
- Plurals built in code (`_plural(n, "file")`) stay English inside a translated sentence.
- Colour codes pass through as placeholders (`{GREY}… {count} more{RESET}`).
- A suspicious text you decided to keep stays in the `check` report.

## Code map

| File | Role |
|------|------|
| `src/ai/cli/localize.py` | The `ai localize` command: arguments, progress lines |
| `src/ai/cli/localize_check.py` | The `check` report for the terminal |
| `src/ai/modules/localize/engine.py` | The steps, the state, `status`, `check`, `ignore`, `revert` |
| `src/ai/modules/localize/profile.py` | Loading the profile; namespaces, lookups, helper |
| `src/ai/modules/localize/extract.py` | Checking the model's extract answers against the code |
| `src/ai/modules/localize/python_literals.py` | Python string literals and candidates (syntax tree) |
| `src/ai/modules/localize/clike_literals.py` | The C-like scanner (Rust, TypeScript, C#...) |
| `src/ai/modules/localize/html_literals.py` | The Angular template scanner |
| `src/ai/modules/localize/inject.py` | Replacing literals with lookups, the helper, data-use checks |
| `src/ai/modules/localize/translate.py` | Checking translations (placeholders, tokens, `avoid`) |
| `src/ai/modules/localize/export.py` | JSON export |
| `src/ai/modules/localize/prompts.py` | Finding and filling the prompts |
| `src/ai/services/locale_service.py` | The JARVIS runtime: language choice, catalog lookup |
| `src/ai/services/lang_format.py` | The `.lang` parser and writer |
| `assets/templates/user/task/localize/` | The shipped prompts |
| `assets/locales/` | JARVIS's catalogs |
| `.agents/locale.json`, `.agents/locale/` | JARVIS's profile and state |
