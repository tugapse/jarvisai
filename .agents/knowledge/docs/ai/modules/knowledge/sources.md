# Knowledge Sources (`src/ai/modules/knowledge/sources.py`)

This file is responsible for defining the structure of knowledge sources and providing logic to parse and merge source entries from various configuration points into a canonical list of `SourceSpec` objects.

## Look here to
- How to convert a raw configuration entry (string or dict) into a `SourceSpec`?
- Where are relative paths resolved against the project root?
- How are duplicate source paths handled when merging multiple configuration groups?
- How to determine the list of source IDs an agent is permitted to use?
- What is the default behavior for an unknown `kind` in a source entry?

## Not here
- The definition of the `working_directory` function: found in [ai/tools/base.md](/ai/tools/base.md).
- The logging mechanism used for warnings: relies on `ai.functions.log`.
- The structure of the pipeline JSON or CLI arguments that feed into `resolve_sources`.

## How it works
### Merging all sources
1. `resolve_sources` iterates through provided `groups` (which can be single entries or iterables).
2. For each `entry` in a group, `parse_source_entry` is called to create a `SourceSpec`.
3. If `parse_source_entry` returns a valid `spec`, it is checked against `seen_paths` and `seen_ids`.
4. If the path is new, the ID is checked against `seen_ids`; if a collision occurs, the ID is suffixed (e.g., `id-2`) until a unique ID is found.
5. The unique `spec` is added to the output list `out`.

### Determining agent allowed sources
1. `agent_allowed_sources` checks if `agent_config` is provided.
2. If provided, it retrieves the value associated with the "knowledge" key.
3. If "knowledge" is present, it is converted to a list of strings and returned; otherwise, `None` is returned.

## Changing it
### Modifying path resolution logic
1. Update `parse_source_entry` to change how paths starting with "@ROOT" are processed.
2. Ensure any changes to path handling are tested against the expected behavior of `os.path.normpath` and `os.path.abspath`.

### Changing ID collision resolution
1. Modify the loop within `resolve_sources` to alter how duplicate IDs are suffixed (e.g., changing the suffix format from `-2` to something else).
2. Verify that the logic correctly updates the `SourceSpec` object when a suffix is applied.

## Contracts & pitfalls
- Paths starting with "@ROOT" are resolved relative to the project root, which is implicitly handled by the logic in `parse_source_entry`.
- Duplicated paths are ignored; the first one encountered in the sequence of groups is kept.
- Duplicated IDs for different paths will receive a numerical suffix (e.g., `id-2`).
- The `kind` field defaults to "auto" if not specified in a dictionary entry.

## Configuration
No configuration.
