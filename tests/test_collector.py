"""Tests use a fake source shaped like ViaggiaTreno responses (synthetic data, no network)."""

from datetime import datetime, timezone

from trenocast.collector import BOLOGNA_CENTRALE, BOLOGNA_CENTRALE_AV, MILANO_CENTRALE, poll_once
from trenocast.storage import Store
from trenocast.viaggiatreno import format_query_time, parse_board, parse_stops, serves_in_order

MIDNIGHT = 1_797_462_000_000  # 17 Dec 2026 00:00 Rome: what dataPartenzaTreno really holds
T0 = MIDNIGHT + 17 * 3_600_000  # 17:00, the scheduled departure (orarioPartenza)


def board_row(number, origin="S05043", dep_ms=MIDNIGHT, dest="MILANO CENTRALE"):
    return {
        "numeroTreno": number,
        "categoriaDescrizione": " FR ",
        "codOrigine": origin,
        "dataPartenzaTreno": dep_ms,
        "destinazione": dest,
        "orarioPartenza": T0,
        "ritardo": 3,
    }


def stop(sid, name, seq, arr=None, actual_arr=None, delay=0):
    return {
        "id": sid,
        "stazione": name,
        "progressivo": seq,
        "arrivo_teorico": arr,
        "arrivoReale": actual_arr,
        "partenza_teorica": arr,
        "partenzaReale": actual_arr,
        "ritardoArrivo": delay,
        "ritardoPartenza": delay,
    }


class FakeSource:
    def __init__(self):
        self.boards = {BOLOGNA_CENTRALE: [board_row(9525), board_row(2100, dest="PIACENZA")], MILANO_CENTRALE: []}
        self.status = {
            9525: {"fermate": [stop("S05043", "BOLOGNA C.LE", 1, T0), stop("S01700", "MILANO C.LE", 2, T0 + 3_600_000)]},
            2100: {"fermate": [stop("S05043", "BOLOGNA C.LE", 1, T0), stop("S05001", "PIACENZA", 2, T0 + 5_000_000)]},
        }

    def departures(self, station_id, when):
        return self.boards[station_id]

    def train_status(self, origin_code, number, departure_ms):
        return self.status[number]


def test_format_query_time_uses_rome_offset():
    winter = datetime(2026, 12, 17, 16, 10, tzinfo=timezone.utc)
    summer = datetime(2026, 7, 1, 16, 10, tzinfo=timezone.utc)
    assert format_query_time(winter) == "Thu Dec 17 2026 17:10:00 GMT+0100"
    assert format_query_time(summer) == "Wed Jul 01 2026 18:10:00 GMT+0200"


def test_parse_board_skips_malformed_rows():
    deps = parse_board([board_row(9525), {"numeroTreno": "x"}])
    assert [d.number for d in deps] == [9525]
    assert deps[0].category == "FR"
    assert deps[0].key == f"S05043|9525|{MIDNIGHT}"
    assert deps[0].scheduled_ms == T0


def test_serves_in_order():
    stops = parse_stops(FakeSource().status[9525])
    assert serves_in_order(stops, BOLOGNA_CENTRALE, MILANO_CENTRALE)
    assert not serves_in_order(stops, MILANO_CENTRALE, BOLOGNA_CENTRALE)


