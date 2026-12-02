## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| KnowledgeRegistry | /src/ai/modules/knowledge/registry.py |

This component provides a thread-safe, persistent registry for tracking knowledge sources associated with different projects. Its primary responsibility is to manage a centralized JSON file (`projects.json`) that maps project identifiers to a list of configured knowledge sources and their build metadata. This allows the system to maintain a global view of which data sources are relevant for any given project without needing to pass configuration repeatedly.

The `KnowledgeRegistry` acts as a persistent data service layer within the application architecture. It interfaces with the file system to load and save state, providing methods to register, retrieve, and modify the configuration for specific projects. It relies on utilities from [ai/functions.md](/ai/functions.md) for root directory resolution and uses [ai/modules/knowledge/sources.md](/ai/modules/knowledge/sources.md) to handle structured source specifications.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `default_registry_path()` | Function | Determines the absolute path for the knowledge registry JSON file, falling back to `~/Ai/system/knowledge/projects.json` if root directory resolution fails. |
| `project_key(project: str)` | Function | Converts a human-readable project path string into a normalized, absolute path string suitable for use as a dictionary key. |
| `project_slug(project: str)` | Function | Generates a unique, filesystem-friendly slug for a project based on its path, formatted as `<name>-<hash8>`. |
| `KnowledgeRegistry` | Class | Manages the loading, saving, and manipulation of the project knowledge registry data. |
| `KnowledgeRegistry.__init__(path: Optional[str] = None)` | Method | Initializes the registry, setting the storage path either to the provided argument or to the default path. |
| `KnowledgeRegistry.projects()` | Method | Returns a copy of the entire registry data dictionary. |
| `KnowledgeRegistry.get(project: str)` | Method | Retrieves the configuration dictionary for a specific project, returning a default empty structure if the project is not found. |
| `KnowledgeRegistry.sources(project: str)` | Method | Retrieves the list of configured knowledge sources for a project, converting raw dictionary entries into `SourceSpec` objects. |
| `KnowledgeRegistry.build_config(project: str)` | Method | Retrieves a copy of the build configuration dictionary for a specific project. |
| `KnowledgeRegistry.add_sources(project: str, specs: Iterable[SourceSpec])` | Method | Registers new knowledge sources for a project. It updates existing entries or adds new ones, ensuring idempotency based on path and ID. |
| `KnowledgeRegistry.remove_source(project: str, source_id: str)` | Method | Removes a source from a project's registry based on its unique ID, returning `True` if a source was removed. |
| `KnowledgeRegistry.set_build_config(project: str, **values: Any)` | Method | Updates or merges key/value pairs into the build configuration for a specified project. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The registry uses an atomic write pattern: data is loaded, modified in memory, written to a temporary file, and then atomically replaced over the main file using `os.replace`. All read/write operations are guarded by a `threading.RLock` to ensure thread safety. Source registration handles merging, ensuring that if a source path/ID already exists, it is not duplicated, while allowing replacement if necessary.
- **Side Effects:** Reads from and writes to the filesystem via `self.path` (which defaults to a location under `~/Ai/system/knowledge/projects.json`).
- **Error Handling:** The `_load` method catches `FileNotFoundError` and general exceptions during JSON loading, logging an error via `func.error` and returning an empty dictionary to prevent application crashes due to corrupted or missing files.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `hashlib`, `json`, `os`, `re`, `threading`, `time`, `typing`
- **Internal:** [ai/functions.md](/ai/functions.md), [ai/modules/knowledge/sources.md](/ai/modules/knowledge/sources.md)
