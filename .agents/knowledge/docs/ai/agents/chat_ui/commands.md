# Chat UI Commands (`src/ai/agents/chat_ui/commands.py`)

This file defines the core slash commands available in the agent chat UI, handling UI state changes, configuration toggles, and interaction with session and memory management.

## Look here to
- How do I list or switch between saved sessions using `/resume`?
- Where is the logic to toggle the display of agent reasoning thoughts?
- How can I programmatically switch the active model configuration via `/model`?
- What is the flow for loading custom pipeline shortcuts defined in JSON files?
- How do I interact with the long-term memory system using `/memory`?
- What are the available commands and keyboard shortcuts for the chat UI?

## Not here
- The definition of the `AgentChatApp` interface: see [ai/agents/chat_ui/app.md](/ai/agents/chat_ui/app.md).
- The rendering logic for displaying command help or memory details: see [ai/agents/chat_ui/renderer.md](/ai/agents/chat_ui/renderer.md).
- The implementation details of session persistence: see [ai/agents/session_manager.md](/ai/agents/session_manager.md).
- The structure of pipeline JSON files: see [ai/services/directory_manager.md](/ai/services/directory_manager.md).

## How it works
### Command Execution Flow
1. A user inputs a command (e.g., `/help` or `/memory search TEXT`).
2. The command is routed to the appropriate handler defined in `COMMANDS` (e.g., `_memory`).
3. The handler executes logic based on the argument (`arg`).
4. State changes (like switching pipeline via `_pipeline`) may occur, potentially returning a boolean indicating a switch.
5. If a pipeline switch occurs and there is subsequent text input (`arg.strip()` is true), the `_shortcut_handler` submits that text as a message to the current pipeline.

### Pipeline Shortcut Loading Flow
1. `pipeline_shortcuts()` iterates through system and user pipeline directories using `DirectoryManager`.
2. It reads and parses JSON files, collecting `command` and `description` keys into a `found` dictionary, keyed by pipeline name.
3. It iterates through `found`, normalizing the command name using `_normalize_command`.
4. If the normalized command is valid, not a built-in command, and not already registered, a `Command` object is created using `_shortcut_handler(name)` and added to the return dictionary.

### Memory Interaction Flow
1. The `_memory` handler checks if `ltm` (the orchestrator's vector memory) exists.
2. It partitions the argument (`arg`) into an `action` (e.g., "search", "show") and `rest`.
3. Based on `action`, it calls the appropriate method on `ltm` (`list_memories`, `search`, `get_memory`, `forget`, `restore`, `conflict_groups`).
4. Results are rendered using `view.render_list` or `view.render_detail` from [ai/modules/vector_memory/memory_view.py](/ai/modules/vector_memory/memory_view.md).

## Changing it
### Adding a new built-in command
1. Define a new handler function matching the signature `handler(app: "AgentChatApp", arg: str) -> None`.
2. Instantiate a `Command` object with the name, help string, and new handler.
3. Add the new `Command` to the `COMMANDS` dictionary.

### Implementing a new pipeline shortcut
1. Create a JSON file in the appropriate pipeline directory (system or user).
2. Define the desired shortcut using the `"command": "/new_shortcut"` key.
3. Ensure the pipeline name is unique and does not conflict with existing built-in commands.
4. The system automatically picks this up via `pipeline_shortcuts()`.

## Contracts & pitfalls
- Built-in commands always take precedence over pipeline shortcuts with the same command name.
- The `_shortcut_handler` relies on `_pipeline` returning `True` to know when to submit the subsequent argument as a message.
- The `_memory` handler assumes `ltm` (vector memory) is available on the orchestrator; if not, it defaults to a disabled state message.
- `_resume` relies on `AgentSessionManager.list_sessions_detailed` returning structured session data.

## Configuration
No configuration.
