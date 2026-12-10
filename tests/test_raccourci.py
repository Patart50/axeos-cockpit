"""Lancement comme depuis un raccourci : sans terminal, sans DISPLAY, depuis un autre dossier."""

import http.client
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

import axeos_cockpit as ac

ROOT = Path(__file__).resolve().parent.parent


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_shortcut_passes_journal(tmp_path):
    files = ac.create_shortcuts(ROOT / "axeos_cockpit.py", Path(sys.executable), tmp_path, platform="linux")
    exec_line = next(line for line in files[0].read_text(encoding="utf-8").splitlines() if line.startswith("Exec="))
    assert exec_line.endswith(" \"--journal\"")


def test_open_browser_linux_prefers_xdg_open(monkeypatch):
    calls = []
    monkeypatch.setattr(ac.webbrowser, "open", lambda url: pytest.fail("webbrowser ne doit pas passer avant xdg-open"))
    monkeypatch.setattr(ac.shutil, "which", lambda name: f"/usr/bin/{name}" if name == "xdg-open" else None)
    monkeypatch.setattr(ac.subprocess, "Popen", lambda cmd, **kw: calls.append(cmd))
    assert ac.open_browser("http://127.0.0.1:8090/", platform="linux") is True
    assert calls == [["xdg-open", "http://127.0.0.1:8090/"]]


def test_open_browser_other_systems_use_webbrowser(monkeypatch):
    opened = []
    monkeypatch.setattr(ac.webbrowser, "open", lambda url: opened.append(url) or True)
    assert ac.open_browser("http://127.0.0.1:8090/", platform="win32") is True
    assert opened == ["http://127.0.0.1:8090/"]


def test_open_browser_none_available(monkeypatch, capsys):
    monkeypatch.setattr(ac.webbrowser, "open", lambda url: False)
    monkeypatch.setattr(ac.shutil, "which", lambda name: None)
    assert ac.open_browser("http://127.0.0.1:8090/", platform="linux") is False
    assert "ouvrez vous-même" in capsys.readouterr().err


def test_start_journal(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    path = ac.start_journal(tmp_path)
    print("ligne de test")
    sys.stdout.flush()
    text = path.read_text(encoding="utf-8")
    sys.stdout.close()
    assert "axeos-cockpit" in text and "ligne de test" in text


@pytest.mark.skipif(sys.platform == "win32", reason="lancement POSIX")
def test_headless_launch_like_a_shortcut(tmp_path):
    port = free_port()
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "BROWSER")}
    env["PATH"] = os.path.dirname(sys.executable)  # ni xdg-open ni navigateur : cas le plus défavorable
    proc = subprocess.Popen(  # noqa: S603
        [sys.executable, str(ROOT / "axeos_cockpit.py"), "--journal", "--config", str(tmp_path / "config.json"),
         "--port", str(port)],
        cwd="/", env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        page = None
        for _ in range(50):
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
                conn.request("GET", "/", headers={"Host": f"127.0.0.1:{port}"})
                page = conn.getresponse().read().decode()
                break
            except OSError:
                time.sleep(0.1)
        assert page and "cockpit-token" in page, "le serveur n'a pas démarré"
        token = re.search(r'name="cockpit-token" content="([^"]+)"', page).group(1)
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        conn.request("POST", "/api/shutdown", body=b"{}", headers={
            "Host": f"127.0.0.1:{port}", "X-Cockpit-Token": token, "Content-Type": "application/json"})
        assert conn.getresponse().status == 200
        assert proc.wait(timeout=5) == 0
        log = (tmp_path / "axeos-cockpit.log").read_text(encoding="utf-8")
        assert "Cockpit" in log and "Arrêté depuis la page" in log
        assert "Navigateur ouvert" in log or "ouvrez vous-même" in log   # le journal dit ce qui s'est passé
    finally:
        if proc.poll() is None:
            proc.kill()


def _exec_line(files):
    return next(line for line in files[0].read_text(encoding="utf-8").splitlines() if line.startswith("Exec="))


def test_shortcut_keeps_port_and_config_linux(tmp_path):
    files = ac.create_shortcuts(ROOT / "axeos_cockpit.py", Path(sys.executable), tmp_path, platform="linux",
                                extra_args=["--port", "8033", "--config", "/home/moi/mes mineurs/config.json"])
    assert _exec_line(files).endswith(' "--journal" "--port" "8033" "--config" "/home/moi/mes mineurs/config.json"')


def test_desktop_quote_escapes():
    assert ac._desktop_quote('/a "b"/$x`y`/100%') == '"/a \\"b\\"/\\$x\\`y\\`/100%%"'


def test_shortcut_keeps_port_macos(tmp_path):
    files = ac.create_shortcuts(ROOT / "axeos_cockpit.py", Path(sys.executable), tmp_path, platform="darwin",
                                extra_args=["--port", "8033"])
    assert files[0].read_text(encoding="utf-8").rstrip().endswith("--journal --port 8033")


def test_shortcut_keeps_port_windows(tmp_path):
    files = ac.create_shortcuts(tmp_path / "axeos_cockpit.py", tmp_path / "python.exe", tmp_path, platform="win32",
                                extra_args=["--port", "8033"])
    assert files[0].read_bytes().rstrip().endswith(b'"--journal" "--port" "8033"')


def test_main_raccourci_passes_port(tmp_path, monkeypatch, capsys):
    seen = {}
    monkeypatch.setattr(ac, "create_shortcuts", lambda *a, **kw: seen.update(kw) or [tmp_path / "x.desktop"])
    assert ac.main(["--raccourci", "--port", "8033", "--config", str(tmp_path / "c.json")]) == 0
    assert seen["extra_args"] == ["--port", "8033", "--config", str((tmp_path / "c.json").resolve())]
    assert "http://127.0.0.1:8033/" in capsys.readouterr().out


def test_main_raccourci_default_port_adds_nothing(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(ac, "create_shortcuts", lambda *a, **kw: seen.update(kw) or [])
    assert ac.main(["--raccourci"]) == 0
    assert seen["extra_args"] == []
