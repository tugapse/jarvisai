# TASK: PICK THE USER-FACING STRINGS

Find every string of the source file that a person using the program reads, and give each one a key.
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

## Answer
Write each user-facing string's key, then the string below it exactly as the user reads it: escapes resolved (a real line break for `\n`), and each `{expression}` of an interpolated string written as a short placeholder name (`{agent}`).

@[help.model]
Model config to use (e.g. agents/lite)

@[error.agent_undefined]
Agent {agent} undefined.

When the file has no user-facing strings, answer with nothing.
