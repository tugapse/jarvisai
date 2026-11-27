## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Markdown Renderer | [agents/chat_ui/markdown.py](/agents/chat_ui/markdown.py) |

This component provides a specialized renderer to convert Markdown syntax into ANSI escape codes suitable for display within a terminal-based chat user interface. It is designed to interpret common Markdown elements such as headings, lists (bulleted and numbered, including nesting), bold/italic text, inline code, links, blockquotes, horizontal rules, and simple tables. The renderer ensures that text wrapping maintains visual alignment, especially for list items.

This module functions as a presentation layer utility, taking raw text output from AI models and transforming it into a structured, styled output stream. It integrates with the `ai.agents.terminal_ui` component to utilize terminal-specific color codes and manages the complex logic of rendering different Markdown structures sequentially.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `visible_len(text: str)` | Function | Calculates the visible length of a string after stripping ANSI escape codes. |
| `render_inline(text: str, base: str = "")` | Function | Applies inline styling (bold, italic, code, links) to a single line of text using ANSI codes. |
| `wrap(styled: str, width: int, first_prefix: str, rest_prefix: str, base: str = "")` | Function | Word-wraps already-styled text, ensuring that ANSI styling carries over correctly across wrapped lines. |
| `_highlight(code: str, lang: str)` | Function | Attempts to highlight code blocks using Pygments if available; otherwise, returns None. |
| `_render_code(lines: List[str], lang: str)` | Function | Renders a list of code lines into a structured block with ANSI styling, potentially using Pygments for syntax highlighting. |
| `_split_row(line: str)` | Function | Parses a single Markdown table row string into a list of cell strings. |
| `_render_table(rows: List[str], base: str)` | Function | Renders a list of Markdown table rows into a structured, styled ANSI output, calculating column widths dynamically. |
| `render_markdown(text: str, width: int = 100, base: str = "")` | Function | The primary entry point; parses the entire Markdown string, iterates through lines, and renders all supported elements into a list of ANSI-formatted lines. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The rendering process is stateful, iterating line-by-line through the input text. It uses a series of regular expressions (`_FENCE_RE`, `_HEADING_RE`, etc.) to classify the line type (code block, heading, table, etc.). For structured elements like tables and lists, it accumulates lines and then processes them in bulk. Inline rendering uses recursive substitution (`render_inline`) to handle nested styling. Text wrapping (`wrap`) manages line breaks while preserving the state of active ANSI color codes (`_active_sgr`).
- **Side Effects:** The component relies on the external `pygments` library for syntax highlighting when rendering fenced code blocks. If `pygments` is not installed, code blocks are rendered with basic inline code styling.
- **Error Handling:** The `_highlight` function explicitly catches `ImportError` and `ClassNotFound` exceptions related to Pygments, falling back to basic styling if highlighting libraries are unavailable or the language is unsupported.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `re`, `typing`
- **Internal:** [ai.agents.terminal_ui](/ai/agents/terminal_ui.md)