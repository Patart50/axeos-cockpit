import socket

import pytest

import axeos_cockpit as ac
from tests.conftest import FakeMiner, load_fixture


def test_normalize_lv07():
    n = ac.normalize_info(load_fixture("system_info_lv07_pro.json"))
    assert n["model"] == "LV07 Pro" and n["asic_model"] == "BM1370"
    assert n["hashrate_ghs"] == pytest.approx(2929.17, abs=0.01)
    assert n["primary"] == {"url": "192.0.2.31", "port": 3335, "user": "compte-exemple.worker1"}
    assert n["fallback"]["url"] == "pool.example.org" and n["fallback"]["port"] == 21496
    assert n["using_fallback"] is False
    assert n["shares_accepted"] == 1495 and n["shares_rejected"] == 0


def test_normalize_hides_network_identity():
    n = ac.normalize_info(load_fixture("system_info_lv07_pro.json"))
    flat = repr(n)
    for secret in ("reseau-exemple", "00:00:5E:00:53:01", "192.0.2.10"):
        assert secret not in flat


def test_normalize_without_fallback():
    n = ac.normalize_info(load_fixture("system_info_sans_secours.json"))
    assert n["fallback"] is None and n["using_fallback"] is None
    assert n["model"] == "Ultra"


def test_normalize_tolerates_garbage():
    n = ac.normalize_info({"stratumURL": "x", "hashRate": "nan", "stratumPort": "abc", "sharesAccepted": None})
    assert n["hashrate_ghs"] is None and n["primary"]["port"] is None and n["shares_accepted"] is None


def test_using_fallback_true():
    info = load_fixture("system_info_lv07_pro.json") | {"isUsingFallbackStratum": 1}
    assert ac.normalize_info(info)["using_fallback"] is True


def test_fetch_ok(fake_miner):
    assert ac.fetch_info(fake_miner.host)["minerModel"] == "LV07 Pro"


def test_fetch_http_error(fake_miner):
    fake_miner.status = 500
    with pytest.raises(ac.MinerError, match="HTTP 500"):
        ac.fetch_info(fake_miner.host)


def test_fetch_not_axeos(fake_miner):
    fake_miner.raw = b"<html>box</html>"
    with pytest.raises(ac.MinerError, match="illisible"):
        ac.fetch_info(fake_miner.host)
    fake_miner.raw = b'{"autre": 1}'
    with pytest.raises(ac.MinerError, match="stratum"):
        ac.fetch_info(fake_miner.host)


def test_fetch_refused():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    with pytest.raises(ac.MinerError):
        ac.fetch_info(f"127.0.0.1:{port}", timeout=1)


def test_fetch_ignores_env_proxy(fake_miner, monkeypatch):
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    assert ac.fetch_info(fake_miner.host)["hostname"] == "LuckyMiner"


def test_poll_marks_offline_and_keeps_last_info(tmp_path):
    fm = FakeMiner(load_fixture("system_info_lv07_pro.json"))
    c = ac.Cockpit(tmp_path / "config.json")
    status, out = c.add_miner({"name": "LV07", "host": fm.host, "worker": "w"})
    assert status == 201
    mid = out["miner"]["id"]
    c.poll_once()
    assert c.status[mid]["online"] is True
    fm.close()
    c.poll_once()
    st = c.status[mid]
    assert st["online"] is False and st["error"]
    assert st["info"]["model"] == "LV07 Pro" and st["last_ok_at"]
