import pytest

import axeos_cockpit as ac


@pytest.mark.parametrize("value,port,ok", [
    ("127.0.0.1:8090", 8090, True),
    ("localhost:8090", 8090, True),
    ("192.0.2.5:8090", 8090, True),
    ("127.0.0.1:8091", 8090, False),
    ("evil.example:8090", 8090, False),   # DNS rebinding
    ("127.0.0.1", 8090, False),
    ("127.0.0.1", 80, True),
    ("[::1]:8090", 8090, False),
    ("", 8090, False),
])
def test_host_header(value, port, ok):
    assert ac.host_header_ok(value, port) is ok


def test_index_injects_token_and_headers(client):
    status, body, headers = client.request("GET", "/", token=False)
    assert status == 200
    assert client.cockpit.token.encode() in body
    assert b"__COCKPIT_TOKEN__" not in body
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert headers["X-Frame-Options"] == "DENY"
    assert "Access-Control-Allow-Origin" not in headers


def test_static_served_and_traversal_blocked(client):
    assert client.request("GET", "/static/app.js", token=False)[0] == 200
    assert client.request("GET", "/static/fonts/public-sans-latin-wght-normal.woff2", token=False)[0] == 200
    for path in ("/static/../axeos_cockpit.py", "/static/%2e%2e/axeos_cockpit.py", "/static/",
                 "/static/index.html", "/static/fonts/../../LICENSE"):
        assert client.request("GET", path, token=False)[0] == 404, path


def test_api_requires_token(client):
    assert client.request("GET", "/api/state", token=False)[0] == 403
    assert client.request("GET", "/api/state", headers={"X-Cockpit-Token": "faux"})[0] == 403
    status, data, _ = client.request("GET", "/api/state")
    assert status == 200 and data["miners"] == []


def test_bad_host_refused(client):
    status, _, _ = client.request("GET", "/", token=False, headers={"Host": f"evil.example:{client.port}"})
    assert status == 403
    status, _, _ = client.request("GET", "/api/state", headers={"Host": f"evil.example:{client.port}"})
    assert status == 403


def test_write_needs_json_and_same_origin(client):
    body = {"name": "A", "host": "192.0.2.10", "worker": "a"}
    status, _, _ = client.request("POST", "/api/miners", body=body, headers={"Content-Type": "text/plain"})
    assert status == 415
    status, _, _ = client.request("POST", "/api/miners", body=body, headers={"Origin": "http://evil.example"})
    assert status == 403
    status, _, _ = client.request("POST", "/api/miners", body=body, token=False)
    assert status == 403
    assert client.cockpit.miners() == []


def test_options_has_no_cors(client):
    status, _, headers = client.request("OPTIONS", "/api/miners", token=False)
    assert status == 405 and "Access-Control-Allow-Origin" not in headers


def test_body_too_large(client):
    big = {"name": "x" * (ac.MAX_BODY + 10), "host": "192.0.2.10", "worker": "a"}
    assert client.request("POST", "/api/miners", body=big)[0] == 413


def test_miner_lifecycle(client, fake_miner):
    status, data, _ = client.request("POST", "/api/miners/test", body={"host": fake_miner.host})
    assert status == 200 and data["info"]["model"] == "LV07 Pro"

    lv07 = {"name": "LV07", "host": fake_miner.host, "worker": "lv07"}
    status, data, _ = client.request("POST", "/api/miners", body=lv07)
    assert status == 201
    mid = data["miner"]["id"]
    assert client.request("POST", "/api/miners", body={"name": "Bis", "host": fake_miner.host, "worker": "b"})[0] == 409

    client.cockpit.poll_once()
    _, state, _ = client.request("GET", "/api/state")
    st = state["miners"][0]["status"]
    assert st["online"] and st["info"]["primary"]["port"] == 3335
    assert "ssid" not in repr(state) and "reseau-exemple" not in repr(state)

    status, data, _ = client.request("POST", "/api/miners", body={"name": "Autre", "host": "192.0.2.99", "worker": "o"})
    other = data["miner"]["id"]
    assert client.request("POST", "/api/miners/order", body={"ids": [other, mid]})[0] == 200
    assert [m["id"] for m in client.cockpit.miners()] == [other, mid]
    assert client.request("POST", "/api/miners/order", body={"ids": [mid]})[0] == 400

    status, data, _ = client.request("PUT", f"/api/miners/{mid}", body=lv07 | {"name": "LV07 salon"})
    assert status == 200 and data["miner"]["name"] == "LV07 salon"
    unknown = {"name": "a", "host": "192.0.2.1", "worker": "a"}
    assert client.request("PUT", "/api/miners/00000000", body=unknown)[0] == 404

    assert client.request("DELETE", f"/api/miners/{mid}")[0] == 200
    assert [m["id"] for m in client.cockpit.miners()] == [other]
    assert ac.load_config(client.cockpit.config_path)["miners"][0]["id"] == other


def test_test_unreachable_miner(client):
    status, data, _ = client.request("POST", "/api/miners/test", body={"host": "127.0.0.1:9"})
    assert status == 502 and "127.0.0.1:9" in data["error"]
    assert client.request("POST", "/api/miners/test", body={"host": "pas valide!"})[0] == 400
