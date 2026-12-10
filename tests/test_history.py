"""J3 : historique SQLite (SPEC § 13), courbes par mineur et cumul par pool."""

import os
import stat
import sys

import pytest

import axeos_cockpit as ac

NOW = 1_800_000_000  # instant fixe, aligné sur l'heure pour des tests lisibles
NOW = NOW // 3600 * 3600


def info(hr=2900.0, acc=100, rej=0, power=45.0, temp=55.0, best=1e6):
    return {"hashrate_ghs": hr, "shares_accepted": acc, "shares_rejected": rej, "power_w": power,
            "temp_c": temp, "vr_temp_c": 48.0, "best_session_diff": best, "using_fallback": False}


@pytest.fixture
def hist(tmp_path):
    h = ac.History(tmp_path / "h.db")
    yield h
    h.close()


def test_parse_diff():
    assert ac.parse_diff("12.00M") == 12e6
    assert ac.parse_diff("1.47G") == pytest.approx(1.47e9)
    assert ac.parse_diff(4840) == 4840.0
    assert ac.parse_diff("") is None and ac.parse_diff("abc") is None and ac.parse_diff(True) is None


def test_normalize_adds_history_fields():
    from tests.conftest import load_fixture
    n = ac.normalize_info(load_fixture("system_info_lv07_pro.json"))
    assert n["vr_temp_c"] == 48 and n["best_session_diff"] == 12e6 and n["best_diff"] == pytest.approx(1.47e9)
    assert n["fan_pct"] == 40 and n["fan_rpm"] == 5553 and n["freq_mhz"] == 725 and n["temp2_c"] == 60.25
    assert n["vin_v"] == pytest.approx(11.6875) and n["iin_a"] == pytest.approx(17.9375) and n["max_power_w"] == 80


def test_one_sample_per_minute_and_deltas(hist):
    assert hist.record("m1", info(acc=100), "p1", NOW) is True
    assert hist.record("m1", info(acc=105), "p1", NOW + 30) is False       # même minute
    assert hist.record("m1", info(acc=110), "p1", NOW + 60) is True
    assert hist.record("m1", info(acc=3), "p1", NOW + 120) is True          # redémarrage : compteur à zéro
    rows = hist.db.execute("SELECT acc, acc_delta FROM samples ORDER BY ts").fetchall()
    assert rows == [(100, 0), (110, 10), (3, 3)]


@pytest.mark.skipif(sys.platform == "win32", reason="droits POSIX")
def test_db_is_private(tmp_path):
    h = ac.History(tmp_path / "p.db")
    h.close()
    assert stat.S_IMODE(os.stat(tmp_path / "p.db").st_mode) == 0o600


def test_series_buckets_and_efficiency(hist):
    for i in range(60):
        hist.record("m1", info(hr=3000.0, acc=i, power=45.0), "p1", NOW - 3600 + i * 60)
    s = hist.series("1h", NOW, miner_id="m1")
    assert s["bucket"] == 60 and len(s["points"]) == 60
    p = s["points"][-1]
    assert p["hashrate"] == 3000.0 and p["efficiency"] == pytest.approx(15.0) and p["acc"] == 1
    s24 = hist.series("24h", NOW, miner_id="m1")
    assert s24["bucket"] == 240 and len(s24["points"]) == 15
    assert sum(p["acc"] for p in s24["points"]) == 59


def test_pool_series_sums_miners(hist):
    for i in range(10):
        t = NOW - 600 + i * 60
        hist.record("m1", info(hr=3000.0, power=45.0), "p1", t)
        hist.record("m2", info(hr=1000.0, power=15.0), "p1", t)
        hist.record("m3", info(hr=500.0), None, t)
    s = hist.series("1h", NOW, pool_key="p1")
    assert all(p["hashrate"] == 4000.0 and p["power"] == 60.0 and p["miners"] == 2 for p in s["points"])
    assert hist.series("1h", NOW, pool_key="inconnu")["points"][0]["hashrate"] == 500.0


def test_maintenance_rolls_up_and_purges(hist):
    old = NOW - 40 * 86400
    for i in range(120):                       # deux heures au détail, il y a 40 jours
        hist.record("m1", info(hr=2000.0 + i, acc=i), "p1", old + i * 60)
    hist.record("m1", info(), "p1", NOW - 400 * 86400)       # au-delà d'un an
    hist.record("m1", info(), "p1", NOW - 60)
    hist.maintenance(NOW)
    assert hist.db.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 1
    rows = hist.db.execute("SELECT ts, n, hashrate_min, hashrate_max, pool_id FROM hourly ORDER BY ts").fetchall()
    assert [r[1] for r in rows] == [60, 60] and rows[0][2] == 2000.0 and rows[1][3] == 2119.0
    assert all(r[4] == "p1" for r in rows)
    s = hist.series("1y", NOW, miner_id="m1")
    assert len(s["points"]) == 2               # l'heure agrégée et le point récent tombent dans 2 intervalles


def test_delete_miner_history(hist):
    hist.record("m1", info(), "p1", NOW)
    hist.delete_miner("m1")
    assert hist.db.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 0


# ---------- intégration ----------
def test_poll_records_pool_used(client, fake_miner):
    # la fixture : secours pool.example.org:21496, compte BTC.worker1 ; principal inconnu
    _, p, _ = client.request("POST", "/api/pools", body={
        "name": "Secours", "coin": "BTC", "mode": "solo", "host": "pool.example.org", "port": 21496,
        "account": "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4"})
    fake_miner.info = fake_miner.info | {"isUsingFallbackStratum": 1}
    _, data, _ = client.request("POST", "/api/miners", body={"name": "LV07", "host": fake_miner.host, "worker": "w"})
    mid = data["miner"]["id"]
    client.cockpit.history.last.clear()     # ignore l'échantillon écrit par la lecture lancée à l'ajout
    client.cockpit.poll_once()
    row = client.cockpit.history.db.execute("SELECT miner_id, pool_id, hashrate FROM samples").fetchone()
    assert row[0] == mid and row[1] == p["pool"]["id"] and row[2] == pytest.approx(2929.17, abs=0.01)


def test_history_api(client, fake_miner):
    _, data, _ = client.request("POST", "/api/miners", body={"name": "LV07", "host": fake_miner.host, "worker": "w"})
    mid = data["miner"]["id"]
    client.cockpit.poll_once()
    status, s, _ = client.request("GET", f"/api/history?miner={mid}&period=1h")
    assert status == 200 and len(s["points"]) == 1 and s["points"][0]["hashrate"] > 0
    assert client.request("GET", f"/api/history?miner={mid}&period=2h")[0] == 400
    assert client.request("GET", "/api/history?miner=00000000")[0] == 404
    assert client.request("GET", "/api/history?pool=inconnu&period=24h")[0] == 200
    assert client.request("GET", "/api/history?pool=00000000")[0] == 404
    assert client.request("GET", "/api/history", token=False)[0] == 403
    assert client.request("DELETE", f"/api/miners/{mid}?history=1")[0] == 200
    assert client.cockpit.history.db.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 0
