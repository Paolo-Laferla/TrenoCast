"""Command line: `python -m trenocast collect` or `python -m trenocast stats`."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .collector import poll_once
from .storage import Store
from .viaggiatreno import Client

log = logging.getLogger("trenocast")


def default_db() -> Path:
    """Where the database lives unless --db is given.

    On macOS it is kept in ~/Library/Application Support/TrenoCast, because macOS
    blocks background jobs from reading ~/Documents, ~/Desktop and ~/Downloads.
    TRENOCAST_DB overrides it; elsewhere it is ./data/trenocast.sqlite.
    """
    if env := os.environ.get("TRENOCAST_DB"):
        return Path(env).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "TrenoCast" / "data" / "trenocast.sqlite"
    return Path("data/trenocast.sqlite")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="trenocast")
    parser.add_argument("--db", type=Path, default=default_db(), help=f"SQLite file (default: {default_db()})")
    sub = parser.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect", help="poll ViaggiaTreno for Bologna-Milano trains")
    c.add_argument("--loop", type=int, metavar="SECONDS", help="keep polling every N seconds instead of once")
    sub.add_parser("stats", help="print what has been collected so far")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    store = Store(args.db)
    try:
        if args.cmd == "stats":
            s = store.stats()
            if s["last_poll_ms"]:
                s["last_poll"] = datetime.fromtimestamp(s["last_poll_ms"] / 1000, timezone.utc).isoformat()
            print(json.dumps(s, indent=2))
            return 0
        client = Client()
        while True:
            r = poll_once(client, store)
            log.info("poll done: %d trains, %d new snapshots, %d errors", r.trains_seen, r.snapshots, r.errors)
            if not args.loop:
                return 1 if r.errors and not r.trains_seen else 0
            time.sleep(args.loop)
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
