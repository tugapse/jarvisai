# Knowledge Sources (`src/ai/modules/knowledge/sources.py`)

This file is responsible for defining the structure of knowledge sources and providing logic to parse and merge source entries from various configurations into a unified list of `SourceSpec` objects.

## Look here to
- how to parse a single configuration entry (string or dict) into a `SourceSpec`
- how to merge multiple lists of source entries from different origins (config, CLI, etc.)
- what the `SourceSpec` structure requires for an entry to be valid
- how to determine the list of source IDs an agent is permitted to access (`agent_allowed_sources`)

## Not here
- The definition of source kinds (`auto`, `knowledge`, `docs`, `symbols`): defined as a tuple constant (`SOURCE_KINDS`).
- The specific configuration keys used in `config.json` or the pipeline JSON: these are external inputs to `resolve_sources`.
- The implementation details of the `ingest_knowledge` tool or server API: these are external data feeds.

## How it works
### Resolving Merged Sources
1. `resolve_sources` iterates through provided `groups` of source entries.
2. For each `entry` in a `group`, `parse_source_entry` is called to convert it into a `SourceSpec`.
3. If `spec` is invalid or its `path` is already in `seen_paths`, the entry is skipped.
4. If the `spec.id` is already in `seen_ids`, a unique, suffixed ID is generated (e.g., `id-2`).
5. The unique `spec` is added to the output list `out`, and its path and ID are recorded in `seen_paths` and `seen_ids`.

### Determining Agent Visibility
1. `agent_allowed_sources` checks if `agent_config` is provided.
2. If provided, it retrieves the value associated with the "knowledge" key.
3. If the value is a string, it is converted to a list containing that string.
4. The resulting list of allowed source IDs is returned, or `None` if no knowledge configuration is present.

## Changing it
### Modifying Path Resolution Behavior
1. Change logic within `parse_source_entry` to alter how relative paths are resolved against `base_dir`.
2. Update the logic handling paths starting with `@ROOT` in `parse_source_entry`.
3. Ensure any changes to path handling are tested against the expected behavior of `os.path.normpath` and `os.path.abspath`.

### Changing Source ID Generation Logic
1. Modify the ID collision resolution loop within `resolve_sources`.
2. Adjust the suffixing logic (e.g., changing from `n=2` to another starting value).
3. Ensure that the `SourceSpec` constructor is used correctly when a new ID is generated.

## Contracts & pitfalls
- Paths in `SourceSpec` must be absolute after `parse_source_entry` completes, resolving against `base_dir` or `os.getcwd()`.
- Duplicated paths are rejected; the first encountered entry for that path is kept.
- Duplicated IDs are resolved by appending a numerical suffix (`-2`, `-3`, etc.) to the original ID.
- `parse_source_entry` defaults to "auto" kind if the provided kind is unrecognized, logging a warning via `ai.functions.log`.
- `agent_allowed_sources` returns `None` if the agent configuration lacks a "knowledge" key, meaning the agent sees all sources defined in the pipeline.

## Configuration
No configuration.
