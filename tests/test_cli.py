import pytest

import axeos_cockpit as ac


def test_version_semver():
    parts = ac.__version__.split(".")
    assert len(parts) == 3 and all(p.isdigit() for p in parts)


def test_defaults_listen_locally():
    args = ac.build_parser().parse_args([])
    assert args.host == "127.0.0.1"
    assert args.port == 8090
    assert args.config == "config.json"


def test_main_ok(capsys):
    assert ac.main([]) == 0
    assert "J0" in capsys.readouterr().out


def test_main_rejects_bad_port():
    assert ac.main(["--port", "70000"]) == 2


@pytest.mark.parametrize("version,ok", [((3, 9), False), ((3, 10), True), ((3, 13), True)])
def test_check_python(version, ok):
    assert ac.check_python(version) is ok
