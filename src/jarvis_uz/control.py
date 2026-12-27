"""Talking to a running Jarvis from the command line, the tray, the bar widget or a keyboard shortcut.

Jarvis listens on 127.0.0.1 (a random port) and writes the port and a random token to control.json in its
state folder; only programs of this user can read that file. Works the same on Linux, Windows and macOS.
Commands: talk, end, toggle, quit, ping.
"""
import asyncio
import json
import os
import secrets
import socket

from .paths import CONTROL_FILE, IS_WINDOWS, ensure_dirs


async def serve(handlers: dict):
    """Start the control server. handlers: command -> callable() returning a short reply string."""
    token = secrets.token_hex(16)

    async def on_client(reader, writer):
        try:
            line = (await asyncio.wait_for(reader.readline(), 5)).decode().strip()
            tok, _, cmd = line.partition(" ")
            if not secrets.compare_digest(tok, token):
                reply = "denied"
            elif cmd in handlers:
                reply = handlers[cmd]() or "ok"
            else:
                reply = "unknown"
            writer.write((reply + "\n").encode())
            await writer.drain()
        except Exception:
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(on_client, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    ensure_dirs()
    tmp = CONTROL_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"port": port, "token": token, "pid": os.getpid()}))
    if not IS_WINDOWS:
        tmp.chmod(0o600)
    os.replace(tmp, CONTROL_FILE)
    return server


def clear():
    try:
        d = json.loads(CONTROL_FILE.read_text())
        if d.get("pid") == os.getpid():
            CONTROL_FILE.unlink()
    except Exception:
        pass


def send(cmd: str, timeout: float = 3.0):
    """Send a command to the running Jarvis. Returns its reply, or None when Jarvis is not running."""
    try:
        d = json.loads(CONTROL_FILE.read_text())
        with socket.create_connection(("127.0.0.1", int(d["port"])), timeout=timeout) as s:
            s.sendall(f"{d['token']} {cmd}\n".encode())
            return s.makefile().readline().strip() or "ok"
    except Exception:
        return None


def running() -> bool:
    return send("ping", timeout=1.5) == "pong"
