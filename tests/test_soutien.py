"""Auteur et soutien (axeos D-011) : adresses valides, identiques à commun-crypto, QR code local."""

import hashlib
import os
import re
from pathlib import Path

import pytest

import axeos_cockpit as ac

ROOT = Path(__file__).resolve().parent.parent
SUPPORT_JS = ROOT / "static" / "support.js"
QR_LIB = ROOT / "static" / "vendor" / "qrcode.js"
QR_SHA256 = "18ae399f81182bc9de916e9c77b195df20cc58d6f2d55a62b085a299f1bf1780"   # qrcode-generator 1.5.2


def literals(text: str) -> list[str]:
    """Chaînes entre apostrophes droites, dans l'ordre (AUTHOR, SPONSORS_URL, DONATION_ADDRESSES)."""
    return re.findall(r"'((?:[^'\\]|\\.)*)'", text)


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)^\s*//.*$", "", text)


def support_block(text: str) -> str:
    text = strip_comments(text)
    start = text.index("export const AUTHOR")
    end = text.find("const BECH32")
    return text[start:end if end > 0 else len(text)]


def test_addresses_are_valid():
    text = SUPPORT_JS.read_text(encoding="utf-8")
    btc = re.search(r"address: '(bc1[^']+)'", text).group(1)
    evm = re.search(r"address: '(0x[^']+)'", text).group(1)
    assert ac.is_btc_address(btc)
    assert re.fullmatch(r"0x[0-9a-fA-F]{40}", evm)
    # QR = adresse seule : un URI « bitcoin:… » est refusé par des wallets (commun D-012, axeos D-039).
    assert f"qr: '{btc}'" in text and f"qr: '{evm}'" in text and "bitcoin:" not in text


def test_no_surname_anywhere():
    text = SUPPORT_JS.read_text(encoding="utf-8")
    assert "name: 'Arnaud'" in text and "handle: 'Patart50'" in text


@pytest.mark.skipif(not os.environ.get("COMMUN_SUPPORT_TS"), reason="COMMUN_SUPPORT_TS non défini (CI)")
def test_same_as_commun_crypto():
    ts = Path(os.environ["COMMUN_SUPPORT_TS"]).read_text(encoding="utf-8")
    js = SUPPORT_JS.read_text(encoding="utf-8")
    assert literals(support_block(js)) == literals(support_block(ts))


def test_qr_library_unchanged():
    assert hashlib.sha256(QR_LIB.read_bytes()).hexdigest() == QR_SHA256


def test_vendor_and_support_served(client):
    status, body, headers = client.request("GET", "/static/vendor/qrcode.js", token=False)
    assert status == 200 and headers["Content-Type"].startswith("text/javascript")
    assert client.request("GET", "/static/support.js", token=False)[0] == 200
    assert client.request("GET", "/static/apropos.js", token=False)[0] == 200
    assert client.request("GET", "/static/vendor/LISEZMOI.md", token=False)[0] == 404
