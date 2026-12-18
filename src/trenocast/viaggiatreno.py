"""Minimal client for the public ViaggiaTreno live-status service (FS / RFI).

The endpoints are undocumented and used by many open source projects. They can
change without notice, so every response is stored raw as well as parsed.
FS reserves rights over this content: keep raw data private, publish only
aggregates and models.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

# The https address only redirects (301) to plain http, so call http directly.
BASE_URL = "http://www.viaggiatreno.it/infomobilita/resteasy/viaggiatreno"
ROME = ZoneInfo("Europe/Rome")
USER_AGENT = "TrenoCast/0.1 (research collector; low request rate)"


def format_query_time(when: datetime) -> str:
    """Format a time the way ViaggiaTreno expects, e.g. 'Thu Dec 17 2026 17:10:00 GMT+0100'."""
    local = when.astimezone(ROME)
    offset = local.strftime("%z")  # +0100 or +0200
    return local.strftime("%a %b %d %Y %H:%M:%S") + f" GMT{offset}"


@dataclass(frozen=True)
class Departure:
    number: int
    category: str
    origin_code: str
    departure_ms: int  # dataPartenzaTreno: midnight of the travel day, used to identify the run
    destination: str
    delay_min: int | None
    scheduled_ms: int  # orarioPartenza: scheduled departure from the board's station

    @property
    def key(self) -> str:
        return f"{self.origin_code}|{self.number}|{self.departure_ms}"


def parse_board(items: list[dict[str, Any]]) -> list[Departure]:
    """Parse a 'partenze' or 'arrivi' board into Departure records."""
    out: list[Departure] = []
    for item in items:
        try:
            out.append(
                Departure(
                    number=int(item["numeroTreno"]),
                    category=(item.get("categoriaDescrizione") or item.get("categoria") or "").strip(),
                    origin_code=str(item["codOrigine"]),
                    departure_ms=int(item["dataPartenzaTreno"]),
                    destination=(item.get("destinazione") or item.get("origine") or "").strip(),
                    delay_min=item.get("ritardo"),
                    scheduled_ms=int(item.get("orarioPartenza") or item.get("orarioArrivo") or item["dataPartenzaTreno"]),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue  # skip malformed rows rather than fail the whole poll
    return out


@dataclass(frozen=True)
class StopEvent:
    seq: int
    station_id: str
    station_name: str
    sched_arr_ms: int | None
    actual_arr_ms: int | None
    sched_dep_ms: int | None
    actual_dep_ms: int | None
    delay_arr_min: int | None
    delay_dep_min: int | None


def parse_stops(status: dict[str, Any]) -> list[StopEvent]:
    """Parse the 'fermate' list of an andamentoTreno response."""
    stops: list[StopEvent] = []
    for i, f in enumerate(status.get("fermate") or []):
        stops.append(
            StopEvent(
                seq=int(f.get("progressivo") or i),
                station_id=str(f.get("id", "")),
                station_name=(f.get("stazione") or "").strip(),
                sched_arr_ms=f.get("arrivo_teorico"),
                actual_arr_ms=f.get("arrivoReale") or f.get("arrivo_reale"),
                sched_dep_ms=f.get("partenza_teorica"),
                actual_dep_ms=f.get("partenzaReale") or f.get("partenza_reale"),
                delay_arr_min=f.get("ritardoArrivo"),
                delay_dep_min=f.get("ritardoPartenza"),
            )
        )
    return stops


def serves_in_order(stops: list[StopEvent], first: str | Iterable[str], then: str | Iterable[str]) -> bool:
    """True if the train stops at a station in `first` and later at one in `then`."""
    first_ids = {first} if isinstance(first, str) else set(first)
    then_ids = {then} if isinstance(then, str) else set(then)
    ids = [s.station_id for s in stops]
    firsts = [i for i, sid in enumerate(ids) if sid in first_ids]
    thens = [i for i, sid in enumerate(ids) if sid in then_ids]
    return bool(firsts and thens) and min(firsts) < max(thens)


def is_finished(stops: list[StopEvent]) -> bool:
    return bool(stops) and stops[-1].actual_arr_ms is not None


class Client:
    def __init__(self, base_url: str = BASE_URL, pause_s: float = 0.5, timeout_s: float = 20.0):
        self.base_url = base_url
        self.pause_s = pause_s
        self.timeout_s = timeout_s

    def _get(self, path: str) -> Any:
        url = f"{self.base_url}/{path}"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            body = resp.read().decode("utf-8")
        time.sleep(self.pause_s)
        return json.loads(body) if body.strip() else None

    def departures(self, station_id: str, when: datetime) -> list[dict[str, Any]]:
        return self._get(f"partenze/{station_id}/{urllib.parse.quote(format_query_time(when))}") or []

    def train_status(self, origin_code: str, number: int, departure_ms: int) -> dict[str, Any] | None:
        return self._get(f"andamentoTreno/{origin_code}/{number}/{departure_ms}")
