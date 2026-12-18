"""One polling pass: find corridor trains, then snapshot every active one."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol

from .storage import Store
from .viaggiatreno import is_finished, parse_board, parse_stops, serves_in_order

log = logging.getLogger("trenocast")

# Station codes on ViaggiaTreno. Bologna has two: the surface station and the
# underground high-speed platforms ("BOLOGNA C.LE/AV"), used by most Frecciarossas.
BOLOGNA_CENTRALE = "S05043"
BOLOGNA_CENTRALE_AV = "S05046"
MILANO_CENTRALE = "S01700"

BOARDS = [BOLOGNA_CENTRALE, MILANO_CENTRALE]  # departure boards to read
BOLOGNA = frozenset({BOLOGNA_CENTRALE, BOLOGNA_CENTRALE_AV})
MILANO = frozenset({MILANO_CENTRALE})

# Each direction: (stops in the first group, then later in the second).
CORRIDOR = [(BOLOGNA, MILANO), (MILANO, BOLOGNA)]


class Source(Protocol):
    def departures(self, station_id: str, when: datetime) -> list[dict[str, Any]]: ...
    def train_status(self, origin_code: str, number: int, departure_ms: int) -> dict[str, Any] | None: ...


@dataclass
class PollResult:
    trains_seen: int = 0
    snapshots: int = 0
    errors: int = 0


def _ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def poll_once(source: Source, store: Store, now: datetime | None = None) -> PollResult:
    now = now or datetime.now(timezone.utc)
    now_ms = _ms(now)
    result = PollResult()

    # 1. Discover trains leaving either end of the corridor.
    for board_station in BOARDS:
        try:
            for dep in parse_board(source.departures(board_station, now)):
                store.add_train(dep, now_ms)
        except (OSError, ValueError) as exc:  # network errors, HTML error pages, bad JSON
            result.errors += 1
            log.warning("departures %s failed: %s", board_station, exc)

    # 2. Snapshot every active train.
    for train_key, origin_code, number, dep_ms in store.active_trains(now_ms):
        try:
            status = source.train_status(origin_code, number, dep_ms)
        except (OSError, ValueError) as exc:
            result.errors += 1
            log.warning("status %s failed: %s", train_key, exc)
            continue
        if not status:
            continue
        result.trains_seen += 1
        stops = parse_stops(status)
        if not stops:
            continue  # no stop list yet: decide on a later poll instead of marking off-route
        on_corridor = any(serves_in_order(stops, a, b) for a, b in CORRIDOR)
        store.mark(train_key, on_corridor=on_corridor)
        if not on_corridor:
            continue
        if store.add_snapshot(train_key, now_ms, status):
            result.snapshots += 1
        store.upsert_stops(train_key, stops, now_ms)
        if is_finished(stops):
            store.mark(train_key, finished=True)

    store.log_poll(now_ms, _ms(datetime.now(timezone.utc)), result.trains_seen, result.snapshots, result.errors)
    store.commit()
    return result
