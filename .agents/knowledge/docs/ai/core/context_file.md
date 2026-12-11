# ContextFile (`ai/core/context_file.py`)

This file defines the `ContextFile` class, which manages the loading and storage of textual content from a specified file path into the system context.

## Look here to
- How to configure `ContextFile` to fail immediately if the source file is missing?
- Where is the logic to read the text content from a file path?
- How to ensure the system handles missing files gracefully without crashing?
- What controls whether a `FileNotFoundError` is raised during loading?

## Not here
- The overall system routing logic: handled elsewhere.
- The definition of the global error flag `THROW_ERROR_ON_LOAD_CONTEXT_FILE_NOT_EXIST`.

## How it works
### Loading ContextFile Content
1. Check if `self.filename` is provided; if not, raise `ValueError`.
2. Check if the file path exists using `Path(self.filename).exists()`.
3. If the file does not exist:
    a. Log an error using `self._logger`.
    b. If `self.throw_error_on_load` is true, raise `FileNotFoundError`.
    c. Otherwise, set `self.loaded = False`.
4. If the file exists:
    a. Read the text content using `Path(self.filename).read_text()` and assign it to `self.content`.
    b. Set `self.loaded = True`.

## Changing it
### Changing the default error behavior
1. Modify the global constant `THROW_ERROR_ON_LOAD_CONTEXT_FILE_NOT_EXIST` at the top of `ai/core/context_file.py`.
2. If changing the default, ensure any calling code that relies on the previous default behavior is updated.

## Contracts & pitfalls
- If `self.filename` is not set, calling `load()` will raise `ValueError`.
- If `self.throw_error_on_load` is true, the `load()` method guarantees a `FileNotFoundError` if the file is absent.
- The content is stored as a string (`str`) in `self.content` upon successful loading.

## Configuration
No configuration.
