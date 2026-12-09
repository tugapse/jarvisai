# ConsoleChatReader (`src/ai/extras/console.py`)

This file provides the `ConsoleChatReader` class to load and display structured chat history from a JSON file to the console, using `ConsoleTokenFormatter` for inline text styling.

## Look here to
- How to load chat history from a specific JSON file path?
- Where is the logic to skip system messages during console output?
- How to change the color assigned to User vs. Assistant messages?
- How to modify the token processing logic for code block delimiters (``)?
- Where is the state reset mechanism for token formatting?

## Not here
- The definition of `ChatRoles` is in [ai/chat/chat.md](/ai/chat/chat.md).
- The color constants (`Color.BLUE`, `Color.YELLOW`, etc.) are defined in [ai/color.md](/ai/color.md).
- The output function `func.out` is imported from [ai/functions.md](/ai/functions.md).

## How it works
### Loading Chat History
1. `ConsoleChatReader.__init__` initializes the reader with a `filename` and sets up `ConsoleTokenFormatter`.
2. `ConsoleChatReader.load` checks if `self.path_file` exists; if not, it raises `FileNotFoundError`.
3. The JSON content is loaded using `json.loads(self.path_file.read_text())`.
4. The code iterates through the resulting list, calling `self._print_chat` for each message.

### Printing a Single Message
1. `ConsoleChatReader._print_chat` checks if `chat_message['role']` is `ChatRoles.SYSTEM`; if true, it returns immediately (skipping printing).
2. It determines the color (`Color.BLUE` for User, `Color.YELLOW` for Assistant) and the prefix text ("User :" or "Assistant").
3. It retrieves the content and passes it to `self.color_text`.
4. The final formatted string is outputted via `func.out` with the determined color, prefix, and content.

### Token Processing Flow
1. `ConsoleChatReader.color_text` splits the raw `text` by spaces.
2. It iterates over these tokens, calling `self.token_processor.process_token(token)` for each.
3. The results are concatenated with a space separator to form the final colored string.
4. `ConsoleTokenFormatter.process_token` checks if the token contains '``'.
5. If '``' is present, it checks `self.token_states['printing_block']` to toggle the state and applies `Color.YELLOW` or `Color.RESET` accordingly.

## Changing it
### Changing Message Colors
1. Modify the conditional logic within `ConsoleChatReader._print_chat` where `color` is assigned based on `chat_message['role']`.
2. Ensure the new color constants are available or update the logic to use existing constants from [ai/color.md](/ai/color.md).

### Modifying Code Block Delimiters
1. Update the check within `ConsoleTokenFormatter.process_token` to look for a different delimiter string instead of '``'.
2. Adjust the state toggling logic within `process_token` to match the new delimiter's behavior (e.g., if the delimiter is now a single character).

## Contracts & pitfalls
- `ConsoleChatReader.load` requires the JSON file to contain a list of dictionaries, where each dictionary must have 'role' and 'content' keys.
- `ConsoleChatReader._print_chat` assumes `chat_message['role']` will only be `ChatRoles.USER` or `ChatRoles.ASSISTANT` if it is not `ChatRoles.SYSTEM`.
- `ConsoleTokenFormatter` relies on `clear_process_token` being called externally after a block of text is processed to ensure subsequent tokens start in the correct state.
- The tokenization in `color_text` is based on splitting by space (`text.split(" ")`), which may incorrectly split content containing internal spaces if the formatting logic relies on tokens being single words.

## Configuration
No configuration.
