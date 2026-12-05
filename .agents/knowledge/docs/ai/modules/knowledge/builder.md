## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| KnowledgeBuilder | /src/ai/modules/knowledge/builder.py |

This component is responsible for orchestrating the generation of project knowledge artifacts—documentation, component knowledge, and symbol references—from source code files. It mimics the functionality of a shell engine by processing files one by one, generating structured outputs for different knowledge types based on configuration.

It serves as the core processing engine within the application architecture. It utilizes configuration derived from [ai/modules/knowledge/registry.md] to determine which files to process and how to structure the output. It relies heavily on LLM interaction via [ai/functions.md] to perform the actual content generation for each file.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `parse_kinds()` | Function | Parses a string or list of kinds (e.g., 'docs,knowledge') into a list of valid kinds. Raises `ValueError` for unknown kinds. |
| `resolve_build_config()` | Function | Determines the complete build configuration (`BuildConfig`) for a project, prioritizing explicit overrides over registry settings and defaults. |
| `export_outputs()` | Function | Copies generated knowledge folders (docs, knowledge, symbols) into a specified export directory, handling additions and deletions. |
| `KnowledgeBuilder` | Class | Manages the scanning, planning, execution, and state tracking for knowledge generation across a project. |
| `KnowledgeService` | Class | Provides a high-level interface for interacting with the builder, handling configuration resolution, execution, and output registration. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `KnowledgeBuilder` first scans source files based on configuration (`scan()`). It then uses `plan()` to determine which files need processing based on state (`file_status`) or explicit input. For each file, it constructs a detailed prompt using `build_messages()`, which includes the source code, related files (via `related_files`), and the manifest. The LLM call is executed, and the output is cleaned and validated against schema rules before being saved to the appropriate target path.
- **Side Effects:** The code interacts extensively with the filesystem (reading source files, writing state files like `.state.json`, and writing final outputs to configured directories). It also spawns external processes to interact with Git (`_git_ignored`, `git_changed`).
- **Error Handling:** It implements retry logic (`max_retries`) for LLM calls. Output validation (`validate_output`) checks for JSON structure and schema compliance, falling back to JSON repair (`_repair_json`) if necessary.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `filecmp`, `hashlib`, `json`, `os`, `re`, `shutil`, `subprocess`, `threading`, `time`, `dataclasses`, `typing`.
- **Internal:** [ai/functions.md], [ai/modules/knowledge/json_repair.md], [ai/modules/knowledge/registry.md], [ai/modules/knowledge/schema.md], [ai/modules/knowledge/sources.md], [ai/services/directory_manager.md], [ai/chat/chat.py], [ai/core/llms/base_llm.py], [ai/tools/tool_registry.py].
