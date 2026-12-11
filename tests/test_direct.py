"""v0.6 : flux en direct des mineurs (WebSocket AxeOS), shares, blocs, stats de pool, rentabilité (SPEC § 19)."""

import base64
import hashlib
import socket
import threading
import time
from decimal import Decimal

import pytest

import axeos_cockpit as ac

RES = "\x1b[0;32mI (1865879) asic_result: ID: 357e, ASIC nr: 1, ver: 214A6000 Nonce 053B020B diff 969.3 of 8192.\x1b[0m"
RES_BIG = "I (1865900) asic_result: ID: 357e, ASIC nr: 0, ver: 2272C000 Nonce A01E00C0 diff 250000.5 of 8192."
SUBMIT = ('I (1865901) stratum_api: tx: {"id": 201, "method": "mining.submit", "params": '
          '["addr.w", "35ca", "2c00000000000000", "6b12e531", "a01e00c0", "00870000"]}')
OK = 'I (1865990) stratum_api: rx: {"id":201,"error":null,"result":true}'
KO = 'I (1865990) stratum_api: rx: {"id":202,"error":[23,"Low difficulty share",null],"result":false}'
NOTIFY = ('I (1) stratum_api: rx: {"id":null,"method":"mining.notify","params":["35ca","00","00","00",'
          '["aa","bb"],"20000000","191a303c","6b12e531",true]}')
VARDIFF = 'I (2) stratum_api: rx: {"id":null,"method":"mining.set_difficulty","params":[16384]}'
POWER = "I (3) power: TPS546 vout: 2.24, iout: 17.94"


def test_nbits():
    assert ac.nbits_to_diff("1d00ffff") == pytest.approx(1.0)
    assert ac.nbits_to_diff("191a303c") == pytest.approx(164e6, rel=1e-3)
    assert ac.nbits_to_diff("zz") is None and ac.nbits_to_diff("00000000") is None


def test_parse_lines():
    r = ac.parse_log_line(RES)
    assert r["kind"] == "res" and r["asic"] == 1 and r["nonce"] == "053B020B" and r["diff"] == 969.3
    assert r["vardiff"] == 8192 and r["cat"] == "shares" and "\x1b" not in r["text"]
    alt = ac.parse_log_line("asic_result: (Pri) Job ID: 35, AsicNr: 3 Core: 1 Ver: 1 Nonce ABCDEF01 diff 12.5 of 512.")
    assert alt["kind"] == "res" and alt["asic"] == 3 and alt["vardiff"] == 512
    s = ac.parse_log_line(SUBMIT)
    assert s["kind"] == "submit" and s["id"] == 201 and s["nonce"] == "A01E00C0"
    assert ac.parse_log_line(OK)["accepted"] is True
    ko = ac.parse_log_line(KO)
    assert ko["accepted"] is False and ko["reason"] == "Low difficulty share"
    n = ac.parse_log_line(NOTIFY)
    assert n["kind"] == "notify" and n["job"] == "35ca" and n["merkle"] == 2 and n["net_diff"] > 1e8
    assert ac.parse_log_line(VARDIFF) == {"text": VARDIFF, "kind": "vardiff", "cat": "stratum", "value": 16384.0}
    p = ac.parse_log_line(POWER)
    assert p["kind"] == "power" and p["vout"] == 2.24 and p["cat"] == "power"
    assert ac.parse_log_line("stratum_api: rx: {pas du json")["kind"] is None
    assert ac.parse_log_line("wifi: connected")["cat"] == "other"


