# VoiceInput (`src/ai/modules/voice/voice_input.py`)

This file manages the entire pipeline for voice interaction, handling wake word detection, speech-to-text transcription via an external service, and dispatching the resulting text to either the chat or an agent.

## Look here to
- configure the `VOICE_INPUT_URL` or `WAKE_MODEL` for the voice engine
- implement the routing logic by modifying `ROUTER_PROMPT` or `prefixed_route`
- change how the voice input is processed when the `target` is set to "router"
- understand the flow when `run_agent` is active and how `agent_waiting` is managed
- check the error handling for when the `jarvis-stt` service is unreachable

## Not here
- The actual speech-to-text transcription logic: handled by the external `jarvis-stt` service.
- The wake word detection logic: handled by the `jarvis-wake` package.
- The definition of the LLM object passed to `Router`: this file only holds a reference to it.

## How it works
### Initializing Voice Input
1. `run(prog, args)` calls `VoiceSettings.from_config` to load all configuration parameters.
2. If `settings.target == "router"`, a `Router` instance is created using `prog.llm`.
3. A `VoiceLoop` is initialized with settings, the router (if applicable), and `prog.run_agent_turn`.
4. `loop.check_service()` verifies connectivity to the STT service.
5. `loop.__call__(chat)` starts the listening process:
    a. It initializes `WakeListener` using `SttClient`.
    b. It starts the listener (`listener.start()` or `listener.start_audio()` if `audio_file` is set).
    c. It enters a `while not chat.terminate` loop, waiting for utterances via `listener.wait()`.
    d. Upon receiving an utterance (`utt`), it calls `loop.dispatch(chat, utt.text)`.
    e. It updates `follow_up` based on `settings.follow_up`.

### Dispatching Text
1. `loop.dispatch(chat, text)` determines the destination based on configuration and state:
    a. If `run_agent` is `None`, the text goes directly to `chat.send_chat(text)`.
    b. If `run_agent` is present, it checks `self.agent_waiting` (if true, route is "agent").
    c. If `self.settings.target == "router"` and `self.router` exists, `self.router.choose(text)` is called to get the route.
    d. Otherwise, `prefixed_route(text)` is used to check for explicit prefixes ("agente", "conversa").
2. If the determined `route` is "agent" or the target is "router", the agent logic is invoked:
    a. `self.agent_waiting` is set to the result of `self.run_agent(text, resume=resume) == "awaiting_user"`.
    b. If the route is "agent", the function returns immediately, allowing the agent's response to be spoken back.
3. If the route is "chat", the text is sent to `chat.send_chat(text)`.

## Changing it
### Changing the Router's Decision Logic
1. Modify `ROUTER_PROMPT` to change the instructions given to the LLM for routing.
2. If you need to change how the LLM's output is interpreted, modify `parse_route`.
3. If you want to change the fallback behavior when the LLM fails to classify, modify the `except Exception as e:` block in `Router.choose`.

### Modifying Prefix-Based Routing
1. Update the `_PREFIXES` dictionary to map new keywords to "agent" or "chat".
2. Adjust the regular expression in `_PREFIX_RE` if the expected voice phrasing changes.

## Contracts & pitfalls
- The `Router` relies on the LLM object passed to it having specific attributes (`system_prompt`, `intercept_tools`, `session_id`) for proper session management.
- `VoiceLoop` assumes that if `run_agent` returns `"awaiting_user"`, the next utterance should be routed to the agent.
- The `VoiceSettings.from_config` method strictly enforces that `target` must be one of `TARGETS` ("chat" or "router"), defaulting to "chat" otherwise.
- `_reply_text` handles various return types from the LLM, but complex nested structures might require manual inspection of the LLM's output format.

## Configuration
VOICE_INPUT_URL: Controls the HTTP endpoint for the STT service. Default: "http://127.0.0.1:8178".
VOICE_INPUT_TOKEN: Authentication token for the STT service. Default: None.
VOICE_INPUT_LANGUAGE: Specifies the language for transcription. Default: "pt".
VOICE_INPUT_PROMPT: A default prompt used when no specific prompt is provided. Default: "Jarvis, abre o terminal.".
WAKE_MODEL: The name of the wake word model to use. Default: "hey_jarvis_v0.1".
WAKE_THRESHOLD: The required confidence threshold for wake word detection. Default: 0.5.
WAKE_FOLLOW_UP_SECONDS: The time to wait after speech before assuming the utterance is complete. Default: 8.0.
WAKE_BEEP: Controls whether a beep sound is used during listening. Default: True.
WAKE_TARGET: Determines if input is routed via the router or sent directly to chat. Default: "chat".
VOICE_INPUT_DEVICE: Specifies the audio input device name. Default: None.
VOICE_INPUT_AUDIO_FILE: Path to a WAV file for testing instead of using the microphone. Default: None.
