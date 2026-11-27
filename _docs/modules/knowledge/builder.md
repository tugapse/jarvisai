## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **KnowledgeBuilder** | [modules/knowledge/builder.py](/modules/knowledge/builder.py) |

The `KnowledgeBuilder` class is the core engine responsible for generating project documentation (`docs`) and structured knowledge components (`knowledge`) from source files. It orchestrates the process of reading source code, determining which files need processing based on configuration and state, and invoking an LLM to produce the required artifacts for each file.

This component sits at the heart of the knowledge extraction pipeline, acting as a bridge between the raw source tree and the structured knowledge store. It utilizes configuration settings to define scope (extensions, output directories) and manages state via `.state.json` files to ensure idempotent and resumable builds, coordinating tasks like code documentation and component extraction.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `KnowledgeBuilder.__init__` | Constructor | Initializes the builder with configuration, LLM interface, and progress/cancellation handlers. |
| `KnowledgeBuilder.scan` | Method | Traverses the source root to find all relevant files based on configuration, filtering out ignored, binary, or oversized files. |
| `KnowledgeBuilder.file_status` | Method | Determines the current state of a file's generated output (ok, missing, outdated, error) by comparing source SHA with stored state. |
| `KnowledgeBuilder.plan` | Method | Determines the list of source files that need processing based on the specified mode (`changed`, `all`, `missing`, etc.). |
| `KnowledgeBuilder.run` | Method | Executes the full build process, iterating over planned files and generating both documentation and knowledge components. |
| `KnowledgeService.build_config` | Method | Resolves the complete `BuildConfig` for a given project, prioritizing command-line overrides over registry settings. |
| `KnowledgeService.status` | Method | Runs a build process in a read-only mode to report the coverage status of the project's knowledge. |
| `KnowledgeService.build` | Method | Executes the full knowledge building process for a project, managing concurrency and state updates. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The builder operates by first scanning the source tree, then planning which files meet the criteria of the requested mode (e.g., changed or missing). For each file, it generates a comprehensive prompt including the source content, related files (via `related_files`), and a manifest of targets. It then iteratively calls an LLM via `llm_call`, validates the output (checking for valid JSON structure for knowledge or minimum length for docs), and updates the state file upon success or failure.
- **Side Effects:** The code extensively interacts with the filesystem: reading source files, writing output files (`.md`, `.json`), reading/writing state files (`.state.json`), and executing external processes (`git`).
- **Error Handling:** Errors are caught during LLM calls, which trigger a retry mechanism up to `max_retries`. Output validation (`validate_output`) checks for empty content, JSON validity, and schema compliance for knowledge components. Build failures are recorded in the state file.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `hashlib`, `json`, `os`, `re`, `subprocess`, `tempfile`, `threading`, `time`, `dataclasses`, `typing`.
- **Internal:** `ai.functions` (as `func`), `ai.modules.knowledge.registry` (as `KnowledgeRegistry`, `project_key`, `project_slug`), `ai.modules.knowledge.schema` (as `looks_like_component`, `parse_component`), `ai.modules.knowledge.sources` (as `SourceSpec`), `ai.direct` (used in `default_llm_call`), `ai.chat.chat` (as `ChatRoles`), `ai.core.llms.base_llm` (as `BaseModel`), `ai.services.directory_manager` (as `DirectoryManager`).