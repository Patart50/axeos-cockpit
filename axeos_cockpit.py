#!/usr/bin/env python3
"""axeos-cockpit : gestion locale des pools de mineurs AxeOS.

Un seul fichier, bibliothèque standard uniquement (axeos D-002).
Le serveur écoute sur cette machine, sert la page du cockpit et ne parle
qu'aux mineurs déclarés (axeos D-006). Sécurité : docs/SPEC.md, § 8.

Licence AGPL-3.0. Créé par Arnaud (Patart50) : https://github.com/Patart50
"""

from __future__ import annotations

import argparse
import http.server
import ipaddress
import json
import os
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

__version__ = "0.2.2"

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
    return {"version": CONFIG_VERSION, "miners": [], "pools": []}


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
    cfg["pools"] = [p for p in (raw.get("pools") or []) if isinstance(p, dict)]  # J2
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


# ======================== ÉTAT DU COCKPIT ========================
class Cockpit:
    def __init__(self, config_path: Path, fetch=fetch_info):
        self.config_path = config_path
        self.config = load_config(config_path)
        self.status: dict[str, dict] = {}
        self.lock = threading.RLock()
        self.token = secrets.token_urlsafe(32)
        self.fetch = fetch
        self.stop = threading.Event()
        self.allow_shutdown = True
        self.shutdown_requested = threading.Event()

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

    def delete_miner(self, mid: str) -> tuple[int, dict]:
        with self.lock:
            existing = self.find(mid)
            if not existing:
                return 404, {"error": "Mineur inconnu."}
            self.config["miners"].remove(existing)
            self.status.pop(mid, None)
            self._save()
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
            if self.find(m["id"]) and self.find(m["id"])["host"] == m["host"]:
                self.status[m["id"]] = entry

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
            self.stop.wait(max(0.5, interval - (time.monotonic() - started)))

    def state(self) -> dict:
        with self.lock:
            miners = [{**m, "status": self.status.get(m["id"])} for m in self.config["miners"]]
            pools = [dict(p) for p in self.config["pools"]]
        return {"version": __version__, "poll_interval": POLL_INTERVAL, "miners": miners, "pools": pools,
                "can_shutdown": self.allow_shutdown, "now": time.time()}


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
            if path == "/api/state":
                return self._json(200, self.cockpit.state())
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
        if method == "POST" and path == "/api/miners/test":
            status, out = c.test_host(data)
        elif method == "POST" and path == "/api/miners":
            status, out = c.add_miner(data)
        elif method == "POST" and path == "/api/miners/order":
            status, out = c.reorder(data)
        elif method == "PUT" and m:
            status, out = c.update_miner(m.group(1), data)
        elif method == "DELETE" and m:
            status, out = c.delete_miner(m.group(1))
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
