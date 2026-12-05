# Voice CLI (`src/ai/cli/voice.py`)

This file defines the command-line interface entry point for interacting with JARVIS using voice input, handling speech-to-text and text-to-speech responses.

## Look here to
- How to run the voice chat with a specific model file (e.g., `ai voice -md gemma.json`).
- Where to configure the microphone device or input URL for `ai voice`.
- How to specify whether the response should be spoken or only printed (`--no-tts`).
- How to direct the voice input to the general chat or to the agent/tools (`--target router`).

## Not here
- The core logic for speech-to-text or text-to-speech processing is in `ai/modules/voice/voice_input.py`.
- The base command structure and argument parsing utilities are in `ai/cli/base.py`.
- The overall application initialization is managed by `ai/__init__.py`.

## How it works
### Voice Command Execution Flow
1. The `register` function sets up the `voice` command using `add_command` from `ai/cli/base.py`.
2. When executed, `voice_command` is called, which checks if `voice_mode` is true.
3. If active, `voice_command` sets `args.voice_no_tts` based on the presence of the `--no-tts` flag.
4. `voice_input.run(prog, args)` is called, which initiates the voice interaction loop managed by the voice module.
5. The program exits with status 0 after `voice_input.run` completes.

## Changing it
### Modifying Voice Input Parameters
1. Update the `add_argument` call within `register` to add a new CLI flag.
2. If the new flag needs to influence the core voice loop, modify the logic inside `voice_command` to process the new argument.
3. If the new flag requires configuration outside the CLI, update the `DEFAULTS` dictionary.

## Contracts & pitfalls
- The voice module requires the "Voice input" engine to be installed (`ai install`).
- The system relies on a `jarvis-stt` service being running or accessible via `VOICE_INPUT_URL`.
- The `--target` choice must be either "chat" or "router" as defined in the choices argument.
- If `--no-tts` is used, the voice engine is not loaded, meaning no spoken output will occur.

## Configuration
VOICE_INPUT_URL: Controls the address for the STT service; defaults to `VOICE_INPUT_URL` environment variable or `http://127.0.0.1:8178`.
VOICE_INPUT_LANGUAGE: Controls the language for STT; defaults to "pt" if not specified.
WAKE_THRESHOLD: Controls the wake word score threshold; defaults to `WAKE_THRESHOLD` environment variable or 0.5.
WAKE_FOLLOW_UP_SECONDS: Controls how long to listen after a response; defaults to `WAKE_FOLLOW_UP_SECONDS` environment variable or None.
WAKE_BEEP: Controls beep behavior; defaults to `WAKE_BEEP` environment variable or 0.
