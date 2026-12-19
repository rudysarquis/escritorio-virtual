"""Each Claude Code desk sees only the sessions started in its own project folder."""
import json
import os
import sys
from pathlib import Path
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server

ONE, TWO = "aaaaaaaa-0000-0000-0000-000000000001", "bbbbbbbb-0000-0000-0000-000000000002"


@pytest.fixture
def office(tmp_path):
    for name in ("one", "two"):
        (tmp_path / "real" / name).mkdir(parents=True)
    (tmp_path / "desks").mkdir()
    for name in ("one", "two"):   # desks are links to the projects
        (tmp_path / "desks" / name).symlink_to(tmp_path / "real" / name)
    paths = {}
    for name, sid, day in (("one", ONE, "01"), ("two", TWO, "02")):
        folder = tmp_path / "home" / "projects" / name
        folder.mkdir(parents=True)
        paths[name] = folder / f"{sid}.jsonl"
        paths[name].write_text("\n".join(json.dumps(row) for row in (
            {"type": "summary"},
            {"type": "user", "sessionId": sid, "cwd": str(tmp_path / "real" / name),
             "timestamp": f"2026-12-{day}T10:00:00Z", "message": {"role": "user", "content": f"hello {name}"}})) + "\n")
    provider = mock.Mock()
    provider._workspace_for_profile = lambda profile: str(tmp_path / "desks" / profile)
    with mock.patch.object(server, "_claude_code_provider", lambda: provider), \
            mock.patch.object(server, "_claude_code_home_path", lambda: str(tmp_path / "home")):
        yield paths


def listed(profile):
    return [row["id"] for row in server._chat_sessions_list_claude_code({"profile": profile})["sessions"]]


def test_each_desk_lists_its_own_project(office):
    assert listed("one") == [ONE] and listed("two") == [TWO]
    assert listed("main") == [TWO, ONE]


def test_another_projects_session_cannot_be_opened_or_deleted(office):
    ref = {"providerKind": "claude-code", "profile": "one", "agentId": "claude-code-one"}
    with mock.patch.object(server, "_chat_sessions_agent", lambda _agent: ref):
        assert server.handle_chat_session_switch("claude-code-one", TWO)[1] == 404
        assert server.handle_chat_session_delete("claude-code-one", TWO)[1] == 404
    assert office["two"].exists()


def test_a_changed_transcript_is_read_again(office):
    assert listed("one") == [ONE]
    with open(office["one"], "a") as handle:
        handle.write(json.dumps({"type": "last-prompt", "lastPrompt": "a newer title"}) + "\n")
    assert server._chat_sessions_list_claude_code({"profile": "one"})["sessions"][0]["title"] == "a newer title"


def test_a_desk_stuck_on_another_projects_session_lets_it_go(office):
    agent = {"id": "claude-code-one", "providerKind": "claude-code", "providerAgentId": "one",
             "capabilities": {"sessions": True}}
    stuck = {"sessionId": TWO, "source": "native-follow", "selectedAt": 9e9, "nativeUpdatedEpoch": 9e9}
    own = {"ok": True, "sessions": [{"id": ONE, "updatedAt": "2026-12-01T10:00:00Z"}]}
    with mock.patch.object(server, "_load_provider_active_session", lambda *_a: stuck), \
            mock.patch.object(server, "handle_chat_sessions_list", lambda *_a, **_k: (own, 200)), \
            mock.patch.object(server, "handle_chat_session_switch", lambda *_a: ({"ok": True, "messages": []}, 200)), \
            mock.patch.object(server, "_save_provider_active_session", lambda _k, _p, sid, **_o: {"sessionId": sid}):
        assert server._sync_provider_active_session(agent, force=True)["sessionId"] == ONE


def test_find_by_id_and_whose_it_is(office):
    ref = {"providerKind": "claude-code", "profile": "one", "agentId": "claude-code-one"}
    desks = [{"id": "claude-code-two", "providerKind": "claude-code", "providerAgentId": "two"}]
    with mock.patch.object(server, "_chat_sessions_agent", lambda _agent: ref), \
            mock.patch.object(server, "_legacy_claude_desk", lambda _desk: True), \
            mock.patch.object(server, "get_roster", lambda: desks):
        assert server.find_chat_session("claude-code-one", ONE)["session"]["title"] == "hello one"
        other = server.find_chat_session("claude-code-one", TWO)
        assert other["session"] is None and other["officeId"] == "claude-code-two"
        assert server.find_chat_session("claude-code-one", "no-such-chat") == {"session": None}
        desks.clear()
        assert "officeId" not in server.find_chat_session("claude-code-one", TWO)


def test_an_old_chat_shows_claudes_own_transcript(office):
    with mock.patch.object(server, "_provider_run_for_agent", lambda *_a: None):
        assert [m["text"] for m in server._load_claude_code_session_history("one", ONE)] == ["hello one"]
        assert server._load_claude_code_session_history("one", TWO) == []


def test_only_the_conversation_is_shown(office):
    def row(kind, role, text, **more):
        return json.dumps({"type": kind, "sessionId": ONE, "message": {"role": role, "content": text}, **more}) + "\n"
    with open(office["one"], "a") as handle:
        handle.write(row("api-request-blob", "user", "<system-reminder>hidden</system-reminder> hello one", hash="x"))
        handle.write(row("user", "user", "added context", isMeta=True, timestamp="2026-12-01T10:00:01Z"))
        handle.write(row("user", "user", "summary of before", isCompactSummary=True, timestamp="2026-12-01T10:00:02Z"))
        handle.write(row("assistant", "assistant", "hi", timestamp="2026-12-01T10:00:03Z"))
        handle.write(row("api-request-blob", "user", "a later copy", hash="y"))
    shown = server._claude_code_jsonl_to_chat_messages(str(office["one"]), {"name": "one"})
    assert [(m["text"], m["ts"]) for m in shown] == [("hello one", "2026-12-01T10:00:00Z"), ("hi", "2026-12-01T10:00:03Z")]
    listed_row = server._claude_code_session_records(workspace=server._claude_code_agent_workspace("one"))[0]
    assert listed_row["title"] == "hello one" and listed_row["preview"] == "hi"


def test_a_chat_opens_in_the_terminal_of_its_own_project(office, monkeypatch, tmp_path):
    ref = {"providerKind": "claude-code", "profile": "one", "agentId": "claude-code-one"}
    opened = mock.Mock()
    monkeypatch.setattr(server, "_chat_sessions_agent", lambda _agent: ref)
    monkeypatch.setattr(server.subprocess, "Popen", opened)
    monkeypatch.setattr(server.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setenv("DISPLAY", ":1")
    monkeypatch.delenv("VO_TERMINAL_ENABLED", raising=False)
    assert server.open_chat_in_terminal("claude-code-one", ONE)[1] == 501   # off unless asked for
    monkeypatch.setenv("VO_TERMINAL_ENABLED", "1")
    for bad in (TWO, "", "$(touch x)", "--dangerously-skip-permissions"):
        assert server.open_chat_in_terminal("claude-code-one", bad)[1] == 404, bad
    opened.assert_not_called()
    assert server.open_chat_in_terminal("claude-code-one", ONE)[1] == 200
    command, options = opened.call_args[0][0], opened.call_args[1]
    assert command[0] == "/usr/bin/gnome-terminal" and command[-1] == ONE and ONE not in command[-3]
    assert options["cwd"] == str(tmp_path / "real" / "one") and "VO_TERMINAL_ENABLED" not in options["env"]
