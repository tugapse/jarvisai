# ai/cli/memory.py (`src/ai/cli/memory.py`)

This file defines the command-line interface structure and execution logic for managing the system's long-term memory.

## Look here to
- How do I list all memories, including superseded or forgotten ones?
- What arguments control the memory search query and filtering by kind?
- Where is the logic to resolve conflicting memories using the model?
- How do I delete a memory permanently instead of just forgetting it?
- What is the entry point for running any memory action from the CLI?

## Not here
- The definition of the memory structure or the underlying vector storage is in [ai/modules/vector_memory/vector_memory.md](/ai/modules/vector_memory/vector_memory.md).
- The rendering logic for displaying memory lists and details is in [ai/agents/chat_ui/renderer.md](/ai/agents/chat_ui/renderer.md).
- The base command registration utilities are in [ai/cli/base.md](/ai/cli/base.md).

## How it works
### CLI Command Registration
1. `register` is called to set up the main `memory` command using `add_command` from [ai/cli/base.md](/ai/cli/base.md).
2. Subcommands (`list`, `search`, `show`, `forget`, `restore`, `conflicts`, `consolidate`) are added to the main action parser using `add_command`.

### Running a Memory Action
1. `memory_command` is the entry point, triggered after the program setup.
2. It retrieves the `memory_action` from the parsed arguments.
3. It checks if `prog.vector_memory` (the LTM instance) is available; otherwise, it calls `func.error` and exits.
4. It calls `run_action(ltm, args, func.out)` to execute the specific memory operation.
5. `run_action` dispatches based on `args.memory_action`:
    - **list**: Calls `ltm.list_memories` with filtering arguments (`kinds`, `include_inactive`, `limit`) and renders the result via `view.render_list`.
    - **search**: Calls `ltm.search` with the joined query and filtering, rendering hits via `view.render_list`.
    - **show**: Retrieves a single record using `ltm.get_memory(refs[0])` and renders it via `view.render_detail`.
    - **forget/restore**: Calls `ltm.forget` or `ltm.restore` on the provided IDs, reporting success or failure.
    - **conflicts**: Calls `ltm.conflict_groups()` and renders the groups via `view.render_groups`.
    - **consolidate**: Calls `ltm.consolidate` with provided limits/dry-run flags, rendering the report via `view.render_consolidation`.

## Changing it
### Modifying Memory Listing Behavior
1. Update the `listing` command arguments in `register` to accept new filtering options.
2. Modify the call to `ltm.list_memories` within `run_action` to incorporate the new filter logic.
3. Update the rendering call to `view.render_list` if the new filter affects display metadata.

### Implementing a New Memory Action (e.g., 'prune')
1. Add a new subcommand to the `actions` parser within `register`.
2. Implement a new branch in `run_action` to handle the new action string.
3. Define the necessary logic using the `ltm` object (e.g., calling `ltm.prune(...)`).
4. Ensure the return code logic (0 for success, 1 for failure) is consistent with existing actions.

## Contracts & pitfalls
- The system relies on `prog.vector_memory` being present and initialized for any memory command to function; otherwise, it fails early.
- `run_action` assumes that if `args.memory_refs` is provided for `show`, it contains at least one ID.
- The `forget` action distinguishes between marking a memory as forgotten (default) and permanent deletion (`--delete`).
- `consolidate` defaults to using `MODEL_CONFIG_NAME` if `--model` is not specified.

## Configuration
No configuration.
