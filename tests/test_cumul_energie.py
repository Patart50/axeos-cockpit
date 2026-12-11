"""v0.5 : cumul par asset et pour tout le parc, consommation électrique, prix du kWh (SPEC § 15, § 18)."""

import time
from decimal import Decimal

import pytest

import axeos_cockpit as ac

NOW = 1_800_000_000 // 3600 * 3600


def info(hr=3000.0, power=45.0):
    return {"hashrate_ghs": hr, "shares_accepted": 1, "shares_rejected": 0, "power_w": power,
            "temp_c": 55.0, "vr_temp_c": 48.0, "best_session_diff": 1e6, "using_fallback": False}


@pytest.fixture
def hist(tmp_path):
    h = ac.History(tmp_path / "h.db")
    yield h
    h.close()


def test_validate_settings():
    off = {"prices_enabled": False}
    assert ac.validate_settings({"kwh_price": "0,2016"}) == ({"kwh_price": "0.2016", **off}, None)
    assert ac.validate_settings({"kwh_price": ""}) == ({"kwh_price": None, **off}, None)
    assert ac.validate_settings({"kwh_price": 0}) == ({"kwh_price": "0", **off}, None)
    assert ac.validate_settings({"kwh_price": "0.20"})[0] == {"kwh_price": "0.2", **off}
    assert ac.validate_settings({"prices_enabled": True}) == ({"kwh_price": None, "prices_enabled": True}, None)
    assert ac.validate_settings({"prices_enabled": "oui"})[0]["prices_enabled"] is False
    for bad in ("abc", "-1", "11", "NaN", "Infinity", "0.1234567"):
        assert ac.validate_settings({"kwh_price": bad})[1], bad
    assert ac.validate_settings([])[1]


def test_settings_roundtrip(tmp_path):
    p = tmp_path / "config.json"
    cfg = ac.empty_config()
    cfg["settings"] = {"kwh_price": "0.25", "prices_enabled": True}
    ac.save_config(p, cfg)
    assert ac.load_config(p)["settings"] == {"kwh_price": "0.25", "prices_enabled": True}
    p.write_text('{"miners": [], "pools": [], "settings": {"kwh_price": "oups"}}', encoding="utf-8")
    assert ac.load_config(p)["settings"] == {"kwh_price": None, "prices_enabled": False}


def test_series_by_asset_and_fleet(hist):
    for i in range(10):
        t = NOW - 600 + i * 60
        hist.record("m1", info(3000.0, 45.0), "p1", t)    # BTC
        hist.record("m2", info(2000.0, 38.0), "p2", t)    # BTC, autre pool
        hist.record("m3", info(1000.0, 15.0), "p3", t)    # DGB
        hist.record("m4", info(500.0, 10.0), None, t)     # pool inconnu
    btc = hist.series("1h", NOW, pool_ids=["p1", "p2"])
    assert {p["hashrate"] for p in btc["points"]} == {5000.0}
    assert {p["miners"] for p in btc["points"]} == {2}
    unknown = hist.series("1h", NOW, pool_ids=[], with_unknown=True)
    assert {p["hashrate"] for p in unknown["points"]} == {500.0}
    assert hist.series("1h", NOW, pool_ids=[])["points"] == []
    fleet = hist.series("1h", NOW, pool_key="*")
    assert {p["hashrate"] for p in fleet["points"]} == {6500.0} and {p["power"] for p in fleet["points"]} == {108.0}
    only = hist.series("1h", NOW, pool_key="*", miner_ids=["m1", "m3"])
    assert {p["hashrate"] for p in only["points"]} == {4000.0}
    assert hist.series("1h", NOW, pool_key="*", miner_ids=[])["points"] == []


def test_energy_samples_and_hourly(hist):
    for i in range(60):          # 1 h à 60 W : 60 Wh
        hist.record("m1", info(power=60.0), "p1", NOW - 3600 + i * 60)
    hist.db.execute("INSERT INTO hourly (miner_id, ts, power, pool_id, n) VALUES ('m1', ?, 30.0, 'p1', 60)",
                    (NOW - 40 * 86400,))                   # 1 h à 30 W il y a 40 jours : 30 Wh
    rows = {(m, p): (round(wh, 6), n) for m, p, wh, n in hist.energy(NOW - 86400)}
    assert rows == {("m1", "p1"): (60.0, 60)}
    rows = {(m, p): (round(wh, 6), n) for m, p, wh, n in hist.energy(NOW - 365 * 86400)}
    assert rows == {("m1", "p1"): (90.0, 120)}


