# VoiceInput (`src/ai/modules/voice/voice_input.py`)

This file manages the entire voice interaction pipeline, handling microphone input, speech-to-text transcription via an external service, and routing the transcribed text to either the chat or an agent.

## Look here to
- configure the `VOICE_INPUT_URL` or `WAKE_MODEL` for the voice service
- implement custom logic for how the voice input is dispatched (e.g., forcing routing)
- understand how the `Router` decides between "agent" or "chat" based on transcribed text
- modify the logic for handling agent responses that require user input (`agent_waiting`)
- check the prerequisites for running voice input (e.g., `jarvis-wake` installation)

## Not here
- The actual speech-to-text transcription logic: handled by the external `jarvis-stt` service at `VOICE_INPUT_URL`.
- The wake word detection mechanism: handled by the `jarvis-wake` package.
- The core chat or agent logic: handled by the main `chat` object passed to `VoiceLoop`.

## How it works
### Initializing Voice Input
1. `run(prog, args)` is called, which first calls `VoiceSettings.from_config` to load all configuration parameters.
2. If `settings.target == "router"`, a `Router` instance is created using `prog.llm`.
3. A `VoiceLoop` is initialized with the settings, the optional router, and the agent runner (`prog.run_agent_turn`).
4. `loop.check_service()` verifies connectivity to the STT service.
5. The `VoiceLoop.__call__` method starts the process: it initializes the `WakeListener` and starts listening (either via microphone or a specified `audio_file`).
6. The loop enters `listener.wait(follow_up=follow_up)` until an utterance (`utt`) is received or the chat terminates.
7. If an utterance is received, `dispatch(chat, utt.text)` is called.

### Dispatching Text Input
1. `dispatch(chat, text)` checks if `self.run_agent` is set.
2. If `run_agent` is not set, the text is sent directly to the `chat` via `chat.send_chat(text)`.
3. If `run_agent` is set, it checks `self.agent_waiting` (if true, route is forced to "agent").
4. If not waiting, it checks `self.settings.target`. If "router", `self.router.choose(text)` is called to get `(route, text)`.
5. Otherwise, `prefixed_route(text)` is used to check for prefixes like "agente" or "conversa".
6. If the determined `route` is "agent", `self.run_agent(text, resume=resume)` is called, and `self.agent_waiting` is set based on the return value.
7. If the route is "chat" (or if the router/prefix logic defaults to it), `chat.send_chat(text)` is called.

## Changing it
### Changing the Router's Decision Logic
1. Modify the `ROUTER_PROMPT` string to change the instructions given to the LLM for routing.
2. If the routing logic needs to check for new keywords, update the `_PREFIXES` dictionary and the `_PREFIX_RE` regex.
3. Ensure the `Router.classify` method correctly handles the LLM state restoration by preserving `system_prompt`, `intercept_tools`, and `session_id` in the `finally` block.

### Modifying Voice Input Configuration Defaults
1. Update the default values within the `VoiceSettings` dataclass (e.g., `DEFAULT_URL`, `DEFAULT_THRESHOLD`).
2. If the configuration loading logic needs adjustment, modify the `VoiceSettings.from_config` method, paying attention to how `ProgramSetting` keys map to settings.

## Contracts & pitfalls
- The `Router` relies on the LLM object (`self._llm`) having specific attributes (`system_prompt`, `intercept_tools`, `session_id`) for its routing mechanism to function correctly.
- The `VoiceLoop` assumes that if `self.run_agent` returns `"awaiting_user"`, the next incoming utterance must be treated as an agent response, setting `self.agent_waiting = True`.
- The `prefixed_route` function requires the input text to start with a recognized prefix for routing to occur; otherwise, it defaults to `None`.
- The `VoiceSettings.from_config` method must handle the conversion of configuration values (e.g., string to `float` for `threshold`).

## Configuration
VOICE_INPUT_URL: Controls the HTTP endpoint for the STT service. Default: "http://127.0.0.1:8178".
VOICE_INPUT_TOKEN: Authentication token for the STT service. Default: None.
VOICE_INPUT_LANGUAGE: Specifies the language code for transcription. Default: "pt".
VOICE_INPUT_PROMPT: A default prompt used when no specific prompt is provided. Default: "Jarvis, abre o terminal.".
WAKE_MODEL: The name of the wake word model to use. Default: "hey_jarvis_v0.1".
WAKE_THRESHOLD: The minimum confidence threshold for wake word detection. Default: 0.5.
WAKE_FOLLOW_UP_SECONDS: The time to wait after a successful utterance before listening again. Default: 8.0.
WAKE_BEEP: Controls whether a beep sound is played during listening. Default: True.
WAKE_TARGET: Determines if the input should be routed via the router or sent directly to the chat. Default: "chat".
VOICE_INPUT_DEVICE: Specifies the audio input device name for microphone use. Default: None.
VOICE_INPUT_AUDIO_FILE: Path to a WAV file to use for testing instead of the microphone. Default: None.
