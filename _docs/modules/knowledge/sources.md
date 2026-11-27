## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **Knowledge Sources Manager** | [modules/knowledge/sources.py](/modules/knowledge/sources.py) |

This component is responsible for defining, parsing, and aggregating all potential sources of knowledge for the AI system. It abstracts how knowledge is acquired, allowing sources to be defined via configuration files (`config.json`), pipeline arguments (`--knowledge`), or dynamically during runtime via tools or APIs. Its primary responsibility is to transform raw configuration entries—which can be simple path strings or structured dictionaries—into standardized, usable `SourceSpec` objects.

This module acts as a critical data ingestion layer within the broader knowledge pipeline. It sits upstream of any actual knowledge retrieval services, providing a unified list of known data locations. It interacts with the system's logging mechanism via `ai.functions` and provides interfaces for agents to query which sources are permissible based on their configuration, linking into the overall pipeline flow managed by components like [ai.functions](/ai/functions.py).

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `SourceSpec` | Class | A frozen data structure holding the unique ID, absolute path, and kind of a defined knowledge source. |
| `_slug` | Function | Converts arbitrary text into a URL-friendly, slugified string suitable for use as a unique identifier. |
| `parse_source_entry` | Function | Converts a raw configuration entry (string or dict) into a `SourceSpec`, handling path resolution and validation. |
| `resolve_sources` | Function | Aggregates and merges multiple lists of source entries from various origins, ensuring path uniqueness and handling ID collisions by appending suffixes. |
| `agent_allowed_sources` | Function | Filters the list of all available source IDs to return only those permitted for a specific agent, based on the agent's configuration. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system iterates through provided groups of source entries. `parse_source_entry` normalizes paths (handling `@ROOT` prefixes and relative resolution against `base_dir`) and validates the source kind. `resolve_sources` maintains sets of seen paths and IDs to enforce uniqueness; if an ID collision occurs, it automatically generates a suffixed ID (e.g., `id-2`).
- **Side Effects:** Reads from the filesystem via `os.path.abspath` and `os.path.isabs` during path normalization. It logs warnings via `ai.functions.log` when entries are invalid or unknown kinds are encountered.
- **Error Handling:** Invalid entries (non-string/non-dict) are logged as warnings and skipped. Entries missing a path are also logged and skipped. Unknown `kind` values default to `"auto"`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `re`, `dataclasses`, `typing`
- **Internal:** [ai.functions](/ai/functions.py)