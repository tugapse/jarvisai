# Markdown Renderer (`src/ai/agents/chat_ui/markdown.py`)

This file is responsible for converting raw Markdown text output from AI models into a list of styled ANSI escape code lines suitable for display in the chat UI.

## Look here to
- How to change the width limit for rendering Markdown content?
- Where to modify the styling (colors/codes) used for bold, italics, or code blocks?
- How to alter the logic for handling nested lists or table rendering?
- How to adjust the wrapping behavior for styled text lines?
- Where is the logic to detect and render fenced code blocks?

## Not here
- The definition of the `TerminalUI` class or its constants: see [ai/agents/terminal_ui.md](/ai/agents/terminal_ui.md).
- The core agent execution flow: see [ai/__init__.md](/ai/__init__.md).

## How it works
### Rendering Fenced Code Blocks
1. The main loop iterates through source lines (`src`).
2. If `_FENCE_RE` matches, it captures the language marker and initiates a loop to consume subsequent lines until the closing fence is found.
3. The collected code lines are passed to `_render_code`.
4. `_render_code` attempts to use `pygments` via `_highlight` to format the code; if `pygments` fails or the language is unknown, it falls back to applying inline code styling (`CODE`).
5. The resulting lines (header, content, footer) are added to the output.

### Rendering Tables
1. If a line contains `|` and the next line matches `_TABLE_SEP_RE`, the table rendering flow begins.
2. All subsequent lines containing `|` are collected as rows.
3. `_render_table` splits rows into cells using `_split_row`.
4. It determines the maximum column count (`cols`) and calculates the required width for each column based on visible length.
5. Each cell content is passed through `render_inline` to apply styling.
6. The final output constructs padded rows, applying bold styling to the header row, and inserts a separator line between the header and body.

### Rendering Headings
1. If `_HEADING_RE` matches, the level and title are extracted.
2. The appropriate color is selected based on the heading level (using `TerminalUI.PRIMARY` for levels 1-2, or `base` otherwise).
3. `wrap` is called to style and wrap the title, which is then added to the output.

### Rendering Lists (Bullet/Numbered)
1. If `_BULLET_RE` or `_NUMBERED_RE` matches, the indentation and marker are determined.
2. A lookahead loop consumes subsequent lines that are indented correctly and are not new block elements, appending their stripped content to the item's body.
3. `wrap` is called using calculated prefixes (`first` and `rest`) to ensure subsequent wrapped lines maintain correct indentation relative to the list item.

### Rendering Plain Text
1. If no specific regex matches, the line is treated as plain text.
2. `wrap` is called to apply inline styling and word-wrap the content, preserving line breaks if they were present in the original source line.

## Changing it
### Changing the Markdown Width Limit
1. Modify the default value passed to `render_markdown` or the internal `width` variable initialization within `render_markdown`.
2. If changing the default, ensure any calling code that relies on the default width is updated or documented.

### Modifying Inline Styling Logic
1. Adjust the regular expressions within `_INLINE_RE` to capture different patterns (e.g., changing how links are identified).
2. Modify the `repl` function inside `render_inline` to change how captured groups are formatted (e.g., changing the color codes applied to bold text).

### Altering Table Structure Rendering
1. Modify `_split_row` to change how delimiters (`|`) are handled or how leading/trailing whitespace is stripped.
2. Adjust `_render_table` to change how the separator line (`RULE + "─┼─".join(...)`) is constructed or how padding is calculated.

## Contracts & pitfalls
- The `wrap` function relies on `visible_len` correctly stripping ANSI codes; if `_SGR_RE` is changed, `visible_len` must be updated.
- Table rendering assumes the first row is the header and subsequent rows are body content, and it relies on `_TABLE_SEP_RE` to distinguish the header separator line.
- The list rendering logic assumes continuation lines are indented by exactly `indent + 2` characters relative to the start of the list item.
- The `render_markdown` function explicitly handles line breaks by keeping them in plain text rendering, which deviates from strict Markdown parsers.

## Configuration
No configuration.
