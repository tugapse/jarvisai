# UIOrchestrator (`src/ai/services/ui_orchestrator.py`)

This file manages all user-facing feedback and visual elements of the assistant, coordinating logging, console output, and progress display.

## Look here to
- How do I configure the console output rate or mode?
- Where do I initialize the logging system for the thinking process?
- How can I reset the display state between user turns?
- What components does the StreamOrchestrator need to interact with?

## Not here
- The specific logic for token formatting is in [ai/extras/output_printer.py](/ai/extras/output_printer.md).
- The core logic for managing the thinking process is in [ai/extras/thinking_log_manager.py](/ai/extras/thinking_log_manager.md).
- Global application settings are defined in [ai/config.py](/ai/config.md).

## How it works
### Initializing UI Components
1. `UIOrchestrator.__init__` is called, setting up references to `ProgramConfig` and initializing empty optional components (`log_manager`, `printer`, `handler`).
2. `UIOrchestrator.initialize(log_filepath)` is called, which logs the start of initialization via `func.log`.
3. `ThinkingLogManager` is instantiated using `log_filepath` and assigned to `self.log_manager`.
4. `OutputPrinter` is instantiated, reading `PRINT_MODE` and `TOKENS_PER_PRINT` from `self.config`.
5. `HandlerManager` is instantiated, reading `THINKING_MODE` and `ENABLE_THINKING_DISPLAY` from `self.config`, and is passed `self.log_manager`.
6. `func.log` confirms display systems are active.

### Preparing for a New Turn
1. `UIOrchestrator.reset_turn()` is called.
2. `self.formatter.clear_process_token()` is executed to clear formatting buffers.
3. If `self.printer` exists, `self.printer.flush_buffers()` is called.

## Changing it
### Changing Console Output Behavior
1. Modify the `ProgramSetting.PRINT_MODE` or `ProgramSetting.TOKENS_PER_PRINT` within [ai/config.py](/ai/config.md).
2. Ensure the new settings are correctly read by `UIOrchestrator.initialize` when the orchestrator is created.

### Altering Thinking Display Logic
1. Modify `ProgramSetting.THINKING_MODE` or `ProgramSetting.ENABLE_THINKING_DISPLAY` in [ai/config.py](/ai/config.md).
2. Update the corresponding initialization call within `UIOrchestrator.initialize` to reflect the new logic if necessary.

## Contracts & pitfalls
- The `initialize` method requires a valid `log_filepath` string to correctly set up `ThinkingLogManager`.
- `reset_turn` relies on `self.printer` being initialized; if `initialize` is skipped, calling `reset_turn` will not flush buffers.
- The `HandlerManager` expects `self.log_manager` to be fully configured before it is passed to it.

## Configuration
ProgramConfig: Controls all settings read by this class.
ProgramSetting.PRINT_MODE: Controls the print mode of the `OutputPrinter`. Default: "line_or_x_tokens".
ProgramSetting.TOKENS_PER_PRINT: Controls how many tokens are printed before a flush. Default: 50.
ProgramSetting.THINKING_MODE: Controls the thinking mode used by `HandlerManager`. Default: "progressbar".
ProgramSetting.ENABLE_THINKING_DISPLAY: Controls visibility of thinking display. Default: True.
