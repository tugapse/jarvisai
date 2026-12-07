"""The command line: sub-commands and the old flags fill the same ``args``."""
import io

import pytest

from ai.cli import _legacy_used, all_defaults, parse_args, warn_legacy


def parse(*argv):
    return parse_args(list(argv), warn=False)[1]


@pytest.mark.parametrize("new,old", [
    (["agent", "-m", "x"], ["--agent", "-m", "x"]),
    (["agent", "--resume", "3f"], ["--resume", "3f"]),
    (["agent", "--pipeline", "small", "-m", "x"], ["--agent", "--pipeline", "small", "-m", "x"]),
    (["agent", "--knowledge", "a", "--knowledge", "b"], ["--agent", "-kb", "a", "-kb", "b"]),
    (["sessions", "list"], ["--list-sessions"]),
    (["server"], ["--server"]),
    (["server", "--relay", "http://gpu:9999"], ["--relay", "http://gpu:9999"]),
    (["server", "totp-setup"], ["--server-totp-setup"]),
    (["server", "frontend", "use", "0.1.0"], ["--frontend", "use", "0.1.0"]),
    (["knowledge", "build"], ["--build-knowledge"]),
    (["knowledge", "build", "src", "--mode", "all", "--ext", "py,ts", "--max", "3", "--force"],
     ["--build-knowledge", "src", "--kb-mode", "all", "--kb-ext", "py,ts", "--kb-max", "3", "--kb-force"]),
    (["knowledge", "list"], ["--knowledge-list"]),
    (["knowledge", "forget", "abc"], ["--knowledge-forget", "abc"]),
    (["models", "list"], ["-l"]),
    (["models", "generate", "mine", "--type", "gguf"], ["--generate-config", "mine", "--model-type", "gguf"]),
    (["tools", "create", "git_status"], ["--create-tool", "git_status"]),
    (["install"], ["--install"]),
    (["config", "reset"], ["--overwrite-config"]),
])
def test_new_and_old_forms_match(new, old):
    a, b = vars(parse(*new)), vars(parse(*old))
    # --resume and --relay imply agent / server mode in the dispatcher (cli_args), not in args
    implied = {"agent"} if old[0] == "--resume" else {"server"} if old[0] == "--relay" else set()
    ignore = implied | {"command", "sessions_command", "server_command", "knowledge_command", "models_command",
              "tools_command", "config_command"}
    assert {k: v for k, v in a.items() if k not in ignore} == {k: v for k, v in b.items() if k not in ignore}


def test_every_default_is_present():
    args = parse()
    for key, value in all_defaults().items():
        assert getattr(args, key) == value


def test_value_before_the_command_is_kept():
    args = parse("-m", "hi", "-md", "agents/lite", "agent")
    assert (args.agent, args.msg, args.model) == (True, "hi", "agents/lite")


def test_defaults_are_not_shared_between_runs():
    parse().modules.append("x")
    assert parse().modules == []


def test_subcommand_flags_are_not_reported_as_legacy():
    assert _legacy_used(["agent", "--pipeline", "small"], "agent") == []
    assert _legacy_used(["--agent", "--pipeline", "small"], None) == ["--agent", "--pipeline"]
    assert _legacy_used(["--relay=http://x"], None) == ["--relay"]


def test_legacy_notice_names_the_new_form():
    stream = io.StringIO()
    warn_legacy(["--server", "-l"], stream)
    text = stream.getvalue()
    assert "--server -> ai server" in text and "-l -> ai models list" in text


def test_server_actions_do_not_start_the_server():
    assert parse("server", "totp-setup").server is False
    assert parse("server", "frontend", "list").server is False
    assert parse("server").server is True


def test_mcp_command():
    assert (parse("mcp", "list").mcp_action, parse("mcp", "list").mcp_server) == ("list", None)
    args = parse("mcp", "enable", "playwright")
    assert (args.mcp_action, args.mcp_server) == ("enable", "playwright")


