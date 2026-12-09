# UIOrchestrator (`src/ai/services/ui_orchestrator.py`)

This file coordinates all user-facing elements of the assistant, managing console output, displaying the AI's thought process, and handling text formatting.

## Look here to
- How do I configure the console output rate (tokens per print)?
- Where do I initialize the logging path for the thinking process?
- How can I change the visual feedback mechanism (e.g., from progressbar to something else)?
- What components must I pass to the `StreamOrchestrator`?
- How do I ensure formatting is clean between chat turns?

## Not here
- The specific logic for token formatting is in [ai/extras/output_printer.py](/ai/extras/output_printer.md).
- The detailed implementation of the thinking log is in [ai/extras/thinking_log_manager.py](/ai/extras/thinking_log_manager.md).
- The core application settings are defined in [ai/config.py](/ai/config.md).

## How it works
### Initialization Flow
1. `UIOrchestrator.__init__` is called, setting up references to configuration and initializing internal component placeholders.
2. `UIOrchestrator.initialize(log_filepath)` is called:
    a. `ThinkingLogManager` is instantiated using `log_filepath`.
    b. `OutputPrinter` is instantiated, reading `PRINT_MODE` and `TOKENS_PER_PRINT` from `ProgramConfig`.
    c. `HandlerManager` is instantiated, reading `THINKING_MODE`, `ENABLE_THINKING_DISPLAY`, and setting `show_thinking_animation` to `True` from `ProgramConfig`.
3. `UIOrchestrator.get_components()` returns the initialized `printer`, `handler`, and `formatter` for external use.

### Turn Reset Flow
1. `UIOrchestrator.reset_turn()` is called.
2. `formatter.clear_process_token()` is executed to clear formatting buffers.
3. If `self.printer` exists, `self.printer.flush_buffers()` is called to ensure buffered output is displayed.

## Changing it
### Changing Console Output Behavior
1. Modify the `tokens_per_print` or `print_mode` settings in `ai/config.py`.
2. Ensure the `UIOrchestrator.initialize` method correctly reads these settings from `ProgramConfig`.

### Altering Thinking Display Logic
1. Modify the `THINKING_MODE` or `ENABLE_THINKING_DISPLAY` settings in `ai/config.py`.
2. Update the corresponding arguments passed to `HandlerManager` during `UIOrchestrator.initialize`.

## Contracts & pitfalls
- The `initialize` method requires a valid `log_filepath` string to correctly set up `ThinkingLogManager`.
- `reset_turn` relies on `self.printer` being initialized; if `initialize` is not called, calling `reset_turn` will not flush buffers.
- The `HandlerManager` is hardcoded to use `show_thinking_animation=True` upon initialization.
- The `get_components` method assumes `self.printer`, `self.handler`, and `self.formatter` have been successfully initialized via `initialize`.

## Configuration
- `ProgramSetting.PRINT_MODE`: Controls the print mode for `OutputPrinter`. Default: "line_or_x_tokens".
- `ProgramSetting.TOKENS_PER_PRINT`: Controls the batch size for `OutputPrinter`. Default: 50.
- `ProgramSetting.THINKING_MODE`: Controls the mode used by `HandlerManager`. Default: "progressbar".
- `ProgramSetting.ENABLE_THINKING_DISPLAY`: Boolean flag controlling if thinking display is active. Default: True.
