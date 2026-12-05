# ai/extras/__init__.py

This file aggregates and exposes key functionalities related to AI operations, including console interaction, output formatting, thought parsing, logging, and handler management.

## Look here to
- access the console interface from the `ai/extras` package
- use the output formatting utilities provided by `ai/extras`
- utilize the thought parsing logic defined in `ai/extras`
- manage logging through the `ai/extras` package
- instantiate or use the `HandlerManager` from `ai/extras`

## Not here
- specific implementation details of `console` or `output_printer` (see respective modules)
- configuration settings for AI extras (check environment variables or dedicated config files)

## How it works
Definitions only: no runtime flow. This file acts as an aggregation point, importing and exposing all public members from `console`, `output_printer`, `think_parser`, `thinking_log_manager`, and `handler_manager` directly under the `ai.extras` namespace.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
No special contracts.

## Configuration
No configuration.
