"""J7 : import / export des pools, bascule groupée."""

import axeos_cockpit as ac
from tests.conftest import FakeMiner, load_fixture

BTC = "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4"


def pool(**kw):
    return {"name": "Solo BTC", "coin": "BTC", "mode": "solo", "host": "pool.example.org", "port": 3333,
            "account": BTC} | kw


def test_export_then_import_roundtrip(client, tmp_path):
    assert client.request("POST", "/api/pools", body=pool())[0] == 201
    assert client.request("POST", "/api/pools", body=pool(name="Partagé", mode="partage", account="moi",
                                                          port=4444, password="d=1000"))[0] == 201
    status, exp, _ = client.request("GET", "/api/pools/export")
    assert status == 200 and exp["format"] == "axeos-cockpit/pools" and len(exp["pools"]) == 2
    assert all("id" not in p for p in exp["pools"]) and exp["pools"][1]["password"] == "d=1000"
    assert client.request("GET", "/api/pools/export", token=False)[0] == 403

    other = CockpitPair(tmp_path)
    try:
        status, r, _ = other.request("POST", "/api/pools/import", body=exp)
        assert status == 200 and r["added"] == ["Solo BTC", "Partagé"] and r["skipped"] == []
        status, r, _ = other.request("POST", "/api/pools/import", body=exp)     # deuxième fois : déjà là
        assert r["added"] == [] and len(r["skipped"]) == 2 and "déjà" in r["skipped"][0]["reason"]
        ids = {p["id"] for p in other.cockpit.config["pools"]}
        assert len(ids) == 2
    finally:
        other.close()


class CockpitPair:
    """Un second cockpit, pour importer ce que le premier a exporté."""

    def __init__(self, tmp_path):
        from tests.conftest import CockpitClient
        (tmp_path / "b").mkdir()
        self.c = CockpitClient(ac.Cockpit(tmp_path / "b" / "config.json"))
        self.cockpit = self.c.cockpit

    def request(self, *a, **kw):
        return self.c.request(*a, **kw)

    def close(self):
        self.c.cockpit.stop.set()
        self.c.close()


def test_import_validates_each_entry(client):
    data = {"format": "axeos-cockpit/pools", "pools": [pool(), pool(name="Faux", account="pas-une-adresse"), "x"]}
    status, r, _ = client.request("POST", "/api/pools/import", body=data)
    assert status == 200 and r["added"] == ["Solo BTC"]
    reasons = {x["name"]: x["reason"] for x in r["skipped"]}
    assert "Adresse Bitcoin invalide" in reasons["Faux"] and "fiche 3" in reasons


def test_import_accepts_bare_list_and_refuses_other_files(client):
    assert client.request("POST", "/api/pools/import", body=[pool()])[1]["added"] == ["Solo BTC"]
    assert client.request("POST", "/api/pools/import", body={"format": "autre", "pools": [pool()]})[0] == 400
    assert client.request("POST", "/api/pools/import", body={"pools": []})[0] == 400


def test_group_switch(client):
    lv = FakeMiner(load_fixture("system_info_lv07_pro.json"))
    bx = FakeMiner(load_fixture("system_info_sans_secours.json"))
    try:
        ids = []
        for name, fm, w in (("LV07", lv, "lv07"), ("Bitaxe", bx, "bitaxe")):
            body = {"name": name, "host": fm.host, "worker": w}
            ids.append(client.request("POST", "/api/miners", body=body)[1]["miner"]["id"])
        _, off, _ = client.request("POST", "/api/miners", body={"name": "Éteint", "host": "127.0.0.1:9", "worker": "o"})
        client.cockpit.poll_once()
        p1 = client.request("POST", "/api/pools", body=pool(host="solo.example.org"))[1]["pool"]["id"]
        p2 = client.request("POST", "/api/pools", body=pool(name="Secours", port=4444))[1]["pool"]["id"]

        status, r, _ = client.request("POST", "/api/apply-group",
                                      body={"miners": [*ids, off["miner"]["id"]], "primary": p1, "fallback": p2})
        assert status == 200 and r["total"] == 3
        res = {x["name"]: x for x in r["results"]}
        assert res["LV07"]["ok"] and lv.patches[-1]["stratumUser"] == f"{BTC}.lv07"
        assert lv.patches[-1]["fallbackStratumPort"] == 4444
        # le Bitaxe n'a pas de secours : refusé avec la raison, sans rien recevoir
        assert not res["Bitaxe"]["ok"] and "secours" in res["Bitaxe"]["error"] and bx.patches == []
        assert not res["Éteint"]["ok"] and "hors ligne" in res["Éteint"]["error"]

        status, r, _ = client.request("POST", "/api/apply-group", body={"miners": [ids[1]], "primary": p1})
        assert r["ok"] == 1 and bx.patches[-1]["stratumUser"] == f"{BTC}.bitaxe"
    finally:
        lv.close()
        bx.close()


def test_group_switch_refusals(client):
    p1 = client.request("POST", "/api/pools", body=pool())[1]["pool"]["id"]
    assert client.request("POST", "/api/apply-group", body={"miners": [], "primary": p1})[0] == 400
    assert client.request("POST", "/api/apply-group", body={"miners": ["a", "a"], "primary": p1})[0] == 400
    assert client.request("POST", "/api/apply-group", body={"miners": ["00000000"], "primary": "x"})[0] == 400
    body = {"miners": ["00000000"], "primary": p1}
    assert client.request("POST", "/api/apply-group", body=body, token=False)[0] == 403
    r = client.request("POST", "/api/apply-group", body={"miners": ["00000000"], "primary": p1})[1]
    assert r["results"][0]["error"] == "Mineur inconnu."


def test_import_flags_internet_stats(client):
    with_stats = pool(stats="ckpool", stats_url="https://stats.example.org/users/{address}")
    r = client.request("POST", "/api/pools/import", body=[with_stats])[1]
    assert r["added"] == ["Solo BTC"]
    assert any("stats.example.org" in w and "Internet" in w for w in r["warnings"])
