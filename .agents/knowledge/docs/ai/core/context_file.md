# ContextFile (`ai/core/context_file.py`)

This file defines the `ContextFile` class, which is responsible for managing the loading and storage of textual content from a specified file path.

## Look here to
- How to configure `ContextFile` to fail immediately if the source file is missing?
- What is the default behavior when `ContextFile.load()` is called and the file does not exist?
- Where is the logic to read the text content from the file path located?
- How can I instantiate `ContextFile` without providing a filename?

## Not here
- The definition of the global constant `THROW_ERROR_ON_LOAD_CONTEXT_FILE_NOT_EXIST` is defined here, but its usage is controlled by the class initialization.
- The logging mechanism used within the class is internal to this file.

## How it works
### Loading the file content
1. Instantiate `ContextFile`, providing a `filename` and optionally setting `throw_error_on_load`.
2. Call `ContextFile.load()`.
3. Check if `self.filename` is set; if not, raise `ValueError`.
4. Check if the file path exists using `Path(self.filename).exists()`.
5. If the file does not exist:
    a. Log an error message.
    b. If `self.throw_error_on_load` is true, raise `FileNotFoundError`.
    c. Otherwise, set `self.loaded = False`.
6. If the file exists:
    a. Read the text content using `Path(self.filename).read_text()` and assign it to `self.content`.
    b. Set `self.loaded = True`.

## Changing it
### Changing the default error behavior
1. Modify the global constant `THROW_ERROR_ON_LOAD_CONTEXT_FILE_NOT_EXIST` at the top of `ai/core/context_file.py`.
2. If changing the default, ensure any calling code that relies on the previous default behavior is updated.

## Contracts & pitfalls
- If `ContextFile.load()` is called without a filename, it will raise a `ValueError`.
- If `throw_error_on_load` is set to `True`, `ContextFile.load()` will raise `FileNotFoundError` if the file is absent.
- The class relies on `pathlib.Path.exists()` and `pathlib.Path.read_text()` for file operations.

## Configuration
No configuration.
