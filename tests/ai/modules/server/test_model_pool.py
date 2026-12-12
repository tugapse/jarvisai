"""ModelPool bookkeeping: use order, idle/busy candidates and the SERVER_MAX_LOADED_MODELS parser."""

from types import SimpleNamespace

import pytest

from ai.modules.server.model_pool import LEASE_AGENT, LEASE_CHAT, LoadedModel, ModelPool, parse_max_models


def model(key, now=0.0):
    return LoadedModel(key=key, llm=SimpleNamespace(name=key), loaded_at=now, last_activity=now)


def lease(kind=LEASE_CHAT, client=""):
    return SimpleNamespace(kind=kind, client=client)


class TestOrder:
    def test_keys_are_most_recently_used_first(self):
        pool = ModelPool()
        for key in ("a", "b", "c"):
            pool.add(model(key))
        pool.touch("a", 5.0)
        assert pool.keys() == ["a", "c", "b"] and pool.mru.key == "a"
        assert pool.get("a").last_activity == 5.0

    def test_idle_lru_skips_busy_and_excluded_models(self):
        pool = ModelPool()
        a, b, c = model("a"), model("b"), model("c")
        for m in (a, b, c):
            pool.add(m)
        a.leases.append(lease())
        assert pool.idle_lru() is b
        assert pool.idle_lru(exclude={"b"}) is c
        assert pool.busy_lru() is a

    def test_remove_and_find_by_engine(self):
        pool = ModelPool()
        a = model("a")
        pool.add(a)
        assert pool.find_llm(a.llm) is a and pool.find_llm(object()) is None
        assert pool.remove("a") is a and pool.remove("a") is None and len(pool) == 0 and pool.mru is None


class TestUsage:
    def test_counts_by_lease_kind(self):
        m = model("a")
        m.leases += [lease(), lease(client="web"), lease(LEASE_AGENT, client="web")]
        m.legacy_agent_runs = 1
        assert (m.generations, m.agent_runs, m.busy, m.clients) == (2, 2, True, ["web"])

    def test_slot_usage_needs_an_engine_slot(self):
        m = model("a")
        assert m.slot_usage() is None
        m.llm.generation_slot = SimpleNamespace(running=1)
        m.leases += [lease(), lease(), lease()]
        assert m.slot_usage() == {"generating": 1, "queued": 2}


@pytest.mark.parametrize("value, expected", [
    (None, 2), ("", 2), (True, 2), (3, 3), (0, 0), (-1, 0), ("4", 4), (" 1 ", 1), (2.0, 2), ("two", None),
    (object(), 2),
])
def test_parse_max_models(value, expected):
    assert parse_max_models(value, 2) == expected
