# Knowledge Schema (`src/ai/modules/knowledge/schema.py`)

This file defines the Pydantic data models used to structure and validate knowledge artifacts, including component metadata, symbol references, and graph structures extracted from source code.

## Look here to
- validate the structure of a knowledge JSON document for a component
- determine if a given JSON blob represents component knowledge or symbol references
- understand the required fields for `ComponentInfo` when parsing knowledge
- see how symbol descriptions are processed from raw input data
- find the path normalization logic used for file keys
- check the rules for permissive validation in knowledge documents

## Not here
- The actual extraction logic for knowledge or symbols (e.g., `code/extract-knowledge.md` or `code/extract-symbols` tasks).
- The definition of the `ComponentInfo` name or `doc_path` content.
- The specific implementation of `VectorInfo` beyond its structure.

## How it works
### Parsing Symbols
1. Input `data` (Dict) is passed to `parse_symbols`.
2. `SymbolsDoc.model_validate(data)` is called to validate against the `SymbolsDoc` schema.
3. The resulting `SymbolsDoc` object is returned.

### Parsing Component Knowledge
1. Input `data` (Dict) is passed to `parse_component`.
2. `ComponentDoc.model_validate(data)` is called to validate against the `ComponentDoc` schema.
3. The resulting `ComponentDoc` object is returned.

### Path Key Generation
1. `file_key(path)` normalizes a path by replacing backslashes, removing anchors (`#`), and stripping `./` prefixes, while preserving extensions.
2. `path_key(path)` calls `file_key(path)` and then uses a regex (`_EXT_RE`) to strip any file extension, creating a canonical key shared across code and documentation.
3. `relative_key(path, root)` calculates the `path_key` of `path` relative to a specified `root` directory, provided it does not navigate above the root.

## Changing it
### Modifying Symbol Field Handling
1. Adjust the logic within `Symbol._text` validator if how `None` or non-string types are converted to strings needs changing.
2. Update `Symbol._params` validator if the expected structure of parameter lists (string vs. dict) changes.
3. Ensure any changes to `Symbol` fields are reflected in the consuming extraction tasks.

### Changing Path Normalization Rules
1. Modify the regex in `_EXT_RE` if the definition of a file extension needs to change.
2. Adjust the logic in `file_key` if handling of `@ROOT` or `./` prefixes needs alteration.
3. Update `_NON_CODE_EXTS` if new file types should be treated as non-code assets.

## Contracts & pitfalls
- Validation is permissive: unknown fields in `_Loose` models are kept.
- `component.source_path` (or `source_path` in `SymbolsDoc`) must not be empty.
- `Symbol.name` must not be empty.
- `Symbol._text` validator converts lists/tuples into space-separated strings, which might lose structural information.
- `Symbol._params` validator expects parameters to be either a dictionary or a list/tuple that can be parsed into a dictionary.
- `path_key` strips extensions, meaning `code_first` must be used to differentiate between files with the same base name but different extensions.

## Configuration
No configuration.
