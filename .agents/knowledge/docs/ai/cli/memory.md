# ai/cli/memory.py (`ai/cli/memory.py`)

This file defines the command-line interface structure and execution logic for managing the system's long-term memory.

## Look here to
- How do I list all active and inactive memories in the folder's long-term memory?
- What arguments are needed to search memories by a specific subject query?
- How can I force the system to resolve conflicting memories using the model?
- Where is the logic to restore a memory that was previously forgotten or superseded?
- How do I specify a memory kind when listing or searching memories?

## Not here
- The definition of the memory structure or the underlying vector database operations ([ai/modules/vector_memory/vector_memory.md](/ai/modules/vector_memory/vector_memory.md)).
- The rendering logic for memory lists and details ([ai/agents/chat_ui/renderer.md](/ai/agents/chat_ui/renderer.md)).
- The core command registration mechanism ([ai/cli/base.md](/ai/cli/base.md)).

## How it works
### Running the memory command
1. The entry point is triggered via `memory_command` after the program setup.
2. It checks if `vector_memory` is available on the program object (`ltm`). If not, it errors out.
3. It calls `run_action` with the memory object (`ltm`), parsed arguments (`args`), and output handler (`func.out`).
4. `run_action` determines the action based on `args.memory_action`.
    - If `list`, it calls `ltm.list_memories` and renders the result using `view.render_list`.
    - If `search`, it calls `ltm.search` and renders the hits using `view.render_list`.
    - If `show`, it retrieves a single record via `ltm.get_memory` and renders it.
    - If `forget` or `restore`, it calls `ltm.forget` or `ltm.restore` respectively, reporting success/failure.
    - If `conflicts`, it calls `ltm.conflict_groups()` and renders the groups.
    - If `consolidate`, it calls `ltm.consolidate` and renders the report.

## Changing it
### Modifying the default limit for memory listing
1. Update the `memory_limit` default value within the `DEFAULTS` dictionary in `ai/cli/memory.py`.
2. If the default needs to be changed for the `list` command specifically, modify the default value passed to `ltm.list_memories` inside `run_action`.

### Adding a new memory action (e.g., 'prune')
1. Define the new action string (e.g., "prune") and its associated arguments in `register`.
2. Implement the logic for the new action within `run_action`, calling the appropriate method on the `ltm` object.
3. Ensure the new action is handled correctly in the `if/elif` structure of `run_action`.

## Contracts & pitfalls
- The `memory_command` relies on `prog.vector_memory` being present; if it is `None`, the program exits with an error referencing `VECTOR_MEMORY_ENABLED`.
- `run_action` assumes that if `args.memory_refs` is provided for `show`, it contains at least one ID.
- The `consolidate` action defaults to using `MODEL_CONFIG_NAME` if `--model` is not specified.
- The `forget` action distinguishes between marking as forgotten (default) and permanent deletion via the `--delete` flag.

## Configuration
No configuration.
