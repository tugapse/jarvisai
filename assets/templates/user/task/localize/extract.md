# TASK: PICK THE USER-FACING STRINGS

CANDIDATES lists the string literals found in the source file. Decide which ones a person using the program reads, and give each of those a key.
The source language is {{SOURCE_LANG}}. Do NOT translate.

## User-facing (pick)
- Help and usage texts, option and group descriptions, command descriptions.
- Menus, labels, titles, prompts and questions shown to the user.
- Status, progress and result messages printed to the user.
- Errors and warnings shown to the user.

## Not user-facing (skip)
- Log and debug messages, comments, docstrings.
- Text sent to a model or to another program: system prompts, instructions and messages built for an LLM (including feedback such as "Your previous output was rejected"), context headers, JSON, SQL, regexes, shell commands.
- Command lines and examples of commands (`ai server --relay`): only the explanation next to a command is user-facing.
- Identifiers and technical values: keys, file paths, URLs, environment variable names, option flags such as `--model`, enum values, format names.
- Usage patterns and metavars: `%(prog)s ACTION [OPTIONS]`, `FILE`, `N`.
{{EXTRACT_RULES}}

## Keys
{{KEY_STYLE}}. Each key is unique in the file. If an EXISTING KEY has the same text, reuse it.

## CANDIDATES
Each candidate: `@[N]` (its number), a `// line` comment, comment lines with its placeholders (`// value1 = expression`), then its text.

## Answer
Go through EVERY candidate, look at the code around its line, and for each user-facing one write its key, then the candidate number below it. Nothing for the others.
A placeholder with a generic name (`value1`) may get a clearer one: add a line `value1 = memory_id` under the number.
Do NOT copy the texts: numbers only.

@[help.list]
4

@[error.memory_not_found]
31
value1 = memory_id

When no candidate is user-facing, answer with nothing.
