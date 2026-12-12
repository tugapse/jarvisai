"""Each GGUF model has its own engine lock and slot: two loaded models generate at the same time."""

from optional_deps import require

require("llama_cpp")

import threading

from ai.core.llms.gguf_model import GGUFImageLLM


def bare():
    return GGUFImageLLM.__new__(GGUFImageLLM)


def test_two_models_do_not_share_the_lock_or_the_slot():
    a, b = bare(), bare()
    assert a._mem_lock is a._mem_lock and a._mem_lock is not b._mem_lock
    assert a.generation_slot is a.generation_slot and a.generation_slot is not b.generation_slot


def test_one_model_generating_does_not_block_another():
    a, b = bare(), bare()
    entered, release = threading.Event(), threading.Event()

    def generate_on_a():
        with a.generation_slot.hold(a._mem_lock):
            entered.set()
            release.wait(2)

    thread = threading.Thread(target=generate_on_a)
    thread.start()
    assert entered.wait(2)
    assert a.generation_slot.running == 1 and b.generation_slot.running == 0
    assert b._mem_lock.acquire(timeout=0.5)  # b is free while a generates
    b._mem_lock.release()
    assert not GGUFImageLLM._load_lock.locked()  # a load elsewhere does not wait for a's generation
    release.set()
    thread.join(2)


def test_lock_is_created_once_under_concurrent_first_use():
    llm = bare()
    locks = []
    threads = [threading.Thread(target=lambda: locks.append(llm._mem_lock)) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(2)
    assert len({id(lock) for lock in locks}) == 1
