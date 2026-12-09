"""CLI requests to the local server keep their history apart from the web sessions."""

from optional_deps import require

require("fastapi")

import json
from types import SimpleNamespace

from ai.modules.server.services.chat import ChatSessionRouter, move_legacy_cli_sessions
from ai.modules.server.services.session_manager import SessionManager
from ai.services.local_server import SESSION_FOLDER


def _request(folder=None, session_id="s1"):
    return SimpleNamespace(session_folder=folder, session_id=session_id)


def test_cli_folder_matches_the_client():
    from ai.modules.server.services.chat import CLI_SESSION_FOLDER
    assert CLI_SESSION_FOLDER == SESSION_FOLDER


def test_cli_requests_are_saved_outside_the_web_root(tmp_path):
    web = tmp_path / "sessions" / "server"
    router = ChatSessionRouter(web, {})
    folder, file, sid = router.build_session_path(_request(SESSION_FOLDER, "cli-1"))
    assert folder == (tmp_path / "sessions" / "cli").resolve()
    assert file == folder / "cli-1.json" and sid == "cli-1"

    file.write_text(json.dumps({"session_id": "cli-1", "messages": []}))
    assert SessionManager(web).list_sessions() == []


def test_web_folders_stay_under_the_web_root(tmp_path):
    web = tmp_path / "sessions" / "server"
    router = ChatSessionRouter(web, {})
    folder, _, _ = router.build_session_path(_request("work"))
    assert folder == web.resolve() / "work"
    folder, _, _ = router.build_session_path(_request(None))
    assert folder == web.resolve()


def test_legacy_cli_sessions_are_moved(tmp_path):
    web = tmp_path / "sessions" / "server"
    (web / "cli").mkdir(parents=True)
    (web / "cli" / "cli-old.json").write_text("{}")
    (web / "keep.json").write_text("{}")

    move_legacy_cli_sessions(web)

    assert (tmp_path / "sessions" / "cli" / "cli-old.json").is_file()
    assert not (web / "cli").exists()
    assert (web / "keep.json").is_file()
    move_legacy_cli_sessions(web)  # nothing left to move: no error
