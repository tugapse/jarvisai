## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| Filesystem Tools | /ai/modules/tools_filesystem/tools.py |

This component provides a comprehensive set of tools for interacting with the local filesystem, enabling operations such as listing directories, reading file contents, writing new files, patching existing content, and deleting files or empty directories. It is designed to allow agents to explore, modify, and manage the project structure programmatically.

This module serves as a core utility service within the application architecture. It relies on foundational path resolution and sanitization utilities found in [ai/tools/base.md] and provides high-level wrappers for filesystem manipulation, acting as the primary interface for file system interaction across the system.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `read_dir` | Function | Lists files and folders within a specified directory, supporting depth control. |
| `read_file` | Function | Reads the entire content or a specific line range from one or more files. |
| `write_file` | Function | Creates a new file or completely overwrites an existing file with provided content. |
| `patch_file` | Function | Replaces a specific, unique block of text within an existing file while preserving surrounding content. |
| `read_files` | Function | Reads the content of multiple specified files in a single operation. |
| `delete_file` | Function | Deletes a specified file or an empty directory within the project scope. |

## 3. Implementation Details & Side Effects
- **Core Logic:** The module contains several private helper functions (`_unescape_text`, `_looks_escaped`, `_fix_escapes`, `_match_ignoring_indent`, etc.) to handle complex text processing, such as undoing JSON-style escapes and performing indentation-agnostic block matching for patching. The public tools wrap these helpers to manage file I/O and return structured status dictionaries.
- **Side Effects:** The component explicitly performs file system operations: reading (`read_dir`, `read_file`, `read_files`), writing (`write_file`, `patch_file`), and deleting (`delete_file`). It interacts with the filesystem and mutates external state (the files on disk).
- **Error Handling:** All public tools wrap their logic in `try...except` blocks to catch general exceptions, returning a dictionary with `"status": "FAILED"` and an error message if any operation fails. Specific checks are implemented for non-unique search blocks in `patch_file` and for empty directories in `delete_file`.

## 4. Dependencies & Configuration
**Environment & Configuration:**
No environment variables or external configurations required.

**Module Dependencies:**
- **Standard/External:** `ast`, `difflib`, `json`, `os`, `re`, `typing`
- **Internal:** [ai/tools/base.md]
