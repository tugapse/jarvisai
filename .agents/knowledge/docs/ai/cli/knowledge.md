## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **knowledge** | [ai/cli/knowledge.py](/ai/cli/knowledge.py) |

This component provides the command-line interface (CLI) functionality for building, managing, and querying the project knowledge base. Its primary responsibility is to orchestrate the process of generating structured knowledge (JSON and Markdown documentation) from source files within a project directory, allowing agents to reference this context.

It acts as a high-level controller within the application architecture, interfacing with the knowledge building logic found in [ai/modules/knowledge/builder.md] and managing the persistence and retrieval of this knowledge via [ai/modules/knowledge/registry.md]. It exposes subcommands for building, listing, forgetting sources, and querying the accumulated knowledge across projects.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `register(subparsers, parent)` | Function | Registers the `knowledge` command and its subcommands (`build`, `list`, `forget`, `query`) with the main parser. |
| `_JoinMessage(argparse.Action)` | Class | Custom argparse action that collects multiple input words into a single message string for the `query` command. |
| `_kinds_arg(value: str)` | Function | Custom type checker for argparse that parses comma-separated kind strings (e.g., "docs,knowledge") into a list. |
| `add_legacy(parser)` | Function | Adds legacy command-line arguments to a parser for backward compatibility. |
| `registry_command(prog, args, directory_manager)` | Function | Handles the `list` and `forget` subcommands, interacting with the knowledge registry. |
| `build(prog, args, directory_manager)` | Function | Handles the `build` subcommand, previewing, confirming, and executing the knowledge generation process. |
| `confirm(question: str, ask=input, interactive=None)` | Function | Prompts the user with a question and requires a 'y' or 'yes' confirmation, respecting terminal availability. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The component uses `argparse` to define a complex CLI structure. The `build` function first calls a `service.preview()` method to determine which files need processing. If files are found, it prompts the user for confirmation (unless `--yes` is used). If confirmed, it executes `service.build()`, which iteratively processes files, generating knowledge and documentation, and then renders the final report. The `registry_command` reads and writes state to the knowledge registry based on CLI flags.
- **Side Effects:** The code interacts with the filesystem (reading source files, writing knowledge/docs via the service layer), spawns processes implicitly through the underlying LLM interaction (if available), and interacts with standard input/output for user prompts (`confirm`, `registry_command`).
- **Error Handling:** It catches general `Exception` during preview and build phases, reporting errors via `func.error` and exiting with a non-zero status code. The `confirm` function handles `EOFError` and `KeyboardInterrupt`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `argparse`, `os`, `sys`
- **Internal:** [ai/cli/base.py](/ai/cli/base.md), [ai/cli/knowledge_view.py](/ai/cli/knowledge_view.md), [ai/color.py](/ai/color.md), [ai/functions.py](/ai/functions.md), [ai/agents/chat_ui/renderer.py](/ai/agents/chat_ui/renderer.md), [ai/modules/knowledge/builder.py](/ai/modules/knowledge/builder.md), [ai/modules/knowledge/registry.py](/ai/modules/knowledge/registry.md)
