"""Outils de test : faux mineur AxeOS et serveur du cockpit sur des ports libres."""

import http.client
import http.server
import json
import threading
from pathlib import Path

import pytest

import axeos_cockpit as ac

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class FakeMiner:
    """Faux mineur AxeOS : GET /api/system/info renvoie self.info."""

    def __init__(self, info: dict):
        self.info = info
        self.status = 200
        self.raw: bytes | None = None
        fake = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):  # noqa: N802
                if self.path != "/api/system/info":
                    self.send_response(404)
                    self.end_headers()
                    return
                body = fake.raw if fake.raw is not None else json.dumps(fake.info).encode()
                self.send_response(fake.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.host = f"127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def fake_miner():
    m = FakeMiner(load_fixture("system_info_lv07_pro.json"))
    yield m
    m.close()


class CockpitClient:
    def __init__(self, cockpit: ac.Cockpit):
        self.cockpit = cockpit
        self.server = ac.make_server(cockpit, "127.0.0.1", 0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def request(self, method, path, body=None, token=True, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        hdrs = {"Host": f"127.0.0.1:{self.port}"}
        if token:
            hdrs["X-Cockpit-Token"] = self.cockpit.token
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            hdrs["Content-Type"] = "application/json"
        hdrs.update(headers or {})
        conn.request(method, path, body=data, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = raw
        return resp.status, payload, dict(resp.getheaders())

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def client(tmp_path):
    c = CockpitClient(ac.Cockpit(tmp_path / "config.json"))
    yield c
    c.cockpit.stop.set()
    c.close()
