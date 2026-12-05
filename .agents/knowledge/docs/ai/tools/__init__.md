# Agent tools package (`ai/tools/__init__.py`)

This file exposes the core components for defining and managing agent tools, including the `@tool` decorator, the `ToolCategory` contract, and the tool registry mechanism.

## Look here to
- How do I register a new tool definition?
- Where is the `@tool` marker defined and used?
- What is the contract for defining a `ToolCategory`?
- How can I handle errors related to tool categories?

## Not here
- The specific implementation details of the `@tool` decorator: see [ai/tools/base.md](/ai/tools/base.md).
- The structure and validation logic of `ToolCategory`: see [ai/tools/category.md](/ai/tools/category.md).
- The overall package structure: see [ai/__init__.md](/ai/__init__.md).

## How it works
Definitions only: no runtime flow. This file serves as the public interface, making `tool`, `ToolCategory`, and `ToolCategoryError` available for use across the repository.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
- The exported symbols (`tool`, `ToolCategory`, `ToolCategoryError`) are the primary entry points for tool definition and management.
- Changes to these symbols must be reflected in any consuming code that relies on this package's public API.

## Configuration
No configuration.
