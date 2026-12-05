# KnowledgeTools (`src/ai/modules/knowledge/tools.py`)

This file provides the `KnowledgeTools` class, which wraps various functions to interact with the `KnowledgeStore`, allowing agents to search, inspect, and update the project's knowledge base.

## Look here to
- How do I search the project knowledge base by meaning?
- Where can I find the structure (component card) of a specific source file?
- How do I check which files depend on or are used by a given file?
- What is the process for loading new source folders into the knowledge base?
- How do I trigger a knowledge update for changed or missing files?
- How do I check the current status and completeness of the knowledge base?

## Not here
- The definition of the knowledge store itself: handled by `ai.modules.knowledge.sources.md` or related components.
- The specific logic for parsing source entries: handled by `ai.modules.knowledge.sources.md`.
- The core logic for building knowledge: handled by `ai.modules.knowledge.builder.md`.

## How it works
### Building tools
1. `get_category_tools` is called: It first calls `get_build_tools` to get tools like `knowledge_status`, `update_knowledge`, and `ingest_knowledge`.
2. It checks `self.store.has_sources()`: If sources exist, it updates the tool list by calling `get_tools` (which returns query tools).
3. The final list of callable tools is returned.

### Querying tools
1. `get_tools` is called: It returns a dictionary mapping names like `"search_knowledge"` to the corresponding methods.
2. When a tool like `search_knowledge` is invoked, it retrieves the `query` from `kwargs`.
3. It calls `self.store.search(str(query), top_k=top_k, sources=self.scope)` to perform the search against the knowledge store.
4. Results are processed, paths are displayed via `display_path`, and the final structured result is returned.

### Knowledge Ingestion Flow
1. `ingest_knowledge` is called with a `path`.
2. `parse_source_entry` (from `ai.modules.knowledge.sources`) is used to create a specification (`spec`) based on the path and kind.
3. Path validation ensures `spec.path` is within the project root.
4. `self.store.add_source(spec, reload=True)` is called to load the source into the store.
5. If a service exists on the store, `service.registry.add_sources` registers the source for the project.

### Knowledge Update Flow
1. `update_knowledge` is called, specifying `paths`, `mode` (e.g., "changed"), and `kinds`.
2. The service checks for availability (`service` and `self.llm` must be present).
3. `parse_kinds` is used to validate the requested kinds.
4. `service.build` is executed, passing the project root, LLM, mode, paths, and kinds to generate/refresh knowledge.
5. The report detailing `done`, `failed`, and `remaining` is returned.

## Changing it
### Modifying search_knowledge parameters
1. Update the logic within `search_knowledge` to accept new query parameters.
2. Ensure any new parameters are handled in the `kwargs.get()` calls, respecting the existing fallback logic (e.g., `query` defaults).
3. If the new parameter requires specific validation, implement it before calling `self.store.search`.

### Adding a new knowledge tool
1. Define a new method on `KnowledgeTools` that accepts `**kwargs` and returns a structured dictionary.
2. Register this new method in `get_tools` by adding a new key-value pair.
3. If the tool requires knowledge building, ensure it is listed in `get_build_tools` if it's meant to be used during knowledge generation.

## Contracts & pitfalls
- The `set_scope` method must be called by the orchestrator before an agent step to ensure thread-local context isolation.
- `search_knowledge` requires a `query` parameter; failure to provide it results in a specific FAILED status.
- `get_component` relies on the path being present in the knowledge base; otherwise, it returns FAILED.
- `update_knowledge` requires `self.llm` to be set via `set_llm` before it can execute successfully.
- `knowledge_neighbors` relies on the path existing in the knowledge base; otherwise, it returns FAILED.

## Configuration
No configuration.
