# HistoryManager (`src/ai/services/history_manager.py`)

This file manages the persistence, loading, and modification of chat history associated with a specific `Chat` instance, ensuring message uniqueness across sessions.

## Look here to
- How to switch the active chat memory file for a running session?
- Where to find the logic that prevents duplicate messages during history loading?
- How to ensure the chat history is saved correctly to disk?
- What is the default path for the thinking log if one isn't explicitly set?
- How to initialize the manager with specific session file paths?

## Not here
- The definition of the `Chat` object itself: see [ai/chat/chat.md](/ai/chat/chat.md).
- The implementation details of the LLM base class: see [ai/core/llms/base_llm.md](/ai/core/llms/base_llm.md).
- The core logging utility functions: see [ai/functions.md](/ai/functions.md).

## How it works
### Initializing Session Context
1. `initialize_session` is called with `session_paths`.
2. It extracts `session_chat_filepath`, `session_thinking_log_filepath`, and `session_workspace_path` from the input dictionary.
3. It immediately calls `load_history()` to populate the `self.chat.messages` based on the loaded chat file.

### Loading History
1. `load_history` checks if `self.chat_filepath` is set and if the file exists using `os.path.exists`.
2. If the file exists, it reads and parses the JSON content into `saved_messages`.
3. It creates a set, `existing_contents`, containing the content of all messages already in `self.chat.messages`.
4. It iterates through `saved_messages`, appending a message to `self.chat.messages` only if its content is not found in `existing_contents`.
5. If an exception occurs during file reading/parsing, `func.log` records a warning.

### Adding a Message
1. `add_message` first checks if the provided `content` is non-empty after stripping whitespace.
2. It creates a `BaseModel` message object using `BaseModel.create_message`.
3. It checks if `self.chat.messages` is non-empty AND if the content of the last message matches the new message's content; if so, it returns early.
4. The new message is appended to `self.chat.messages`.

### Saving State
1. `save` checks if `self.chat_filepath` is set.
2. It ensures the directory structure exists using `os.makedirs(..., exist_ok=True)`.
3. It writes the entire `self.chat.messages` list to the file as formatted JSON.

## Changing it
### Modifying message uniqueness check during load
1. Locate `load_history` in `src/ai/services/history_manager.py`.
2. Adjust the logic that builds `existing_contents` if the uniqueness criteria needs to change (e.g., checking message IDs instead of content).
3. Ensure that any downstream components relying on the message structure are compatible with the change.

### Changing the default thinking log path
1. Locate `get_log_path` in `src/ai/services/history_manager.py`.
2. Modify the fallback path: `func.get_root_directory() + "/logs/active_thinking.log"`.
3. Verify that `func.get_root_directory()` in [ai/functions.md](/ai/functions.md) returns the expected root directory.

## Contracts & pitfalls
- Message content uniqueness check in `load_history` relies strictly on the string content (`msg.get("content")`) being identical to prevent duplication.
- `add_message` prevents adding a message if it is identical to the *last* message in the history.
- `save` requires `self.chat_filepath` to be set; otherwise, no saving occurs.
- `load_history` silently skips loading if `self.chat_filepath` is not set or the file does not exist.
- `BaseModel.create_message` must be correctly implemented to produce messages compatible with JSON serialization for `save` to work.

## Configuration
No configuration.
