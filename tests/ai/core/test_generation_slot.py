"""GenerationSlot: counts the generation holding an engine lock and the ones waiting for it."""

import threading
import time

from ai.core.llms.generation_slot import GenerationSlot


def wait_for(condition, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.01)
    return False


def test_one_runs_and_the_others_wait():
    slot, lock, release = GenerationSlot(), threading.Lock(), threading.Event()

    def generate():
        with slot.hold(lock):
            release.wait(2)

    threads = [threading.Thread(target=generate) for _ in range(3)]
    for t in threads:
        t.start()
    assert wait_for(lambda: slot.running == 1 and slot.waiting == 2)
    release.set()
    for t in threads:
        t.join(2)
    assert (slot.running, slot.waiting) == (0, 0)
    assert not lock.locked()


def test_listeners_hear_every_change_and_are_added_once():
    slot, calls = GenerationSlot(), []

    def listener():
        calls.append((slot.running, slot.waiting))

    slot.subscribe(listener)
    slot.subscribe(listener)
    with slot.hold(threading.Lock()):
        pass
    assert calls == [(0, 1), (1, 0), (0, 0)]


def test_failing_listener_does_not_break_the_generation():
    slot = GenerationSlot()
    slot.subscribe(lambda: 1 / 0)
    with slot.hold(threading.Lock()):
        assert slot.running == 1
    assert slot.running == 0


def test_error_inside_releases_the_lock():
    slot, lock = GenerationSlot(), threading.Lock()
    try:
        with slot.hold(lock):
            raise RuntimeError("engine failed")
    except RuntimeError:
        pass
    assert not lock.locked() and slot.running == 0
