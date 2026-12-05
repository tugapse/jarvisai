# HistoryManager (`src/ai/services/history_manager.py`)

This file manages the persistence and state of chat history, handling loading from disk, saving to disk, and preventing message duplication across sessions.

## Look here to
- how to switch the active chat memory file for a running session
- where to find the default path for the active thinking log
- how to ensure a message is not duplicated when loading history from disk
- what happens when saving the chat history fails
- how to initialize the manager with specific session paths

## Not here
- the definition of a `Chat` object: see [ai/chat/chat.md](/ai/chat/chat.md)
- the logic for creating a message object: see [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md)
- the root directory resolution: see [ai/functions.md](/ai/functions.md)

## How it works
### Initializing Session Context
1. Call `initialize_session(session_paths)`: Sets `self.chat_filepath`, `self.thinking_log_filepath`, and `self.workspace_path` from the input dictionary.
2. Immediately calls `load_history()` to populate the chat object from disk.

### Loading History
1. `load_history()` checks if `self.chat_filepath` is set and exists on disk.
2. If valid, it reads the JSON content from the file.
3. It determines `existing_contents` by extracting content from messages already in `self.chat.messages`.
4. It iterates through `saved_messages`, appending only those whose content is not in `existing_contents` to `self.chat.messages`.
5. If an exception occurs during file operations, `func.log` records a WARN.

### Adding a Message
1. `add_message(role, content)` first checks if `content` is empty or whitespace.
2. It creates a message using `BaseModel.create_message(role, content.strip())`.
3. It checks if `self.chat.messages` is non-empty and if the content of the last message matches the new message's content; if so, it returns early.
4. The message is appended to `self.chat.messages`.

### Saving State
1. `save()` checks if `self.chat_filepath` is set.
2. It ensures the directory structure exists using `os.makedirs(..., exist_ok=True)`.
3. It writes `self.chat.messages` to the file path as formatted JSON.
4. If an exception occurs, `func.log` records an ERROR.

## Changing it
### Modifying History Loading Logic
1. Modify `load_history()` to change how `existing_contents` is determined (e.g., checking message IDs instead of content).
2. Ensure any downstream code relying on the content-based de-duplication is updated if the check is changed.

### Changing Session Switching Behavior
1. Modify `switch_active_session(new_chat_filepath)` to alter the behavior when the file path is the same (currently returns immediately).
2. If the clearing of RAM context (`self.chat.messages.clear()`) needs to be conditional, adjust the logic inside this method.

## Contracts & pitfalls
- `load_history()` relies on `self.chat.messages` containing messages that have a `.get("content")` method that returns a string for accurate de-duplication.
- `add_message()` strictly prevents adding a message if it is identical to the immediately preceding message in the history.
- `save()` requires the directory structure for `self.chat_filepath` to be writable; failure results in a logged ERROR but does not halt execution.
- `get_log_path()` defaults to a hardcoded location (`/logs/active_thinking.log`) if `self.thinking_log_filepath` is not explicitly set.

## Configuration
No configuration.
