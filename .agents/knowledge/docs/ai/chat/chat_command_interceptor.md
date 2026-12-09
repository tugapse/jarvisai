# ChatCommandInterceptor (`src/ai/chat/chat_command_interceptor.py`)

This file manages the lifecycle and execution of specific commands within a running chat session, such as saving, loading, and listing sessions.

## Look here to
- How to implement a new custom command that is recognized by the chat session.
- Where to find the logic for converting a raw session name into a valid filename.
- How to trigger the saving or loading of the current chat session state.
- What commands are currently recognized by the interceptor (`/save`, `/load`, `/list`, etc.).

## Not here
- The core logic of the chat session itself: handled by [ai/chat/chat.md](/ai/chat/chat.md).
- The definition of colors used in output: handled by [ai/color.md](/ai/color.md).
- The underlying utility functions like `func.out` or `func.error`: handled by [ai/functions.md](/ai/functions.md).

## How it works
### Command Execution Flow
1. The `ChatCommandInterceptor` is initialized and registers the `run` method to listen for `Chat.EVENT_COMMAND_STARTED` on the attached `Chat` object.
2. When a command starts, `run(command_text)` splits the input into parts.
3. It checks if the first part (`command`) matches predefined commands (`/save`, `/load`, `/list`) or if it is in `self.extra_commands`.
4. If `/save`, `_session_name` is called to validate the name, and `save_session` is executed.
5. If `/load`, `_session_name` is called, and `load_session` is executed (which checks for file existence).
6. If `/list`, `list_sessions` is executed to scan `self.root_folder`.
7. If the command is unknown, a warning is logged using `func.out`.
8. Regardless of success or failure, `self.chat.terminate_command()` is called in the `finally` block.

### Session Saving Flow
1. `save_session(filename)` ensures `self.root_folder` exists using `os.makedirs(..., exist_ok=True)`.
2. It opens the specified file in `self.root_folder` for writing.
3. It serializes `self.chat.messages` using `json.dump` and logs success via `func.out`.

### Session Loading Flow
1. `load_session(filename)` first checks if the file exists in `self.root_folder`. If not, it logs a warning and returns.
2. If the file exists, it reads the JSON content into `self.chat.messages`.
3. It initializes `ConsoleChatReader(filename)` and iterates over the loaded messages, printing each one using `reader._print_chat(message)`.

## Changing it
### Adding a new recognized command
1. Add the new command string (e.g., "/newcmd") to the `COMMANDS` tuple.
2. Implement a new handler method (e.g., `handle_newcmd`) within `ChatCommandInterceptor`.
3. In `run`, add an `elif` block to check for the new command and call the new handler.
4. If the command requires arguments, update the logic in `run` to correctly parse arguments similar to how `/save` and `/load` handle them.

### Modifying session naming conventions
1. Update the logic within the static method `_session_name(raw: str)`.
2. Ensure that any calling code (e.g., in `run`) correctly handles the return value (empty string vs. filename).

## Contracts & pitfalls
- The `run` method assumes that if `command_text` is provided, it can be split into at least one part, otherwise `command` defaults to `""`.
- `_session_name` strictly enforces that the resulting filename must end in `.json` if it wasn't already, and strips path components using `os.path.basename`.
- `load_session` relies on `ConsoleChatReader` being correctly initialized and capable of printing messages via `_print_chat`.
- The `handle_extra_command` method currently raises `NotImplementedError`, meaning any custom command added to `self.extra_commands` will fail unless this method is overridden or implemented.

## Configuration
No configuration.