def test_hub_share_flow():
    hub = ac.LiveHub()
    t = 1000.0
    for line in (NOTIFY, VARDIFF, RES, RES_BIG):
        assert hub.handle("m1", line, t) is None
    assert hub.handle("m1", SUBMIT, t + 0.1) is None
    share = hub.handle("m1", OK, t + 0.188)
    assert share["accepted"] and share["diff"] == 250000.5 and share["latency_ms"] == 88
    assert share["block"] is False and share["net_diff"] > 1e8 and share["job"] == "35ca"
    assert hub.handle("m1", KO, t + 1) is None             # réponse sans envoi connu : ignorée
    st = hub.public_state("m1")
    assert st["vardiff"] == 8192 and st["latency_ms"] == 88 and st["merkle"] == 2 and st["job"] == "35ca"
    last, evs = hub.since(0, {"m1"}, t + 2, logs=False)
    assert [e["type"] for e in evs] == ["notify", "vardiff", "res", "res", "submit", "result"]
    assert last == hub.seq and all(e["miner"] == "m1" for e in evs)
    _, with_logs = hub.since(0, {"m1"}, t + 2, logs=True)
    assert sum(e["type"] == "log" for e in with_logs) == 7
    assert hub.since(last, {"m1"}, t + 2, logs=True)[1] == []
    assert hub.since(0, {"autre"}, t + 2, logs=True)[1] == []
    assert hub.since(10**9, {"m1"}, t + 2, logs=False)[1]           # seq inconnue : on repart de zéro
    assert hub.since(0, {"m1"}, t + 1000, logs=False)[1] == []       # instantané : 5 dernières minutes


def test_block_detection():
    hub = ac.LiveHub()
    low = NOTIFY.replace("191a303c", "1d00ffff")                    # difficulté réseau 1
    for line in (low, RES_BIG, SUBMIT):
        hub.handle("m1", line, 5.0)
    share = hub.handle("m1", OK, 5.1)
    assert share["block"] is True


# ---------- client WebSocket contre un petit serveur de test ----------
def _frame(opcode, payload, fin=True):
    n = len(payload)
    head = bytes([(0x80 if fin else 0) | opcode])
    head += bytes([n]) if n < 126 else bytes([126]) + n.to_bytes(2, "big")
    return head + payload


@pytest.fixture
def ws_server():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    got = {}

    def run():
        conn, _ = srv.accept()
        data = b""
        while b"\r\n\r\n" not in data:
            data += conn.recv(4096)
        key = next(ln.split(":", 1)[1].strip() for ln in data.decode().split("\r\n")
                   if ln.lower().startswith("sec-websocket-key"))
        acc = base64.b64encode(hashlib.sha1((key + ac.WS_GUID).encode()).digest()).decode()  # noqa: S324
        conn.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      f"Sec-WebSocket-Accept: {acc}\r\n\r\n").encode() + _frame(1, b"ligne 1"))
        conn.sendall(_frame(9, b"hi"))
        got["pong"] = conn.recv(64)
        conn.sendall(_frame(1, b"debut ", fin=False) + _frame(0, b"fin\nautre"))
        conn.sendall(_frame(1, b"x" * 300))
        conn.sendall(_frame(8, b""))
        time.sleep(0.2)
        conn.close()
    t = threading.Thread(target=run, daemon=True)
    t.start()
    yield f"127.0.0.1:{srv.getsockname()[1]}", got
    srv.close()


def test_ws_client(ws_server):
    host, got = ws_server
    sock, rest = ac.ws_open(host)
    r = ac.WsReader(sock, rest)
    assert r.message() == "ligne 1"
    assert r.message() is None                       # ping → pong envoyé
    assert r.message() == "debut fin\nautre"         # message fragmenté
    assert r.message() == "x" * 300
    with pytest.raises(ac.WsError):
        r.message()
    sock.close()
    pong = got["pong"]
    assert pong[0] == 0x8A and pong[1] & 0x80                       # pong masqué
    mask = pong[2:6]
    assert bytes(b ^ mask[i % 4] for i, b in enumerate(pong[6:8])) == b"hi"


def test_ws_refused():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def run():
        conn, _ = srv.accept()
        conn.recv(4096)
        conn.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
        conn.close()
    threading.Thread(target=run, daemon=True).start()
    with pytest.raises(ac.WsError):
        ac.ws_open(f"127.0.0.1:{srv.getsockname()[1]}")
    srv.close()


