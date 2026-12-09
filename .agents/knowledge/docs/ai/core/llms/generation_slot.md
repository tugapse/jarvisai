# GenerationSlot (`src/ai/core/llms/generation_slot.py`)

This file manages the state of an engine's generation slot, tracking how many generations are actively running and how many are queued waiting for access to a shared lock.

## Look here to
- How to track the number of queued generations waiting for an engine lock.
- Where to implement a listener that reacts to changes in running/waiting generation counts.
- How to wrap an existing lock acquisition/release cycle to report generation status.

## Not here
- The implementation details of the underlying lock mechanism being wrapped.
- The logic for displaying the generation status (e.g., in `ai ps`).
- The definition of the `threading.Lock` object itself.

## How it works
### Acquiring a generation slot
1. `hold(lock)` is called, which immediately calls `self._change(waiting=1)` to increment the waiting count.
2. The code attempts to acquire the provided `lock.acquire()`.
3. If acquisition fails (raises `BaseException`), `self._change(waiting=-1)` is called to revert the waiting count, and the exception is re-raised.
4. If acquisition succeeds, `self._change(waiting=-1, running=1)` is called to decrement waiting and increment running.
5. The `yield` statement executes the protected block of code.
6. In the `finally` block, `lock.release()` is called, followed by `self._change(running=-1)` to decrement the running count.

### Notifying listeners on state change
1. `subscribe(listener)` adds a callable to `self._listeners`.
2. `unsubscribe(listener)` removes a callable from `self._listeners`.
3. `_change(running, waiting)` updates `self.running` and `self.waiting` under `self._counts_lock`.
4. After updating counts, it iterates over a copy of `self._listeners` and calls each `listener()`, catching any exceptions to ensure the notification process does not halt other listeners.

## Changing it
### Modifying listener notification behavior
1. Modify the `try...except Exception` block within `_change` to handle specific exceptions instead of catching all exceptions.
2. Ensure that the listener list is copied (`list(self._listeners)`) before iteration to prevent iteration errors if listeners modify the list during notification.

### Changing how waiting/running counts are updated
1. Adjust the arguments passed to `self._change` within `hold` (e.g., changing `waiting=1` to `waiting=2`) to alter the initial state reporting when entering the context manager.
2. Update the logic inside `_change` if the definition of "running" or "waiting" needs to change (e.g., changing `max(0, ...)` logic).

## Contracts & pitfalls
- Listeners registered via `subscribe` must be robust; any exception thrown by a listener during notification will be caught and ignored by `_change` to prevent blocking other listeners.
- The `hold` context manager relies entirely on the provided `lock` being correctly acquired and released by the caller; failure to release the lock will cause `self.running` to remain incorrectly high.
- The `_counts_lock` protects the internal state (`running`, `waiting`, `_listeners`) during updates via `_change`.

## Configuration
No configuration.
