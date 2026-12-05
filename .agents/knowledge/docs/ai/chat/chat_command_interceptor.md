# ChatCommandInterceptor (`src/ai/chat/chat_command_interceptor.py`)

This file manages the interception and execution of specific commands within an active chat session, such as saving, loading, and listing sessions.

## Look here to
- How to implement a custom command handler for an extra command?
- Where is the logic for converting a raw session name into a valid filename?
- How to trigger the session saving mechanism from within the chat flow?
- What commands are available to the user in the chat interface?
- How does the interceptor hook into the chat event system?

## Not here
- The core logic for chat message processing: handled by [ai/chat/chat.md](/ai/chat/chat.md).
- The definition of available colors and styling: found in [ai/color.md](/ai/color.md).
- The underlying functions for outputting messages: provided by [ai/functions.md](/ai/functions.md).

## How it works
### Command Execution Flow
1. The `ChatCommandInterceptor` is initialized and registers the `run` method to listen for `Chat.EVENT_COMMAND_STARTED` on the attached `Chat` object.
2. When a command is received, `run(command_text)` splits the input into parts.
3. It checks the first part (`command`):
    - If it is "/save" or "/load", it calls `_session_name` to validate/format the name, and then executes `save_session` or `load_session` accordingly.
    - If it is "/list", `list_sessions` is called to display saved files.
    - If it matches an entry in `self.extra_commands`, `handle_extra_command` is called.
    - Otherwise, an "Unknown command" warning is issued.
4. Regardless of the command outcome, `self.chat.terminate_command()` is called in the `finally` block.

### Session Saving Flow
1. `save_session(filename)` ensures the `self.root_folder` exists using `os.makedirs(..., exist_ok=True)`.
2. It opens the file path (`os.path.join(self.root_folder, filename)`) for writing.
3. It serializes `self.chat.messages` using `json.dump` and outputs an "=== Session saved ===" INFO message.

### Session Loading Flow
1. `load_session(filename)` first checks if the file exists in `self.root_folder`. If not, it warns and exits.
2. If the file exists, it reads the JSON content into `self.chat.messages`.
3. It initializes `ConsoleChatReader(filename)` and iterates over the loaded messages, printing each one using `reader._print_chat(message)`.
4. It outputs an "=== Session loaded ===" WARNING message.

## Changing it
### Adding a new built-in command (e.g., "/clear")
1. Add the command string (e.g., "/clear") to the `COMMANDS` tuple in `ChatCommandInterceptor`.
2. Implement the specific logic for this command in a new method on `ChatCommandInterceptor`.
3. Update the `run` method to check for the new command and call the new handler method.

### Integrating a custom command
1. Define the command string in the `extra_commands` list during the initialization of `ChatCommandInterceptor`.
2. Implement the logic in `handle_extra_command(command)` by overriding the method and removing the `NotImplementedError` raise.
3. Ensure the command handler logic correctly interacts with `self.chat` or other necessary components.

## Contracts & pitfalls
- Session names must be converted to filenames using `_session_name`, which strips directories and appends `.json` if missing.
- The `load_session` method relies on `ConsoleChatReader` to correctly render the messages after loading.
- The `run` method wraps all command execution in a `try...except` block, meaning any unhandled exception in command logic will result in an error log via `func.error`.
- `handle_extra_command` must be overridden if a custom command is registered, otherwise, it raises `NotImplementedError`.

## Configuration
No configuration.
