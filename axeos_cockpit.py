#!/usr/bin/env python3
"""axeos-cockpit : gestion locale des pools de mineurs AxeOS.

Un seul fichier, bibliothèque standard uniquement (axeos D-002).
Jalon J0 : squelette. Le serveur, le paramétrage et la lecture d'état
arrivent au jalon J1 (docs/SPEC.md, § 12).

Licence AGPL-3.0. Créé par Arnaud (Patart50) : https://github.com/Patart50
"""

from __future__ import annotations

import argparse
import sys

__version__ = "0.0.1"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8090
DEFAULT_CONFIG = "config.json"
MIN_PYTHON = (3, 10)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="axeos_cockpit.py",
        description="Cockpit local pour gérer les pools de vos mineurs AxeOS.",
    )
    parser.add_argument("--host", default=DEFAULT_HOST,
                        help=f"adresse d'écoute (défaut : {DEFAULT_HOST}, cette machine seulement)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help=f"port d'écoute (défaut : {DEFAULT_PORT})")
    parser.add_argument("--config", default=DEFAULT_CONFIG,
                        help=f"fichier de configuration (défaut : {DEFAULT_CONFIG})")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def check_python(version: tuple[int, ...] = sys.version_info[:2]) -> bool:
    return tuple(version[:2]) >= MIN_PYTHON


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not check_python():
        print("axeos-cockpit demande Python 3.10 ou plus récent.", file=sys.stderr)
        return 1
    if not 1 <= args.port <= 65535:
        print("Port invalide (1 à 65535).", file=sys.stderr)
        return 2
    print(f"axeos-cockpit {__version__} : squelette J0, le serveur arrive au jalon J1.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
