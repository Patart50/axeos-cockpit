"""J2 : fiches de pools (Solo / Partagé), détection, bascule et pool de secours."""

import time

import pytest

import axeos_cockpit as ac

BTC = "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4"           # vecteur BIP173
TAPROOT = "bc1p0xlxvlhemja6c4dqv22uapctqupfhlxm9h8z3k2e72q4k9hcz7vqzk5jj0"  # vecteur BIP350


def pool(**kw):
    base = {"name": "Solo BTC", "coin": "btc", "mode": "solo", "host": "pool.example.org", "port": 3333,
            "account": BTC}
    return base | kw


# ---------- adresses Bitcoin ----------
@pytest.mark.parametrize("addr", [BTC, BTC.upper(), TAPROOT, "1BvBMSEYstWetqTFn5Au4m4GFg7xJaNVN2",
                                  "3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy",
                                  "bc1qd5j0yrrxp6wrk5ds0xne97hdrz5fvxjl8q22p4"])
def test_btc_valid(addr):
    assert ac.is_btc_address(addr)


@pytest.mark.parametrize("addr", [
    "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t5",       # somme de contrôle
    "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kemeawh",       # v0 encodée en bech32m
    "tb1qw508d6qejxtdg4y5r3zarvary0c5xw7kxpjzsx",       # testnet
    "bc1Qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4",       # casse mélangée
    "1BvBMSEYstWetqTFn5Au4m4GFg7xJaNVN3",               # somme de contrôle base58
    "0x7e4b6bad06813506b724b5ea3cc9545a7b97eba4", "", "compte-exemple",
])
def test_btc_invalid(addr):
    assert not ac.is_btc_address(addr)


# ---------- fiches ----------
def test_validate_pool_solo_btc():
    p, err, warns = ac.validate_pool(pool(host="stratum+tcp://Pool.Example.org:3333/", port=None))
    assert err is None and warns == []
    assert p["coin"] == "BTC" and p["host"] == "pool.example.org" and p["port"] == 3333
    assert p["password"] == "x" and p["add_worker"] is True and len(p["id"]) == 8


def test_solo_btc_bad_address_refused():
    _, err, _ = ac.validate_pool(pool(account=BTC[:-1] + "5"))
    assert "Adresse Bitcoin invalide" in err


def test_solo_other_coin_only_warns():
    p, err, warns = ac.validate_pool(pool(coin="DGB", account="court"))
    assert err is None and p and "DGB" in warns[0]


def test_shared_pool_accepts_account_name():
    p, err, _ = ac.validate_pool(pool(mode="partage", account="arnaud-pool"))
    assert err is None and p["mode"] == "partage"


@pytest.mark.parametrize("change,msg", [
    ({"name": ""}, "Nom"), ({"coin": "bitcoin!"}, "Asset"), ({"mode": "pps"}, "Type"),
    ({"host": ""}, "Hôte"), ({"port": 0}, "Port"), ({"port": 70000}, "Port"),
    ({"account": ""}, "Adresse"), ({"account": "a b"}, "Adresse"),
    ({"account": BTC + ".lv07"}, "worker"), ({"password": "a b"}, "Mot de passe"),
])
def test_validate_pool_errors(change, msg):
    _, err, _ = ac.validate_pool(pool(**change))
    assert err and msg in err


def test_worker_suffix_allowed_without_add_worker():
    p, err, _ = ac.validate_pool(pool(account=BTC + ".rig", add_worker=False))
    assert err is None and p["add_worker"] is False


def test_stratum_user():
    p, _, _ = ac.validate_pool(pool())
    assert ac.stratum_user(p, "lv07") == f"{BTC}.lv07"
    assert ac.stratum_user(p | {"add_worker": False}, "lv07") == BTC


def test_detect_pool():
    a, _, _ = ac.validate_pool(pool(id="aaaaaaaa"))
    b, _, _ = ac.validate_pool(pool(id="bbbbbbbb", name="Partagé", mode="partage", account="moi", port=4444))
    pools = [a, b]
    assert ac.detect_pool(pools, "pool.example.org", 3333, f"{BTC}.lv07", "lv07") == "aaaaaaaa"
    assert ac.detect_pool(pools, "stratum+tcp://POOL.example.org", 3333, f"{BTC}.autre", "lv07") == "aaaaaaaa"
    assert ac.detect_pool(pools, "pool.example.org", 4444, "moi.lv07", "lv07") == "bbbbbbbb"
    assert ac.detect_pool(pools, "pool.example.org", 3334, f"{BTC}.lv07", "lv07") is None
    assert ac.detect_pool(pools, "autre.example.org", 3333, f"{BTC}.lv07", "lv07") is None


def test_config_roundtrip_with_pools(tmp_path):
    c = ac.Cockpit(tmp_path / "config.json")
    assert c.add_pool(pool())[0] == 201
    assert ac.load_config(tmp_path / "config.json")["pools"][0]["account"] == BTC


# ---------- API ----------
def test_pool_crud_and_conflict(client):
    status, data, _ = client.request("POST", "/api/pools", body=pool())
    assert status == 201
    pid = data["pool"]["id"]
    assert client.request("POST", "/api/pools", body=pool(name="Doublon"))[0] == 409
    status, data, _ = client.request("PUT", f"/api/pools/{pid}", body=pool(name="Renommé"))
    assert status == 200 and data["pool"]["name"] == "Renommé" and data["pool"]["id"] == pid
    assert client.request("GET", "/api/state")[1]["pools"][0]["name"] == "Renommé"
    assert client.request("DELETE", f"/api/pools/{pid}")[0] == 200
    assert client.request("DELETE", f"/api/pools/{pid}")[0] == 404
    assert client.request("POST", "/api/pools", body=pool(account="faux"))[0] == 400


