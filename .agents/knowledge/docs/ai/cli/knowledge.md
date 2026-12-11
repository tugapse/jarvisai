# Knowledge Management CLI (`src/ai/cli/knowledge.py`)

This file provides the command-line interface for building, listing, forgetting, syncing, and querying the project knowledge managed by the agents.

## Look here to
- How do I generate the project knowledge for the current directory or a specific source root?
- Where can I find the command to list all projects that have registered knowledge?
- What options control which file types or build modes are used when running `ai knowledge build`?
- How do I exchange knowledge between this local project and a remote JARVIS server?
- How do I ask a question against the aggregated knowledge of all projects?

## Not here
- The specific logic for parsing file kinds: handled in [ai/modules/knowledge/builder.py](/ai/modules/knowledge/builder.md).
- The implementation of the knowledge registry: found in [ai/modules/knowledge/registry.py](/ai/modules/knowledge/registry.md).
- The UI rendering logic for displaying knowledge details: located in [ai/cli/knowledge_view.py](/ai/cli/knowledge_view.md).
- The underlying model configuration: referenced via `prog.llm` and `MODEL_CONFIG_NAME`.

## How it works
### Building Knowledge
1. Entry point is `build(prog, args, directory_manager)`.
2. Checks if `args.build_knowledge` is set; otherwise, returns.
3. Verifies the knowledge module is enabled (`prog.modules["knowledge"]`).
4. Calls `service.preview(project, **options, **overrides)` to determine files to touch.
5. If `preview["files"]` is empty:
    a. If orphans exist, it calls `service.prune()` and exits.
    b. If no files are to be built, it checks for `--export` and calls `service.export()`.
6. If files exist:
    a. If `--yes` is not set, it prompts the user via `confirm()`.
    b. If `prog.llm` is missing, it errors out.
    c. Calls `service.build()` with progress reporting via `progress()` function.
    d. Renders the final report and exits.

### Listing Knowledge
1. Entry point is `registry_command(prog, args, directory_manager)`.
2. Checks if `knowledge_list` or `knowledge_forget` is set.
3. If `knowledge_forget` is set, it uses `KnowledgeRegistry().remove_source()` and exits.
4. If `knowledge_list` is set:
    a. If `knowledge_list_scope` is "all", it iterates through `registry.projects()` and renders summaries using `project_summary()`.
    b. Otherwise, it renders details for the current project using `project_details()`.

### Syncing Knowledge
1. Entry point is `sync_command(prog, args, directory_manager)`.
2. Initializes `RemoteServer` using `args.knowledge_sync`.
3. Determines `pull` and `push` flags based on `--pull` and `--push`.
4. Calls `sync_with()` from [ai/modules/knowledge/sync.py](/ai/modules/knowledge/sync.md) to perform the exchange, handling `SyncError` or `RemoteServerError`.
5. Reports the results based on `report["dry_run"]`.

### Querying Knowledge
1. Entry point is `query(prog, args, directory_manager)`.
2. Sets the agent pipeline to `QUERY_PIPELINE` ("knowledge.json").
3. If `query_words` are provided, they are packaged into `namespace.msg` via `_JoinMessage`.
4. Sets `agent=True` to initiate the knowledge-aware chat session.

## Changing it
### Modifying Build File Selection Logic
1. Adjust the logic within `build()` to change how `overrides` dictionary is constructed, specifically modifying how `args.kb_ext` or `args.kb_files` are processed before calling `service.preview()`.
2. Ensure any changes to file selection logic are tested against the behavior defined in `ai/modules/knowledge/builder.py`.

### Changing Sync Behavior
1. Modify `sync_command()` to alter how `pull` and `push` flags are derived from command-line arguments, potentially changing the default behavior of `pull = not getattr(args, "sync_push", False)`.
2. Update the reporting logic in `sync_command()` if the structure of the report returned by `sync_with()` changes.

## Contracts & pitfalls
- The `build` function relies on `prog.llm` being present; if it is absent, the build fails immediately.
- The `confirm()` function requires an interactive terminal (`sys.stdin.isatty() and sys.stdout.isatty()`) to proceed; non-interactive runs require `--yes`.
- `registry_command` assumes that if `knowledge_forget` is provided, the ID exists in the registry for the current project path.
- The `sync_with` function dictates that the version made from the current source wins in conflicts, and nothing is deleted.

## Configuration
No configuration.
