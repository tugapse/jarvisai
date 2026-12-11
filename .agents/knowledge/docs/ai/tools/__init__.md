# Agent tools package (`ai/tools/__init__.py`)

This file exposes the core components for defining and managing agent tools, including the `@tool` decorator, the `ToolCategory` contract, and the tool registry mechanism.

## Look here to
- How do I define a new function as an agent tool?
- Where is the `ToolCategory` contract defined?
- How do I access the `@tool` decorator for tool registration?
- What are the available exceptions related to tool categories?

## Not here
- The specific implementation details of the `@tool` decorator: see [ai/tools/base.md](/ai/tools/base.md).
- The structure and validation logic of tool categories: see [ai/tools/category.md](/ai/tools/category.md).
- The overall package structure: see [ai/__init__.md](/ai/__init__.md).

## How it works
Definitions only: no runtime flow. This file aggregates and exposes the public API components (`tool`, `ToolCategory`, `ToolCategoryError`) from its submodules for external use.

## Changing it
No extension points: change the code directly.

## Contracts & pitfalls
The exposed symbols (`tool`, `ToolCategory`, `ToolCategoryError`) must be correctly imported and used by consumers to ensure tool registration and categorization work as expected.

## Configuration
No configuration.