@pytest.mark.parametrize("argv,action", [
    (["service", "install"], "install"), (["service", "status"], "status"), (["service", "start"], "start"),
    (["service", "stop"], "stop"), (["service", "restart"], "restart"), (["service", "enable"], "enable"),
    (["service", "disable"], "disable"), (["service", "uninstall"], "uninstall"), (["service", "logs"], "logs"),
])
def test_service_actions(argv, action):
    args = parse(*argv)
    assert args.service_action == action and not args.server and not args.service_run


def test_service_install_options():
    args = parse("service", "install", "--boot", "--no-start", "--force", "--print")
    assert (args.service_boot, args.service_no_start, args.service_force, args.service_print) == (True,) * 4
    args = parse("service", "logs", "-f", "-n", "20")
    assert (args.service_follow, args.service_lines) == (True, 20)


def test_service_run_is_a_server_run_without_a_model():
    args = parse("service", "run", "--root", "/srv/ai")
    assert (args.server, args.service_run, args.service_root, args.model) == (True, True, "/srv/ai", None)
    assert args.service_action is None


def test_service_run_is_hidden_from_the_help(capsys):
    with pytest.raises(SystemExit):
        parse("service", "--help")
    out = capsys.readouterr().out
    assert "install" in out and "\n    run " not in out


def test_knowledge_query_runs_the_knowledge_agent():
    args = parse("knowledge", "query")
    assert (args.agent, args.pipeline, args.msg) == (True, "knowledge.json", None)
    args = parse("knowledge", "query", "how", "are", "sessions", "saved?", "-md", "agents/lite")
    assert (args.agent, args.pipeline, args.msg, args.model) == (True, "knowledge.json", "how are sessions saved?", "agents/lite")
    assert "query_words" not in vars(args) or not args.query_words


def test_models_server_actions():
    status = parse("models", "status")
    assert status.model_status and not status.load_model and not status.unload_model
    load = parse("models", "load", "agents/lite", "--server", "19999")
    assert load.load_model == "agents/lite" and load.on_busy == "wait" and load.server_target == "19999"
    assert parse("models", "load", "small", "--force").on_busy == "force"
    assert parse("models", "load", "small", "--no-wait").on_busy == "fail"
    assert parse("models", "unload").unload_model
    assert parse("models", "generate", "x", "--type", "gguf", "--force").force is True


def test_models_load_force_and_no_wait_exclude_each_other():
    with pytest.raises(SystemExit):
        parse("models", "load", "small", "--force", "--no-wait")


def test_knowledge_build_only_takes_several_kinds(capsys):
    assert parse("knowledge", "build", "--only", "docs,knowledge").kb_only == ["docs", "knowledge"]
    assert parse("knowledge", "build").kb_only is None
    with pytest.raises(SystemExit):
        parse("knowledge", "build", "--only", "doc")
    assert "unknown kind 'doc'" in capsys.readouterr().err


def test_knowledge_sync_command():
    args = parse("knowledge", "sync", "server-x:9999", "--pull", "--dry-run")
    assert args.knowledge_sync == "server-x:9999" and args.sync_pull and not args.sync_push and args.sync_dry_run
    args = parse("knowledge", "sync", "server-x", "--remote-project", "/srv/proj")
    assert args.sync_remote_project == "/srv/proj" and not args.sync_pull and not args.sync_push
    with pytest.raises(SystemExit):
        parse("knowledge", "sync", "server-x", "--pull", "--push")


@pytest.mark.parametrize("argv, actions", [
    (["server", "fallback"], []),
    (["server", "fallback", "on", "agents/lite"], ["on", "agents/lite"]),
    (["server", "fallback", "off"], ["off"]),
])
def test_server_fallback_is_a_maintenance_command(argv, actions):
    # 'ai server fallback' alone parses to an empty action list: the flag must still mark it,
    # or the program loads the default model first (and fails when it is missing).
    args = parse(*argv)
    assert args.server is False and args.server_fallback_command is True and (args.server_fallback or []) == actions


def test_other_commands_are_not_the_fallback_command():
    assert parse("server").server_fallback_command is False
