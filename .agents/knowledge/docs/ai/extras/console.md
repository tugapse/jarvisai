# ConsoleChatReader (`src/ai/extras/console.py`)

This file provides the `ConsoleChatReader` class to load and display structured chat history from a JSON file to the console, using `ConsoleTokenFormatter` for text styling.

## Look here to
- How do I load and display a chat history from a JSON file?
- Where is the logic to color User messages blue and Assistant messages yellow?
- How can I modify the token processing to handle different delimiters instead of '``'?
- What is the entry point for reading a chat history file?

## Not here
- The definition of `ChatRoles` is in [ai/chat/chat.md](/ai/chat/chat.md).
- The color constants are defined in [ai/color.md](/ai/color.md).
- The output function `func.out` is located in [ai/functions.md](/ai/functions.md).

## How it works
### Loading and Displaying Chat History
1. The process starts by instantiating `ConsoleChatReader` with a filename.
2. Calling `load()` checks if the file exists; if not, it raises `FileNotFoundError`.
3. The file content is read and parsed into a list of chat messages (`j_obj`).
4. The code iterates through `j_obj`, calling `_print_chat` for each message.
5. `_print_chat` checks the message `role`; if it is `ChatRoles.SYSTEM`, it returns immediately (skipping printing).
6. Otherwise, it determines the color (`Color.BLUE` for `ChatRoles.USER`, `Color.YELLOW` otherwise) and text prefix.
7. `color_text` is called on the message content, which splits the content by spaces and passes each token to `ConsoleTokenFormatter.process_token`.
8. The final colored string is outputted using `func.out` with appropriate formatting.

### Token Processing Flow
1. `ConsoleTokenFormatter.process_token` receives a token.
2. It checks if the token contains '``'.
3. If it does, it checks the internal state `self.token_states['printing_block']`.
4. If `False`, the token is appended with `Color.YELLOW`, and the state is set to `True`.
5. If `True`, the token is appended with `Color.RESET`, and the state is set to `False`.
6. If '``' is not in the token, the token is returned unchanged.

## Changing it
### Changing the message roles that are skipped
1. Modify the conditional check inside `_print_chat` to include other roles besides `ChatRoles.SYSTEM`.
2. Ensure the new roles are handled correctly in the color assignment logic if they should be printed.

### Changing the token delimiter for code blocks
1. Modify the check inside `ConsoleTokenFormatter.process_token` from `'``' in token` to check for the new delimiter string.
2. Update the logic within `process_token` to correctly toggle the `printing_block` state based on the new delimiter.

## Contracts & pitfalls
- `load()` requires the input JSON file to contain a list of dictionaries, where each dictionary must have 'role' and 'content' keys.
- `_print_chat` assumes that if the role is not `ChatRoles.SYSTEM`, it must be either `ChatRoles.USER` or the Assistant role (which defaults to yellow).
- `ConsoleTokenFormatter` relies on `clear_process_token()` being called appropriately after a block of text to prevent state leakage between messages.
- The `color_text` method relies on splitting by space (`text.split(" ")`), meaning delimiters embedded within a word (not separated by spaces) will not trigger token formatting.

## Configuration
No configuration.
