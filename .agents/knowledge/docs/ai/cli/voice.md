# Voice CLI (`src/ai/cli/voice.py`)

This file registers and executes the command-line interface for interacting with JARVIS via voice input, handling speech-to-text and text-to-speech responses.

## Look here to
- How to configure the voice input URL or language for `ai voice`?
- What options control the wake word sensitivity or follow-up listening time?
- How do I force the voice interaction to use the agent logic instead of the general chat?
- Where is the entry point to start the voice interaction loop?

## Not here
- The specific implementation of speech-to-text or text-to-speech: handled by `ai/modules/voice/voice_input.py`.
- The definition of the command structure: handled by `ai/cli/base.py`.
- The overall application initialization: handled by `ai/__init__.py`.

## How it works
### Voice Command Execution Flow
1. The `register` function sets up the `voice` command using `add_command` from `ai/cli/base.py`.
2. When invoked, the command sets `voice_mode=True` and ensures the `voice` module is loaded.
3. The `voice_command` function is called, which checks if `voice_mode` is true.
4. It determines if TTS should be disabled by checking if `modules` is empty (i.e., if `--no-tts` was used).
5. `voice_input.run(prog, args)` is called, which initiates the main voice interaction loop using the logic in `ai/modules/voice/voice_input.py`.
6. Upon completion, `sys.exit(0)` terminates the process.

## Changing it
### Modifying Wake Word Threshold
1. Update the default value for `WAKE_THRESHOLD` in the system configuration (if applicable).
2. Modify the `--threshold` argument definition in `register` if a new default or validation is required.
3. Ensure the consuming logic in `ai/modules/voice/voice_input.py` correctly uses the provided `voice_threshold`.

### Changing the Default Target Behavior
1. Modify the default value for `WAKE_TARGET` in the system configuration.
2. Update the `choices` tuple in the `--target` argument definition within `register` if new targets are needed.
3. Verify that `voice_input.run` correctly interprets the `voice_target` argument when deciding between "chat" and "router".

## Contracts & pitfalls
- The system requires the "Voice input" engine (`ai install`, it installs jarvis-wake) and a jarvis-stt service to be running.
- The `--target` choice must be either "chat" or "router"; forcing "router" with specific arguments can force agent interaction.
- If `--no-tts` is used, the `modules` list is set to `[]`, which dictates that the voice engine should only print answers.
- The `voice_command` function relies on `voice_mode` being set correctly by the parser before execution.

## Configuration
VOICE_INPUT_URL: Controls the address for the jarvis-stt service; defaults to `http://127.0.0.1:8178` if not specified via `--url`.
VOICE_INPUT_LANGUAGE: Controls the language for speech-to-text; defaults to "pt" if not specified via `--language`.
WAKE_THRESHOLD: The score required for the wake word to be recognized; defaults to 0.5 if not specified via `--threshold`.
WAKE_FOLLOW_UP_SECONDS: How long to listen after an answer without the wake word; defaults to `None` if not specified via `--follow-up`.
WAKE_BEEP: Controls the beep sound during wake/end; defaults to `True` (or controlled by `--no-beep`).
