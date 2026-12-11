# TASK: TRANSLATE A STRING CATALOG

Translate every value of CATALOG from {{SOURCE_LANG}} to {{TARGET_LANG}}.
{{LANGUAGE_NOTES}}

## Rules
- Keep every key, and only the keys given: no additions, no omissions.
- Keep placeholders exactly as written, name and format spec included (`{agent}`, `{size:.1f}`); move them where the grammar of {{TARGET_LANG}} needs them.
- Keep formatting tokens and markup unchanged: `%(prog)s`, `%s`, `[bold]...[/bold]`.
- Keep the line structure: same number of lines, blank lines where they are. In aligned lines (a command, spaces, an explanation) translate only the explanation and keep its column.
- Do not translate: commands, option flags, file paths, code, environment variable names, and these terms: {{GLOSSARY}}.
- Keep in the source language any word the user must type back as an answer (`type 'yes' to confirm`, `(yes/no)`, `(y/N)`): the program compares the answer with that exact word.
- Follow the language notes above strictly: they override your habits for {{TARGET_LANG}}. A translation using one of these words is rejected:
{{AVOID}}
- Translate the meaning in the tone of software interface text: short, direct, consistent. Use the same translation for the same term across the catalog.

## Answer
The same keys in the same `.lang` format, with the values translated:

@[cli.memory.help.list]
<the translation>
