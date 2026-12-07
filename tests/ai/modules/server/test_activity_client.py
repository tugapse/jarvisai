"""The server's activity line says who a generation is for (ai ps, the web System page)."""

from types import SimpleNamespace

from ai.core.llms.jarvis import JarvisAiModel
from ai.modules.server.services.client_access import client_label, requester_name
from ai.services.process_manager import ProcessManager


def test_activity_names_the_client(hub, loads):
    hub.get_brain("small", "")
    with hub.acquire("small", "", client="think: agent: thinking"):
        assert ProcessManager._state["activity"] == "busy: 1 chat · for think: agent: thinking"
        with hub.acquire("small", "", client="phone"):
            assert ProcessManager._state["activity"] == "busy: 2 chats · for think: agent: thinking; phone"
    assert ProcessManager._state["activity"] == "idle (small)"


def test_no_client_keeps_the_old_line(hub, loads):
    with hub.acquire("small", ""):
        assert ProcessManager._state["activity"] == "busy: 1 chat"


def test_client_label():
    assert client_label({"host": "think", "activity": "busy: 1 generating"}) == "think: 1 generating"
    assert client_label({"host": "think"}) == "think"
    assert client_label(None) == ""


def test_jarvis_client_sends_host_and_activity(monkeypatch):
    monkeypatch.setattr("socket.gethostname", lambda: "think")
    monkeypatch.setitem(ProcessManager._state, "activity", "agent: reading files")
    assert JarvisAiModel.client_info() == {"host": "think", "activity": "agent: reading files"}
    monkeypatch.setitem(ProcessManager._state, "activity", "ready")
    assert JarvisAiModel.client_info() == {"host": "think"}


def test_requester_is_the_device_name_else_the_address():
    auth = SimpleNamespace(is_local_request=lambda *a: False, peek_device=lambda *a, **k: {"name": "pixel"})
    request = SimpleNamespace(client=SimpleNamespace(host="192.168.1.50"), headers={}, cookies={},
                              app=SimpleNamespace(state=SimpleNamespace(auth=auth)))
    assert requester_name(request) == "pixel"
    auth.peek_device = lambda *a, **k: None
    assert requester_name(request) == "192.168.1.50"
