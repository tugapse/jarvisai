# Chat UI Commands (`src/ai/agents/chat_ui/commands.py`)

This file defines the core slash commands available in the agent chat UI, handling UI state changes, configuration toggles, and interaction with session and memory management.

## Look here to
- How do I list or switch between saved sessions using `/resume`?
- Where is the logic to toggle the display of agent reasoning thoughts (`/thoughts`)?
- How can I programmatically switch the active pipeline using `/pipeline`?
- What are the available commands and keyboard shortcuts in the chat UI (`/help`)?
- How is long-term memory accessed, searched, or cleared (`/memory`)?
- How do I define custom pipeline shortcuts based on JSON files?

## Not here
- The specific implementation details of session switching are in [ai/agents/session_manager.md](/ai/agents/session_manager.md).
- The rendering logic for displaying command help and memory is in [ai/agents/chat_ui/renderer.md](/ai/agents/chat_ui/renderer.md).
- The structure of the agent pipeline itself is defined in pipeline JSON files read via [ai/services/directory_manager.md](/ai/services/directory_manager.md).

## How it works
### Command Execution Flow
1. User inputs a command (e.g., `/model <config>`) into the chat UI.
2. The command handler (e.g., `_model`) is called with the `AgentChatApp` instance and the argument.
3. The handler executes its logic (e.g., calling `app.switch_model(arg)`).
4. The result is displayed to the user via `app.write()`.

### Pipeline Shortcut Discovery Flow
1. `pipeline_shortcuts()` is called, iterating through system and user pipeline directories using `DirectoryManager`.
2. It reads JSON files, extracting `command` and `description` fields.
3. It normalizes the command name using `_normalize_command` to ensure it matches the regex pattern.
4. If the command is valid and not already defined, a `Command` object is created, linking to `_shortcut_handler(name)`.
5. `_shortcut_handler(pipeline)` wraps the `_pipeline` function, which attempts to switch the pipeline and then submits the remaining argument as a message if the switch was successful.

### Memory Operation Flow
1. User invokes `/memory <action> [args]`.
2. `_memory` checks if `ltm` (vector memory) exists on the orchestrator.
3. Based on the `action` (e.g., "search", "forget"), the appropriate method on `ltm` is called (e.g., `ltm.search(rest, ...)`).
4. Results are rendered using `view.render_list` or `view.render_detail` from [ai/modules/vector_memory/memory_view.md](/ai/modules/vector_memory/memory_view.md).

## Changing it
### Adding a new built-in command
1. Define a new handler function matching the signature `handler(app: "AgentChatApp", arg: str) -> None`.
2. Instantiate a `Command` object using the new handler and its description.
3. Add the new `Command` to the `COMMANDS` dictionary in `src/ai/agents/chat_ui/commands.py`.

### Implementing a new pipeline shortcut
1. Create a JSON file in the system or user pipeline directory.
2. Define the desired shortcut using the `"command": "/new_shortcut"` key.
3. Define the help text using the `"description": "..."` key.
4. The system automatically discovers this via `pipeline_shortcuts()`.

## Contracts & pitfalls
- Handlers must accept `(app: "AgentChatApp", arg: str)` and must use `app.write()` to output to the UI.
- The `_shortcut_handler` relies on `_pipeline` returning `True` to know if it should submit the remaining argument (`arg.strip()`) as a message.
- Pipeline shortcuts are overridden: User pipeline JSONs override system pipeline JSONs, but built-in commands always take precedence over shortcuts.
- Memory operations rely on the presence of `ltm` on the orchestrator; if absent, memory functionality is disabled.

## Configuration
No configuration.
