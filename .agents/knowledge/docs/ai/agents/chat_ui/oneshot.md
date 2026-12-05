# OneShotIO (`src/ai/agents/chat_ui/oneshot.py`)

This file provides the `OneShotIO` interface for running a single agent request to completion, mimicking the chat UI output style while handling non-interactive execution paths.

## Look here to
- How to modify the behavior when the agent hands control back to USER in a non-TTY environment.
- Where to change the logic for automatically replying when no terminal is present.
- How to strip ANSI color codes when outputting to a non-TTY stream.
- How to execute a single agent run with full tool access enabled.
- Where to find the logic for rendering the initial prompt preview.

## Not here
- The core agent orchestration logic: found in [ai/agents/agent.md](/ai/agents/agent.md).
- The definition of agent event types: found in [ai/agents/agent_io.md](/ai/agents/agent_io.md).
- The rendering functions for messages and summaries: found in [ai/agents/chat_ui/renderer.md](/ai/agents/chat_ui/renderer.md).

## How it works
### Running a single agent request
1. `run_one_shot` initializes `OneShotIO` (or uses a provided instance).
2. `build_orchestrator` creates the orchestrator, injecting the `io` instance and setting `full_access` based on the argument.
3. `orchestrator.llm_connector.on_token` is set to `io.on_token`.
4. `io.auto_reply` is set from the pipeline configuration if available.
5. `io.write` renders the user message preview.
6. `io.state.start_turn()` begins the session.
7. `orchestrator.run_loop` executes the agent until completion or user hand-off.
8. Upon completion, `io.write` renders the turn summary based on the result's `reason`.
9. A resume hint is written, which may include a `--pipeline` flag derived from the input pipeline.

### Handling user input in non-interactive mode
1. If `self.interactive` is false, `request_user_input` checks if `self._auto_replied` is true and `self._tools_since_reply` is 0.
2. If both are true, the function returns `self.auto_reply` (or "" if none is set), simulating an automatic reply.
3. If not auto-replying, the run ends immediately if no terminal is available.

### Handling user input in interactive mode
1. If `self.interactive` is true, `request_user_input` prompts the user via `self.read("  › ")`.
2. It wraps the input reading in a `try...except` block to catch `EOFError` or `KeyboardInterrupt`, returning "" on interruption.
3. The `SIGINT` handler is temporarily set to the default handler to ensure Ctrl+C only ends the run, not the entire process.

## Changing it
### Modifying the auto-reply condition for non-interactive runs
1. Change the condition inside `OneShotIO.request_user_input` where `self._auto_replied and self._tools_since_reply == 0` is checked.
2. If changing this logic, ensure any downstream logic relying on the return value (e.g., in `run_one_shot`) is updated.

### Changing the resume hint format
1. Modify the `_pipeline_option` helper function to alter how the pipeline name is extracted or formatted.
2. If changing the logic, verify that `run_one_shot` correctly calls this helper when constructing the final resume string.

## Contracts & pitfalls
- `OneShotIO.request_user_input` returns "" if the user interrupts (Ctrl+C/EOF) in interactive mode.
- In non-interactive mode, if the agent reaches a USER hand-off and `oneshot_auto_reply` is not set, the run ends immediately unless a tool was run since the last reply.
- `_erase_rows` relies on `self.color` being true and the terminal size being large enough; it silently fails otherwise.
- `run_one_shot` assumes that if `reason` is "awaiting\_user", the session should continue with a message prompt.

## Configuration
No configuration.
