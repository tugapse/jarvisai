## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| KnowledgeBuilder | /src/ai/modules/knowledge/builder.py |

This component is the core engine responsible for generating comprehensive documentation and structured knowledge artifacts for a project based on its source code. It orchestrates the process of scanning source files, determining which files need updating based on state, and invoking an LLM to generate content for both Markdown documentation (`docs`) and structured JSON knowledge components (`knowledge`).

It serves as the primary builder service within the application architecture. It relies on configuration derived from `KnowledgeService` to define project scope, output locations, and processing modes. It interacts heavily with state management (`.state.json`) to ensure idempotent and incremental builds, and it uses `KnowledgeRegistry` to manage project metadata.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `BuildConfig` | Class | Holds the configuration settings for a project build, including source roots, output directories, and file extensions. |
| `KnowledgeBuilder` | Class | Manages the entire build lifecycle: scanning, planning, executing LLM calls, and saving state. |
| `KnowledgeService` | Class | High-level interface for CLI/Agent interaction, responsible for resolving build configurations and running the `KnowledgeBuilder`. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `KnowledgeBuilder` first scans the source directory based on configuration (`scan`). It then determines which files are "missing," "outdated," or "changed" using file hashing and state comparison (`file_status`). The `plan` method aggregates these decisions into a queue. For each file/kind pair, it constructs a detailed prompt, including the source content, related files (derived via `related_files`), and the manifest, before calling the LLM via `llm_call`. The output is cleaned and validated against schema/length constraints before being written to disk.
- **Side Effects:** Reads source files from the filesystem, reads/writes state files (`.state.json`), executes external `git` commands, and interacts with the filesystem to write output files (`.md` and `.json`).
- **Error Handling:** Catches `OSError` during file operations. LLM calls are wrapped in a retry loop (`max_retries`) with logic to append rejection feedback to the prompt if validation fails (`validate_output`).

## 4. Dependencies & Configuration
**Environment & Configuration:**
- `KNOWLEDGE_EXTENSIONS` — Defines which file extensions should be processed; if unset, defaults to processing all text files.

**Module Dependencies:**
- **Standard/External:** `hashlib`, `json`, `os`, `re`, `subprocess`, `tempfile`, `threading`, `time`, `dataclasses`, `typing`.
- **Internal:** [ai.functions](/ai/functions.md), [ai.modules.knowledge.registry](/ai/modules/knowledge/registry.md), [ai.modules.knowledge.schema](/ai/modules/knowledge/schema.md), [ai.modules.knowledge.sources](/ai/modules/knowledge/sources.md), [ai.services.directory_manager](/ai/services/directory_manager.md), [ai.chat.chat](/ai/chat/chat.md), [ai.core.llms.base_llm](/ai/core/llms/base_llm.md), [ai.direct](/ai/direct.md).
