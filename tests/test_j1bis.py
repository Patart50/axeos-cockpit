"""J1 bis : arrêt depuis la page, port public (Docker), cockpit déjà lancé, raccourcis."""

import sys
import threading
import time

import pytest

import axeos_cockpit as ac
from tests.conftest import CockpitClient


def test_host_header_public_port():
    assert ac.host_header_ok("127.0.0.1:9000", {8090, 9000})
    assert not ac.host_header_ok("127.0.0.1:9001", {8090, 9000})


def test_public_port_accepted_by_server(tmp_path):
    cockpit = ac.Cockpit(tmp_path / "c.json")
    server = ac.make_server(cockpit, "127.0.0.1", 0, public_port=9000)
    c = CockpitClient.__new__(CockpitClient)
    c.cockpit, c.server, c.port = cockpit, server, server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert c.request("GET", "/api/state", headers={"Host": "127.0.0.1:9000"})[0] == 200
        assert c.request("GET", "/api/state", headers={"Host": "127.0.0.1:9001"})[0] == 403
    finally:
        c.close()


def test_state_exposes_can_shutdown(client):
    assert client.request("GET", "/api/state")[1]["can_shutdown"] is True
    client.cockpit.allow_shutdown = False
    assert client.request("GET", "/api/state")[1]["can_shutdown"] is False


def test_shutdown_needs_token(client):
    assert client.request("POST", "/api/shutdown", body={}, token=False)[0] == 403
    assert not client.cockpit.shutdown_requested.is_set()


def test_shutdown_disabled_in_docker_mode(client):
    client.cockpit.allow_shutdown = False
    status, data, _ = client.request("POST", "/api/shutdown", body={})
    assert status == 403 and "Docker" in data["error"]
    assert not client.cockpit.shutdown_requested.is_set()


def test_shutdown_stops_server(tmp_path):
    cockpit = ac.Cockpit(tmp_path / "c.json")
    c = CockpitClient(cockpit)
    serving = c.server  # serve_forever tourne dans un fil de CockpitClient
    status, data, _ = c.request("POST", "/api/shutdown", body={})
    assert status == 200 and data["stopping"] is True
    assert cockpit.shutdown_requested.wait(2)
    deadline = time.time() + 3
    while time.time() < deadline:
        try:
            c.request("GET", "/api/state")
        except OSError:
            break
        time.sleep(0.1)
    else:
        pytest.fail("le serveur répond encore après l'arrêt")
    serving.server_close()


def test_already_running_detected(client):
    assert ac.cockpit_already_running(client.port) is True


def test_main_reopens_when_already_running(client, tmp_path, capsys):
    code = ac.main(["--config", str(tmp_path / "autre.json"), "--port", str(client.port), "--no-browser"])
    assert code == 0
    assert "tourne déjà" in capsys.readouterr().out


def test_bad_public_port():
    assert ac.main(["--public-port", "0"]) == 2


def test_shortcut_linux(tmp_path):
    home = tmp_path / "home"
    (home / "Bureau").mkdir(parents=True)
    script = tmp_path / "app" / "axeos_cockpit.py"
    script.parent.mkdir()
    script.write_text("")
    files = ac.create_shortcuts(script, tmp_path / "python3", home, platform="linux")
    assert {f.parent.name for f in files} == {"applications", "Bureau"}
    text = files[0].read_text(encoding="utf-8")
    py, sc = (ac._desktop_quote(str(p)) for p in ((tmp_path / "python3").resolve(), script.resolve()))
    assert f"Exec={py} {sc} " in text
    assert "Terminal=false" in text
    if sys.platform != "win32":
        assert files[0].stat().st_mode & 0o111


def test_shortcut_linux_xdg_desktop(tmp_path):
    home = tmp_path / "home"
    (home / ".config").mkdir(parents=True)
    (home / ".config" / "user-dirs.dirs").write_text('XDG_DESKTOP_DIR="$HOME/MonBureau"\n', encoding="utf-8")
    (home / "MonBureau").mkdir()
    assert ac.desktop_dir(home, "linux") == home / "MonBureau"


def test_shortcut_macos(tmp_path):
    files = ac.create_shortcuts(tmp_path / "axeos_cockpit.py", tmp_path / "python3", tmp_path / "home", "darwin")
    assert files[0].name == "axeos-cockpit.command"
    assert files[0].read_text(encoding="utf-8").startswith("#!/bin/sh")


def test_shortcut_windows_prefers_pythonw(tmp_path):
    bindir = tmp_path / "py"
    bindir.mkdir()
    (bindir / "python.exe").write_text("")
    (bindir / "pythonw.exe").write_text("")
    home = tmp_path / "home"
    (home / "OneDrive" / "Bureau").mkdir(parents=True)
    files = ac.create_shortcuts(tmp_path / "axeos_cockpit.py", bindir / "python.exe", home, "win32")
    assert files[0].parent == home / "OneDrive" / "Bureau"
    content = files[0].read_bytes()
    assert b"pythonw.exe" in content and content.startswith(b"@echo off\r\nstart ")
