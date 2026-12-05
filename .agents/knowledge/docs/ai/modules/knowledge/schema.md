# Knowledge Schema (`src/ai/modules/knowledge/schema.py`)

This file defines the Pydantic data models used to structure and validate knowledge artifacts derived from source code, including component metadata, symbol references, and graph structures.

## Look here to
- validate the structure of a knowledge JSON document for a component
- validate the structure of a symbol reference JSON document
- implement logic to distinguish between knowledge JSON and symbol JSON files
- understand how path normalization (`file_key` and `path_key`) is performed for artifact keys
- modify the validation rules for `ComponentInfo` or `Symbol` fields
- use `parse_symbols` or `parse_component` to load validated data

## Not here
- The specific content extraction logic: this file only defines the *schema* for data produced by `code/extract-knowledge` or `code/extract-symbols`.
- The actual knowledge retrieval or graph traversal logic: this file only defines the data structures.
- The definition of `ComponentInfo` or `Symbol` fields: their signatures and descriptions are available elsewhere.

## How it works
### Validating Component Knowledge
1. Input data (Dict) is passed to `parse_component`.
2. `ComponentDoc.model_validate(data)` is called, which validates the data against the `ComponentDoc` schema.
3. The function returns a validated `ComponentDoc` object.

### Validating Symbol References
1. Input data (Dict) is passed to `parse_symbols`.
2. `SymbolsDoc.model_validate(data)` is called, which validates the data against the `SymbolsDoc` schema.
3. The function returns a validated `SymbolsDoc` object.

### File Type Identification
1. `looks_like_component(data)` checks if the input dictionary contains a `component` key whose value is a dictionary.
2. `looks_like_symbols(data)` checks if the input dictionary contains a `symbols` list and a `source_path` string, while ensuring no `component` key exists.

### Path Key Generation
1. `file_key(path)` normalizes a path by replacing backslashes with forward slashes, stripping prefixes like `@ROOT` and `./`, and removing duplicate slashes, while preserving the file extension.
2. `path_key(path)` calls `file_key(path)` and then uses a regex (`_EXT_RE`) to strip any file extension, creating a canonical key shared across code, knowledge, and documentation.
3. `relative_key(path, root)` calculates the `path_key` of `path` relative to `root`, provided the path does not navigate above the root directory.

## Changing it
### Modifying Component Metadata Structure
1. Update the fields within `ComponentMeta` (e.g., add a new list field).
2. Ensure any downstream consumers relying on the old structure are updated to handle the new field.
3. If the new field requires specific validation, add a `@field_validator` to `ComponentMeta`.

### Altering Symbol Parsing Logic
1. Modify the logic within `Symbol._text` or `Symbol._params` to change how `None` or complex types are serialized into strings.
2. If the input format for `params` changes (e.g., moving from list of dicts to a simple dict), update `Symbol._params`.

### Changing Path Normalization Rules
1. Adjust the regex in `_EXT_RE` if the definition of a file extension needs to change.
2. Modify the logic in `file_key` if path prefixes (like `@ROOT`) or traversal rules need alteration.

## Contracts & pitfalls
- `ComponentInfo.source_path` must not be empty; `_not_empty` validator enforces this.
- `Symbol.name` must not be empty; `_name_not_empty` validator enforces this.
- Validation is permissive: unknown fields in `_Loose` models are kept.
- `Symbol` fields like `id`, `label`, `parent`, etc., default to empty strings or lists if `None` is encountered during parsing, due to `_text` and `_text_list` validators.
- `path_key` strips extensions, meaning `card.component.html` and `card.component.ts` will resolve to the same key (`card.component`) if they share a base name.
- `code_first` dictates that code files take precedence over non-code extensions when names conflict.

## Configuration
No configuration.
