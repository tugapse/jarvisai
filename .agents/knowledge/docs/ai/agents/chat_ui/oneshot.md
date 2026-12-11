# OneShotIO (`src/ai/agents/chat_ui/oneshot.py`)

This file implements the `OneShotIO` interface for running a single, non-interactive agent request that displays output using the chat UI renderer.

## Look here to
- How to run a single agent request with chat-style output (`run_one_shot`).
- How to configure automatic replies when running without a terminal (`oneshot_auto_reply`).
- Where to modify the behavior when the agent hands control back to the user (`request_user_input`).
- How to force tools to run without asking for permission (`full_access` flag in `run_one_shot`).

## Not here
- The core agent logic or orchestration flow: handled by `ai/agents/agent.md`.
- The definition of agent events: found in `ai/agents/agent_io.md`.
- The rendering logic for messages: handled by `ai/agents/chat_ui/renderer.md`.

## How it works
### Running a One-Shot Session
1. `run_one_shot` is called, initializing `OneShotIO` (or using a provided instance).
2. `build_orchestrator` creates the orchestrator, injecting the `io` instance and setting `orchestrator.full_access` based on the input.
3. `io.auto_reply` is set from the pipeline configuration if available.
4. The user prompt is rendered via `io.write(R.render_user_message(_prompt_preview(prompt)))`.
5. `orchestrator.run_loop` executes the agent until completion or user hand-off.
6. Upon completion, `io.write(R.render_turn_summary(...))` displays the final state.
7. A resume hint is written to `io.write`, indicating how to continue the session.

### Handling User Input (Interactive Mode)
1. `request_user_input` is called when the agent yields control.
2. If `self.interactive` is true, the method enters a loop, calling `self.read("  › ")` until input is received or an interrupt occurs.
3. If `self.interactive` is false (non-TTY), it checks if `self._auto_replied` is true and `self._tools_since_reply` is 0; if so, it returns `self.auto_reply` or `""`.

### Handling User Input (Non-Interactive Mode)
1. If `self.interactive` is false, `request_user_input` checks if `self._auto_replied` is true and `self._tools_since_reply` is 0.
2. If the condition is met, it writes the `self.auto_reply` message and returns it, otherwise it returns `""`.

## Changing it
### Modifying the Auto-Reply Logic
1. Change the logic within `request_user_input` in `OneShotIO` to alter when `self._auto_replied` is set to true or when the return value is determined for non-interactive runs.
2. Ensure that if the logic changes, the condition for `self._tools_since_reply == 0` is correctly evaluated against the agent's state.

### Changing the Resume Hint Format
1. Modify the `_pipeline_option` helper function to change how the pipeline name is extracted or formatted for the resume hint.
2. Update the call site in `run_one_shot` if the logic for determining the resume hint needs to change based on `reason`.

## Contracts & pitfalls
- `OneShotIO` relies on `sys.stdin.isatty()` to determine `self.interactive`; if this check is unreliable, the behavior of `request_user_input` will be incorrect.
- When running non-interactively, the agent will only auto-reply if it has run a tool since the last automatic reply (`self._tools_since_reply > 0`).
- `request_user_input` in interactive mode relies on `signal.SIGINT` being handled by the application's main loop to terminate the run gracefully.
- `_erase_rows` only functions correctly if `self.color` is true and the terminal size is sufficient; otherwise, screen manipulation fails silently.

## Configuration
No configuration.
