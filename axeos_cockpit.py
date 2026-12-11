#!/usr/bin/env python3
"""axeos-cockpit : gestion locale des pools de mineurs AxeOS.

Un seul fichier, bibliothèque standard uniquement (axeos D-002).
Le serveur écoute sur cette machine, sert la page du cockpit et ne parle
qu'aux mineurs déclarés (axeos D-006). Sécurité : docs/SPEC.md, § 8.

Licence AGPL-3.0. Créé par Arnaud (Patart50) : https://github.com/Patart50
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import http.server
import ipaddress
import json
import math
import os
import re
import secrets
import shlex
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

__version__ = "1.0.0"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8090
DEFAULT_CONFIG = "config.json"   # à côté du script, quel que soit le dossier de lancement
MIN_PYTHON = (3, 10)

STATIC_DIR = Path(__file__).resolve().parent / "static"
POLL_INTERVAL = 5.0       # s, lecture d'état de chaque mineur (SPEC § 7)
MINER_TIMEOUT = 4.0       # s, délai d'un appel au mineur
MAX_BODY = 64 * 1024      # octets, corps de requête accepté
MAX_DRAIN = 1024 * 1024   # octets, corps trop grand lu puis jeté avant la réponse 413
MAX_MINER_RESPONSE = 512 * 1024
MAX_MINERS = 50
MAX_POOLS = 100
SWITCH_GRACE = 120.0     # s, délai pour constater une bascule (SPEC § 7)
SWITCH_KEEP = 600.0      # s, durée d'affichage du résultat d'une bascule
DB_NAME = "axeos-cockpit.db"
DETAIL_DAYS = 30         # historique au détail minute (axeos D-026)
HOURLY_DAYS = 365        # puis agrégé à l'heure
MAINTENANCE_INTERVAL = 600.0
PERIODS = {"1h": 3600, "24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400, "1y": 365 * 86400}
MAX_POINTS = 360         # points renvoyés par courbe
ENERGY_PERIODS = ("24h", "7d", "30d", "1y")
MAX_KWH_PRICE = Decimal("10")
PRICE_INTERVAL = 600.0   # s, cours relus au plus toutes les 10 min (si activés)
PRICE_API = "https://api.coinpaprika.com/v1/tickers/{id}?quotes=EUR"
RE_PRICE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,59}$")
MAX_BLOCK_REWARD = Decimal("1000000000")
CONFIG_VERSION = 1

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2",
    ".svg": "image/svg+xml",
    ".txt": "text/plain; charset=utf-8",
}

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")

SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}

TOKEN_PLACEHOLDER = "__COCKPIT_TOKEN__"  # noqa: S105 — marqueur remplacé par le jeton, pas un secret


# ======================== CONFIGURATION ========================
class ConfigError(Exception):
    pass


RE_HOSTNAME = re.compile(r"^(?=.{1,253}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$")
RE_WORKER = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
RE_ID = re.compile(r"^[a-f0-9]{8}$")


def empty_config() -> dict:
    return {"version": CONFIG_VERSION, "miners": [], "pools": [],
            "settings": {"kwh_price": None, "prices_enabled": False}}


def validate_settings(data: Any) -> tuple[dict | None, str | None]:
    """Réglages (SPEC § 18) : prix du kWh en euros, en Decimal, gardé en texte (vide = non renseigné) ;
    cours CoinPaprika (désactivés par défaut : aucun appel internet sans accord, axeos D-011)."""
    if not isinstance(data, dict):
        return None, "Corps JSON invalide."
    prices = data.get("prices_enabled") is True
    raw = data.get("kwh_price")
    if raw is None or str(raw).strip() == "":
        return {"kwh_price": None, "prices_enabled": prices}, None
    txt = str(raw).strip().replace(",", ".").replace(" ", "")
    try:
        price = Decimal(txt)
    except InvalidOperation:
        return None, "Prix du kWh invalide : un nombre en euros, ex. 0,2016."
    if not price.is_finite() or price < 0 or price > MAX_KWH_PRICE:
        return None, "Prix du kWh invalide : entre 0 et 10 € par kWh."
    if price.as_tuple().exponent < -6:
        return None, "Prix du kWh : 6 décimales au plus."
    return {"kwh_price": format(price.normalize() if price else Decimal(0), "f"), "prices_enabled": prices}, None


def clean_miner_host(raw: Any) -> tuple[str | None, str | None]:
    """'http://192.0.2.10/' -> '192.0.2.10' ; accepte un port (« hôte:port »).
    Retourne (hôte, None) ou (None, message d'erreur)."""
    s = str(raw or "").strip().lower()
    s = re.sub(r"^https?://", "", s).split("/")[0]
    if not s:
        return None, "Adresse du mineur requise (ex. 192.168.1.50)."
    host, port = s, None
    if s.count(":") == 1:
        host, p = s.split(":")
        if not p.isdigit() or not 1 <= int(p) <= 65535:
            return None, "Port invalide (1 à 65535)."
        port = int(p)
    elif ":" in s:
        return None, "Adresse IPv6 non prise en charge : utilisez l'IPv4 du mineur."
    try:
        ip = ipaddress.ip_address(host)
        if ip.version != 4:
            return None, "Adresse IPv6 non prise en charge : utilisez l'IPv4 du mineur."
    except ValueError:
        if not RE_HOSTNAME.match(host):
            return None, "Adresse invalide : une IPv4 (ex. 192.168.1.50) ou un nom d'hôte local."
    return (f"{host}:{port}" if port else host), None


def validate_miner(data: Any, existing: dict | None = None) -> tuple[dict | None, str | None]:
    if not isinstance(data, dict):
        return None, "Corps JSON invalide."
    name = str(data.get("name") or "").strip()
    if not 1 <= len(name) <= 40:
        return None, "Nom requis (40 caractères max)."
    host, err = clean_miner_host(data.get("host"))
    if err:
        return None, err
    worker = str(data.get("worker") or "").strip()
    if not RE_WORKER.match(worker):
        return None, "Worker requis : lettres, chiffres, - ou _ (32 caractères max), sans espace ni point."
    mid = existing["id"] if existing else str(data.get("id") or "")
    if not RE_ID.match(mid):
        mid = secrets.token_hex(4)
    return {"id": mid, "name": name, "host": host, "worker": worker}, None


def load_config(path: Path) -> dict:
    if not path.exists():
        return empty_config()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ConfigError(f"{path} illisible ({e}). Corrigez-le ou déplacez-le : il n'est pas écrasé.") from e
    if not isinstance(raw, dict):
        raise ConfigError(f"{path} : format inattendu.")
    cfg = empty_config()
    seen_ids, seen_hosts = set(), set()
    for item in raw.get("miners") or []:
        m, err = validate_miner(item)
        if err or m["id"] in seen_ids or m["host"] in seen_hosts:
            print(f"[CONFIG] Mineur ignoré ({item.get('name') if isinstance(item, dict) else item!r}) : "
                  f"{err or 'doublon'}", file=sys.stderr)
            continue
        seen_ids.add(m["id"])
        seen_hosts.add(m["host"])
        cfg["miners"].append(m)
    seen_pool_ids = set()
    for item in raw.get("pools") or []:
        p, err, _ = validate_pool(item)
        if err or p["id"] in seen_pool_ids:
            print(f"[CONFIG] Pool ignoré ({item.get('name') if isinstance(item, dict) else item!r}) : "
                  f"{err or 'doublon'}", file=sys.stderr)
            continue
        seen_pool_ids.add(p["id"])
        cfg["pools"].append(p)
    settings, err = validate_settings(raw.get("settings") or {})
    if err:
        print(f"[CONFIG] Réglages ignorés : {err}", file=sys.stderr)
    else:
        cfg["settings"] = settings
    return cfg


def save_config(path: Path, cfg: dict) -> None:
    """Écriture atomique, lisible par l'utilisateur seul (mode 600)."""
    tmp = path.with_name(path.name + ".tmp")
    data = json.dumps(cfg, ensure_ascii=False, indent=2) + "\n"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(data)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


# ======================== POOLS ========================
RE_COIN = re.compile(r"^[A-Z0-9]{2,10}$")
POOL_MODES = ("solo", "partage")
_BECH32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def clean_stratum_host(raw: Any) -> tuple[str | None, int | None, str | None]:
    """'stratum+tcp://Pool.Example.org:3333/' -> ('pool.example.org', 3333, None)."""
    s = str(raw or "").strip().lower()
    s = re.sub(r"^[a-z0-9+.-]+://", "", s).split("/")[0]
    port = None
    if s.count(":") == 1:
        s, p = s.split(":")
        if not p.isdigit() or not 1 <= int(p) <= 65535:
            return None, None, "Port invalide dans l'hôte (1 à 65535)."
        port = int(p)
    elif ":" in s:
        return None, None, "Adresse IPv6 non prise en charge pour un pool."
    if not s:
        return None, None, "Hôte du pool requis (ex. pool.exemple.org)."
    try:
        ipaddress.IPv4Address(s)
    except ValueError:
        if not RE_HOSTNAME.match(s):
            return None, None, "Hôte du pool invalide (ex. pool.exemple.org ou 192.168.1.20)."
    return s, port, None


def _bech32_polymod(values: list[int]) -> int:
    gen = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
    chk = 1
    for v in values:
        top = chk >> 25
        chk = (chk & 0x1FFFFFF) << 5 ^ v
        for i in range(5):
            if (top >> i) & 1:
                chk ^= gen[i]
    return chk


def _convertbits(data: list[int], frombits: int, tobits: int) -> list[int] | None:
    acc = bits = 0
    out = []
    maxv = (1 << tobits) - 1
    for v in data:
        acc = (acc << frombits) | v
        bits += frombits
        while bits >= tobits:
            bits -= tobits
            out.append((acc >> bits) & maxv)
    if bits >= frombits or (acc << (tobits - bits)) & maxv:
        return None
    return out


def is_btc_address(addr: str) -> bool:
    """Adresse Bitcoin mainnet valide, somme de contrôle comprise : bech32 (bc1q…, BIP173),
    bech32m (bc1p…, BIP350), base58check (1…, 3…)."""
    a = (addr or "").strip()
    if a[:3].lower() == "bc1":
        if a != a.lower() and a != a.upper():
            return False
        a = a.lower()
        sep = a.rfind("1")
        if sep != 2 or len(a) > 90 or len(a) < sep + 7:
            return False
        data = [_BECH32.find(c) for c in a[sep + 1:]]
        if -1 in data:
            return False
        hrp = a[:sep]
        const = _bech32_polymod([ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp] + data)
        version = data[0]
        if version > 16 or const != (1 if version == 0 else 0x2BC830A3):
            return False
        prog = _convertbits(data[1:-6], 5, 8)
        if prog is None or not 2 <= len(prog) <= 40:
            return False
        return version != 0 or len(prog) in (20, 32)
    if a[:1] in ("1", "3") and 26 <= len(a) <= 35:
        n = 0
        for c in a:
            i = _B58.find(c)
            if i < 0:
                return False
            n = n * 58 + i
        if n.bit_length() > 200:
            return False
        raw = n.to_bytes(25, "big")
        leading_ones = len(a) - len(a.lstrip("1"))
        leading_zeros = len(raw) - len(raw.lstrip(b"\0"))
        if leading_ones != leading_zeros:
            return False
        if hashlib.sha256(hashlib.sha256(raw[:-4]).digest()).digest()[:4] != raw[-4:]:
            return False
        return (raw[0] == 0 and a[0] == "1") or (raw[0] == 5 and a[0] == "3")
    return False


def validate_pool(data: Any, existing: dict | None = None) -> tuple[dict | None, str | None, list[str]]:
    """Fiche de pool (SPEC § 5). Retourne (pool, erreur, avertissements)."""
    warnings: list[str] = []
    if not isinstance(data, dict):
        return None, "Corps JSON invalide.", warnings
    name = str(data.get("name") or "").strip()
    if not 1 <= len(name) <= 60:
        return None, "Nom du pool requis (60 caractères max).", warnings
    coin = str(data.get("coin") or "").strip().upper()
    if not RE_COIN.match(coin):
        return None, "Asset requis : son symbole, ex. BTC, BCH, DGB.", warnings
    mode = str(data.get("mode") or "")
    if mode not in POOL_MODES:
        return None, "Type requis : Solo ou Partagé.", warnings
    host, port_in_host, err = clean_stratum_host(data.get("host"))
    if err:
        return None, err, warnings
    try:
        port = int(data.get("port") or port_in_host or 0)
    except (TypeError, ValueError):
        port = 0
    if not 1 <= port <= 65535:
        return None, "Port du pool requis (1 à 65535), ex. 3333.", warnings
    account = str(data.get("account") or "").strip()
    if not account or len(account) > 200 or re.search(r"\s", account):
        return None, ("Adresse de paiement requise, sans espace." if mode == "solo"
                      else "Compte requis (identifiant sur le pool ou adresse), sans espace."), warnings
    add_worker = data.get("add_worker", True) is not False
    if add_worker and "." in account:
        return None, ("Le worker du mineur est ajouté automatiquement : saisissez le compte sans « .worker », "
                      "ou décochez « Ajouter le worker du mineur »."), warnings
    if mode == "solo":
        address = account.split(".")[0]
        if coin == "BTC" and not is_btc_address(address):
            return None, ("Adresse Bitcoin invalide (somme de contrôle incorrecte). En solo, le compte doit être "
                          "votre adresse de paiement : en cas d'erreur, un bloc trouvé serait perdu."), warnings
        if coin != "BTC" and (len(address) < 20 or not address.isalnum()):
            warnings.append(f"En solo, le compte est normalement votre adresse {coin} : vérifiez-la, "
                            "le cockpit ne sait contrôler que les adresses Bitcoin.")
    password = str(data.get("password") if data.get("password") not in (None, "") else "x")
    if len(password) > 64 or re.search(r"\s", password):
        return None, "Mot de passe stratum invalide (64 caractères max, sans espace).", warnings
    price_id = str(data.get("price_id") or "").strip().lower()
    if price_id and not RE_PRICE_ID.match(price_id):
        return None, "Identifiant de cours invalide : celui de CoinPaprika, ex. btc-bitcoin.", warnings
    reward_raw = str(data.get("block_reward") or "").strip().replace(",", ".").replace(" ", "")
    reward = None
    if reward_raw:
        try:
            r = Decimal(reward_raw)
        except InvalidOperation:
            return None, "Récompense de bloc invalide : un nombre de coins, ex. 3,125.", warnings
        if not r.is_finite() or r <= 0 or r > MAX_BLOCK_REWARD or r.as_tuple().exponent < -8:
            return None, "Récompense de bloc invalide : nombre positif, 8 décimales au plus.", warnings
        reward = format(r.normalize(), "f")
    stats = str(data.get("stats") or "none")
    if stats not in STATS_FORMATS:
        return None, "Format de stats inconnu.", warnings
    stats_url = str(data.get("stats_url") or "").strip()
    if stats == "none":
        stats_url = ""
    elif not re.match(r"^https?://[^\s/]+\S*$", stats_url) or len(stats_url) > 300:
        return None, "URL de stats requise : une adresse http(s)://… (300 caractères max).", warnings
    elif stats == "ckpool" and "{address}" not in stats_url and account.split(".")[0] not in stats_url:
        warnings.append("CKPool : l'URL contient normalement votre adresse, ou {address} à sa place "
                        "(ex. https://eusolo.ckpool.org/users/{address}).")
    pid = existing["id"] if existing else str(data.get("id") or "")
    if not RE_ID.match(pid):
        pid = secrets.token_hex(4)
    return {"id": pid, "name": name, "coin": coin, "mode": mode, "host": host, "port": port,
            "account": account, "password": password, "add_worker": add_worker,
            "price_id": price_id or None, "block_reward": reward, "stats": stats, "stats_url": stats_url or None}, \
        None, warnings


def stratum_user(pool: dict, worker: str) -> str:
    """Utilisateur stratum envoyé au mineur : compte.worker, ou le compte seul (axeos D-009)."""
    return f"{pool['account']}.{worker}" if pool.get("add_worker", True) else pool["account"]


def detect_pool(pools: list[dict], url: str, port: int | None, user: str, worker: str) -> str | None:
    """Fiche correspondant à une config stratum lue sur le mineur : hôte et port, puis
    utilisateur exact, puis même compte avec un autre worker."""
    host, port_in_url, _ = clean_stratum_host(url)
    if not host:
        return None
    port = port or port_in_url
    same = [p for p in pools if p["host"] == host and p["port"] == port]
    for p in same:
        if user == stratum_user(p, worker):
            return p["id"]
    for p in same:
        if user == p["account"] or user.startswith(p["account"] + "."):
            return p["id"]
    return None


# ======================== MINEURS (API AxeOS) ========================
class MinerError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Un mineur ne redirige pas : refuser évite d'être renvoyé vers un autre hôte."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


# Pas de proxy système pour le réseau local, pas de redirection.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def fetch_info(host: str, timeout: float = MINER_TIMEOUT) -> dict:
    """GET http://<hôte>/api/system/info : seule lecture faite sur un mineur."""
    req = urllib.request.Request(  # noqa: S310 — schéma http fixé, hôte validé par clean_miner_host
        f"http://{host}/api/system/info",
        headers={"Accept": "application/json", "User-Agent": f"axeos-cockpit/{__version__}"},
    )
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            if resp.status != 200:
                raise MinerError(f"réponse HTTP {resp.status}")
            body = resp.read(MAX_MINER_RESPONSE + 1)
    except MinerError:
        raise
    except urllib.error.HTTPError as e:
        raise MinerError(f"réponse HTTP {e.code} (est-ce bien un mineur AxeOS ?)") from e
    except TimeoutError as e:
        raise MinerError("ne répond pas (délai dépassé)") from e
    except urllib.error.URLError as e:
        reason = e.reason
        if isinstance(reason, TimeoutError):
            raise MinerError("ne répond pas (délai dépassé)") from e
        if isinstance(reason, ConnectionRefusedError):
            raise MinerError("connexion refusée") from e
        if isinstance(reason, socket.gaierror):
            raise MinerError("nom d'hôte inconnu") from e
        raise MinerError(f"injoignable ({reason})") from e
    except OSError as e:
        raise MinerError(f"injoignable ({e})") from e
    if len(body) > MAX_MINER_RESPONSE:
        raise MinerError("réponse trop grande (est-ce bien un mineur AxeOS ?)")
    try:
        info = json.loads(body)
    except ValueError as e:
        raise MinerError("réponse illisible (est-ce bien un mineur AxeOS ?)") from e
    if not isinstance(info, dict) or "stratumURL" not in info:
        raise MinerError("réponse sans configuration stratum (est-ce bien un mineur AxeOS ?)")
    return info


def fetch_price_eur(price_id: str, timeout: float = 10.0) -> Decimal:
    """Cours en euros (CoinPaprika), lu en Decimal. Appelé seulement si l'utilisateur l'a activé."""
    url = PRICE_API.format(id=urllib.parse.quote(price_id))
    req = urllib.request.Request(url, headers={"Accept": "application/json",  # noqa: S310 — URL https fixe
                                                "User-Agent": f"axeos-cockpit/{__version__}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 — URL https fixe
        data = json.loads(r.read(MAX_MINER_RESPONSE), parse_float=Decimal)
    price = data["quotes"]["EUR"]["price"]
    return price if isinstance(price, Decimal) else Decimal(str(price))


WRITE_ROUTES = {("PATCH", "/api/system"), ("POST", "/api/system/restart")}


def send_to_miner(host: str, method: str, path: str, body: dict | None = None,
                  timeout: float = MINER_TIMEOUT) -> int:
    """Seules écritures faites sur un mineur : changer la config stratum, redémarrer (SPEC § 7)."""
    if (method, path) not in WRITE_ROUTES:
        raise MinerError(f"écriture non autorisée : {method} {path}")
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(  # noqa: S310 — schéma http fixé, hôte validé par clean_miner_host
        f"http://{host}{path}", data=data, method=method,
        headers={"Content-Type": "application/json", "User-Agent": f"axeos-cockpit/{__version__}"},
    )
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            resp.read(MAX_MINER_RESPONSE)
            return resp.status
    except urllib.error.HTTPError as e:
        raise MinerError(f"le mineur a refusé ({method} {path} : HTTP {e.code})") from e
    except TimeoutError as e:
        raise MinerError("ne répond pas (délai dépassé)") from e
    except (urllib.error.URLError, OSError) as e:
        raise MinerError(f"injoignable ({getattr(e, 'reason', e)})") from e


def parse_diff(raw: Any) -> float | None:
    """'12.00M', '1.47G', 4840 -> nombre (difficulté d'une share)."""
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    s = str(raw or "").strip().upper().replace(",", ".")
    if not s:
        return None
    mult = {"K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12, "P": 1e15, "E": 1e18}
    try:
        return float(s[:-1]) * mult[s[-1]] if s[-1] in mult else float(s)
    except ValueError:
        return None


def _num(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) != float("inf") else None


def _int(v: Any) -> int | None:
    x = _num(v)
    return int(x) if x is not None else None


def _str(v: Any, limit: int = 200) -> str:
    return str(v)[:limit] if v not in (None, "") else ""


def normalize_info(info: dict) -> dict:
    """Ne garde que ce dont le cockpit a besoin. Le SSID, la MAC et les IP du mineur
    ne sont pas renvoyés à la page (axeos D-015). Les mots de passe stratum ne sont
    pas exposés par AxeOS (axeos D-014)."""
    has_fallback = "fallbackStratumURL" in info
    using = info.get("isUsingFallbackStratum")
    return {
        "hostname": _str(info.get("hostname"), 64),
        "model": _str(info.get("minerModel") or info.get("deviceModel"), 64),
        "asic_model": _str(info.get("ASICModel"), 32),
        "asic_count": _int(info.get("asicCount")),
        "board": _str(info.get("boardVersion"), 32),
        "version": _str(info.get("version"), 32),
        "hashrate_ghs": _num(info.get("hashRate")),          # AxeOS : GH/s
        "shares_accepted": _int(info.get("sharesAccepted")),
        "shares_rejected": _int(info.get("sharesRejected")),
        "uptime_s": _int(info.get("uptimeSeconds")),
        "power_w": _num(info.get("power")),
        "temp_c": _num(info.get("temp")),
        "vr_temp_c": _num(info.get("vrTemp")),
        "temp2_c": _num(info.get("temp2")) if _num(info.get("temp2")) else None,
        "avg_hashrate_ghs": _num(info.get("avgHashRate")),
        "freq_mhz": _num(info.get("frequency")),
        "core_mv": _num(info.get("coreVoltageActual") or info.get("coreVoltage")),
        "vin_v": (lambda v: v / 1000 if v and v > 100 else v)(_num(info.get("voltage"))),
        "iin_a": (lambda v: v / 1000 if v and v > 100 else v)(_num(info.get("current"))),
        "max_power_w": _num(info.get("maxPower")),
        "fan_pct": _num(info.get("fanspeed")),
        "fan_rpm": _int(info.get("fanrpm")),
        "best_session_diff": parse_diff(info.get("bestSessionDiff")),
        "best_diff": parse_diff(info.get("bestDiff")),
        "primary": {
            "url": _str(info.get("stratumURL"), 253),
            "port": _int(info.get("stratumPort")),
            "user": _str(info.get("stratumUser")),
        },
        "fallback": {
            "url": _str(info.get("fallbackStratumURL"), 253),
            "port": _int(info.get("fallbackStratumPort")),
            "user": _str(info.get("fallbackStratumUser")),
        } if has_fallback else None,
        "using_fallback": bool(_int(using)) if using is not None else None,
    }


# ======================== STATS DE POOL (sites des pools, SPEC § 16) ========================
# Appelées par le serveur, seulement pour un pool dont la fiche a une URL de stats (axeos D-029, D-030),
# 60 s de cache. Chaque format est ramené à un même résumé ; « raw » affiche les nombres du JSON.
STATS_FORMATS = ("none", "ckpool", "public-pool", "miningcore", "offchain", "raw")
STATS_LABELS = {"ckpool": "CKPool", "public-pool": "Public-Pool", "miningcore": "Miningcore", "offchain": "Offchain",
                "raw": "Autre (brut)"}
STATS_TTL = 60.0
STATS_TIMEOUT = 10.0
RE_HR_TEXT = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([kKMGTPE]?)")
HR_UNITS = {"": 1, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12, "P": 1e15, "E": 1e18}


def fetch_json_url(url: str, timeout: float = STATS_TIMEOUT) -> Any:
    req = urllib.request.Request(url, headers={"Accept": "application/json",  # noqa: S310 — http(s) vérifié
                                                "User-Agent": f"axeos-cockpit/{__version__}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 — http(s) vérifié à la saisie
        return json.loads(r.read(MAX_MINER_RESPONSE).decode("utf-8", "replace"))


def hr_to_ghs(v: Any) -> float | None:
    """« 3.05T », « 812G », 3.05e12 (H/s) → GH/s."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v) / 1e9
    m = RE_HR_TEXT.match(str(v or ""))
    if not m:
        return None
    return float(m.group(1)) * HR_UNITS[m.group(2)] / 1e9


def _ts(v: Any) -> float | None:
    """Horodatage en secondes (epoch, ms ou ISO 8601)."""
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
        return float(v) / 1000 if v > 1e11 else float(v)
    if isinstance(v, str) and v:
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def _flatten(obj: Any, prefix: str = "", out: list | None = None, depth: int = 0) -> list:
    out = [] if out is None else out
    if depth > 3 or len(out) >= 24:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            _flatten(v, f"{prefix}.{k}" if prefix else str(k), out, depth + 1)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out.append({"label": prefix[:60], "value": obj})
    return out


def parse_pool_stats(fmt: str, main: Any, extra: Any = None) -> dict:
    """JSON d'un pool → résumé commun : hashrate 1 h / 24 h (GH/s), meilleure share, record, dernière share,
    workers, difficulté réseau, et lignes « extra » (étiquette, valeur) propres au format."""
    out: dict[str, Any] = {"hashrate_1h": None, "hashrate_24h": None, "best_share": None, "best_ever": None,
                           "last_share": None, "workers": None, "net_diff": None, "extra": []}
    if not isinstance(main, dict):
        raise ValueError("JSON inattendu (objet attendu)")
    if fmt == "ckpool":
        out.update(hashrate_1h=hr_to_ghs(main.get("hashrate1hr")), hashrate_24h=hr_to_ghs(main.get("hashrate1d")),
                   best_share=_num(main.get("bestshare")), best_ever=_num(main.get("bestever")),
                   last_share=_ts(main.get("lastshare")), workers=_int(main.get("workers")))
        out["extra"] = [{"label": "Hashrate 5 min", "value": main.get("hashrate5m")},
                        {"label": "Hashrate 7 j", "value": main.get("hashrate7d")},
                        {"label": "Shares", "value": main.get("shares")}]
    elif fmt == "public-pool":
        workers = main.get("workers") if isinstance(main.get("workers"), list) else []
        hrs = [hr_to_ghs(w.get("hashRate")) for w in workers if isinstance(w, dict)]
        seen = [_ts(w.get("lastSeen")) for w in workers if isinstance(w, dict)]
        out.update(hashrate_1h=sum(h for h in hrs if h) or None, best_ever=_num(main.get("bestDifficulty")),
                   workers=_int(main.get("workersCount")) or len(workers),
                   last_share=max((s for s in seen if s), default=None))
        out["extra"] = [{"label": f"Worker {str(w.get('name') or '?')[:24]}",
                         "value": f"{(hr_to_ghs(w.get('hashRate')) or 0) / 1000:.2f} TH/s"}
                        for w in workers[:6] if isinstance(w, dict)]
    elif fmt == "miningcore":
        pool = main.get("pool") if isinstance(main.get("pool"), dict) else main
        net = (pool.get("networkStats") or {}) if isinstance(pool, dict) else {}
        out["net_diff"] = _num(net.get("networkDifficulty"))
        if isinstance(extra, dict):
            perf = extra.get("performance") or {}
            ws = perf.get("workers") or {}
            hr = sum((_num((w or {}).get("hashrate")) or 0) for w in ws.values()) if isinstance(ws, dict) else 0
            out.update(hashrate_1h=hr / 1e9 if hr else None, workers=len(ws) if isinstance(ws, dict) else None,
                       last_share=_ts(extra.get("lastShare") or perf.get("created")))
            out["extra"] = [{"label": "Shares en attente", "value": extra.get("pendingShares")},
                            {"label": "Solde en attente", "value": extra.get("pendingBalance")},
                            {"label": "Payé aujourd'hui", "value": extra.get("todayPaid")},
                            {"label": "Total payé", "value": extra.get("totalPaid")}]
    elif fmt == "offchain":
        a, d = main, extra if isinstance(extra, dict) else {}
        chances, reward = d.get("chances") or {}, d.get("reward") or {}
        connected = a.get("connected") or {}
        share = a.get("shareExact")
        if share is None and a.get("sharePercent") is not None:
            share = (_num(a.get("sharePercent")) or 0) / 100
        projected = _num(a.get("projectedValue"))
        p_left = _num(chances.get("pRemainingWindow"))
        out.update(hashrate_1h=hr_to_ghs(connected.get("hashRate")), best_ever=_num(a.get("bestDifficulty")),
                   net_diff=_num((d.get("network") or {}).get("difficulty")))
        out["offchain"] = {
            "known": bool(a.get("known")), "share": share, "projected_sats": projected,
            "expected_sats": projected * p_left if projected is not None and p_left is not None else None,
            "excluded": a.get("excludedReason"),
            "coinbase_sats": _num(a.get("coinbaseValue") or reward.get("coinbaseValue")),
            "min_sats": _num(a.get("minOutputSats")) or 2100, "rank": a.get("rank"),
            "participants": a.get("participants"),
            "shares_counted": a.get("sharesCounted"), "pool_hashrate_ghs": hr_to_ghs(a.get("poolHashRate")),
            "phase": a.get("phase"), "live_start": _ts(a.get("liveStart")), "live_end": _ts(a.get("liveEnd")),
            "p_block_left": p_left, "p_block_24h": _num(chances.get("pFull24h")), "source_time": _ts(a.get("time")),
        }
    elif fmt == "raw":
        out["extra"] = _flatten(main)
    out["extra"] = [e for e in out["extra"] if e.get("value") not in (None, "")][:24]
    return out


def stats_address(pool: dict) -> str:
    return urllib.parse.quote(pool["account"].split(".")[0], safe="")


# ======================== FLUX EN DIRECT (WebSocket AxeOS) ========================
# Le cockpit lit le flux de logs de chaque mineur (ws://mineur/api/ws, comme l'interface AxeOS),
# en extrait les résolutions ASIC, les shares envoyées, les réponses de la pool, le job et la
# difficulté réseau (SPEC § 19, D-036). Client WebSocket minimal, bibliothèque standard.
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
WS_MAX_FRAME = 1024 * 1024
WS_RETRY = (5.0, 60.0)          # s, reconnexion : premier délai, délai maximal
LIVE_MAX_EVENTS = 20000         # événements gardés en mémoire, tous mineurs
LIVE_SNAPSHOT_S = 300           # s, ce que reçoit une page qui s'ouvre
LIVE_MAX_REPLY = 4000           # événements par réponse
RE_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
RE_ASIC = re.compile(r"asic_result:.*?(?:ASIC\s*nr|AsicNr|asic_nr)\s*:?\s*(\d+).*?Nonce\s+([0-9A-Fa-f]{1,16})"
                     r".*?diff\s+([0-9]+(?:\.[0-9]+)?)\s+of\s+([0-9]+(?:\.[0-9]+)?)", re.I)
RE_STRATUM = re.compile(r"stratum_api:\s*(tx|rx):\s*(\{.*\})\s*$")
RE_POWER = re.compile(r"vout:\s*([0-9.]+)\s*,\s*iout:\s*([0-9.]+)", re.I)


def nbits_to_diff(nbits: Any) -> float | None:
    """Difficulté réseau à partir du champ nbits d'un mining.notify (hex, 8 caractères)."""
    try:
        v = int(str(nbits), 16)
    except (TypeError, ValueError):
        return None
    exp, mant = v >> 24, v & 0xFFFFFF
    if mant == 0 or exp < 3:
        return None
    target = mant << (8 * (exp - 3))
    return (0xFFFF << 208) / target if target else None


def parse_log_line(line: str) -> dict:
    """Une ligne de log AxeOS → événement. kind : res, submit, result, notify, vardiff, power ou None.
    cat (filtre de la console) : shares, stratum, power ou other."""
    text = RE_ANSI.sub("", line).strip()
    out: dict[str, Any] = {"text": text[:2000], "kind": None, "cat": "other"}
    m = RE_ASIC.search(text)
    if m:
        out.update(kind="res", cat="shares", asic=int(m.group(1)), nonce=m.group(2).upper(),
                   diff=float(m.group(3)), vardiff=float(m.group(4)))
        return out
    m = RE_STRATUM.search(text)
    if m:
        out["cat"] = "stratum"
        try:
            msg = json.loads(m.group(2))
        except ValueError:
            return out
        if not isinstance(msg, dict):
            return out
        method, params = msg.get("method"), msg.get("params")
        if m.group(1) == "tx" and method == "mining.submit" and isinstance(params, list) and len(params) >= 5:
            out.update(kind="submit", cat="shares", id=msg.get("id"), nonce=str(params[4]).upper())
        elif m.group(1) == "rx" and method == "mining.notify" and isinstance(params, list) and len(params) >= 7:
            out.update(kind="notify", job=str(params[0])[:32], net_diff=nbits_to_diff(params[6]),
                       merkle=len(params[4]) if isinstance(params[4], list) else None,
                       clean=bool(params[8]) if len(params) > 8 else None)
        elif m.group(1) == "rx" and method == "mining.set_difficulty" and isinstance(params, list) and params:
            out.update(kind="vardiff", value=_num(params[0]))
        elif m.group(1) == "rx" and method is None and "result" in msg and msg.get("id") is not None:
            err = msg.get("error")
            reason = None
            if err:
                reason = str(err[1] if isinstance(err, list) and len(err) > 1 else
                             err.get("message") if isinstance(err, dict) else err)[:80]
            out.update(kind="result", cat="shares", id=msg.get("id"), accepted=msg.get("result") is True and not err,
                       reason=reason)
        return out
    m = RE_POWER.search(text)
    if m or "power" in text[:40].lower() or "temp" in text[:60].lower():
        out["cat"] = "power"
        if m:
            out.update(kind="power", vout=float(m.group(1)), iout=float(m.group(2)))
    return out


class WsError(Exception):
    pass


def ws_open(host: str, timeout: float = MINER_TIMEOUT) -> tuple[socket.socket, bytes]:
    """Poignée de main WebSocket vers ws://host/api/ws. Retourne la socket et les octets déjà lus."""
    name, _, port = host.rpartition(":") if host.count(":") == 1 else (host, "", "")
    name = name or host
    sock = socket.create_connection((name, int(port or 80)), timeout=timeout)
    try:
        key = base64.b64encode(os.urandom(16)).decode()
        sock.sendall((f"GET /api/ws HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk or len(buf) > 16384:
                raise WsError("Réponse WebSocket invalide.")
            buf += chunk
        head, _, rest = buf.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        if " 101 " not in lines[0] + " ":
            raise WsError(f"Flux de logs refusé ({lines[0][:60]}).")
        digest = hashlib.sha1((key + WS_GUID).encode()).digest()  # noqa: S324 — imposé par RFC 6455
        expected = base64.b64encode(digest).decode()
        accept = next((ln.split(":", 1)[1].strip() for ln in lines[1:]
                       if ln.lower().startswith("sec-websocket-accept:")), "")
        if accept != expected:
            raise WsError("Clé WebSocket incorrecte.")
        return sock, rest
    except BaseException:
        sock.close()
        raise


def ws_frame(opcode: int, payload: bytes = b"") -> bytes:
    """Trame client (masquée, RFC 6455 § 5.3)."""
    mask = os.urandom(4)
    n = len(payload)
    head = bytes([0x80 | opcode])
    head += bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + n.to_bytes(2, "big")
    return head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload))


class WsReader:
    def __init__(self, sock: socket.socket, initial: bytes = b""):
        self.sock, self.buf = sock, initial

    def _need(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise WsError("Flux de logs fermé par le mineur.")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def message(self) -> str | None:
        """Prochain message texte (None pour une trame de contrôle traitée)."""
        parts: list[bytes] = []
        while True:
            b0, b1 = self._need(2)
            fin, opcode, masked, n = b0 & 0x80, b0 & 0x0F, b1 & 0x80, b1 & 0x7F
            if n == 126:
                n = int.from_bytes(self._need(2), "big")
            elif n == 127:
                n = int.from_bytes(self._need(8), "big")
            if n > WS_MAX_FRAME:
                raise WsError("Trame WebSocket trop grande.")
            mask = self._need(4) if masked else None
            data = self._need(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 8:
                raise WsError("Flux de logs fermé par le mineur.")
            if opcode == 9:
                self.sock.sendall(ws_frame(0xA, data[:125]))
                return None
            if opcode == 0xA:
                return None
            parts.append(data)
            if sum(len(p) for p in parts) > WS_MAX_FRAME:
                raise WsError("Message WebSocket trop grand.")
            if fin:
                return b"".join(parts).decode("utf-8", "replace")


class LiveHub:
    """Événements en direct de tous les mineurs, numérotés (seq) pour que la page ne lise que la suite."""

    def __init__(self):
        self.lock = threading.Lock()
        self.seq = 0
        self.events: deque = deque(maxlen=LIVE_MAX_EVENTS)
        self.state: dict[str, dict] = {}

    def miner(self, mid: str) -> dict:
        st = self.state.get(mid)
        if st is None:
            st = self.state[mid] = {"connected": False, "error": None, "job": None, "net_diff": None,
                                    "merkle": None, "vardiff": None, "vout": None, "iout": None,
                                    "pending": {}, "recent": deque(maxlen=64), "latency": deque(maxlen=20),
                                    "last_share": None, "since": None}
        return st

    def push(self, mid: str, ev: dict, now: float) -> dict:
        with self.lock:
            self.seq += 1
            ev = {**ev, "seq": self.seq, "t": now, "miner": mid}
            self.events.append(ev)
        return ev

    def handle(self, mid: str, line: str, now: float) -> dict | None:
        """Traite une ligne. Retourne la share jugée par la pool (à enregistrer), sinon None."""
        ev = parse_log_line(line)
        if not ev["text"]:
            return None
        with self.lock:
            st = self.miner(mid)
        kind = ev.pop("kind")
        self.push(mid, {"type": "log", "text": ev["text"], "cat": ev["cat"]}, now)
        if kind == "res":
            with self.lock:
                st["recent"].append((ev["nonce"], ev["diff"]))
                if ev["vardiff"]:
                    st["vardiff"] = ev["vardiff"]
            self.push(mid, {"type": "res", "asic": ev["asic"], "nonce": ev["nonce"], "diff": ev["diff"],
                            "vardiff": ev["vardiff"]}, now)
        elif kind == "submit":
            with self.lock:
                diff = next((d for n, d in reversed(st["recent"]) if n == ev["nonce"]), None)
                st["pending"][ev["id"]] = (now, ev["nonce"], diff)
                if len(st["pending"]) > 200:
                    st["pending"].pop(next(iter(st["pending"])))
            self.push(mid, {"type": "submit", "id": ev["id"], "nonce": ev["nonce"], "diff": diff}, now)
        elif kind == "result":
            with self.lock:
                sent = st["pending"].pop(ev["id"], None)
            if sent is None:
                return None
            latency = round((now - sent[0]) * 1000)
            with self.lock:
                st["latency"].append(latency)
                st["last_share"] = now
                net = st["net_diff"]
                job = st["job"]
            out = {"type": "result", "id": ev["id"], "nonce": sent[1], "diff": sent[2], "accepted": ev["accepted"],
                   "reason": ev["reason"], "latency_ms": latency,
                   "block": bool(sent[2] and net and sent[2] >= net)}
            self.push(mid, out, now)
            return {**out, "net_diff": net, "job": job}
        elif kind == "notify":
            with self.lock:
                st.update(job=ev["job"], merkle=ev["merkle"])
                if ev["net_diff"]:
                    st["net_diff"] = ev["net_diff"]
            self.push(mid, {"type": "notify", "job": ev["job"], "net_diff": ev["net_diff"],
                            "merkle": ev["merkle"]}, now)
        elif kind == "vardiff" and ev.get("value"):
            with self.lock:
                st["vardiff"] = ev["value"]
            self.push(mid, {"type": "vardiff", "value": ev["value"]}, now)
        elif kind == "power":
            with self.lock:
                st.update(vout=ev["vout"], iout=ev["iout"])
        return None

    def public_state(self, mid: str) -> dict:
        with self.lock:
            st = self.miner(mid)
            lat = list(st["latency"])
            return {k: st[k] for k in ("connected", "error", "job", "net_diff", "merkle", "vardiff", "vout", "iout",
                                       "last_share", "since")} | {
                "latency_ms": round(sum(lat) / len(lat)) if lat else None}

    def since(self, seq: int, miners: set[str], now: float, logs: bool) -> tuple[int, list[dict]]:
        with self.lock:
            last = self.seq
            if seq > last:           # le cockpit a redémarré : on repart du début
                seq = 0
            floor = now - LIVE_SNAPSHOT_S if seq == 0 else 0
            out = [e for e in self.events if e["seq"] > seq and e["miner"] in miners and e["t"] >= floor
                   and (logs or e["type"] != "log")]
        return last, out[-LIVE_MAX_REPLY:]

    def forget(self, mid: str) -> None:
        with self.lock:
            self.state.pop(mid, None)


# ======================== HISTORIQUE (SQLite) ========================
class History:
    """Historique des mineurs (SPEC § 13, axeos D-026) : un échantillon par mineur et par minute,
    agrégé à l'heure au-delà de 30 jours, effacé au-delà d'un an. sqlite3 : bibliothèque standard."""

    SCHEMA = """
    CREATE TABLE IF NOT EXISTS samples (
        miner_id TEXT NOT NULL, ts INTEGER NOT NULL,
        hashrate REAL, temp REAL, vr_temp REAL, power REAL,
        acc INTEGER, rej INTEGER, acc_delta INTEGER, rej_delta INTEGER,
        best_session REAL, pool_id TEXT, using_fallback INTEGER,
        PRIMARY KEY (miner_id, ts)
    ) WITHOUT ROWID;
    CREATE TABLE IF NOT EXISTS hourly (
        miner_id TEXT NOT NULL, ts INTEGER NOT NULL,
        hashrate REAL, hashrate_min REAL, hashrate_max REAL, temp REAL, temp_max REAL,
        vr_temp REAL, vr_temp_max REAL, power REAL, acc_delta INTEGER, rej_delta INTEGER,
        best_session REAL, pool_id TEXT, n INTEGER,
        PRIMARY KEY (miner_id, ts)
    ) WITHOUT ROWID;
    CREATE INDEX IF NOT EXISTS samples_pool ON samples (pool_id, ts);
    CREATE INDEX IF NOT EXISTS hourly_pool ON hourly (pool_id, ts);
    """

    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.Lock()
        self.db = sqlite3.connect(str(path), check_same_thread=False, timeout=15, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript(self.SCHEMA)
        self.db.executescript(self.SCHEMA_LIVE)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        self.last: dict[str, tuple[int, int | None, int | None]] = {}   # mineur -> (minute, acc, rej)

    def close(self) -> None:
        with self.lock:
            self.db.close()

    def record(self, miner_id: str, info: dict, pool_id: str | None, now: float) -> bool:
        """Écrit au plus un échantillon par minute. Retourne True si un échantillon est écrit."""
        minute = int(now // 60 * 60)
        prev = self.last.get(miner_id)
        if prev and prev[0] == minute:
            return False
        acc, rej = info.get("shares_accepted"), info.get("shares_rejected")

        def delta(cur, before):
            if cur is None:
                return None
            if before is None:
                return 0
            return cur - before if cur >= before else cur     # compteur remis à zéro (redémarrage)
        acc_d = delta(acc, prev[1] if prev else None)
        rej_d = delta(rej, prev[2] if prev else None)
        with self.lock:
            self.db.execute(
                "INSERT OR REPLACE INTO samples VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (miner_id, minute, info.get("hashrate_ghs"), info.get("temp_c"), info.get("vr_temp_c"),
                 info.get("power_w"), acc, rej, acc_d, rej_d, info.get("best_session_diff"), pool_id,
                 None if info.get("using_fallback") is None else int(bool(info.get("using_fallback")))))
        self.last[miner_id] = (minute, acc, rej)
        return True

    def maintenance(self, now: float) -> None:
        """Agrège à l'heure ce qui dépasse 30 jours, efface ce qui dépasse un an."""
        cutoff = int(now - DETAIL_DAYS * 86400) // 3600 * 3600
        with self.lock:
            self.db.execute("BEGIN")
            try:
                self.db.execute("""
                    INSERT OR REPLACE INTO hourly
                    SELECT miner_id, ts / 3600 * 3600, AVG(hashrate), MIN(hashrate), MAX(hashrate),
                           AVG(temp), MAX(temp), AVG(vr_temp), MAX(vr_temp), AVG(power),
                           SUM(acc_delta), SUM(rej_delta), MAX(best_session),
                           (SELECT s2.pool_id FROM samples s2 WHERE s2.miner_id = s.miner_id
                              AND s2.ts / 3600 = s.ts / 3600 ORDER BY s2.ts DESC LIMIT 1),
                           COUNT(*)
                    FROM samples s WHERE ts < ? GROUP BY miner_id, ts / 3600""", (cutoff,))
                self.db.execute("DELETE FROM samples WHERE ts < ?", (cutoff,))
                self.db.execute("DELETE FROM hourly WHERE ts < ?", (int(now - HOURLY_DAYS * 86400),))
                self.db.execute("DELETE FROM shares WHERE ts < ?", (now - DETAIL_DAYS * 86400,))
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise

    def delete_miner(self, miner_id: str) -> None:
        with self.lock:
            for table in ("samples", "hourly", "shares", "records", "blocks"):
                self.db.execute(f"DELETE FROM {table} WHERE miner_id = ?", (miner_id,))  # noqa: S608 — noms fixes
        self.last.pop(miner_id, None)

    # ---------- shares, records et blocs (flux en direct, SPEC § 19) ----------
    SCHEMA_LIVE = """
    CREATE TABLE IF NOT EXISTS shares (
        ts REAL NOT NULL, miner_id TEXT NOT NULL, pool_id TEXT, diff REAL, accepted INTEGER NOT NULL, reason TEXT
    );
    CREATE INDEX IF NOT EXISTS shares_ts ON shares (ts);
    CREATE TABLE IF NOT EXISTS records (
        miner_id TEXT NOT NULL, pool_id TEXT NOT NULL, best REAL NOT NULL, ts REAL NOT NULL,
        PRIMARY KEY (miner_id, pool_id)
    ) WITHOUT ROWID;
    CREATE TABLE IF NOT EXISTS blocks (
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, miner_id TEXT NOT NULL, pool_id TEXT,
        pool_name TEXT, coin TEXT, diff REAL, net_diff REAL, accepted INTEGER, reason TEXT, job TEXT
    );
    """

    def record_share(self, now: float, miner_id: str, pool: dict | None, share: dict) -> None:
        pid = pool["id"] if pool else None
        with self.lock:
            self.db.execute("INSERT INTO shares VALUES (?,?,?,?,?,?)",
                            (now, miner_id, pid, share.get("diff"), int(bool(share.get("accepted"))),
                             share.get("reason")))
            if share.get("accepted") and share.get("diff"):
                self.db.execute(
                    "INSERT INTO records VALUES (?,?,?,?) ON CONFLICT (miner_id, pool_id) DO UPDATE SET "
                    "best = excluded.best, ts = excluded.ts WHERE excluded.best > records.best",
                    (miner_id, pid or "inconnu", share["diff"], now))
            if share.get("block"):
                self.db.execute(
                    "INSERT INTO blocks (ts, miner_id, pool_id, pool_name, coin, diff, net_diff, accepted, reason, "
                    "job) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (now, miner_id, pid, pool["name"] if pool else None, pool["coin"] if pool else None,
                     share.get("diff"), share.get("net_diff"), int(bool(share.get("accepted"))), share.get("reason"),
                     share.get("job")))

    @staticmethod
    def _scope_sql(miner_ids: list[str], pool_ids: list[str] | None, with_unknown: bool = False) -> tuple[str, list]:
        """Filtre « mineurs de la portée » et, pour un pool ou un asset, « pools de la portée »."""
        if not miner_ids:
            return "0", []
        where = f"miner_id IN ({','.join('?' * len(miner_ids))})"
        args: list = list(miner_ids)
        if pool_ids is not None:
            parts = [f"pool_id IN ({','.join('?' * len(pool_ids))})"] if pool_ids else []
            if with_unknown:
                parts.append("pool_id IS NULL OR pool_id = 'inconnu'")
            where += f" AND ({' OR '.join(parts) or '0'})"
            args += pool_ids
        return where, args

    def pool_stats(self, now: float, miner_ids: list[str], pool_ids: list[str] | None,
                   with_unknown: bool = False) -> dict:
        where, args = self._scope_sql(miner_ids, pool_ids, with_unknown)
        day = now - 86400
        with self.lock:
            best24, acc, rej, last = self.db.execute(
                f"SELECT MAX(CASE WHEN accepted THEN diff END), SUM(accepted), SUM(1 - accepted), MAX(ts) "  # noqa: S608 — filtres en paramètres « ? »
                f"FROM shares WHERE ts >= ? AND {where}", (day, *args)).fetchone()
            hours = self.db.execute(
                f"SELECT CAST((ts - ?) / 3600 AS INTEGER), MAX(diff) FROM shares "  # noqa: S608 — filtres en paramètres « ? »
                f"WHERE ts >= ? AND accepted AND {where} GROUP BY 1", (day, day, *args)).fetchall()
            reasons = self.db.execute(
                f"SELECT COALESCE(reason, 'refusée'), COUNT(*) FROM shares WHERE ts >= ? AND NOT accepted AND {where} "  # noqa: S608 — filtres en paramètres « ? »
                f"GROUP BY 1 ORDER BY 2 DESC", (day, *args)).fetchall()
            best_ever = self.db.execute(f"SELECT MAX(best) FROM records WHERE {where}", args).fetchone()[0]  # noqa: S608 — filtres en paramètres « ? »
            last_ever = self.db.execute(f"SELECT MAX(ts) FROM shares WHERE {where}", args).fetchone()[0]  # noqa: S608 — filtres en paramètres « ? »
            hr = {}
            for span in (3600, 86400):
                hr[span] = self.db.execute(
                    f"SELECT SUM(h) FROM (SELECT AVG(hashrate) AS h FROM samples WHERE ts >= ? AND {where} "  # noqa: S608 — filtres en paramètres « ? »
                    f"GROUP BY miner_id)", (now - span, *args)).fetchone()[0]
        per_hour = [None] * 24
        for i, d in hours:
            if 0 <= i < 24:
                per_hour[i] = d
        return {"best_24h": best24, "accepted_24h": acc or 0, "rejected_24h": rej or 0,
                "last_share": last or last_ever, "best_ever": best_ever, "best_per_hour": per_hour,
                "rejects": [{"reason": r, "count": n} for r, n in reasons],
                "hashrate_1h": hr[3600], "hashrate_24h": hr[86400]}

    def blocks(self, miner_ids: list[str], pool_ids: list[str] | None, with_unknown: bool = False,
               start: float = 0) -> list[dict]:
        where, args = self._scope_sql(miner_ids, pool_ids, with_unknown)
        with self.lock:
            rows = self.db.execute(
                f"SELECT id, ts, miner_id, pool_id, pool_name, coin, diff, net_diff, accepted, reason, job FROM blocks "  # noqa: S608 — filtres en paramètres « ? »
                f"WHERE ts >= ? AND {where} ORDER BY ts DESC LIMIT 500", (start, *args)).fetchall()
        keys = ("id", "ts", "miner_id", "pool_id", "pool_name", "coin", "diff", "net_diff", "accepted", "reason", "job")
        return [dict(zip(keys, r, strict=True)) | {"accepted": bool(r[8])} for r in rows]

    def first_ts(self) -> float | None:
        with self.lock:
            a = self.db.execute("SELECT MIN(ts) FROM samples").fetchone()[0]
            b = self.db.execute("SELECT MIN(ts) FROM hourly").fetchone()[0]
        vals = [v for v in (a, b) if v is not None]
        return min(vals) if vals else None


    @staticmethod
    def _where(miner_id: str | None, pool_key: str | None, pool_ids: list[str] | None,
               with_unknown: bool) -> tuple[str, list]:
        """Filtre SQL : un mineur, un pool, un ensemble de pools (un asset) ou tout le parc."""
        if miner_id is not None:
            return "miner_id = ?", [miner_id]
        if pool_ids is not None:
            parts, args = [], []
            if pool_ids:
                parts.append(f"pool_id IN ({','.join('?' * len(pool_ids))})")
                args.extend(pool_ids)
            if with_unknown:
                parts.append("pool_id IS NULL")
            return (f"({' OR '.join(parts)})" if parts else "0"), args
        if pool_key == "*":
            return "1", []
        return ("pool_id IS NULL", []) if pool_key == "inconnu" else ("pool_id = ?", [pool_key])

    def series(self, period: str, now: float, miner_id: str | None = None,
               pool_key: str | None = None, pool_ids: list[str] | None = None,
               with_unknown: bool = False, miner_ids: list[str] | None = None) -> dict:
        """Courbe d'un mineur, ou cumul d'un pool (« inconnu » pour les mineurs sans fiche),
        d'un asset (ses pools) ou de tout le parc (« * »). Au plus MAX_POINTS intervalles.
        miner_ids : limite un cumul aux mineurs encore déclarés (un mineur retiré n'y compte plus)."""
        span = PERIODS[period]
        start = int(now - span)
        bucket = max(60, -(-span // MAX_POINTS) // 60 * 60)
        where, args = self._where(miner_id, pool_key, pool_ids, with_unknown)
        if miner_ids is not None:
            where = f"{where} AND miner_id IN ({','.join('?' * len(miner_ids))})" if miner_ids else "0"
            args = [*args, *miner_ids]
        points: dict[int, dict] = {}
        with self.lock:
            for table in ("samples", "hourly"):      # le détail minute d'abord : il prime
                rows = self.db.execute(f"""
                    SELECT b, SUM(hr), MAX(t), MAX(vt), SUM(pw), SUM(acc), SUM(rej), MAX(best), MAX(pool), COUNT(*)
                    FROM (SELECT ts / ? * ? AS b, miner_id, AVG(hashrate) AS hr, AVG(temp) AS t,
                                 AVG(vr_temp) AS vt, AVG(power) AS pw, SUM(acc_delta) AS acc,
                                 SUM(rej_delta) AS rej, MAX(best_session) AS best, MAX(pool_id) AS pool
                          FROM {table} WHERE {where} AND ts >= ? GROUP BY b, miner_id)
                    GROUP BY b ORDER BY b""",  # noqa: S608 — nom de table fixé, valeurs en paramètres
                    [bucket, bucket, *args, start]).fetchall()
                for b, hr, t, vt, pw, acc, rej, best, pool, n in rows:
                    if b in points:      # intervalle à cheval sur les deux tables : on garde le détail
                        continue
                    points[b] = {"t": b, "hashrate": hr, "temp": t, "vr_temp": vt, "power": pw,
                                 "efficiency": (pw / (hr / 1000)) if pw and hr else None,
                                 "acc": acc, "rej": rej, "best": best, "pool": pool, "miners": n}
        return {"period": period, "bucket": bucket, "start": start, "end": int(now),
                "points": [points[k] for k in sorted(points)]}

    def energy(self, start: float) -> list[tuple[str, str | None, float, int]]:
        """Énergie consommée depuis start (SPEC § 18) : (mineur, pool, Wh, minutes mesurées).
        Un échantillon minute vaut P × 1 min ; une ligne horaire vaut P moyen × n minutes."""
        out: dict[tuple[str, str | None], list] = {}
        with self.lock:
            rows = self.db.execute(
                "SELECT miner_id, pool_id, SUM(power), COUNT(power) FROM samples "
                "WHERE ts >= ? AND power IS NOT NULL GROUP BY miner_id, pool_id", (int(start),)).fetchall()
            rows += self.db.execute(
                "SELECT miner_id, pool_id, SUM(power * n), SUM(n) FROM hourly "
                "WHERE ts >= ? AND power IS NOT NULL GROUP BY miner_id, pool_id", (int(start),)).fetchall()
        for mid, pool, watt_minutes, minutes in rows:
            acc = out.setdefault((mid, pool), [0.0, 0])
            acc[0] += (watt_minutes or 0.0) / 60.0
            acc[1] += int(minutes or 0)
        return [(mid, pool, wh, n) for (mid, pool), (wh, n) in out.items()]


# ======================== ÉTAT DU COCKPIT ========================
class Cockpit:
    def __init__(self, config_path: Path, fetch=fetch_info, send=send_to_miner, history: bool = True,
                 ws_open=ws_open, fetch_price=None, fetch_json=None):
        self.config_path = config_path
        self.config = load_config(config_path)
        self.history = History(config_path.parent / DB_NAME) if history else None
        self.last_maintenance = 0.0
        self.status: dict[str, dict] = {}
        self.lock = threading.RLock()
        self.token = secrets.token_urlsafe(32)
        self.fetch = fetch
        self.send = send
        self.switches: dict[str, dict] = {}
        self.stop = threading.Event()
        self.allow_shutdown = True
        self.shutdown_requested = threading.Event()
        self.live = LiveHub()
        self.live_threads: dict[tuple[str, str], threading.Thread] = {}
        self.ws_open = ws_open
        self.fetch_price = fetch_price or fetch_price_eur
        self.prices: dict[str, dict] = {}
        self.prices_at = 0.0
        self.fetch_json = fetch_json or fetch_json_url
        self.stats_cache: dict[str, dict] = {}

    # ---------- mineurs ----------
    def miners(self) -> list[dict]:
        with self.lock:
            return [dict(m) for m in self.config["miners"]]

    def find(self, mid: str) -> dict | None:
        with self.lock:
            return next((m for m in self.config["miners"] if m["id"] == mid), None)

    def _save(self):
        save_config(self.config_path, self.config)

    def add_miner(self, data: Any) -> tuple[int, dict]:
        m, err = validate_miner(data)
        if err:
            return 400, {"error": err}
        with self.lock:
            if len(self.config["miners"]) >= MAX_MINERS:
                return 409, {"error": f"{MAX_MINERS} mineurs au maximum."}
            if any(x["host"] == m["host"] for x in self.config["miners"]):
                return 409, {"error": "Ce mineur est déjà déclaré (même adresse)."}
            while any(x["id"] == m["id"] for x in self.config["miners"]):
                m["id"] = secrets.token_hex(4)
            self.config["miners"].append(m)
            self._save()
        self.poll_async([m])
        return 201, {"miner": m}

    def update_miner(self, mid: str, data: Any) -> tuple[int, dict]:
        with self.lock:
            existing = self.find(mid)
            if not existing:
                return 404, {"error": "Mineur inconnu."}
            m, err = validate_miner(data, existing=existing)
            if err:
                return 400, {"error": err}
            if any(x["host"] == m["host"] and x["id"] != mid for x in self.config["miners"]):
                return 409, {"error": "Un autre mineur a déjà cette adresse."}
            idx = self.config["miners"].index(existing)
            self.config["miners"][idx] = m
            if m["host"] != existing["host"]:
                self.status.pop(mid, None)
            self._save()
        self.poll_async([m])
        return 200, {"miner": m}

    def history_series(self, query: dict) -> tuple[int, dict]:
        if not self.history:
            return 404, {"error": "Historique désactivé."}
        period = query.get("period", "24h")
        if period not in PERIODS:
            return 400, {"error": "Période invalide (1h, 24h, 7d, 30d, 1y)."}
        mid, pool, coin = query.get("miner"), query.get("pool"), query.get("coin")
        with self.lock:
            current = [m["id"] for m in self.config["miners"]]
        if query.get("all") == "1":
            return 200, self.history.series(period, time.time(), pool_key="*", miner_ids=current)
        if coin:
            coin = coin.upper()
            if coin != "?" and not RE_COIN.match(coin):
                return 400, {"error": "Asset invalide."}
            with self.lock:
                ids = [p["id"] for p in self.config["pools"] if p["coin"] == coin]
            return 200, self.history.series(period, time.time(), pool_ids=ids, with_unknown=coin == "?",
                                            miner_ids=current)
        if mid:
            if not self.find(mid):
                return 404, {"error": "Mineur inconnu."}
            return 200, self.history.series(period, time.time(), miner_id=mid)
        if pool:
            if pool != "inconnu" and not self.find_pool(pool):
                return 404, {"error": "Pool inconnu."}
            return 200, self.history.series(period, time.time(), pool_key=pool, miner_ids=current)
        return 400, {"error": "Paramètre miner, pool, coin ou all attendu."}

    # ---------- portée : un mineur, un pool, un asset ou tout le parc ----------
    def scope(self, query: dict) -> tuple[dict | None, str | None]:
        """Mineurs et pools concernés par une requête (?miner=, ?pool=, ?coin= ou ?all=1)."""
        with self.lock:
            miners = [m["id"] for m in self.config["miners"]]
            pools = [dict(p) for p in self.config["pools"]]
            used = {m["id"]: self.pool_used(m, self.status.get(m["id"])) for m in self.config["miners"]}
        mid, pid, coin = query.get("miner"), query.get("pool"), query.get("coin")
        if mid:
            if mid not in miners:
                return None, "Mineur introuvable."
            return {"kind": "miner", "key": mid, "miners": [mid], "pool_ids": None, "unknown": False,
                    "pools": pools}, None
        if pid:
            if pid != "inconnu" and not any(p["id"] == pid for p in pools):
                return None, "Pool introuvable."
            members = [m for m in miners if (used[m] or "inconnu") == pid]
            return {"kind": "pool", "key": pid, "miners": members, "pool_ids": [] if pid == "inconnu" else [pid],
                    "unknown": pid == "inconnu", "pools": pools}, None
        if coin:
            coin = coin.upper()
            if coin != "?" and not RE_COIN.match(coin):
                return None, "Asset invalide."
            ids = [p["id"] for p in pools if p["coin"] == coin]
            members = [m for m in miners if (used[m] in ids) or (coin == "?" and used[m] is None)]
            return {"kind": "coin", "key": coin, "miners": members, "pool_ids": ids, "unknown": coin == "?",
                    "pools": pools}, None
        if query.get("all") == "1":
            return {"kind": "all", "key": "*", "miners": miners, "pool_ids": None, "unknown": False,
                    "pools": pools}, None
        return None, "Paramètre miner, pool, coin ou all attendu."

    # ---------- flux en direct ----------
    def ensure_live(self) -> None:
        """Un fil de lecture du flux de logs par mineur ; il s'arrête seul si le mineur est retiré ou change d'IP."""
        for m in self.miners():
            key = (m["id"], m["host"])
            t = self.live_threads.get(key)
            if t is None or not t.is_alive():
                t = threading.Thread(target=self._live_loop, args=(m["id"], m["host"]), daemon=True)
                self.live_threads[key] = t
                t.start()

    def _live_loop(self, mid: str, host: str) -> None:
        delay = WS_RETRY[0]
        while not self.stop.is_set():
            m = self.find(mid)
            if not m or m["host"] != host:
                return
            st = self.live.miner(mid)
            try:
                sock, rest = self.ws_open(host)
            except (OSError, WsError) as e:
                st.update(connected=False, error=str(e) if isinstance(e, WsError) else "Flux de logs injoignable.")
                self.stop.wait(delay)
                delay = min(WS_RETRY[1], delay * 2)
                continue
            delay = WS_RETRY[0]
            st.update(connected=True, error=None, since=time.time())
            try:
                sock.settimeout(90)
                reader = WsReader(sock, rest)
                while not self.stop.is_set():
                    msg = reader.message()
                    if msg is None:
                        continue
                    m = self.find(mid)
                    if not m or m["host"] != host:
                        return
                    for line in msg.splitlines():
                        self.on_live_line(m, line, time.time())
            except (OSError, WsError) as e:
                st.update(connected=False, error=str(e) if isinstance(e, WsError) else "Flux de logs interrompu.")
            finally:
                sock.close()
            self.stop.wait(delay)

    def on_live_line(self, m: dict, line: str, now: float) -> None:
        share = self.live.handle(m["id"], line, now)
        if share is None or not self.history:
            return
        with self.lock:
            pid = self.pool_used(m, self.status.get(m["id"]))
            pool = dict(self.find_pool(pid)) if pid and self.find_pool(pid) else None
        try:
            self.history.record_share(now, m["id"], pool, share)
        except sqlite3.Error as e:
            print(f"[HISTORIQUE] Share non enregistrée : {e}", file=sys.stderr)
        if share.get("block"):
            print(f"[BLOC] Share {share.get('diff')} ≥ difficulté réseau {share.get('net_diff')} "
                  f"({m['name']}, {'acceptée' if share.get('accepted') else 'refusée'} par la pool)")

    def live_since(self, query: dict) -> tuple[int, dict]:
        sc, err = self.scope(query)
        if err:
            return 400, {"error": err}
        try:
            seq = max(0, int(query.get("since") or 0))
        except ValueError:
            return 400, {"error": "Paramètre since invalide."}
        now = time.time()
        last, events = self.live.since(seq, set(sc["miners"]), now, logs=query.get("logs") == "1")
        return 200, {"seq": last, "now": now, "events": events,
                     "miners": {mid: self.live.public_state(mid) for mid in sc["miners"]}}

    # ---------- stats de pool (télémétrie locale) ----------
    def pool_stats(self, query: dict) -> tuple[int, dict]:
        sc, err = self.scope(query)
        if err:
            return 400, {"error": err}
        if not self.history:
            return 503, {"error": "Historique indisponible."}
        out = self.history.pool_stats(time.time(), sc["miners"], sc["pool_ids"], sc["unknown"])
        nets = [self.live.public_state(m)["net_diff"] for m in sc["miners"]]
        out["net_diff"] = max((n for n in nets if n), default=None)
        out["source"] = "local"
        # Stats du site du pool : pour un mineur (son pool en cours) ou pour un pool.
        pid = None
        if sc["kind"] == "miner":
            with self.lock:
                m = self.find(sc["key"])
                pid = self.pool_used(m, self.status.get(m["id"])) if m else None
        elif sc["kind"] == "pool" and sc["key"] != "inconnu":
            pid = sc["key"]
        pool = next((p for p in sc["pools"] if p["id"] == pid), None)
        if pool and pool.get("stats") not in (None, "none") and pool.get("stats_url"):
            ext = self.pool_external(pool, refresh=query.get("refresh") == "1")
            out["external"] = ext
            out["source"] = "pool"
            d = ext.get("data") or {}
            if d.get("net_diff") and not out["net_diff"]:
                out["net_diff"] = d["net_diff"]
            if d.get("best_ever"):
                out["best_ever"] = max(out["best_ever"] or 0, d["best_ever"])
            if d.get("last_share"):
                out["last_share"] = max(out["last_share"] or 0, d["last_share"])
        return 200, out

    def pool_external(self, pool: dict, refresh: bool = False) -> dict:
        """Stats lues sur le site du pool, 60 s de cache (axeos D-030). Retourne {format, cached, at, data|error}."""
        key = f"{pool['id']}|{pool['stats']}|{pool['stats_url']}|{pool['account']}"
        now = time.time()
        c = self.stats_cache.get(key)
        if c and now - c["at"] < (10 if refresh else STATS_TTL):
            return {**c, "cached": True}
        addr = stats_address(pool)
        url = pool["stats_url"].replace("{address}", addr)
        fmt = pool["stats"]
        out: dict[str, Any] = {"format": fmt, "label": STATS_LABELS.get(fmt, fmt), "at": now, "cached": False,
                               "host": urllib.parse.urlsplit(url).hostname}
        try:
            if fmt == "miningcore":
                base = url.rstrip("/")
                main = self.fetch_json(base)
                miner = None
                try:
                    miner = self.fetch_json(f"{base}/miners/{addr}")
                except (OSError, ValueError):
                    miner = None
                out["data"] = parse_pool_stats(fmt, main, miner)
            elif fmt == "offchain":
                base = url.rstrip("/")
                a = self.fetch_json(f"{base}/address/{addr}")
                try:
                    d = self.fetch_json(f"{base}/data.json")
                except (OSError, ValueError):
                    d = {}
                out["data"] = parse_pool_stats(fmt, a, d)
            else:
                out["data"] = parse_pool_stats(fmt, self.fetch_json(url))
        except urllib.error.HTTPError as e:
            out["error"] = f"Stats du pool : HTTP {e.code}."
        except (OSError, ValueError) as e:
            out["error"] = f"Stats du pool injoignables ({e.__class__.__name__})."
        self.stats_cache[key] = out
        return out

    def blocks_list(self, query: dict) -> tuple[int, dict]:
        sc, err = self.scope(query)
        if err:
            return 400, {"error": err}
        if not self.history:
            return 503, {"error": "Historique indisponible."}
        pools = {p["id"]: p for p in sc["pools"]}
        rows = self.history.blocks(sc["miners"], sc["pool_ids"], sc["unknown"])
        for r in rows:
            reward = pools.get(r["pool_id"], {}).get("block_reward")
            r["reward"] = reward if r["accepted"] else None
        return 200, {"blocks": rows}

    # ---------- cours (CoinPaprika, sur demande uniquement) ----------
    def refresh_prices(self, now: float) -> None:
        with self.lock:
            on = bool((self.config.get("settings") or {}).get("prices_enabled"))
            ids = sorted({p["price_id"] for p in self.config["pools"] if p.get("price_id")})
        if not on or not ids or now - self.prices_at < PRICE_INTERVAL:
            return
        self.prices_at = now
        for pid in ids:
            try:
                price = self.fetch_price(pid)
            except (OSError, ValueError, KeyError, TypeError, InvalidOperation) as e:
                self.prices[pid] = {"price": None, "error": f"cours indisponible ({e.__class__.__name__})", "at": now}
                continue
            self.prices[pid] = {"price": price, "error": None, "at": now}

    def price_of(self, price_id: str | None) -> Decimal | None:
        if not price_id or not (self.config.get("settings") or {}).get("prices_enabled"):
            return None
        p = (self.prices.get(price_id) or {}).get("price")
        return p if isinstance(p, Decimal) else None

    # ---------- rentabilité et espérance (SPEC § 18, montants en Decimal) ----------
    def economics(self, query: dict) -> tuple[int, dict]:
        sc, err = self.scope(query)
        if err:
            return 400, {"error": err}
        period = query.get("period", "all")
        if period not in ("24h", "7d", "30d", "all"):
            return 400, {"error": "Période invalide (24h, 7d, 30d, all)."}
        now = time.time()
        first = self.history.first_ts() if self.history else None
        start = now - PERIODS[period] if period != "all" else (first or now)
        with self.lock:
            pools = {p["id"]: dict(p) for p in self.config["pools"]}
            raw_price = (self.config.get("settings") or {}).get("kwh_price")
            prices_on = bool((self.config.get("settings") or {}).get("prices_enabled"))
            miners = {m["id"]: dict(m) for m in self.config["miners"] if m["id"] in sc["miners"]}
            live = {mid: (self.status.get(mid) or {}) for mid in miners}
            used = {mid: self.pool_used(miners[mid], self.status.get(mid)) for mid in miners}
        kwh_price = Decimal(raw_price) if raw_price is not None else None
        rows = self.history.energy(start) if self.history else []
        blocks = self.history.blocks(sc["miners"], sc["pool_ids"], sc["unknown"], start) if self.history else []

        def in_scope(mid: str, pid: str | None) -> bool:
            if mid not in miners:
                return False
            if sc["pool_ids"] is None:
                return True
            return (pid in sc["pool_ids"]) or (sc["unknown"] and pid not in pools)

        def group(mid: str, pid: str | None) -> str:
            return pools.get(pid, {}).get("coin", "?") if sc["kind"] == "miner" else mid
        acc: dict[str, dict] = {}

        def bucket(key: str) -> dict:
            return acc.setdefault(key, {"wh": 0.0, "minutes": 0, "blocks": 0, "coins": {}, "pools": set()})

        for mid, pid, wh, n in rows:
            if in_scope(mid, pid):
                b = bucket(group(mid, pid))
                b["wh"] += wh
                b["minutes"] += n
                if pid in pools:
                    b["pools"].add(pid)
        for blk in blocks:
            if not blk["accepted"]:
                continue
            b = bucket(group(blk["miner_id"], blk["pool_id"]))
            b["blocks"] += 1
            pool = pools.get(blk["pool_id"]) or {}
            if pool.get("block_reward"):
                coin = pool["coin"]
                b["coins"][coin] = b["coins"].get(coin, Decimal(0)) + Decimal(pool["block_reward"])

        # Espérance : pour chaque pool réellement utilisé, temps moyen par bloc = D × 2^32 / H.
        expect: dict[str, dict] = {}
        for mid in miners:
            st = live[mid]
            if not st.get("online") or not st.get("info"):
                continue
            pid = used[mid]
            if not in_scope(mid, pid) or pid not in pools:
                continue
            e = expect.setdefault(pid, {"ghs": 0.0, "watts": 0.0, "net_diff": None, "members": []})
            e["ghs"] += st["info"].get("hashrate_ghs") or 0
            e["watts"] += st["info"].get("power_w") or 0
            e["members"].append(mid)
            nd = self.live.public_state(mid)["net_diff"]
            if nd:
                e["net_diff"] = max(e["net_diff"] or 0, nd)

        def money(d: Decimal | None) -> str | None:
            if d is None:
                return None
            q = (Decimal("0.01") if abs(d) >= 1 else Decimal("0.0001") if abs(d) >= Decimal("0.01")
                 else Decimal("0.0000001"))
            return format(d.quantize(q, rounding=ROUND_HALF_UP).normalize() if d else Decimal(0), "f")

        def kwh(wh: float) -> Decimal:
            return (Decimal(repr(round(wh, 3))) / 1000).quantize(Decimal("0.001"))

        def expect_row(pid: str, e: dict) -> dict:
            pool = pools[pid]
            secs = e["net_diff"] * 2**32 / (e["ghs"] * 1e9) if e["net_diff"] and e["ghs"] else None
            reward = Decimal(pool["block_reward"]) if pool.get("block_reward") else None
            price = self.price_of(pool.get("price_id"))
            per_day = None
            if secs and reward:
                raw = Decimal(repr(86400 / secs)) * reward
                per_day = raw.quantize(Decimal("0.0001") if raw >= 1 else Decimal("0.00000001"))
            return {"pool_id": pid, "pool": pool["name"], "coin": pool["coin"], "mode": pool["mode"],
                    "net_diff": e["net_diff"], "hashrate_ghs": e["ghs"], "seconds_per_block": secs,
                    "p24": 1 - math.exp(-86400 / secs) if secs else None,
                    "p30": 1 - math.exp(-30 * 86400 / secs) if secs else None,
                    "coins_per_day": format(per_day.normalize(), "f") if per_day is not None else None,
                    "value_per_day": money(per_day * price) if per_day is not None and price is not None else None,
                    "watts": e["watts"], "members": e["members"]}

        exp_rows = sorted((expect_row(pid, e) for pid, e in expect.items()), key=lambda r: -r["hashrate_ghs"])

        def finish(key: str, b: dict) -> dict:
            e = kwh(b["wh"])
            cost = e * kwh_price if kwh_price is not None else None
            value = Decimal(0)
            priced = True
            coins_out = {}
            for coin, amount in b["coins"].items():
                coins_out[coin] = format(amount.normalize(), "f")
                pid = next((p for p in b["pools"] if pools.get(p, {}).get("coin") == coin), None)
                price = self.price_of(pools.get(pid, {}).get("price_id")) if pid else None
                if price is None:
                    priced = False
                else:
                    value += amount * price
            gains = value if priced else None
            return {"key": key, "blocks": b["blocks"], "coins": coins_out, "kwh": format(e, "f"),
                    "cost": money(cost), "gains": money(gains),
                    "result": money(gains - cost) if gains is not None and cost is not None else None,
                    "minutes": b["minutes"]}

        total = {"wh": 0.0, "minutes": 0, "blocks": 0, "coins": {}, "pools": set()}
        for b in acc.values():
            total["wh"] += b["wh"]
            total["minutes"] = max(total["minutes"], b["minutes"])
            total["blocks"] += b["blocks"]
            total["pools"] |= b["pools"]
            for c, v in b["coins"].items():
                total["coins"][c] = total["coins"].get(c, Decimal(0)) + v
        tot = finish("total", total)
        watts = sum(r["watts"] for r in exp_rows)
        day_cost = (kwh(watts * 24) * kwh_price) if kwh_price is not None else None
        day_value = None
        if exp_rows and all(r["value_per_day"] is not None for r in exp_rows):
            day_value = sum((Decimal(r["value_per_day"]) for r in exp_rows), Decimal(0))
        projection = (day_value or Decimal(0)) - day_cost if day_cost is not None else None
        group_rows = []
        for key, b in acc.items():
            row = finish(key, b)
            if sc["kind"] == "miner":
                row["label"] = "?" if key == "?" else key
                row["pools"] = sorted(pools[p]["name"] for p in b["pools"])
                row["expect"] = next((r for r in exp_rows if r["coin"] == key), None)
                cp = next((pools[p].get("price_id") for p in b["pools"] if pools[p].get("price_id")), None)
            else:
                row["label"] = miners.get(key, {}).get("name", key)
                row["pools"] = sorted(pools[p]["name"] for p in b["pools"])
                row["expect"] = next((r for r in exp_rows if key in r["members"]), None)
                cp = pools.get(used.get(key), {}).get("price_id")
            price = self.price_of(cp)
            row["price"] = format(price.normalize(), "f") if price is not None else None
            row["price_error"] = (None if price is not None else "cours désactivé" if not prices_on
                                  else "pas d'id de cours" if not cp else (self.prices.get(cp) or {}).get("error")
                                  or "en attente")
            group_rows.append(row)
        return 200, {"period": period, "since": start, "kwh_price": raw_price, "prices_enabled": prices_on,
                     "total": tot, "expect": exp_rows, "watts": watts,
                     "day_cost": money(day_cost), "day_value": money(day_value), "projection_day": money(projection),
                     "rows": sorted(group_rows, key=lambda r: r["label"])}

    # ---------- réglages et consommation électrique ----------
    def update_settings(self, data: Any) -> tuple[int, dict]:
        if isinstance(data, dict):
            with self.lock:
                data = {**(self.config.get("settings") or {}), **data}   # un champ absent garde sa valeur
        settings, err = validate_settings(data)
        if err:
            return 400, {"error": err}
        with self.lock:
            if settings.get("prices_enabled") != (self.config.get("settings") or {}).get("prices_enabled"):
                self.prices_at = 0.0
            self.config["settings"] = settings
            self._save()
        return 200, {"settings": settings}

    @staticmethod
    def _money(kwh: Decimal, price: Decimal | None) -> str | None:
        if price is None:
            return None
        return format((kwh * price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")

    def energy(self, query: dict) -> tuple[int, dict]:
        """Consommation par mineur, par pool, par asset et totale (SPEC § 18) : énergie mesurée
        sur la période (historique), puissance actuelle et coût projeté sur 24 h. Montants en Decimal."""
        period = query.get("period", "24h")
        if period not in ENERGY_PERIODS:
            return 400, {"error": "Période invalide (24h, 7d, 30d, 1y)."}
        now = time.time()
        rows = self.history.energy(now - PERIODS[period]) if self.history else []
        with self.lock:
            miners = [dict(m) for m in self.config["miners"]]
            pools = {p["id"]: p["coin"] for p in self.config["pools"]}
            raw_price = (self.config.get("settings") or {}).get("kwh_price")
            watts = {}
            for m in miners:
                st = self.status.get(m["id"]) or {}
                info = st.get("info") or {}
                watts[m["id"]] = info.get("power_w") if st.get("online") else None
        price = Decimal(raw_price) if raw_price is not None else None
        kwh = lambda wh: (Decimal(repr(round(wh, 3))) / 1000).quantize(Decimal("0.001"))  # noqa: E731

        def entry(wh: float, minutes: int) -> dict:
            e = kwh(wh)
            return {"kwh": format(e, "f"), "cost": self._money(e, price), "minutes": minutes}

        per_miner: dict[str, list] = {m["id"]: [0.0, 0] for m in miners}
        per_pool: dict[str, list] = {}
        per_coin: dict[str, list] = {}
        total = [0.0, 0]
        for mid, pool, wh, n in rows:
            if mid not in per_miner:
                continue         # mineur retiré : hors du total affiché
            key = pool if pool in pools else "inconnu"
            coin = pools.get(pool, "?")
            for bucket in (per_miner[mid], per_pool.setdefault(key, [0.0, 0]),
                           per_coin.setdefault(coin, [0.0, 0]), total):
                bucket[0] += wh
                bucket[1] += n
        now_w = sum(w for w in watts.values() if w)
        day_kwh = lambda w: kwh((w or 0) * 24)  # noqa: E731
        return 200, {
            "period": period, "kwh_price": raw_price, "now": now,
            "total": {**entry(*total), "watts": round(now_w, 1),
                      "day_kwh": format(day_kwh(now_w), "f"), "day_cost": self._money(day_kwh(now_w), price),
                      "month_kwh": format(day_kwh(now_w) * 30, "f"),
                      "month_cost": self._money(day_kwh(now_w) * 30, price)},
            "miners": {mid: {**entry(*v), "watts": watts.get(mid),
                             "day_cost": self._money(day_kwh(watts.get(mid)), price) if watts.get(mid) else None}
                       for mid, v in per_miner.items()},
            "pools": {k: entry(*v) for k, v in per_pool.items()},
            "coins": {k: entry(*v) for k, v in per_coin.items()},
        }

    def delete_miner(self, mid: str, purge_history: bool = False) -> tuple[int, dict]:
        with self.lock:
            existing = self.find(mid)
            if not existing:
                return 404, {"error": "Mineur inconnu."}
            self.config["miners"].remove(existing)
            self.status.pop(mid, None)
            self.switches.pop(mid, None)
            self._save()
        if purge_history and self.history:
            self.history.delete_miner(mid)
        return 200, {"deleted": mid}

    def reorder(self, data: Any) -> tuple[int, dict]:
        ids = data.get("ids") if isinstance(data, dict) else None
        with self.lock:
            current = [m["id"] for m in self.config["miners"]]
            if not isinstance(ids, list) or sorted(map(str, ids)) != sorted(current):
                return 400, {"error": "Ordre invalide : la liste doit contenir chaque mineur une fois."}
            by_id = {m["id"]: m for m in self.config["miners"]}
            self.config["miners"] = [by_id[i] for i in ids]
            self._save()
        return 200, {"order": ids}

    def test_host(self, data: Any) -> tuple[int, dict]:
        """Test d'une adresse saisie, avant enregistrement : une seule lecture
        GET /api/system/info, jamais d'écriture (axeos D-013)."""
        host, err = clean_miner_host(data.get("host") if isinstance(data, dict) else None)
        if err:
            return 400, {"error": err}
        try:
            info = self.fetch(host)
        except MinerError as e:
            return 502, {"error": f"Mineur {host} : {e}."}
        return 200, {"host": host, "info": normalize_info(info)}

    # ---------- pools ----------
    def find_pool(self, pid: str) -> dict | None:
        with self.lock:
            return next((p for p in self.config["pools"] if p["id"] == pid), None)

    def _pool_conflict(self, p: dict, exclude: str | None = None) -> str | None:
        for x in self.config["pools"]:
            if x["id"] != exclude and (x["host"], x["port"], x["account"]) == (p["host"], p["port"], p["account"]):
                return f"La fiche « {x['name']} » a déjà cet hôte, ce port et ce compte."
        return None

    def add_pool(self, data: Any) -> tuple[int, dict]:
        p, err, warnings = validate_pool(data)
        if err:
            return 400, {"error": err}
        with self.lock:
            if len(self.config["pools"]) >= MAX_POOLS:
                return 409, {"error": f"{MAX_POOLS} pools au maximum."}
            conflict = self._pool_conflict(p)
            if conflict:
                return 409, {"error": conflict}
            while any(x["id"] == p["id"] for x in self.config["pools"]):
                p["id"] = secrets.token_hex(4)
            self.config["pools"].append(p)
            self._save()
        return 201, {"pool": p, "warnings": warnings}

    def update_pool(self, pid: str, data: Any) -> tuple[int, dict]:
        with self.lock:
            existing = self.find_pool(pid)
            if not existing:
                return 404, {"error": "Pool inconnu."}
            p, err, warnings = validate_pool(data, existing=existing)
            if err:
                return 400, {"error": err}
            conflict = self._pool_conflict(p, exclude=pid)
            if conflict:
                return 409, {"error": conflict}
            self.config["pools"][self.config["pools"].index(existing)] = p
            self._save()
        return 200, {"pool": p, "warnings": warnings}

    def delete_pool(self, pid: str) -> tuple[int, dict]:
        with self.lock:
            existing = self.find_pool(pid)
            if not existing:
                return 404, {"error": "Pool inconnu."}
            self.config["pools"].remove(existing)
            self._save()
        return 200, {"deleted": pid}

    # ---------- bascule ----------
    # ---------- import / export des pools (J7) ----------
    def export_pools(self) -> dict:
        """Fiches de pools, pour les sauvegarder ou les reprendre sur une autre machine.
        Contient comptes, adresses et mots de passe stratum : à garder pour soi."""
        with self.lock:
            pools = [{k: v for k, v in p.items() if k != "id"} for p in self.config["pools"]]
        return {"format": "axeos-cockpit/pools", "version": 1, "app_version": __version__,
                "exported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "pools": pools}

    def import_pools(self, data: Any) -> tuple[int, dict]:
        """Ajoute les fiches d'un export. Chaque fiche est revalidée comme une saisie ; une fiche
        déjà présente (même hôte, port et compte) ou invalide est ignorée, avec sa raison."""
        items = data.get("pools") if isinstance(data, dict) else data
        if isinstance(data, dict) and data.get("format") not in (None, "axeos-cockpit/pools"):
            return 400, {"error": "Ce fichier n'est pas un export de pools d'axeos-cockpit."}
        if not isinstance(items, list) or not items:
            return 400, {"error": "Aucune fiche de pool dans ce fichier."}
        added, skipped, warnings = [], [], []
        for i, item in enumerate(items[:MAX_POOLS], 1):
            label = str(item.get("name") or f"fiche {i}") if isinstance(item, dict) else f"fiche {i}"
            if isinstance(item, dict):
                item = {k: v for k, v in item.items() if k != "id"}    # un nouvel identifiant à chaque import
            p, err, warns = validate_pool(item)
            if err:
                skipped.append({"name": label, "reason": err})
                continue
            with self.lock:
                if len(self.config["pools"]) >= MAX_POOLS:
                    skipped.append({"name": label, "reason": f"{MAX_POOLS} pools au maximum."})
                    continue
                conflict = self._pool_conflict(p)
                if conflict:
                    skipped.append({"name": label, "reason": "déjà dans la liste (même hôte, port et compte)."})
                    continue
                while any(x["id"] == p["id"] for x in self.config["pools"]):
                    p["id"] = secrets.token_hex(4)
                self.config["pools"].append(p)
            added.append(p["name"])
            warnings += [f"{p['name']} : {w}" for w in warns]
            if p.get("stats_url"):
                # axeos D-030 : tout appel vers Internet est signalé, y compris quand il vient d'un fichier.
                host = urllib.parse.urlsplit(p["stats_url"]).hostname or "?"
                warnings.append(f"{p['name']} : ses stats seront lues sur {host} (appel Internet, toutes les "
                                f"60 s au plus). Retirez l'URL de la fiche si vous ne connaissez pas ce site.")
        if len(items) > MAX_POOLS:
            skipped.append({"name": "…", "reason": f"fichier tronqué à {MAX_POOLS} fiches."})
        if added:
            with self.lock:
                self._save()
        return 200, {"added": added, "skipped": skipped, "warnings": warnings}

    # ---------- bascule groupée (J7) ----------
    def apply_group(self, data: Any) -> tuple[int, dict]:
        """Même pool sur plusieurs mineurs : une bascule par mineur, l'une après l'autre (SPEC § 4).
        Un échec n'arrête pas les suivantes ; chaque mineur a son résultat."""
        if not isinstance(data, dict):
            return 400, {"error": "Corps JSON invalide."}
        ids = data.get("miners")
        if not isinstance(ids, list) or not ids or len(ids) > MAX_MINERS or len(set(map(str, ids))) != len(ids):
            return 400, {"error": "Cochez au moins un mineur (chacun une seule fois)."}
        if not self.find_pool(str(data.get("primary") or "")):
            return 400, {"error": "Choisissez le pool principal."}
        results = []
        for mid in map(str, ids):
            m = self.find(mid)
            status, out = self.apply(mid, {"primary": data.get("primary"), "fallback": data.get("fallback")})
            results.append({"id": mid, "name": m["name"] if m else mid, "ok": status == 202,
                            "error": out.get("error"), "switch": out.get("switch")})
        ok = sum(r["ok"] for r in results)
        print(f"[BASCULE] Groupée : {ok}/{len(results)} mineur(s) reconfiguré(s)")
        return 200, {"results": results, "ok": ok, "total": len(results)}

    def apply(self, mid: str, data: Any) -> tuple[int, dict]:
        """Envoie le pool principal (et, si demandé, le pool de secours) au mineur, puis le
        redémarre. Seul un mineur déclaré peut être reconfiguré (axeos D-006)."""
        if not isinstance(data, dict):
            return 400, {"error": "Corps JSON invalide."}
        with self.lock:
            miner = self.find(mid)
            if not miner:
                return 404, {"error": "Mineur inconnu."}
            miner = dict(miner)
            primary = self.find_pool(str(data.get("primary") or ""))
            fallback_id = data.get("fallback") or None
            fallback = self.find_pool(str(fallback_id)) if fallback_id else None
            st = self.status.get(mid) or {}
            switching = self.switches.get(mid)
        if not primary:
            return 400, {"error": "Choisissez le pool principal."}
        if fallback_id and not fallback:
            return 400, {"error": "Pool de secours inconnu."}
        if not st.get("online"):
            return 409, {"error": "Mineur hors ligne : impossible de le reconfigurer maintenant."}
        if fallback and (st.get("info") or {}).get("fallback") is None:
            return 400, {"error": "Ce firmware n'a pas de pool de secours."}
        if switching and switching["state"] == "restarting":
            return 409, {"error": "Une bascule est déjà en cours sur ce mineur."}

        payload = {"stratumURL": primary["host"], "stratumPort": primary["port"],
                   "stratumUser": stratum_user(primary, miner["worker"]), "stratumPassword": primary["password"]}
        expected = {"primary": [primary["host"], primary["port"], payload["stratumUser"]], "fallback": None}
        if fallback:
            payload.update(fallbackStratumURL=fallback["host"], fallbackStratumPort=fallback["port"],
                           fallbackStratumUser=stratum_user(fallback, miner["worker"]),
                           fallbackStratumPassword=fallback["password"])
            expected["fallback"] = [fallback["host"], fallback["port"], payload["fallbackStratumUser"]]
        try:
            self.send(miner["host"], "PATCH", "/api/system", payload)
        except MinerError as e:
            return 502, {"error": f"Mineur {miner['name']} : {e}. Rien n'a été changé."}
        restart_error = None
        try:
            self.send(miner["host"], "POST", "/api/system/restart", None)
        except MinerError as e:
            # Le mineur coupe souvent la connexion en redémarrant : pas forcément une erreur.
            restart_error = str(e)
        now = time.time()
        sw = {"state": "restarting", "started_at": now, "deadline": now + SWITCH_GRACE, "finished_at": None,
              "primary_name": primary["name"], "fallback_name": fallback["name"] if fallback else None,
              "expected": expected, "restart_error": restart_error}
        with self.lock:
            self.switches[mid] = sw
        print(f"[BASCULE] {miner['name']} -> {primary['name']}"
              + (f" (secours : {fallback['name']})" if fallback else ""))
        return 202, {"switch": self._public_switch(sw)}

    @staticmethod
    def _public_switch(sw: dict | None) -> dict | None:
        if not sw:
            return None
        return {k: sw[k] for k in ("state", "started_at", "deadline", "finished_at", "primary_name",
                                   "fallback_name", "restart_error")}

    @staticmethod
    def _matches(info: dict, expected: dict) -> bool:
        def same(cur: dict | None, exp: list | None) -> bool:
            if exp is None:
                return True
            if not cur:
                return False
            return [clean_stratum_host(cur.get("url"))[0], cur.get("port"), cur.get("user")] == exp
        return same(info.get("primary"), expected["primary"]) and same(info.get("fallback"), expected["fallback"])

    def _update_switch(self, mid: str, entry: dict, now: float) -> None:
        sw = self.switches.get(mid)
        if not sw:
            return
        if sw["state"] == "restarting":
            # Une lecture faite juste après l'envoi peut encore montrer l'ancienne config :
            # on ne confirme qu'avec une réponse arrivée après le redémarrage demandé.
            if entry["online"] and entry["info"] and now - sw["started_at"] > 3 and self._matches(entry["info"],
                                                                                                    sw["expected"]):
                sw.update(state="confirmed", finished_at=now)
                print(f"[BASCULE] Confirmée : {sw['primary_name']}")
            elif now > sw["deadline"]:
                sw.update(state="unconfirmed", finished_at=now)
                print(f"[BASCULE] Non confirmée après {int(SWITCH_GRACE)} s : {sw['primary_name']}")
        elif sw["finished_at"] and now - sw["finished_at"] > SWITCH_KEEP:
            self.switches.pop(mid, None)

    # ---------- lecture d'état ----------
    def _poll_one(self, m: dict) -> None:
        now = time.time()
        try:
            info = normalize_info(self.fetch(m["host"]))
            entry = {"online": True, "info": info, "error": None, "checked_at": now, "last_ok_at": now}
        except MinerError as e:
            with self.lock:
                prev = self.status.get(m["id"]) or {}
            entry = {"online": False, "info": prev.get("info"), "error": str(e), "checked_at": now,
                     "last_ok_at": prev.get("last_ok_at")}
        with self.lock:
            if not (self.find(m["id"]) and self.find(m["id"])["host"] == m["host"]):
                return
            self.status[m["id"]] = entry
            self._update_switch(m["id"], entry, now)
            pool_used = self.pool_used(m, entry) if entry["online"] else None
        if entry["online"] and self.history:
            try:
                self.history.record(m["id"], entry["info"], pool_used, now)
            except sqlite3.Error as e:
                print(f"[HISTORIQUE] Écriture impossible : {e}", file=sys.stderr)

    def pool_used(self, m: dict, entry: dict | None) -> str | None:
        """Fiche du pool sur lequel le mineur travaille vraiment (secours s'il l'utilise)."""
        det = self._detected(m, entry)
        info = (entry or {}).get("info") or {}
        return det["fallback"] if info.get("using_fallback") else det["primary"]

    def poll_once(self) -> None:
        miners = self.miners()
        if not miners:
            return
        with ThreadPoolExecutor(max_workers=min(16, len(miners))) as ex:
            list(ex.map(self._poll_one, miners))

    def poll_async(self, miners: list[dict]) -> None:
        for m in miners:
            threading.Thread(target=self._poll_one, args=(m,), daemon=True).start()

    def poll_forever(self, interval: float = POLL_INTERVAL) -> None:
        while not self.stop.is_set():
            started = time.monotonic()
            try:
                self.poll_once()
            except Exception as e:  # une erreur imprévue ne doit pas arrêter le suivi
                print(f"[SUIVI] Erreur : {e}", file=sys.stderr)
            now = time.time()
            try:
                self.ensure_live()
                threading.Thread(target=self.refresh_prices, args=(now,), daemon=True).start() \
                    if now - self.prices_at >= PRICE_INTERVAL else None
            except Exception as e:  # noqa: BLE001
                print(f"[DIRECT] Erreur : {e}", file=sys.stderr)
            if self.history and now - self.last_maintenance > MAINTENANCE_INTERVAL:
                self.last_maintenance = now
                try:
                    self.history.maintenance(now)
                except sqlite3.Error as e:
                    print(f"[HISTORIQUE] Maintenance impossible : {e}", file=sys.stderr)
            self.stop.wait(max(0.5, interval - (time.monotonic() - started)))

    def _detected(self, m: dict, st: dict | None) -> dict:
        info = (st or {}).get("info") or {}
        out = {"primary": None, "fallback": None}
        for key in out:
            cur = info.get(key)
            if cur and cur.get("url"):
                out[key] = detect_pool(self.config["pools"], cur["url"], cur.get("port"), cur.get("user") or "",
                                       m["worker"])
        return out

    def state(self) -> dict:
        with self.lock:
            miners = [{**m, "status": self.status.get(m["id"]),
                       "detected": self._detected(m, self.status.get(m["id"])),
                       "pool_used": self.pool_used(m, self.status.get(m["id"])),
                       "switch": self._public_switch(self.switches.get(m["id"]))}
                      for m in self.config["miners"]]
            pools = [dict(p) for p in self.config["pools"]]
            settings = dict(self.config.get("settings") or {"kwh_price": None, "prices_enabled": False})
        return {"version": __version__, "poll_interval": POLL_INTERVAL, "miners": miners, "pools": pools,
                "settings": settings, "can_shutdown": self.allow_shutdown, "now": time.time()}


# ======================== SERVEUR HTTP ========================
def host_header_ok(value: str, ports: int | set[int]) -> bool:
    """Host accepté : localhost ou une IP littérale, sur un port du serveur (le port
    d'écoute, et le port publié quand Docker le change : --public-port).
    Un nom de domaine est refusé : protection contre le DNS rebinding (SPEC § 8)."""
    ports = {ports} if isinstance(ports, int) else set(ports)
    v = (value or "").strip().lower()
    if v.startswith("["):
        return False
    host, _, p = v.rpartition(":") if ":" in v else (v, "", "80")
    if not p.isdigit() or int(p) not in ports:
        return False
    if host == "localhost":
        return True
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "axeos-cockpit"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    cockpit: Cockpit  # posé par make_server
    verbose = False

    def log_message(self, fmt, *args):
        if self.verbose:
            super().log_message(fmt, *args)

    # ---------- réponses ----------
    def _send(self, status: int, body: bytes, ctype: str, cache: str = "no-store") -> None:
        self.send_response(status)
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        if status >= 400 and self.command in ("POST", "PUT", "DELETE"):
            # Corps peut-être non lu : fermer évite de l'interpréter comme une requête suivante.
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, obj: dict) -> None:
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, status: int, msg: str) -> None:
        self._json(status, {"error": msg})

    # ---------- contrôles ----------
    def _ports(self) -> set[int]:
        return {self.server.server_address[1], *getattr(self.server, "public_ports", ())}

    def _host_ok(self) -> bool:
        if host_header_ok(self.headers.get("Host", ""), self._ports()):
            return True
        self._error(403, "En-tête Host refusé : ouvrez le cockpit par son adresse IP ou localhost.")
        return False

    def _origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is None or origin == f"http://{self.headers.get('Host', '')}":
            return True
        self._error(403, "Origine refusée.")
        return False

    def _token_ok(self) -> bool:
        if secrets.compare_digest(self.headers.get("X-Cockpit-Token", ""), self.cockpit.token):
            return True
        self._error(403, "Jeton absent ou invalide : rechargez la page du cockpit.")
        return False

    def _read_json(self) -> tuple[bool, Any]:
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            self._error(415, "Content-Type application/json attendu.")
            return False, None
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not 0 <= length <= MAX_BODY:
            # Lire (et jeter) un corps raisonnable avant de répondre : sous Windows, fermer avec
            # des données non lues envoie un RST et le client ne voit jamais la réponse 413.
            if 0 < length <= MAX_DRAIN:
                self.rfile.read(length)
            self._error(413, "Corps de requête trop grand.")
            return False, None
        raw = self.rfile.read(length) if length else b""
        try:
            return True, json.loads(raw or b"{}")
        except ValueError:
            self._error(400, "Corps JSON invalide.")
            return False, None

    # ---------- méthodes ----------
    def do_GET(self):  # noqa: N802
        if not self._host_ok():
            return
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            return self._serve_index()
        if path.startswith("/static/"):
            return self._serve_static(path[len("/static/"):])
        if path.startswith("/api/"):
            if not self._token_ok():
                return
            if path == "/api/pools/export":
                return self._json(200, self.cockpit.export_pools())
            if path == "/api/state":
                return self._json(200, self.cockpit.state())
            if path == "/api/history":
                query = dict(urllib.parse.parse_qsl(self.path.split("?", 1)[1] if "?" in self.path else ""))
                status, out = self.cockpit.history_series(query)
                return self._json(status, out)
            query = dict(urllib.parse.parse_qsl(self.path.split("?", 1)[1] if "?" in self.path else ""))
            route = {"/api/energy": self.cockpit.energy, "/api/live": self.cockpit.live_since,
                     "/api/poolstats": self.cockpit.pool_stats, "/api/economics": self.cockpit.economics,
                     "/api/blocks": self.cockpit.blocks_list}.get(path)
            if route:
                status, out = route(query)
                return self._json(status, out)
        self._error(404, "Introuvable.")

    do_HEAD = do_GET

    def _write(self, method: str):
        if not (self._host_ok() and self._origin_ok() and self._token_ok()):
            return
        path = self.path.split("?", 1)[0]
        data = None
        if method in ("POST", "PUT"):
            ok, data = self._read_json()
            if not ok:
                return
        c = self.cockpit
        m = re.fullmatch(r"/api/miners/([a-f0-9]{8})", path)
        pm = re.fullmatch(r"/api/pools/([a-f0-9]{8})", path)
        am = re.fullmatch(r"/api/miners/([a-f0-9]{8})/apply", path)
        if method == "POST" and path == "/api/miners/test":
            status, out = c.test_host(data)
        elif method == "POST" and path == "/api/miners":
            status, out = c.add_miner(data)
        elif method == "POST" and path == "/api/miners/order":
            status, out = c.reorder(data)
        elif method == "PUT" and m:
            status, out = c.update_miner(m.group(1), data)
        elif method == "DELETE" and m:
            purge = "history=1" in (self.path.split("?", 1)[1] if "?" in self.path else "")
            status, out = c.delete_miner(m.group(1), purge_history=purge)
        elif method == "POST" and am:
            status, out = c.apply(am.group(1), data)
        elif method == "POST" and path == "/api/pools/import":
            status, out = c.import_pools(data)
        elif method == "POST" and path == "/api/apply-group":
            status, out = c.apply_group(data)
        elif method == "POST" and path == "/api/pools":
            status, out = c.add_pool(data)
        elif method == "PUT" and pm:
            status, out = c.update_pool(pm.group(1), data)
        elif method == "DELETE" and pm:
            status, out = c.delete_pool(pm.group(1))
        elif method == "PUT" and path == "/api/settings":
            status, out = c.update_settings(data)
        elif method == "POST" and path == "/api/shutdown":
            if not c.allow_shutdown:
                status, out = 403, {"error": "Arrêt depuis la page désactivé (Docker : arrêtez le conteneur)."}
            else:
                self._json(200, {"stopping": True})
                c.shutdown_requested.set()
                # shutdown() attend la fin de serve_forever : à lancer hors du fil de cette requête.
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
        else:
            status, out = 404, {"error": "Introuvable."}
        self._json(status, out)

    def do_POST(self):  # noqa: N802
        self._write("POST")

    def do_PUT(self):  # noqa: N802
        self._write("PUT")

    def do_DELETE(self):  # noqa: N802
        self._write("DELETE")

    def do_OPTIONS(self):  # noqa: N802
        # Pas de CORS : une page d'un autre site ne doit pas pouvoir appeler l'API.
        self._error(405, "Méthode non autorisée.")

    # ---------- fichiers ----------
    def _serve_index(self):
        try:
            html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        except OSError:
            return self._error(500, "index.html introuvable.")
        self._send(200, html.replace(TOKEN_PLACEHOLDER, self.cockpit.token).encode("utf-8"),
                   CONTENT_TYPES[".html"])

    def _serve_static(self, rel: str):
        if not rel or rel.startswith("/") or "\\" in rel or "\x00" in rel:
            return self._error(404, "Introuvable.")
        target = (STATIC_DIR / rel).resolve()
        ctype = CONTENT_TYPES.get(target.suffix.lower())
        if STATIC_DIR not in target.parents or not ctype or not target.is_file() or target.name == "index.html":
            return self._error(404, "Introuvable.")
        self._send(200, target.read_bytes(), ctype, cache="no-cache")


class CockpitServer(http.server.ThreadingHTTPServer):
    """Sous Windows, SO_REUSEADDR laisse un second serveur prendre un port déjà utilisé :
    deux cockpits tourneraient sur le même port. On demande l'usage exclusif à la place."""

    allow_reuse_address = sys.platform != "win32"
    daemon_threads = True

    def server_bind(self):
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(cockpit: Cockpit, host: str, port: int, verbose: bool = False,
                public_port: int | None = None) -> CockpitServer:
    handler = type("CockpitHandler", (Handler,), {"cockpit": cockpit, "verbose": verbose})
    server = CockpitServer((host, port), handler)
    server.daemon_threads = True
    server.public_ports = {public_port} if public_port else set()
    return server


def cockpit_already_running(port: int, timeout: float = 1.5) -> bool:
    """Un cockpit répond-il déjà sur ce port ? (double-clic sur le raccourci alors
    qu'il tourne déjà : on rouvre simplement la page.)"""
    req = urllib.request.Request(f"http://127.0.0.1:{port}/", headers={"Host": f"127.0.0.1:{port}"})  # noqa: S310
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            return resp.status == 200 and b'name="cockpit-token"' in resp.read(4096)
    except (OSError, ValueError):
        return False


def _spawn(cmd: list[str]) -> bool:
    try:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,  # noqa: S603
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError as e:
        print(f"{cmd[0]} : {e}", file=sys.stderr)
        return False


def open_browser(url: str, platform: str = sys.platform) -> bool:
    """Ouvre la page dans le navigateur de bureau (axeos D-020).
    Sous Linux, xdg-open d'abord : depuis un raccourci (session Wayland sans DISPLAY,
    Python < 3.12), webbrowser peut ne rien trouver, ou lancer un navigateur texte
    (lynx, w3m) invisible tout en répondant « ouvert »."""
    if platform.startswith("linux"):
        for cmd in (["xdg-open", url], ["gio", "open", url]):
            if shutil.which(cmd[0]) and _spawn(cmd):
                print(f"Navigateur ouvert par {cmd[0]} sur {url}")
                return True
    try:
        if webbrowser.open(url):
            print(f"Navigateur ouvert sur {url}")
            return True
    except Exception as e:  # webbrowser peut lever selon l'environnement
        print(f"webbrowser : {e}", file=sys.stderr)
    print(f"Aucun navigateur trouvé : ouvrez vous-même {url}", file=sys.stderr)
    return False


def start_journal(directory: Path) -> Path | None:
    """--journal : sorties écrites dans axeos-cockpit.log, à côté de config.json. Un raccourci lance
    le cockpit sans terminal ; sans ce fichier, une erreur de démarrage serait invisible."""
    path = directory / "axeos-cockpit.log"
    try:
        f = open(path, "w", encoding="utf-8", buffering=1)  # noqa: SIM115 — reste ouvert tant que le cockpit tourne
    except OSError:
        return None
    sys.stdout = sys.stderr = f
    print(f"axeos-cockpit {__version__} — démarré le {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Python {sys.version.split()[0]} ({sys.executable}), système {sys.platform}")
    return path


# ======================== RACCOURCIS ========================
def desktop_dir(home: Path, platform: str) -> Path:
    """Bureau de l'utilisateur (OneDrive peut le déplacer sous Windows)."""
    if platform == "win32":
        for d in (home / "OneDrive" / "Desktop", home / "OneDrive" / "Bureau", home / "Desktop", home / "Bureau"):
            if d.is_dir():
                return d
        return home / "Desktop"
    if platform == "darwin":
        return home / "Desktop"
    xdg = home / ".config" / "user-dirs.dirs"
    if xdg.is_file():
        m = re.search(r'^XDG_DESKTOP_DIR="?\$HOME/([^"\n]+)"?', xdg.read_text(encoding="utf-8"), re.M)
        if m:
            return home / m.group(1)
    for d in (home / "Bureau", home / "Desktop"):
        if d.is_dir():
            return d
    return home / "Desktop"


def _desktop_quote(arg: str) -> str:
    """Argument d'une ligne Exec= (.desktop) : guillemets, et \\ " ` $ échappés."""
    # « % » introduit un code de champ (%f, %u…) : il se double.
    return '"' + re.sub(r'(["`$\\\\])', r"\\\1", arg).replace("%", "%%") + '"'


def _bat_quote(arg: str) -> str:
    if '"' in arg or "%" in arg:
        raise ValueError(f"caractère non pris en charge dans un raccourci Windows : {arg!r}")
    return f'"{arg}"'


def create_shortcuts(script: Path, python: Path, home: Path, platform: str = sys.platform,
                     extra_args: list[str] | None = None) -> list[Path]:
    """Crée le raccourci de lancement pour ce système. Retourne les fichiers créés.
    Le cockpit se lance sans fenêtre de console quand c'est possible : on l'arrête
    par le bouton « Arrêter » de la page (axeos D-017)."""
    script, python = script.resolve(), python.resolve()
    args = [str(python), str(script), "--journal", *(extra_args or [])]
    created: list[Path] = []
    desk = desktop_dir(home, platform)
    if platform == "win32":
        pythonw = python.with_name("pythonw.exe")
        exe = pythonw if pythonw.is_file() else python
        desk.mkdir(parents=True, exist_ok=True)
        target = desk / "axeos-cockpit.bat"
        # newline="" : sous Windows, write_text transformerait sinon \r\n en \r\r\n.
        cmd = " ".join(_bat_quote(a) for a in [str(exe), *args[1:]])
        target.write_text(f'@echo off\r\nstart "" {cmd}\r\n', encoding="utf-8", newline="")
        created.append(target)
    elif platform == "darwin":
        desk.mkdir(parents=True, exist_ok=True)
        target = desk / "axeos-cockpit.command"
        target.write_text(f"#!/bin/sh\nexec {shlex.join(args)}\n", encoding="utf-8")
        target.chmod(0o755)
        created.append(target)
    else:
        icon = script.parent / "static" / "icone.svg"
        entry = ("[Desktop Entry]\nType=Application\nName=axeos-cockpit\n"
                 "Comment=Gérer les pools de vos mineurs AxeOS\n"
                 f'Exec={" ".join(_desktop_quote(a) for a in args)}\n'
                 f"Icon={icon}\nTerminal=false\nCategories=Utility;Network;\n")
        apps = home / ".local" / "share" / "applications"
        for d in (apps, desk):
            if d is desk and not d.is_dir():
                continue
            d.mkdir(parents=True, exist_ok=True)
            target = d / "axeos-cockpit.desktop"
            target.write_text(entry, encoding="utf-8")
            target.chmod(0o755)
            created.append(target)
    return created


# ======================== LANCEMENT ========================
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="axeos_cockpit.py",
        description="Cockpit local pour gérer les pools de vos mineurs AxeOS.",
    )
    parser.add_argument("--host", default=DEFAULT_HOST,
                        help=f"adresse d'écoute (défaut : {DEFAULT_HOST}, cette machine seulement)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help=f"port d'écoute (défaut : {DEFAULT_PORT})")
    parser.add_argument("--config", default=None,
                        help=f"fichier de configuration (défaut : {DEFAULT_CONFIG} à côté du script)")
    parser.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur au démarrage")
    parser.add_argument("--public-port", type=int, default=None,
                        help="port par lequel le navigateur joint le cockpit s'il diffère de --port (Docker)")
    parser.add_argument("--no-shutdown", action="store_true",
                        help="masquer le bouton « Arrêter » de la page (Docker)")
    parser.add_argument("--journal", action="store_true",
                        help="écrire les messages dans axeos-cockpit.log, à côté de config.json (raccourcis)")
    parser.add_argument("--raccourci", action="store_true",
                        help="créer un raccourci de lancement sur le bureau, puis quitter")
    parser.add_argument("--verbose", action="store_true", help="journaliser chaque requête")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def check_python(version: tuple[int, ...] = sys.version_info[:2]) -> bool:
    return tuple(version[:2]) >= MIN_PYTHON


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.journal:
        cfg = Path(args.config).expanduser() if args.config else Path(__file__).resolve().parent / DEFAULT_CONFIG
        start_journal(cfg.resolve().parent)
    try:
        return _run(args)
    except Exception:
        import traceback
        traceback.print_exc()   # dans le journal si --journal
        return 9


def _run(args: argparse.Namespace) -> int:
    if not check_python():
        print("axeos-cockpit demande Python 3.10 ou plus récent.", file=sys.stderr)
        return 1
    if not 1 <= args.port <= 65535:
        print("Port invalide (1 à 65535).", file=sys.stderr)
        return 2
    if args.public_port is not None and not 1 <= args.public_port <= 65535:
        print("Port public invalide (1 à 65535).", file=sys.stderr)
        return 2
    script = Path(__file__).resolve()
    if args.raccourci:
        try:
            # Le raccourci garde les options données ici : --port et --config (axeos D-021).
            extra: list[str] = []
            if args.port != DEFAULT_PORT:
                extra += ["--port", str(args.port)]
            if args.config:
                extra += ["--config", str(Path(args.config).expanduser().resolve())]
            files = create_shortcuts(script, Path(sys.executable), Path.home(), extra_args=extra)
        except (OSError, ValueError) as e:
            print(f"Raccourci impossible à créer ({e}).", file=sys.stderr)
            return 5
        for f in files:
            print(f"Raccourci créé : {f}")
        print(f"Il ouvrira le cockpit sur http://127.0.0.1:{args.port}/")
        return 0
    config_path = Path(args.config).expanduser() if args.config else script.parent / DEFAULT_CONFIG
    try:
        cockpit = Cockpit(config_path)
    except ConfigError as e:
        print(f"Configuration : {e}", file=sys.stderr)
        return 3
    cockpit.allow_shutdown = not args.no_shutdown
    try:
        server = make_server(cockpit, args.host, args.port, verbose=args.verbose, public_port=args.public_port)
    except OSError as e:
        if cockpit_already_running(args.port):
            print(f"Le cockpit tourne déjà : http://127.0.0.1:{args.port}/")
            if not args.no_browser:
                open_browser(f"http://127.0.0.1:{args.port}/")
            return 0
        print(f"Impossible d'écouter sur {args.host}:{args.port} ({e}). Port déjà pris ? Essayez --port.",
              file=sys.stderr)
        return 4

    url_host = "127.0.0.1" if args.host in ("0.0.0.0", "") else args.host  # noqa: S104 — comparaison, pas d'écoute
    url = f"http://{url_host}:{args.port}/"
    print(f"axeos-cockpit {__version__}")
    print(f"Configuration : {cockpit.config_path.resolve()} ({len(cockpit.config['miners'])} mineur(s))")
    print(f"Cockpit       : {url}")
    if not is_loopback(args.host):
        print("ATTENTION : le cockpit est joignable depuis votre réseau. Toute personne de ce réseau qui ouvre "
              "la page peut reconfigurer vos mineurs. Préférez l'écoute locale par défaut.", file=sys.stderr)
    print("Pour arrêter : bouton « Arrêter » de la page, ou Ctrl+C ici." if cockpit.allow_shutdown
          else "Ctrl+C pour arrêter.")

    poller = threading.Thread(target=cockpit.poll_forever, daemon=True)
    poller.start()
    if not args.no_browser:
        threading.Timer(0.6, open_browser, args=(url,)).start()
    try:
        server.serve_forever(poll_interval=0.5)
        if cockpit.shutdown_requested.is_set():
            print("Arrêté depuis la page.")
    except KeyboardInterrupt:
        print("\nArrêt.")
    finally:
        cockpit.stop.set()
        server.server_close()
        if cockpit.history:
            cockpit.history.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
