import json
import os
import stat
import sys

import pytest

import axeos_cockpit as ac


@pytest.mark.parametrize("raw,expected", [
    ("192.0.2.10", "192.0.2.10"),
    ("  http://192.0.2.10/ ", "192.0.2.10"),
    ("192.0.2.10:8080", "192.0.2.10:8080"),
    ("LuckyMiner.local", "luckyminer.local"),
    ("bitaxe", "bitaxe"),
])
def test_clean_host_ok(raw, expected):
    assert ac.clean_miner_host(raw) == (expected, None)


@pytest.mark.parametrize("raw", ["", None, "192.0.2.10:0", "192.0.2.10:99999", "::1", "[::1]:80",
                                 "exemple_invalide!", "-bad.local"])
def test_clean_host_ko(raw):
    host, err = ac.clean_miner_host(raw)
    assert host is None and err


def test_validate_miner():
    m, err = ac.validate_miner({"name": " LV07 salon ", "host": "192.0.2.10", "worker": "lv07-salon"})
    assert err is None
    assert m["name"] == "LV07 salon" and m["host"] == "192.0.2.10" and len(m["id"]) == 8


@pytest.mark.parametrize("data", [
    {"name": "", "host": "192.0.2.10", "worker": "w"},
    {"name": "x" * 41, "host": "192.0.2.10", "worker": "w"},
    {"name": "a", "host": "192.0.2.10", "worker": "avec.point"},
    {"name": "a", "host": "192.0.2.10", "worker": "avec espace"},
    {"name": "a", "host": "192.0.2.10", "worker": ""},
    "pas un objet",
])
def test_validate_miner_ko(data):
    m, err = ac.validate_miner(data)
    assert m is None and err


def test_validate_keeps_existing_id():
    m, _ = ac.validate_miner({"name": "a", "host": "192.0.2.10", "worker": "w", "id": "zzz"},
                             existing={"id": "abcd1234"})
    assert m["id"] == "abcd1234"


def test_load_missing_gives_empty(tmp_path):
    assert ac.load_config(tmp_path / "absent.json") == ac.empty_config()


def test_load_invalid_json_refuses(tmp_path):
    p = tmp_path / "config.json"
    p.write_text("{pas du json", encoding="utf-8")
    with pytest.raises(ac.ConfigError):
        ac.load_config(p)
    assert p.read_text(encoding="utf-8") == "{pas du json"  # jamais écrasé


def test_load_drops_invalid_and_duplicates(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"miners": [
        {"id": "aaaaaaaa", "name": "A", "host": "192.0.2.10", "worker": "a"},
        {"id": "bbbbbbbb", "name": "B", "host": "192.0.2.10", "worker": "b"},
        {"id": "cccccccc", "name": "", "host": "192.0.2.11", "worker": "c"},
    ]}), encoding="utf-8")
    cfg = ac.load_config(p)
    assert [m["id"] for m in cfg["miners"]] == ["aaaaaaaa"]


@pytest.mark.skipif(sys.platform == "win32", reason="droits POSIX")
def test_save_is_private_and_roundtrips(tmp_path):
    p = tmp_path / "config.json"
    cfg = ac.empty_config()
    cfg["miners"].append({"id": "aaaaaaaa", "name": "Ç", "host": "192.0.2.10", "worker": "a"})
    ac.save_config(p, cfg)
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert ac.load_config(p) == cfg
    assert not (tmp_path / "config.json.tmp").exists()
