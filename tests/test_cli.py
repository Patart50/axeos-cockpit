import pytest

import axeos_cockpit as ac


def test_version_semver():
    parts = ac.__version__.split(".")
    assert len(parts) == 3 and all(p.isdigit() for p in parts)


def test_defaults_listen_locally():
    args = ac.build_parser().parse_args([])
    assert args.host == "127.0.0.1"
    assert args.port == 8090
    assert args.config is None and args.public_port is None and not args.no_shutdown


def test_main_refuses_broken_config(tmp_path):
    bad = tmp_path / "config.json"
    bad.write_text("{", encoding="utf-8")
    assert ac.main(["--config", str(bad), "--no-browser"]) == 3


def test_main_port_taken(tmp_path):
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    try:
        port = s.getsockname()[1]
        assert ac.main(["--config", str(tmp_path / "c.json"), "--port", str(port), "--no-browser"]) == 4
    finally:
        s.close()


def test_is_loopback():
    assert ac.is_loopback("127.0.0.1") and ac.is_loopback("localhost")
    assert not ac.is_loopback("0.0.0.0")  # noqa: S104
    assert not ac.is_loopback("192.0.2.1")


def test_main_rejects_bad_port():
    assert ac.main(["--port", "70000"]) == 2


@pytest.mark.parametrize("version,ok", [((3, 9), False), ((3, 10), True), ((3, 13), True)])
def test_check_python(version, ok):
    assert ac.check_python(version) is ok
