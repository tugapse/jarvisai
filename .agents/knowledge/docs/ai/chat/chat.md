# Chat (`src/ai/chat/chat.py`)

This file manages the interactive chat session, handling user input, command parsing, conversational state, and file attachment workflows.

## Look here to
- How do I enable or disable the agent mode for task execution?
- Where is the logic to handle file attachments staged before sending a message?
- How can I change the default prompts displayed to the user and assistant?
- What are the available commands and how are they triggered?
- How is the chat history capped or managed?

## Not here
- The specific implementation of LLM interactions or response generation: handled by `ai/core/llms/base_llm.py`.
- The definition of core events: managed in `ai/core/events.py`.
- The implementation of external functions called during chat: found in `ai/functions.md`.

## How it works
### Main Chat Loop
1. The `loop()` method continuously calls `process_loop_frame()` until `self.terminate` is set to `True`.
2. `process_loop_frame()` prompts the user via `self.prompt_session.prompt()`, using `_get_prompt_text` for display and `_get_bottom_toolbar` for status.
3. If input starts with `@`, `_handle_file_attachment()` is called, storing content in `self.pending_files` and returning to the loop.
4. If input starts with `/`, `run_command()` is executed.
5. If input is non-empty and not a command:
    a. If `self.agent_mode_active` is true, the input is treated as a task, combined with `self.pending_files`, `self.agent_mode_active` is reset, and `EVENT_AGENT_RUN_REQUESTED` is triggered.
    b. Otherwise, the input is combined with `self.pending_files` (if any), and `send_chat()` is called.
6. `send_chat()` sets `self.waiting_for_response = True`, logs the user message, and triggers `EVENT_CHAT_SENT`.

### Command Execution Flow
1. `run_command(message)` checks the input:
    - If `/clear`, `_reset_chat()` is called, and `self.running_command` is set to `False`.
    - If `/agent`, `self.agent_mode_active` is set to `True`, and `self.running_command` is set to `False`.
    - If a listener is registered for `EVENT_COMMAND_STARTED`, `self.running_command` is set to `True`, and `start_command(message)` is called.
    - Otherwise, an unknown command message is output, and `self.running_command` is set to `False`.

## Changing it
### Modifying Chat Prompts
1. Change `self.user_prompt` and `self.assistant_prompt` in `__init__` to alter the default text displayed to the user and assistant.
2. Update `_get_prompt_text` if the display logic needs to change based on state.

### Implementing a New Command
1. Define the new command string (e.g., `/newcmd`).
2. Modify `run_command()` to include an `elif` block matching the new command.
3. If the command requires external logic, ensure the necessary event listeners are set up to handle `EVENT_COMMAND_STARTED` or trigger other events.

## Contracts & pitfalls
- `self.pending_files` must be cleared after being processed by either `send_chat` or when `agent_mode_active` is reset, otherwise files will persist incorrectly.
- The `PrefixCompleter` relies on `os.sep` being consistent with the file system being scanned; path manipulation in `_file_completion` must respect this.
- `self.max_chat_log` dictates the maximum number of messages stored in `self.messages`, and `_check_messages_size` handles the FIFO eviction.
- `_handle_file_attachment` assumes the file path provided by the user is accessible and readable by the process.

## Configuration
No configuration.