def _setup_miner(client, fake_miner):
    _, data, _ = client.request("POST", "/api/miners", body={"name": "LV07", "host": fake_miner.host, "worker": "lv07"})
    mid = data["miner"]["id"]
    client.cockpit.poll_once()
    return mid


def test_detected_in_state(client, fake_miner):
    mid = _setup_miner(client, fake_miner)
    # la fixture LV07 a pour secours pool.example.org:21496, compte BTC.worker1
    _, data, _ = client.request("POST", "/api/pools", body=pool(name="Secours", port=21496))
    m = client.request("GET", "/api/state")[1]["miners"][0]
    assert m["id"] == mid and m["detected"] == {"primary": None, "fallback": data["pool"]["id"]}


def test_apply_primary_and_fallback(client, fake_miner, monkeypatch):
    mid = _setup_miner(client, fake_miner)
    _, p1, _ = client.request("POST", "/api/pools", body=pool(name="Principal", host="solo.example.org"))
    _, p2, _ = client.request("POST", "/api/pools", body=pool(name="Partagé", mode="partage", account="moi",
                                                              add_worker=False, password="d=1000", port=4444))
    p1, p2 = p1["pool"]["id"], p2["pool"]["id"]

    status, data, _ = client.request("POST", f"/api/miners/{mid}/apply", body={"primary": p1, "fallback": p2})
    assert status == 202 and data["switch"]["state"] == "restarting"
    assert fake_miner.patches == [{
        "stratumURL": "solo.example.org", "stratumPort": 3333, "stratumUser": f"{BTC}.lv07",
        "stratumPassword": "x", "fallbackStratumURL": "pool.example.org", "fallbackStratumPort": 4444,
        "fallbackStratumUser": "moi", "fallbackStratumPassword": "d=1000"}]
    assert fake_miner.restarts == 1
    # deuxième bascule refusée tant que la première n'est pas constatée
    assert client.request("POST", f"/api/miners/{mid}/apply", body={"primary": p1})[0] == 409

    sw = client.cockpit.switches[mid]
    sw["started_at"] -= 10                      # la lecture suivante arrive « après » le redémarrage
    client.cockpit.poll_once()
    m = client.request("GET", "/api/state")[1]["miners"][0]
    assert m["switch"]["state"] == "confirmed"
    assert m["detected"] == {"primary": p1, "fallback": p2}


def test_apply_without_fallback_keeps_it(client, fake_miner):
    mid = _setup_miner(client, fake_miner)
    _, p1, _ = client.request("POST", "/api/pools", body=pool())
    assert client.request("POST", f"/api/miners/{mid}/apply", body={"primary": p1["pool"]["id"]})[0] == 202
    assert not any(k.startswith("fallback") for k in fake_miner.patches[0])


def test_apply_unconfirmed_after_deadline(client, fake_miner):
    mid = _setup_miner(client, fake_miner)
    fake_miner.apply_on_restart = False         # le mineur garde l'ancienne config
    _, p1, _ = client.request("POST", "/api/pools", body=pool())
    client.request("POST", f"/api/miners/{mid}/apply", body={"primary": p1["pool"]["id"]})
    sw = client.cockpit.switches[mid]
    sw["started_at"] -= 200
    sw["deadline"] = time.time() - 1
    client.cockpit.poll_once()
    assert client.cockpit.switches[mid]["state"] == "unconfirmed"


def test_apply_refusals(client, fake_miner):
    mid = _setup_miner(client, fake_miner)
    _, p1, _ = client.request("POST", "/api/pools", body=pool())
    p1 = p1["pool"]["id"]
    assert client.request("POST", f"/api/miners/{mid}/apply", body={})[0] == 400
    assert client.request("POST", f"/api/miners/{mid}/apply", body={"primary": p1, "fallback": "00000000"})[0] == 400
    assert client.request("POST", "/api/miners/00000000/apply", body={"primary": p1})[0] == 404
    assert client.request("POST", f"/api/miners/{mid}/apply", body={"primary": p1}, token=False)[0] == 403
    fake_miner.patch_status = 500
    status, data, _ = client.request("POST", f"/api/miners/{mid}/apply", body={"primary": p1})
    assert status == 502 and "Rien n'a été changé" in data["error"]
    assert fake_miner.restarts == 0


def test_apply_refused_when_offline(client):
    _, data, _ = client.request("POST", "/api/miners", body={"name": "Off", "host": "127.0.0.1:9", "worker": "o"})
    mid = data["miner"]["id"]
    client.cockpit.poll_once()
    _, p1, _ = client.request("POST", "/api/pools", body=pool())
    assert client.request("POST", f"/api/miners/{mid}/apply", body={"primary": p1["pool"]["id"]})[0] == 409


def test_fallback_refused_without_firmware_support(client):
    from tests.conftest import FakeMiner, load_fixture
    fm = FakeMiner(load_fixture("system_info_sans_secours.json"))
    try:
        mid = _setup_miner(client, fm)
        _, p1, _ = client.request("POST", "/api/pools", body=pool())
        p1 = p1["pool"]["id"]
        status, data, _ = client.request("POST", f"/api/miners/{mid}/apply", body={"primary": p1, "fallback": p1})
        assert status == 400 and "secours" in data["error"]
        assert fm.patches == []
    finally:
        fm.close()


def test_send_to_miner_only_allowed_routes():
    with pytest.raises(ac.MinerError, match="non autorisée"):
        ac.send_to_miner("127.0.0.1:9", "POST", "/api/system/OTA")
