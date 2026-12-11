"""Stats lues sur le site du pool (SPEC § 16, D-029, D-030) : formats, cache, erreurs."""

import time
import urllib.error

import pytest

import axeos_cockpit as ac

CK = {"hashrate1m": "3.1T", "hashrate5m": "3.08T", "hashrate1hr": "3.05T", "hashrate1d": "2.9T", "hashrate7d": "2.8T",
      "lastshare": 1765430000, "workers": 2, "shares": 1234, "bestshare": 1234567.8, "bestever": 1.47e9}
PP = {"bestDifficulty": 5.5e8, "workersCount": 2, "workers": [
    {"name": "lv07a", "hashRate": "3050000000000", "lastSeen": "2026-12-11T05:00:00.000Z"},
    {"name": "lv07b", "hashRate": 2.5e12, "lastSeen": "2026-12-11T05:01:00Z"}]}
MC_POOL = {"pool": {"id": "dgb", "networkStats": {"networkDifficulty": 1.2e9}}}
MC_MINER = {"pendingShares": 12.5, "pendingBalance": 1.25, "totalPaid": 10, "todayPaid": 0.5,
            "performance": {"created": "2026-12-11T05:00:00Z", "workers": {"bitaxe": {"hashrate": 1.18e12}}}}
OC_A = {"known": True, "sharePercent": 0.04, "projectedValue": 141481, "coinbaseValue": 319328250, "rank": 37,
        "participants": 900, "connected": {"hashRate": 3.09e12}, "poolHashRate": 1.8e18, "bestDifficulty": 2e8,
        "liveStart": "2026-12-11T00:00:00Z", "liveEnd": "2026-12-12T00:00:00Z", "phase": "live", "minOutputSats": 2100}
OC_D = {"chances": {"pRemainingWindow": 0.5, "pFull24h": 0.6}, "network": {"difficulty": 1.5e14}}


def test_hashrate_text():
    assert ac.hr_to_ghs("3.05T") == pytest.approx(3050)
    assert ac.hr_to_ghs("812G") == pytest.approx(812)
    assert ac.hr_to_ghs(3.05e12) == pytest.approx(3050)
    assert ac.hr_to_ghs("n/a") is None


def test_formats():
    ck = ac.parse_pool_stats("ckpool", CK)
    assert ck["hashrate_1h"] == pytest.approx(3050) and ck["hashrate_24h"] == pytest.approx(2900)
    assert ck["best_ever"] == 1.47e9 and ck["workers"] == 2 and ck["last_share"] == 1765430000
    pp = ac.parse_pool_stats("public-pool", PP)
    assert pp["hashrate_1h"] == pytest.approx(5550) and pp["workers"] == 2 and pp["best_ever"] == 5.5e8
    assert pp["last_share"] > 1.7e9 and len(pp["extra"]) == 2
    mc = ac.parse_pool_stats("miningcore", MC_POOL, MC_MINER)
    assert mc["net_diff"] == 1.2e9 and mc["hashrate_1h"] == pytest.approx(1180) and mc["workers"] == 1
    assert {e["label"] for e in mc["extra"]} >= {"Solde en attente", "Total payé"}
    oc = ac.parse_pool_stats("offchain", OC_A, OC_D)
    assert oc["offchain"]["share"] == pytest.approx(0.0004)
    assert oc["offchain"]["expected_sats"] == pytest.approx(70740.5)
    assert oc["offchain"]["live_end"] - oc["offchain"]["live_start"] == 86400 and oc["net_diff"] == 1.5e14
    raw = ac.parse_pool_stats("raw", {"a": 1, "b": {"c": 2.5, "d": "texte"}, "e": True})
    assert raw["extra"] == [{"label": "a", "value": 1}, {"label": "b.c", "value": 2.5}]
    with pytest.raises(ValueError):
        ac.parse_pool_stats("ckpool", [1, 2])


def test_pool_validation():
    base = {"name": "P", "coin": "BTC", "mode": "solo", "host": "eusolo.ckpool.org", "port": 3333,
            "account": "bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq"}
    p, err, warn = ac.validate_pool({**base, "stats": "ckpool", "stats_url": "https://eusolo.ckpool.org/users/{address}"})
    assert err is None and p["stats"] == "ckpool" and not warn
    p, err, warn = ac.validate_pool({**base, "stats": "ckpool", "stats_url": "https://eusolo.ckpool.org/users/"})
    assert err is None and warn
    assert ac.validate_pool({**base, "stats": "ckpool", "stats_url": "javascript:alert(1)"})[1]
    assert ac.validate_pool({**base, "stats": "ckpool"})[1]
    assert ac.validate_pool({**base, "stats": "inconnu"})[1]
    p, err, _ = ac.validate_pool({**base, "stats": "none", "stats_url": "https://x.example"})
    assert p["stats"] == "none" and p["stats_url"] is None


def _setup(client, fetch):
    c = client.cockpit
    c.fetch_json = fetch
    with c.lock:
        c.config["miners"] = [{"id": "aaaaaaaa", "name": "A", "host": "192.0.2.10", "worker": "a"}]
        c.config["pools"] = [{"id": "11111111", "name": "CK", "coin": "BTC", "mode": "solo", "host": "pool.example",
                              "port": 3333, "account": "bc1qexample", "password": "x", "add_worker": True,
                              "stats": "ckpool", "stats_url": "https://pool.example/users/{address}"}]
        c.status["aaaaaaaa"] = {"online": True, "info": {"hashrate_ghs": 3000.0, "primary": {
            "url": "pool.example", "port": 3333, "user": "bc1qexample.a"}}}
    return c


def test_poolstats_external_and_cache(client):
    calls = []

    def fetch(url):
        calls.append(url)
        return CK
    _setup(client, fetch)
    st, out, _ = client.request("GET", "/api/poolstats?miner=aaaaaaaa")
    assert st == 200 and out["source"] == "pool" and calls == ["https://pool.example/users/bc1qexample"]
    ext = out["external"]
    assert ext["format"] == "ckpool" and ext["cached"] is False and ext["host"] == "pool.example"
    assert out["best_ever"] == 1.47e9 and out["last_share"] == 1765430000
    st, out, _ = client.request("GET", "/api/poolstats?pool=11111111")
    assert out["external"]["cached"] is True and len(calls) == 1            # cache 60 s
    assert "external" not in client.request("GET", "/api/poolstats?all=1")[1]


def test_poolstats_external_error(client):
    def fetch(url):
        raise urllib.error.HTTPError(url, 404, "not found", {}, None)
    c = _setup(client, fetch)
    out = client.request("GET", "/api/poolstats?miner=aaaaaaaa")[1]
    assert out["external"]["error"] == "Stats du pool : HTTP 404." and out["best_24h"] is None

    def boom(url):
        raise OSError("dns")
    c.fetch_json, c.stats_cache = boom, {}
    assert "injoignables" in client.request("GET", "/api/poolstats?miner=aaaaaaaa")[1]["external"]["error"]


def test_offchain_two_calls(client):
    calls = []

    def fetch(url):
        calls.append(url)
        return OC_D if url.endswith("data.json") else OC_A
    c = _setup(client, fetch)
    with c.lock:
        c.config["pools"][0].update(stats="offchain", stats_url="https://pool.example/", mode="partage")
    out = client.request("GET", "/api/poolstats?miner=aaaaaaaa")[1]
    assert calls == ["https://pool.example/address/bc1qexample", "https://pool.example/data.json"]
    assert out["external"]["data"]["offchain"]["rank"] == 37
    assert time.time() - out["external"]["at"] < 5
