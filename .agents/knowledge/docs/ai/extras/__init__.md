# ai/extras/__init__.py

This file aggregates and exposes key functionalities related to AI operations, including console interaction, output formatting, thought parsing, logging, and handler management.

## Look here to
- access the console interaction utilities from the extras package
- use the output formatting tools provided by the extras package
- utilize the thought parsing logic within the extras package
- manage thinking logs using the extras package components
- instantiate or use the HandlerManager from the extras package

## Not here
- specific implementation details of `console` or `output_printer`
- the internal logic of `think_parser`
- the detailed logging mechanisms managed by `thinking_log_manager`

## How it works
Definitions only: no runtime flow. This file serves as an aggregation point, importing and exposing all public symbols from its submodules (`console`, `output_printer`, `think_parser`, `thinking_log_manager`) and explicitly importing `HandlerManager` from `handler_manager`.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
No special contracts.

## Configuration
No configuration.
