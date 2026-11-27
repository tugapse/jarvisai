## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| KnowledgeRegistry | /modules/knowledge/registry.py |

This component provides a thread-safe, persistent registry for tracking knowledge sources and build configurations associated with different projects. Its primary responsibility is to manage a centralized JSON file (`projects.json`) that maps project identifiers to their specific knowledge metadata, ensuring that knowledge source definitions do not need to be passed repeatedly across the application.

This registry acts as a critical state management service within the application's knowledge subsystem. It interfaces with the filesystem to persist state, allowing other modules, such as those dealing with knowledge ingestion or execution, to retrieve project-specific configurations via methods like `get()` or `sources()`. It relies on `ai.functions` for determining the root directory.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `default_registry_path()` | Function | Determines and returns the absolute path to the default projects registry JSON file, falling back to `~/Ai/system/knowledge/projects.json` if root directory retrieval fails. |
| `project_key(project: str)` | Function | Converts a user-provided project path string into a normalized, absolute, and canonical key suitable for use in the registry dictionary. |
| `project_slug(project: str)` | Function | Generates a standardized, filesystem-safe slug for a project based on its path, incorporating a short SHA1 hash for uniqueness. |
| `KnowledgeRegistry` | Class | Manages the loading, saving, and querying of project knowledge metadata from a JSON file. |
| `KnowledgeRegistry.__init__(path: Optional[str] = None)` | Method | Initializes the registry, setting the path to the provided value or using `default_registry_path()`. |
| `KnowledgeRegistry.projects()` | Method | Returns a copy of the entire registry data dictionary. |
| `KnowledgeRegistry.get(project: str)` | Method | Retrieves the metadata dictionary for a specific project, returning a default empty structure if the project is not found. |
| `KnowledgeRegistry.sources(project: str)` | Method | Retrieves all registered knowledge sources for a project, converting raw dictionary entries into `SourceSpec` objects. |
| `KnowledgeRegistry.build_config(project: str)` | Method | Retrieves a copy of the build configuration dictionary for a specified project. |
| `KnowledgeRegistry.add_sources(project: str, specs: Iterable[SourceSpec])` | Method | Registers new knowledge sources for a project. It merges sources, replacing existing ones if IDs match, and filters out memory-based sources. |
| `KnowledgeRegistry.remove_source(project: str, source_id: str)` | Method | Removes a source from a project's registry entry based on its unique ID, returning `True` if a source was removed. |
| `KnowledgeRegistry.set_build_config(project: str, **values: Any)` | Method | Updates or sets specific key/value pairs within a project's build configuration, returning the updated configuration dictionary. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The registry uses an atomic write pattern (`_save`) involving writing to a temporary file and then using `os.replace` to ensure data integrity during writes. All read and write operations are protected by a `threading.RLock` (`_LOCK`) to guarantee thread safety. Updates are performed via a callback function passed to `_update`, which modifies the entry in memory before saving the entire structure.
- **Side Effects:** Reads and writes to the filesystem (`self.path`) are performed via `open()` and `os.replace()`. It also interacts with `func.get_root_directory()` to determine the default path.
- **Error Handling:** The `_load` method explicitly catches `FileNotFoundError` and general exceptions during file reading, logging errors via `func.error()` and returning an empty dictionary upon failure.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `hashlib`, `json`, `os`, `re`, `threading`, `time`, `typing`
- **Internal:** [ai.functions](/ai/functions.py), [ai.modules.knowledge.sources.SourceSpec](/ai/modules/knowledge/sources.py)