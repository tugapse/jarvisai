# TASK: REPLACE STRINGS WITH CATALOG LOOKUPS

The source file still contains strings that are in the catalog (see STRINGS). Replace each one with a lookup.

## Input
- STRINGS: one entry per string: `@[key]`, comment lines with `// source:` (how the string was written when it was extracted) and its placeholders (`// name = expression`), then its text.
- The source file.

## Lookup form
{{ACCESSOR}}

## Rules
- Each edit replaces one snippet: `old` is copied from the file character for character and must occur EXACTLY ONCE in it. If the string occurs more than once, widen `old` with surrounding code until it is unique.
- `new` is `old` with only the string replaced by its lookup. Keep everything else in `old` unchanged: indentation, arguments, commas, comments.
- Use only the keys in STRINGS, and pass each placeholder as a named argument with its original expression.
- A message built from several pieces becomes one lookup: replace the whole expression.
- Do not add imports or helper functions: the pipeline adds them.
- Do not touch anything else: no reformatting, renaming, refactoring or fixes, even when the code looks wrong.
- Leave out a string that can't be found or is not user-facing where it occurs.

## Answer
One `@[old.N]` / `@[new.N]` pair per edit, N = 1, 2, 3...:

@[old.1]
    parser.add_argument("--model", help="Model config to use (e.g. agents/lite)")

@[new.1]
    parser.add_argument("--model", help=_t("help.model"))