def test_poll_keeps_only_corridor_trains(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    src = FakeSource()
    now = datetime.fromtimestamp((T0 + 600_000) / 1000, timezone.utc)

    r = poll_once(src, store, now)
    assert r.errors == 0 and r.snapshots == 1
    s = store.stats()
    assert s["trains_total"] == 2 and s["trains_on_corridor"] == 1

    # Unchanged status: no duplicate snapshot; off-corridor train no longer polled.
    r2 = poll_once(src, store, now)
    assert r2.snapshots == 0 and r2.trains_seen == 1

    # Train arrives: snapshot stored and train marked finished.
    src.status[9525]["fermate"][-1]["arrivoReale"] = T0 + 3_900_000
    r3 = poll_once(src, store, now)
    assert r3.snapshots == 1
    assert store.stats()["trains_finished"] == 1
    assert poll_once(src, store, now).trains_seen == 0


def test_poll_survives_source_errors(tmp_path):
    class Broken(FakeSource):
        def departures(self, station_id, when):
            raise OSError("403 Access Denied")

    r = poll_once(Broken(), Store(tmp_path / "t.sqlite"), datetime.now(timezone.utc))
    assert r.errors == 2 and r.trains_seen == 0


def test_evening_trains_are_polled_although_run_id_is_midnight(tmp_path):
    """Regression: dataPartenzaTreno is midnight, so filtering on it dropped every train after 08:00."""
    store = Store(tmp_path / "t.sqlite")
    evening = datetime.fromtimestamp((T0 + 3_000_000) / 1000, timezone.utc)  # 17:50, >8h after midnight
    assert poll_once(FakeSource(), store, evening).snapshots == 1


def test_old_database_gets_scheduled_column(tmp_path):
    import sqlite3

    path = tmp_path / "old.sqlite"
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE trains (train_key TEXT PRIMARY KEY, number INTEGER NOT NULL, category TEXT, origin_code TEXT NOT NULL,"
        " departure_ms INTEGER NOT NULL, destination TEXT, on_corridor INTEGER, finished INTEGER NOT NULL DEFAULT 0,"
        " first_seen_ms INTEGER NOT NULL)"
    )
    db.execute(f"INSERT INTO trains VALUES ('S05043|9525|{MIDNIGHT}', 9525, 'FR', 'S05043', {MIDNIGHT}, 'MILANO', NULL, 0, 1)")
    db.commit()
    db.close()
    store = Store(path)
    evening = datetime.fromtimestamp((T0 + 3_000_000) / 1000, timezone.utc)
    assert poll_once(FakeSource(), store, evening).snapshots == 1


def test_frecciarossa_via_bologna_av_platforms_counts(tmp_path):
    """Regression: most Frecciarossas stop at BOLOGNA C.LE/AV (S05046), not S05043."""
    src = FakeSource()
    src.boards[BOLOGNA_CENTRALE] = [board_row(9610, origin="S08409", dest="MILANO CENTRALE")]
    src.status[9610] = {
        "fermate": [
            stop("S08409", "ROMA TERMINI", 1, T0 - 7_000_000),
            stop(BOLOGNA_CENTRALE_AV, "BOLOGNA C.LE/AV", 2, T0),
            stop("S01700", "MILANO C.LE", 3, T0 + 3_600_000),
        ]
    }
    store = Store(tmp_path / "t.sqlite")
    assert poll_once(src, store, datetime.fromtimestamp((T0 + 600_000) / 1000, timezone.utc)).snapshots == 1
    assert store.stats()["trains_on_corridor"] == 1


def test_empty_stop_list_does_not_mark_off_route(tmp_path):
    src = FakeSource()
    src.status[9525] = {"fermate": []}
    store = Store(tmp_path / "t.sqlite")
    now = datetime.fromtimestamp((T0 + 600_000) / 1000, timezone.utc)
    poll_once(src, store, now)
    row = store.db.execute("SELECT on_corridor FROM trains WHERE number = 9525").fetchone()
    assert row[0] is None


def test_upgrade_rechecks_trains_marked_off_route(tmp_path):
    path = tmp_path / "t.sqlite"
    store = Store(path)
    store.db.execute("PRAGMA user_version = 1")
    store.add_train(parse_board([board_row(9610)])[0], 1)
    store.mark(f"S05043|9610|{MIDNIGHT}", on_corridor=False)
    store.commit()
    store.close()
    store = Store(path)
    assert store.db.execute("SELECT on_corridor FROM trains").fetchone()[0] is None