# ---------- API ----------
def _setup(client, net="1d00ffff"):
    c = client.cockpit
    with c.lock:
        c.config["miners"] = [{"id": "aaaaaaaa", "name": "A", "host": "192.0.2.10", "worker": "a"},
                              {"id": "bbbbbbbb", "name": "B", "host": "192.0.2.11", "worker": "b"}]
        c.config["pools"] = [{"id": "11111111", "name": "Solo TAR", "coin": "TAR", "mode": "solo",
                              "host": "pool.example", "port": 3335, "account": "tar1qexample", "password": "x",
                              "add_worker": True, "price_id": "tar-tarcoin", "block_reward": "50000"}]
        info = {"hashrate_ghs": 3000.0, "power_w": 45.0, "primary": {"url": "pool.example", "port": 3335,
                                                                       "user": "tar1qexample.a"}}
        c.status["aaaaaaaa"] = {"online": True, "info": info}
        c.status["bbbbbbbb"] = {"online": True, "info": {**info, "primary": {"url": "x.example", "port": 1,
                                                                             "user": "z"}}}
    m = c.find("aaaaaaaa")
    now = time.time()
    for line in (NOTIFY.replace("191a303c", net), RES, RES_BIG, SUBMIT, OK):
        c.on_live_line(m, line, now)
    c.on_live_line(c.find("bbbbbbbb"), RES, now)
    return c, now


def test_live_api(client):
    c, now = _setup(client)
    st, out, _ = client.request("GET", "/api/live?miner=aaaaaaaa&since=0")
    assert st == 200 and [e["type"] for e in out["events"]] == ["notify", "res", "res", "submit", "result"]
    assert out["miners"]["aaaaaaaa"]["job"] == "35ca"
    st, out2, _ = client.request("GET", "/api/live?miner=aaaaaaaa&since=0&logs=1")
    assert sum(e["type"] == "log" for e in out2["events"]) == 5
    st, out3, _ = client.request("GET", f"/api/live?miner=aaaaaaaa&since={out['seq']}")
    assert out3["events"] == []
    st, out4, _ = client.request("GET", "/api/live?all=1&since=0")
    assert {e["miner"] for e in out4["events"]} == {"aaaaaaaa", "bbbbbbbb"}
    st, out5, _ = client.request("GET", "/api/live?pool=11111111&since=0")
    assert {e["miner"] for e in out5["events"]} == {"aaaaaaaa"}
    st, out6, _ = client.request("GET", "/api/live?pool=inconnu&since=0")
    assert {e["miner"] for e in out6["events"]} == {"bbbbbbbb"}
    assert client.request("GET", "/api/live?miner=cccccccc")[0] == 400
    assert client.request("GET", "/api/live?since=0")[0] == 400
    assert client.request("GET", "/api/live?all=1&since=abc")[0] == 400
    assert client.request("GET", "/api/live?all=1", token=False)[0] == 403


def test_shares_blocks_poolstats(client):
    c, now = _setup(client)       # réseau à difficulté 1 : la share est un bloc
    st, out, _ = client.request("GET", "/api/blocks?miner=aaaaaaaa")
    assert st == 200 and len(out["blocks"]) == 1
    b = out["blocks"][0]
    assert b["pool_name"] == "Solo TAR" and b["coin"] == "TAR" and b["accepted"] and b["reward"] == "50000"
    assert client.request("GET", "/api/blocks?coin=TAR")[1]["blocks"]
    assert client.request("GET", "/api/blocks?pool=inconnu")[1]["blocks"] == []
    st, ps, _ = client.request("GET", "/api/poolstats?pool=11111111")
    assert st == 200 and ps["best_24h"] == 250000.5 and ps["accepted_24h"] == 1 and ps["rejected_24h"] == 0
    assert ps["best_ever"] == 250000.5 and ps["net_diff"] == pytest.approx(1.0) and ps["source"] == "local"
    assert len(ps["best_per_hour"]) == 24 and ps["best_per_hour"][23] == 250000.5
    st, ps2, _ = client.request("GET", "/api/poolstats?miner=bbbbbbbb")
    assert ps2["best_24h"] is None and ps2["accepted_24h"] == 0


def test_rejected_share_reason(client):
    c, now = _setup(client, net="191a303c")
    m = c.find("aaaaaaaa")
    c.on_live_line(m, RES_BIG.replace("A01E00C0", "0000BEEF"), now)
    c.on_live_line(m, SUBMIT.replace('"id": 201', '"id": 202').replace("a01e00c0", "0000beef"), now)
    c.on_live_line(m, KO, now + 0.05)
    ps = client.request("GET", "/api/poolstats?miner=aaaaaaaa")[1]
    assert ps["rejected_24h"] == 1 and ps["rejects"] == [{"reason": "Low difficulty share", "count": 1}]
    assert client.request("GET", "/api/blocks?all=1")[1]["blocks"] == []      # 250 000 < 164 M


