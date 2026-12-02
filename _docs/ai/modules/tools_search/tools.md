## 1. Overview & Purpose
| Component | Source File |
| :--- | :--- |
| **tools** | [src/ai/modules/tools_search/tools.py](/src/ai/modules/tools_search/tools.py) |

This component provides utility functions for searching content and filenames across a project directory structure. It exposes two primary tools: `smart_search`, which scans the entire project or a specified subdirectory for patterns in both filenames and file contents, and `grep_file`, which performs a targeted search within a single specified file. These tools are designed to help developers quickly locate definitions, usages, or specific textual content within a large codebase.

Architecturally, this module functions as a specialized search service layer. It utilizes low-level file system traversal (`os.walk`) and external process execution (`subprocess` calling `grep`) to fulfill its search requests. It relies on core utilities from [ai/tools/base.md](/ai/tools/base.md) for path resolution and sanitization, fitting into the broader application's utility and discovery service layer.

## 2. Public API & Interfaces
| Entity | Type | Description |
| :--- | :--- | :--- |
| `smart_search` | Function | Searches the project (or a specified folder) for a pattern in names and contents. Accepts `pattern`, `path`, `exclude_dirs`, and `page`. Returns a dictionary containing matched filenames, content lines, and pagination metadata. |
| `grep_file` | Function | Finds lines matching a pattern within a single file. Accepts `path`, `pattern`, `context`, `ignore_case`, and `max_matches`. Returns a dictionary with match status, path, total matches, and formatted output. |

## 3. Implementation Details & Side Effects
- **Core Logic:** `smart_search` first scans directories using `os.walk`, applying exclusion logic based on predefined and user-supplied directories. It compiles regex patterns for filename matching. For content searching, it attempts to execute the external `grep` command via `subprocess`. If `grep` is unavailable, it falls back to a custom Python implementation (`_python_grep`). `grep_file` reads the target file line-by-line, compiles the regex, and then iterates through lines to find matches, displaying context lines around each hit.
- **Side Effects:** Interacts with the filesystem (reading directories and files) and executes external processes (`subprocess.run` calling `grep`).
- **Error Handling:** Both public functions wrap their core logic in `try...except Exception` blocks, returning a standardized dictionary with `"status": "FAILED"` and an error message if any exception occurs during execution. `smart_search` also handles specific errors related to pattern compilation and input validation.

## 4. Dependencies & Configuration
**Environment & Configuration:**
- None

**Module Dependencies:**
- **Standard/External:** `os`, `re`, `shutil`, `subprocess`, `typing`
- **Internal:** [ai/tools/base.md](/ai/tools/base.md)
