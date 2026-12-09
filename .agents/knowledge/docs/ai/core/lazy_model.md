# LazyModel (`src/ai/core/lazy_model.py`)

This file provides a proxy object, `LazyModel`, that defers the actual loading of the primary program model until the first attribute access or assignment occurs.

## Look here to
- How to trigger the actual loading of the model instance?
- Where is the model loading function (`load`) passed into the `LazyModel`?
- How to ensure that attribute writes modify the real model instance?
- What happens if the underlying model loading function returns `None`?

## Not here
- The definition of the model loading function itself: this is provided externally to `LazyModel`.
- The specific implementation of the model: `LazyModel` only wraps the loading mechanism.

## How it works
### Accessing the Model
1. An instance of `LazyModel` is created, storing the `load` function via `__init__`.
2. When an attribute is accessed (e.g., `model.chat`), `__getattr__` is called.
3. `__getattr__` calls `self._model()`, which executes the stored `_load()` function to retrieve the actual model.
4. If `_load()` returns `None`, a `RuntimeError` is raised.
5. The retrieved model is then used to fetch the requested attribute.

### Setting Attributes on the Model
1. When an attribute is set (e.g., `model.config = value`), `__setattr__` is called.
2. `__setattr__` retrieves the current model via `self._model()`.
3. The attribute is then set directly on the real model instance using `setattr(self._model(), name, value)`.

## Changing it
### Changing the Error on Model Failure
1. Modify the `RuntimeError` message within `_model()` in `src/ai/core/lazy_model.py`.
2. No other files need to change as this is an internal exception handling mechanism.

## Contracts & pitfalls
- The `load` function passed to `__init__` must return a valid object instance; otherwise, accessing any attribute will raise a `RuntimeError`.
- Attribute writes (`__setattr__`) are guaranteed to modify the underlying model instance, not the proxy object.
- The proxy object always reports `True` for boolean checks (`__bool__`).

## Configuration
No configuration.
