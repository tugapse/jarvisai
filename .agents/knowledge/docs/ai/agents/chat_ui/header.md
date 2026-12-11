# Header (`src/ai/agents/chat_ui/header.py`)

This file manages the visual state and rendering logic for the pinned header displayed in the full-screen chat interface, handling dynamic messages, robot animations, and context display.

## Look here to
- determine the appropriate header height (full vs. compact) based on terminal size.
- implement logic for the robot's facial expressions and animations based on the current operational mood.
- change the timing thresholds for when the header switches from greeting to displaying tips.
- modify how the header displays status information (`info` tuples) in the full view.
- alter the message displayed when the agent is in a specific state (e.g., `PERMISSION`, `LOADING`).

## Not here
- The definition of terminal colors and styles: handled in [ai/agents/chat_ui/renderer.md].
- The core terminal interface implementation: found in [ai/agents/terminal_ui.md].
- The overall agent lifecycle or state management: handled elsewhere in the system.

## How it works
### State Initialization
1. The `Header` object initializes by capturing the current time (`self.started`) and generating a greeting using `greeting_for(now().hour)` combined with a random choice from `GREETINGS`.
2. It shuffles the list of available `TIPS` to ensure varied display order.

### Determining Message and Mood
1. The `mood_and_message` method is called, which first checks for high-priority states: `permission_tool`, `loading`, or `compacting`.
2. If no high-priority state is active, it checks if the turn has recently ended (`status.turn_reason` and time elapsed < `DONE_SECONDS`) to return a `DONE` or `ERROR` message.
3. If the agent was previously active (`not self._was_idle`), it resets the idle timer.
4. If idle, it checks the elapsed time against `GREETING_SECONDS`; if less, it returns `IDLE` with the greeting; otherwise, it calculates the index into `self.tips` based on `TIP_SECONDS` and returns the appropriate tip.

### Rendering the Header
1. The `render` method first calls `mood_and_message` to get the current `mood` and `message`.
2. If `animate=True`, it calls `_typed` to calculate the partially typed string based on the current time and the last text change.
3. It calls `height` to decide between `_full` or `_compact` rendering.
4. `_full` constructs the header by building the title, iterating over the provided `info` pairs to create status lines, and then assembling the robot art using `robot_rows` for the full-height display.
5. `_compact` constructs a shorter header by displaying a summary of the first three `info` values alongside the mini-robot face.

## Changing it
### Adjusting Robot Animation Speed
1. Modify the `TYPE_SPEED` constant to change the character typing rate.
2. Modify the time-based calculations within `robot_face` (e.g., `t * 2.5`) to alter the frequency of eye/mouth changes.

### Changing Idle Message Sequence
1. Modify the `GREETINGS` list to change the initial welcome messages.
2. Modify the `TIPS` list to change the available tips shown during idle periods.
3. Adjust `GREETING_SECONDS` or `TIP_SECONDS` to change the timing between these messages.

### Modifying Full Header Layout
1. Change the `ROBOT_WIDTH` constant to adjust the space allocated for the robot art.
2. Modify the logic inside `_full` to change how many `info` pairs are displayed (currently limited to 4).

## Contracts & pitfalls
- The `HeaderStatus` snapshot must be consistent across frames; changes in `turn_ended` or `turn_reason` dictate the message state.
- The `_typed` method relies on `self._text` being set correctly when the message changes; if the message changes abruptly, the typing effect resets.
- The `_full` rendering assumes `info` contains at least 4 pairs to populate the status lines correctly.
- The robot animation relies on `TerminalUI.PRIMARY`, `TerminalUI.WARN`, `RED`, and `GREEN` being correctly defined in [ai/agents/terminal_ui.md].

## Configuration
No configuration.
