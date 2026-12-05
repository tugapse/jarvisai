# Chat (`ai/chat/chat.py`)

This file manages the interactive chat session, handling user input, command parsing, conversational state, and file attachment workflow via a prompt interface.

## Look here to
- How do I change the default prompt text for the user or assistant?
- Where should I modify the list of available commands for prefix completion?
- How can I alter the logic for processing user input when files are pending attachment?
- What is the flow for initiating an agent task versus a standard chat message?
- How is the chat history truncated or managed?

## Not here
- The definition of chat roles (e.g., USER, ASSISTANT): defined in `ChatRoles` within this file.
- The implementation details of LLM interaction: handled by classes inheriting from `BaseModel` in [ai/core/llms/base_llm.md].
- The core event dispatching mechanism: defined in [ai/core/events.md].

## How it works
### Main Chat Loop
1. The `loop()` method continuously calls `process_loop_frame()` until `self.terminate` is true.
2. `process_loop_frame()` prompts the user using `self.prompt_session.prompt()`, displaying context via `_get_prompt_text` and `_get_bottom_toolbar`.
3. If input starts with '@', `_handle_file_attachment()` is called, storing content in `self.pending_files` and returning to the loop.
4. If input starts with '/', `run_command()` is called to execute predefined commands.
5. If input is non-empty and not starting with '/', it checks for pending files:
    a. If `self.agent_mode_active` is true, the input is combined with pending files, `self.agent_mode_active` is reset, and `EVENT_AGENT_RUN_REQUESTED` is triggered.
    b. Otherwise, the input is combined with pending files, and `send_chat()` is called, triggering `EVENT_CHAT_SENT`.
6. `send_chat()` sets `self.waiting_for_response = True`, logs the user message, and triggers `EVENT_CHAT_SENT`.

### Command Execution Flow
1. `run_command(message)` checks the input:
    a. If "/clear", `_reset_chat()` is called, setting `self.running_command = False`.
    b. If "/agent", `self.agent_mode_active` is set to true, and `self.running_command` is set to false.
    c. If an event listener is registered for `EVENT_COMMAND_STARTED`, `self.running_command` is set to true, and the event is triggered.
    d. Otherwise, an unknown command message is output, and `self.running_command` is set to false.

## Changing it
### Modifying the Chat History Limit
1. Change the value of `self.max_chat_log` in `__init__`.
2. Verify that `_check_messages_size` correctly uses this limit to pop the oldest message from `self.messages`.

### Adding a New Command
1. Define the new command string (e.g., "/newcmd") and its associated logic.
2. Update the `self.terminate_tokens` list if it should act as a termination command.
3. Implement the logic within `run_command()` to handle the new command string.
4. If the command requires completion suggestions, update the `commands` list passed to `Chat` initialization or `update_suggestions`.

## Contracts & pitfalls
- File attachment via '@' is deferred; the file content is only sent when the next non-command input is received, or when agent mode is active.
- `self.pending_files` is cleared immediately after the input that triggered the attachment is processed (either by `send_chat` or agent mode activation).
- The chat history is strictly limited by `self.max_chat_log` (default 50 messages), oldest messages are discarded upon overflow.
- The prompt session uses `DummyOutput` on Windows if stdout is not a TTY, which affects how output appears in non-interactive environments.

## Configuration
No configuration.