def _seed(client, now):
    c = client.cockpit
    with c.lock:
        c.config["miners"] = [{"id": "aaaaaaaa", "name": "A", "host": "192.0.2.10", "worker": "a"},
                              {"id": "bbbbbbbb", "name": "B", "host": "192.0.2.11", "worker": "b"}]
        c.config["pools"] = [{"id": "11111111", "name": "P", "coin": "BTC", "mode": "solo", "host": "pool.example",
                              "port": 3333, "account": "x", "password": "x", "add_worker": True}]
        c.status["aaaaaaaa"] = {"online": True, "info": {"power_w": 50.0}}
        c.status["bbbbbbbb"] = {"online": False, "info": {"power_w": 40.0}}
    for i in range(60):
        c.history.record("aaaaaaaa", info(power=50.0), "11111111", now - 3600 + i * 60)
        c.history.record("bbbbbbbb", info(power=40.0), None, now - 3600 + i * 60)


def test_energy_api_and_settings(client):
    now = int(time.time())
    _seed(client, now)
    st, out, _ = client.request("GET", "/api/energy?period=24h")
    assert st == 200 and out["kwh_price"] is None
    assert out["miners"]["aaaaaaaa"]["kwh"] == "0.050" and out["miners"]["bbbbbbbb"]["kwh"] == "0.040"
    assert out["total"]["kwh"] == "0.090" and out["total"]["cost"] is None
    assert out["total"]["watts"] == 50.0 and out["total"]["day_kwh"] == "1.200"      # B hors ligne : 0 W
    assert out["pools"]["11111111"]["kwh"] == "0.050" and out["pools"]["inconnu"]["kwh"] == "0.040"
    assert out["coins"]["BTC"]["kwh"] == "0.050" and out["coins"]["?"]["kwh"] == "0.040"
    assert out["miners"]["bbbbbbbb"]["watts"] is None

    st, out, _ = client.request("PUT", "/api/settings", {"kwh_price": "0,25"})
    assert st == 200 and out["settings"] == {"kwh_price": "0.25", "prices_enabled": False}
    assert ac.load_config(client.cockpit.config_path)["settings"]["kwh_price"] == "0.25"
    st, out, _ = client.request("PUT", "/api/settings", {"prices_enabled": True})
    assert out["settings"] == {"kwh_price": "0.25", "prices_enabled": True}     # le prix est gardé
    st, out, _ = client.request("GET", "/api/energy?period=24h")
    assert out["total"]["cost"] == "0.02" and out["total"]["day_cost"] == "0.30"
    assert out["total"]["month_kwh"] == "36.000" and out["total"]["month_cost"] == "9.00"
    assert Decimal(out["miners"]["aaaaaaaa"]["day_cost"]) == Decimal("0.30")
    st, state, _ = client.request("GET", "/api/state")
    assert state["settings"] == {"kwh_price": "0.25", "prices_enabled": True}

    assert client.request("PUT", "/api/settings", {"kwh_price": "-2"})[0] == 400
    assert client.request("GET", "/api/energy?period=2h")[0] == 400
    assert client.request("GET", "/api/energy", token=False)[0] == 403
    assert client.request("PUT", "/api/settings", {"kwh_price": "1"}, token=False)[0] == 403


def test_history_api_coin_and_all(client):
    now = int(time.time())
    _seed(client, now)
    st, out, _ = client.request("GET", "/api/history?coin=btc&period=1h")
    assert st == 200 and out["points"] and {p["miners"] for p in out["points"]} == {1}
    st, out, _ = client.request("GET", "/api/history?coin=%3F&period=1h")
    assert st == 200 and {p["power"] for p in out["points"]} == {40.0}
    st, out, _ = client.request("GET", "/api/history?all=1&period=1h")
    assert st == 200 and {p["power"] for p in out["points"]} == {90.0}
    assert client.request("GET", "/api/history?coin=b!c")[0] == 400
    client.cockpit.history.record("cccccccc", info(power=99.0), "11111111", now - 120)   # mineur retiré
    st, out, _ = client.request("GET", "/api/history?all=1&period=1h")
    assert {p["power"] for p in out["points"]} == {90.0}
    st, out, _ = client.request("GET", "/api/history?pool=11111111&period=1h")
    assert {p["power"] for p in out["points"]} == {50.0}
