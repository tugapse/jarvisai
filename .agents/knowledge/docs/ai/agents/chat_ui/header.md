# Header (`src/ai/agents/chat_ui/header.py`)

This file manages the visual state and rendering logic for the persistent header displayed in the chat interface, including dynamic messages, robot animations, and session metadata.

## Look here to
- How to change the timing constants for the greeting, tips, or turn duration?
- Where is the logic to determine the current message/mood based on `HeaderStatus`?
- How to modify the visual representation of the robot face for different moods?
- What controls the switch between the full-height and compact header display?
- How to inject custom timing functions (like `time.monotonic`) into the header state?

## Not here
- The definition of the `HeaderStatus` structure itself (though it is used here).
- The specific rendering primitives like `BOLD`, `CYAN`, or `_truncate` (see [ai/agents/chat_ui/renderer.md](/ai/agents/chat_ui/renderer.md)).
- The core terminal drawing capabilities (see [ai/agents/terminal_ui.py](/ai/agents/terminal_ui.md)).

## How it works
### Initializing Header State
1. An instance of `Header` is created, capturing the initial time via `self.started` and generating a greeting based on the current hour using `greeting_for(now().hour)`.
2. The header initializes its list of tips by copying and shuffling `TIPS`.

### Determining Mood and Message
1. The `mood_and_message` method is called, first checking for immediate override conditions: `permission_tool` or `loading` in `HeaderStatus`.
2. If not overriding, it checks for `compacting` or general `busy` status, returning specific messages based on `status.phase` or `status.task`.
3. If idle, it checks if the turn has recently ended (within `DONE_SECONDS`) to return `DONE` or `ERROR` based on `turn_reason`.
4. If still idle, it checks the time elapsed since `self._idle_since` against `GREETING_SECONDS` and then cycles through `self.tips` based on `TIP_SECONDS`.

### Rendering the Header
1. The `render` method first calls `mood_and_message` to get the current `mood` and `message`.
2. If `animate=True`, it calculates the currently typed portion of the message using `_typed`, which updates `self._text` if the message changes.
3. It determines the required height using `height(rows)`, which checks if `rows` meets `MIN_ROWS_FOR_FULL`.
4. If compact, `_compact` is called, using `mini_face` for the robot.
5. If full, `_full` is called, which constructs the title, iterates over provided `info` pairs to build metadata lines, and then constructs the bordered output using `robot_rows` for the full robot art.

## Changing it
### Adjusting Robot Animation Speed
1. Modify the `TYPE_SPEED` constant in `src/ai/agents/chat_ui/header.py` to change characters per second during typing.
2. Modify the time-based calculations within `robot_face` (e.g., `t * 2.5`) to alter the speed of eye/mouth changes.

### Changing Idle Message Cycling
1. Update the `TIPS` list in `src/ai/agents/chat_ui/header.py` with new tips.
2. Adjust `TIP_SECONDS` to change how frequently the tips cycle when the header is idle.

### Changing Header Height Threshold
1. Modify `MIN_ROWS_FOR_FULL` to change the minimum terminal height required to display the full header layout.

## Contracts & pitfalls
- The `HeaderStatus` snapshot must be taken consistently across frames; changes in the timing or state of this snapshot directly affect the displayed message.
- The `_typed` method relies on `self._text` being set correctly when the message changes; if the message changes but `self._text` is not updated, the typing animation will appear stuck.
- The `_full` rendering logic assumes `info` contains at least 4 pairs for the metadata lines to be populated correctly.
- The robot animation logic in `robot_face` uses modulo arithmetic based on time (`t`) to ensure cyclical, deterministic animation frames.

## Configuration
No configuration.