def test_economics(client):
    c, now = _setup(client)
    for i in range(60):
        c.history.record("aaaaaaaa", {"hashrate_ghs": 3000.0, "power_w": 60.0}, "11111111", now - 3600 + i * 60)
    st, eco, _ = client.request("GET", "/api/economics?miner=aaaaaaaa&period=24h")
    assert st == 200 and eco["total"]["kwh"] == "0.060" and eco["total"]["blocks"] == 1
    assert eco["total"]["coins"] == {"TAR": "50000"} and eco["total"]["gains"] is None     # cours désactivés
    assert eco["total"]["cost"] is None and eco["prices_enabled"] is False
    row = eco["rows"][0]
    assert row["label"] == "TAR" and row["price_error"] == "cours désactivé"
    exp = eco["expect"][0]
    assert exp["pool"] == "Solo TAR" and exp["seconds_per_block"] == pytest.approx(2**32 / 3e12)
    assert exp["p24"] == pytest.approx(1.0)

    c.fetch_price = lambda pid: Decimal("0.0000032")
    client.request("PUT", "/api/settings", {"kwh_price": "0,2", "prices_enabled": True})
    c.refresh_prices(time.time())
    eco = client.request("GET", "/api/economics?miner=aaaaaaaa&period=24h")[1]
    assert eco["total"]["cost"] == "0.012" and eco["total"]["gains"] == "0.16"
    assert eco["total"]["result"] == "0.148" and eco["rows"][0]["price"] == "0.0000032"
    assert eco["day_cost"] == "0.216"            # 45 W pendant 24 h × 0,2 €
    eco_all = client.request("GET", "/api/economics?all=1&period=all")[1]
    assert {r["label"] for r in eco_all["rows"]} == {"A"}
    assert client.request("GET", "/api/economics?all=1&period=2y")[0] == 400

    def boom(pid):
        raise OSError("réseau")
    c.fetch_price, c.prices_at = boom, 0
    c.refresh_prices(time.time())
    eco = client.request("GET", "/api/economics?miner=aaaaaaaa&period=24h")[1]
    assert eco["total"]["gains"] is None and "indisponible" in eco["rows"][0]["price_error"]


def test_prices_off_means_no_call(client):
    c, _ = _setup(client)
    calls = []
    c.fetch_price = lambda pid: calls.append(pid) or Decimal(1)
    c.refresh_prices(time.time())
    assert calls == []


def test_pool_price_fields():
    base = {"name": "P", "coin": "TAR", "mode": "solo", "host": "pool.example", "port": 3335,
            "account": "tar1qexampleaddressxxxxxxxxxx"}
    p, err, _ = ac.validate_pool({**base, "price_id": "TAR-Tarcoin-2", "block_reward": "50 000,5"})
    assert err is None and p["price_id"] == "tar-tarcoin-2" and p["block_reward"] == "50000.5"
    p, err, _ = ac.validate_pool(base)
    assert p["price_id"] is None and p["block_reward"] is None
    assert ac.validate_pool({**base, "price_id": "../x"})[1]
    for bad in ("abc", "-1", "0", "1.123456789"):
        assert ac.validate_pool({**base, "block_reward": bad})[1], bad


def test_live_thread_reads_and_stops(tmp_path):
    lines = [NOTIFY, RES]

    class FakeSock:
        def __init__(self):
            self.chunks = [_frame(1, "\n".join(lines).encode())]

        def settimeout(self, t):
            pass

        def recv(self, n):
            if self.chunks:
                return self.chunks.pop(0)
            time.sleep(0.05)
            return b""

        def sendall(self, b):
            pass

        def close(self):
            pass

    opened = []

    def fake_open(host):
        opened.append(host)
        return FakeSock(), b""
    cfg = tmp_path / "config.json"
    c = ac.Cockpit(cfg, ws_open=fake_open)
    c.add_miner({"name": "A", "host": "192.0.2.10", "worker": "a"})
    mid = c.miners()[0]["id"]
    c.ensure_live()
    deadline = time.time() + 3
    while time.time() < deadline and not c.live.public_state(mid)["job"]:
        time.sleep(0.05)
    assert opened == ["192.0.2.10"] and c.live.public_state(mid)["job"] == "35ca"
    c.stop.set()
    c.history.close()
