"""CLI entry point: help output and subprocess smoke tests."""

import subprocess
import sys
import time
from pathlib import Path

import pytest

from cli.display import render_state, resolve_target

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MAIN = PROJECT_ROOT / "main.py"


def run_cli(*args, timeout=20):
    return subprocess.run([sys.executable, str(MAIN), *args],
                          capture_output=True, text=True, timeout=timeout,
                          cwd=str(PROJECT_ROOT))


def test_help_lists_all_commands():
    result = run_cli("help")
    assert result.returncode == 0
    out = result.stdout
    for word in ("server", "client", "test", "help", "--players",
                 "--host", "--port", "--name", "--room",
                 "python main.py server", "python main.py test"):
        assert word in out, f"{word!r} missing from help output"


@pytest.mark.parametrize("topic", ["server", "client", "test"])
def test_help_topic(topic):
    result = run_cli("help", topic)
    assert result.returncode == 0
    assert topic in result.stdout
    assert "Usage" in result.stdout


def test_help_flags():
    for flag in (["--help"], ["-h"], ["server", "--help"],
                 ["client", "--help"], ["test", "--help"]):
        result = run_cli(*flag)
        assert result.returncode == 0, flag
        assert "usage" in result.stdout.lower()


def test_no_arguments_shows_help_and_fails():
    result = run_cli()
    assert result.returncode != 0
    assert "server" in (result.stdout + result.stderr)


def test_unknown_command_fails_with_usage():
    result = run_cli("bogus")
    assert result.returncode != 0
    assert "usage" in (result.stdout + result.stderr).lower()


def test_unknown_help_topic_fails():
    result = run_cli("help", "bogus")
    assert result.returncode != 0


SAMPLE_STATE = {
    "public": {
        "room_code": "ABC123", "phase": "voting", "phase_label": "Voting",
        "seconds_remaining": 12, "runoff_active": False,
        "runoff_candidate_ids": [],
        "players": [
            {"seat": 1, "player_id": "id-alice", "name": "Alice",
             "alive": True, "connected": True, "is_host": True, "role": None},
            {"seat": 2, "player_id": "id-bob", "name": "Bob",
             "alive": False, "connected": True, "is_host": False,
             "role": "civilian"},
        ],
        "player_count": 2, "alive_count": 1, "host_id": "id-alice",
        "config": {}, "last_elimination": {
            "player_id": "id-bob", "name": "Bob", "role": "civilian",
            "eliminated": True, "cause": "night", "reason": "eliminated"},
        "winner": None,
    },
    "private": {"player_id": "id-alice", "your_role": "civilian",
                "is_alive": True, "is_host": True, "mafia_teammates": [],
                "can_vote": True, "valid_target_ids": [],
                "you_voted": False, "chat_channel": "public"},
}


def test_render_state_shows_room_phase_and_role():
    lines = render_state(SAMPLE_STATE)
    text = "\n".join(lines)
    assert "ABC123" in text
    assert "Voting" in text
    assert "Your role: CIVILIAN" in text
    assert "Bob" in text and "civilian" in text


def test_resolve_target_by_seat_name_and_prefix():
    assert resolve_target("2", SAMPLE_STATE) == "id-bob"
    assert resolve_target("alice", SAMPLE_STATE) == "id-alice"
    assert resolve_target("bo", SAMPLE_STATE) == "id-bob"
    assert resolve_target("id-al", SAMPLE_STATE) == "id-alice"
    assert resolve_target("nobody", SAMPLE_STATE) is None
    assert resolve_target("99", SAMPLE_STATE) is None


def _collect_output(proc, sink):
    import threading

    def reader():
        for line in proc.stdout:
            sink.append(line)

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    return thread


def _wait_for_text(sink, needle, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if any(needle in line for line in sink):
            return True
        time.sleep(0.1)
    return False


def test_server_subprocess_and_scripted_clients():
    """End-to-end smoke test: real server + real client processes."""
    import re

    from test_launcher import find_free_port, wait_for_port

    port = find_free_port()
    server = subprocess.Popen(
        [sys.executable, str(MAIN), "server", "--host", "127.0.0.1",
         "--port", str(port)], cwd=str(PROJECT_ROOT),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    host_client = guest_client = None
    try:
        assert wait_for_port("127.0.0.1", port, process=server, timeout=10)
        host_out = []
        host_client = subprocess.Popen(
            [sys.executable, str(MAIN), "client", "--host", "127.0.0.1",
             "--port", str(port), "--name", "Host"],
            cwd=str(PROJECT_ROOT), stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        _collect_output(host_client, host_out)
        host_client.stdin.write("create\n")
        host_client.stdin.flush()
        assert _wait_for_text(host_out, "Joined room", timeout=10), host_out
        match = re.search(r"Joined room ([A-Z0-9]{6})", "".join(host_out))
        assert match, host_out
        code = match.group(1)

        guest_out = []
        guest_client = subprocess.Popen(
            [sys.executable, str(MAIN), "client", "--host", "127.0.0.1",
             "--port", str(port), "--name", "Guest", "--room", code],
            cwd=str(PROJECT_ROOT), stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        _collect_output(guest_client, guest_out)
        assert _wait_for_text(guest_out, f"Joined room {code}", timeout=10), guest_out
        assert _wait_for_text(guest_out, "Host", timeout=10), guest_out
        guest_client.stdin.write("quit\n")
        guest_client.stdin.flush()
        assert guest_client.wait(timeout=10) == 0
        host_client.stdin.write("quit\n")
        host_client.stdin.flush()
        assert host_client.wait(timeout=10) == 0
    finally:
        for proc in (host_client, guest_client):
            if proc is not None and proc.poll() is None:
                proc.terminate()
        if server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
