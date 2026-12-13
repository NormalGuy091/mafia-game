"""Testing mode: one server subprocess + N real client subprocesses.

Used by ``python main.py test --players 5``. Each client is an actual,
independent ``main.py client`` process (a new console window on Windows)
with its own socket and session -- nothing is simulated.

Coordination: player 1 auto-creates a room and writes the server-issued
room code to a temp file; the other clients wait for that file and then
auto-join through the normal protocol. The server and engine used are
exactly the ones used for normal multiplayer.
"""

import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from config import MAX_PLAYERS, MIN_PLAYERS

PROJECT_ROOT = Path(__file__).resolve().parent


def find_free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return sock.getsockname()[1]


def wait_for_port(host: str, port: int, timeout: float = 15.0,
                  process=None) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            return False
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def _client_command(port: int, index: int, code_file: Path):
    cmd = [sys.executable, str(PROJECT_ROOT / "main.py"), "client",
           "--host", "127.0.0.1", "--port", str(port),
           "--name", f"Player{index}"]
    if index == 1:
        cmd += ["--auto-create", "--room-code-file", str(code_file)]
    else:
        cmd += ["--room-code-file", str(code_file)]
    return cmd


def run_test_mode(players: int = 5, port: int = None) -> int:
    if not (MIN_PLAYERS <= players <= MAX_PLAYERS):
        print(f"Error: --players must be between {MIN_PLAYERS} and {MAX_PLAYERS}.")
        return 2
    port = port or find_free_port()
    session_dir = Path(tempfile.mkdtemp(prefix="mafia-test-"))
    code_file = session_dir / "room_code.txt"
    server_proc = None
    client_procs = []
    print(f"Test mode: starting server on 127.0.0.1:{port} and "
          f"{players} client window(s)...")
    try:
        server_proc = subprocess.Popen(
            [sys.executable, str(PROJECT_ROOT / "main.py"), "server",
             "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(PROJECT_ROOT))
        if not wait_for_port("127.0.0.1", port, process=server_proc):
            print("Error: test server did not start.")
            return 1
        kwargs = {}
        if sys.platform.startswith("win"):
            kwargs["creationflags"] = subprocess.CREATE_NEW_CONSOLE
        for index in range(1, players + 1):
            proc = subprocess.Popen(_client_command(port, index, code_file),
                                    cwd=str(PROJECT_ROOT), **kwargs)
            client_procs.append(proc)
            print(f"  started Player{index} client (pid {proc.pid})")
        print("All clients launched. Player1 is the host: type 'start' in "
              "that window when everyone has joined.")
        while any(p.poll() is None for p in client_procs):
            time.sleep(0.5)
        return 0
    except KeyboardInterrupt:
        print("\nTest mode interrupted; closing clients and server...")
        return 0
    finally:
        for proc in client_procs:
            if proc.poll() is None:
                proc.terminate()
        for proc in client_procs:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        if server_proc is not None and server_proc.poll() is None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_proc.kill()
        try:
            code_file.unlink(missing_ok=True)
            session_dir.rmdir()
        except OSError:
            pass
