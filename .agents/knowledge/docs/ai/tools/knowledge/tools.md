# KnowledgeTools (`src/ai/tools/knowledge/tools.py`)

This file provides the `KnowledgeTools` class, which wraps various functions to interact with a `KnowledgeStore`, allowing agents to search, inspect, and update the project's knowledge base.

## Look here to
- How do I search the project knowledge base by meaning?
- Where can I find the structural information (component card) for a specific file?
- How do I check which files depend on or are used by a given file?
- What is the process for loading new source files into the knowledge base?
- How do I trigger a knowledge base update or refresh for changed files?
- How can I check the current status and completeness of the knowledge base?

## Not here
- The definition of the `KnowledgeStore` itself: managed by the injected `store` object.
- The specific implementation of path display logic: handled by `display_path` in [ai/modules/knowledge/project_paths.md](/ai/modules/knowledge/project_paths.md).
- The core logic for parsing source entries: handled by `parse_source_entry` in [ai/modules/knowledge/sources.md](/ai/modules/knowledge/sources.md).
- The definition of the base `tool` decorator: found in [ai/tools/base.md](/ai/tools/base.md).

## How it works
### Building tools
1. `get_category_tools` is called to retrieve all available tools.
2. It first calls `get_build_tools` to get tools that always exist (`knowledge_status`, `update_knowledge`, `ingest_knowledge`).
3. It checks `self.store.has_sources()`. If sources exist, it calls `get_tools` to include query tools (`search_knowledge`, `get_component`, etc.); otherwise, only build tools are returned.

### Searching knowledge
1. `search_knowledge` accepts a query via `query`, `search`, or `pattern`.
2. It validates the query and sets `top_k` (defaulting to 5, capped between 1 and 15).
3. It calls `self.store.search(str(query), top_k=top_k, sources=self.scope)` to get hits.
4. If hits exist, it iterates through them, formatting the results with `display_path` and truncating summaries using `_ellipsis`.

### Getting component structure
1. `get_component` accepts a path via `path`, `file`, or `component`.
2. It calls `self.store.get_component(str(path), sources=self.scope)`.
3. If successful, it converts the result to a dictionary, applies `display_path` to all path fields, and ensures `uses`, `used_by`, etc., contain display paths.

### Updating knowledge
1. `update_knowledge` requires `service` and `self.llm` to be available.
2. It validates `paths` (from `paths`, `path`, or `files`) and determines the `mode` (`missing`, `changed`, or `all`).
3. It parses `kinds` using `parse_kinds`.
4. It calls `service.build(get_project_root(), llm=self.llm, mode=mode, files=paths, max_files=max_files, kinds=kinds)` to execute the build process.

## Changing it
### Modifying search_knowledge parameters
1. Update the logic within `search_knowledge` to accept new keyword arguments.
2. Ensure the fallback logic for `query` (`kwargs.get("query") or kwargs.get("search") or kwargs.get("pattern")`) is updated if a new primary search parameter is introduced.
3. Verify that the error handling in `search_knowledge` correctly propagates exceptions from `self.store.search`.

### Changing knowledge ingestion source types
1. Modify `ingest_knowledge` to support a new `kind` type (e.g., 'test_results').
2. Update the `kind` validation logic by modifying `parse_source_entry` in [ai/modules/knowledge/sources.md](/ai/modules/knowledge/sources.md) if necessary.
3. Update the `kind` handling within `ingest_knowledge` to correctly process the new source type.

## Contracts & pitfalls
- The `set_scope` method must be called by the orchestrator before any agent step to ensure thread-local context is set correctly for concurrent server runs.
- `search_knowledge` relies on `self.store.has_sources()` returning a callable that correctly reflects source availability.
- `get_component` and `knowledge_neighbors` rely on `display_path` correctly resolving paths relative to the project root.
- `update_knowledge` requires `self.llm` to be set via `set_llm` before it can execute successfully.
- `ingest_knowledge` strictly enforces that the provided path must be inside the project root to prevent path traversal attacks.

## Configuration
No configuration.
