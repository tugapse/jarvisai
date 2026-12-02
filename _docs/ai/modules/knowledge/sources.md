## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **sources.py** | [src/ai/modules/knowledge/sources.py](/src/ai/modules/knowledge/sources.py) |

This component is responsible for defining, parsing, and resolving the various sources from which knowledge can be ingested into the system. It abstracts the complexity of source definition, allowing knowledge to be specified via configuration files, command-line arguments, or runtime inputs. Its primary function is to convert raw configuration entries (strings or dictionaries) into structured `SourceSpec` objects.

This module acts as a core data ingestion utility within the knowledge pipeline. It sits upstream of the actual knowledge processing logic, providing a curated list of valid knowledge sources. It interacts with other components like [ai/functions.py](/ai/functions.md) for logging and relies on the structure defined by the `SourceSpec` dataclass to feed subsequent pipeline stages.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `SourceSpec` | Class | A frozen data structure representing a single, resolved knowledge source, containing an ID, absolute path, and kind. |
| `_slug` | Function | Converts arbitrary text into a URL-friendly slug format, suitable for use as a unique identifier. |
| `parse_source_entry` | Function | Converts a raw configuration entry (string or dict) into a validated `SourceSpec`, handling path resolution and type checking. |
| `resolve_sources` | Function | Merges and deduplicates source entries provided from multiple input groups, ensuring path uniqueness and handling ID collisions. |
| `agent_allowed_sources` | Function | Filters a list of potential sources to return only those explicitly allowed for a given agent configuration, or `None` if no restriction is set. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The system iterates through provided source groups, using `parse_source_entry` to normalize each entry into a `SourceSpec`. `resolve_sources` manages deduplication by tracking seen paths and IDs, applying suffixing to IDs if collisions occur. Path resolution handles user expansion (`~`) and special root markers (`@ROOT`).
- **Side Effects:** Interacts with the filesystem via `os.path.expanduser`, `os.path.isabs`, `os.path.join`, and `os.path.normpath` to resolve paths. It also calls `ai/functions.py` for logging warnings.
- **Error Handling:** `parse_source_entry` logs warnings via `func.log` if an entry is not a string or dictionary, or if it lacks a path. It also warns if an unknown `kind` is provided, defaulting to `"auto"`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `os`, `re`, `dataclasses`, `typing`
- **Internal:** [ai/functions.py](/ai/functions.md)
