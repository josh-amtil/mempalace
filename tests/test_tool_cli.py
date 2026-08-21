import json
from types import SimpleNamespace

import pytest

from mempalace import tool_cli


def test_call_accepts_short_tool_name_and_prints_result(monkeypatch, capsys):
    seen = {}

    def fake_run(command, **kwargs):
        seen["command"] = command
        seen["request"] = json.loads(kwargs["input"])
        response = {"jsonrpc": "2.0", "id": 1, "result": {"content": [{"text": "ok"}]}}
        return SimpleNamespace(
            stdout=(json.dumps(response) + "\n").encode(), stderr=b"", returncode=0
        )

    monkeypatch.setattr(tool_cli.subprocess, "run", fake_run)
    tool_cli.main(["call", "status"])

    assert seen["request"]["params"] == {"name": "mempalace_status", "arguments": {}}
    assert seen["command"][-2:] == ["-m", "mempalace.mcp_server"]
    assert json.loads(capsys.readouterr().out)["content"][0]["text"] == "ok"


def test_call_reads_arguments_from_stdin(monkeypatch, capsys):
    monkeypatch.setattr(tool_cli.sys, "stdin", SimpleNamespace(read=lambda: '{"wing":"demo"}'))

    def fake_run(_command, **kwargs):
        request = json.loads(kwargs["input"])
        assert request["params"]["arguments"] == {"wing": "demo"}
        response = {"jsonrpc": "2.0", "id": 1, "result": {"content": []}}
        return SimpleNamespace(
            stdout=(json.dumps(response) + "\n").encode(), stderr=b"", returncode=0
        )

    monkeypatch.setattr(tool_cli.subprocess, "run", fake_run)
    tool_cli.main(["call", "list_rooms", "--arguments-file", "-"])
    assert json.loads(capsys.readouterr().out) == {"content": []}


def test_mcp_error_is_a_cli_failure(monkeypatch, capsys):
    response = {"jsonrpc": "2.0", "id": 1, "error": {"code": -32601, "message": "Unknown tool"}}
    monkeypatch.setattr(
        tool_cli.subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(
            stdout=(json.dumps(response) + "\n").encode(), stderr=b"", returncode=0
        ),
    )
    with pytest.raises(SystemExit) as exc:
        tool_cli.main(["call", "missing"])
    assert exc.value.code == 1
    assert json.loads(capsys.readouterr().err)["code"] == -32601


def test_arguments_must_be_object():
    with pytest.raises(SystemExit) as exc:
        tool_cli.main(["call", "status", "--arguments", "[]"])
    assert exc.value.code == 1
