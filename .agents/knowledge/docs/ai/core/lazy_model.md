# LazyModel (`ai/core/lazy_model.py`)

This file implements a proxy object, `LazyModel`, that defers the actual loading of the primary program model until the first attribute access or assignment occurs.

## Look here to
- How to trigger the loading of the actual model instance for the first time?
- Where is the function responsible for loading the model supplied during initialization?
- How to ensure attribute writes are correctly propagated to the underlying model?
- What happens if the model loading function returns None?

## Not here
- The definition of the actual model object being proxied.
- The implementation details of the model loading function passed to `__init__`.

## How it works
### Accessing an attribute
1. An attribute access (e.g., `model.chat`) triggers `__getattr__`.
2. `__getattr__` calls `self._model()`, which executes the stored loading function (`self._load()`).
3. If the loaded model is `None`, a `RuntimeError` is raised.
4. The actual attribute is retrieved from the loaded model using `getattr(self._model(), name)`.

### Setting an attribute
1. An attribute assignment (e.g., `model.setting = value`) triggers `__setattr__`.
2. `__setattr__` calls `self._model()` to get the loaded model.
3. The value is then set on the underlying model using `setattr(self._model(), name, value)`.

## Changing it
### Changing the error on failed model load
1. Modify the `RuntimeError` message within `_model()` in `ai/core/lazy_model.py`.
2. No other files need modification as this is an internal exception handling mechanism.

## Contracts & pitfalls
- The `load` function passed to `__init__` must successfully return a non-None object upon first call, or a `RuntimeError` will be raised.
- Attribute writes are always forwarded to the underlying model via `__setattr__`.
- The object is always considered truthy (`__bool__` always returns True).

## Configuration
No configuration.
