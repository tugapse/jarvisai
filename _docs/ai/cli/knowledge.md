## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| knowledge | [/ai/cli/knowledge.py](/ai/cli/knowledge.py) |

This component provides the command-line interface (CLI) functionality for building, listing, and querying the project's accumulated knowledge base. Its primary responsibility is to manage the persistence and retrieval of structured knowledge derived from source code files, allowing agents to interact with the codebase contextually.

It serves as a high-level service layer within the application architecture, orchestrating interactions between the knowledge builder, the knowledge registry, and the agent query pipeline. It integrates with components like [ai/modules/knowledge/builder.md] for generation and [ai/modules/knowledge/registry.md] for state management, while also providing the entry point for the conversational agent via the query mechanism.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| register | Function | Registers the knowledge command structure with the main parser, defining subcommands like `build`, `list`, `forget`, and `query`. |
| _JoinMessage | Class | An `argparse.Action` subclass that collects multiple positional arguments following `ai knowledge query` into a single message attribute (`msg`) for the agent. |
| add_legacy | Function | Adds legacy command-line arguments to the main parser for backward compatibility. |
| registry_command | Function | Handles the `ai knowledge list` and `ai knowledge forget` commands, interacting with the `KnowledgeRegistry` to view or remove registered knowledge sources. |
| build | Function | Handles the `ai knowledge build` command, orchestrating the preview and execution of knowledge generation using the service layer. |
| confirm | Function | Prompts the user for confirmation (y/n) when a build operation requires user consent, respecting terminal availability. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The `build` function first previews the potential changes based on provided options. If confirmation is granted, it then executes the knowledge generation process, utilizing a progress reporting mechanism to update the console in real-time. The `registry_command` fetches the current state from the `KnowledgeRegistry` to display registered sources and their build status.
- **Side Effects:** The code interacts with the filesystem (checking for file existence in `registry_command`), reads from standard input (`confirm` function), and writes to standard output (`func.out` calls, including live progress updates).
- **Error Handling:** The `build` function catches general exceptions during the service call and reports them via `func.error`. The `registry_command` handles cases where a requested source ID for forgetting is not found, exiting with an error code.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `argparse`, `os`, `sys`, `time`
- **Internal:** [ai/cli/base.md] (via `add_command`, `add_actions`), [ai/modules/knowledge/registry.md], [ai/modules/knowledge/builder.md], [ai/functions.md], [ai/color.md], [ai/cli/knowledge_view.md], [ai/agents/chat_ui/renderer.md]
