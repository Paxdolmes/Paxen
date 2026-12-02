"""Fitting the 5 GB disk without losing accuracy: the database keeps a few days, training reads the rest from the
history store and gets exactly the same samples; buses are shown live only and their stored history goes."""
from datetime import datetime, timedelta, timezone

import pytest

from paxen import evaluate, history
from paxen.archive import LocalArchive
from paxen.db import AppSecret, DaySample, ExportedDay, ObservedArrival, Prediction, WatchedStop

NOW = datetime(2026, 11, 12, 9, 0, tzinfo=timezone.utc)  # London = UTC in November
DAYS = [datetime(2026, 11, d, 6, 0, tzinfo=timezone.utc) for d in (9, 10, 11)]


def a_day(session, start, n=60):
    """A busy-ish day on two lines: measured (Trackernet) and inferred arrivals, a train whose arrival falls after
    midnight, a placeholder id, and a bus that must never be used."""
    rows = []
    for i in range(n):
        t = (start + timedelta(seconds=40 * i)).replace(tzinfo=None)
        line, stop, method = (("district", "940GZZLUFBY", "trackernet") if i % 3 else
                              ("victoria", "940GZZLUWWL", "inferred"))
        veh = "000" if i % 17 == 0 else f"{start.day}{i:03d}"
        for tts in (600, 240, 90):  # three snapshots of the same train as it comes in
            polled = t + timedelta(seconds=600 - tts)
            rows.append(Prediction(source="tfl", polled_at=polled, stop_id=stop, line_id=line, mode="tube",
                                   vehicle_id=veh, expected_arrival=t + timedelta(seconds=600 + (i % 5) * 7),
                                   tts_s=tts, platform="Eastbound - Platform 1", direction="eastbound"))
        arrived = t + timedelta(seconds=600 + (i % 7) * 11)
        rows.append(ObservedArrival(source="tfl", stop_id=stop, line_id=line, vehicle_id=veh, direction="eastbound",
                                    arrived_at=arrived, earliest=arrived, latest=arrived, method=method,
                                    quality=1.0 if method == "trackernet" else 0.6))
    late = (start.replace(hour=23, minute=50)).replace(tzinfo=None)  # its train arrives after midnight
    rows.append(Prediction(source="tfl", polled_at=late, stop_id="940GZZLUFBY", line_id="district", mode="tube",
                           vehicle_id="late", expected_arrival=late + timedelta(minutes=15), tts_s=900,
                           platform="Eastbound - Platform 1", direction="eastbound"))
    rows.append(ObservedArrival(source="tfl", stop_id="940GZZLUFBY", line_id="district", vehicle_id="late",
                                direction="eastbound", arrived_at=late + timedelta(minutes=16),
                                earliest=late, latest=late, method="trackernet", quality=1.0))
    bus = start.replace(tzinfo=None) + timedelta(hours=2)
    rows.append(Prediction(source="tfl", polled_at=bus, stop_id="490000077A", line_id="25", mode="bus",
                           vehicle_id="LX11", expected_arrival=bus + timedelta(minutes=5), tts_s=300,
                           direction="outbound"))
    rows.append(ObservedArrival(source="tfl", stop_id="490000077A", line_id="25", vehicle_id="LX11",
                                direction="outbound", arrived_at=bus + timedelta(minutes=6),
                                earliest=bus, latest=bus, method="inferred", quality=0.6))
    session.add_all(rows)
    session.commit()


def key(samples):
    return [(x.polled_at, x.line_id, x.stop_id, x.lead_s, x.error_s, x.method, x.event) for x in samples]


@pytest.fixture
def three_days(session, tmp_path, monkeypatch):
    # a small per-day sample, so days are really thinned to 1 in `stride` (as the full network's are)
    monkeypatch.setattr(evaluate, "MAX_PER_DAY", 20)
    monkeypatch.setattr(evaluate, "PRESAMPLE", 2)
    monkeypatch.setenv("PAXEN_HISTORY_CACHE", str(tmp_path / "cache"))
    for d in DAYS:
        a_day(session, d)
    archive = LocalArchive(str(tmp_path / "store"))
    history.export_pending(session, "tfl", NOW, archive)
    evaluate.thin_history(session, "tfl", NOW, pause_s=0, exported=history.exported_days(session, "tfl"))
    return archive


def test_training_reads_the_same_samples_once_days_leave_the_database(session, three_days):
    archive = three_days
    assert {r.day for r in session.query(DaySample).filter(DaySample.thinned.is_(True))} == {"2026-11-09",
                                                                                             "2026-11-10"}
    assert all(r.stride > 1 for r in session.query(DaySample).filter(DaySample.thinned.is_(True)))
    before = {m: evaluate.load_daily(session, "tfl", m, archive=archive) for m in (None, ("trackernet",))}
    assert len({x.day for x in before[None]}) == 3 and len(before[None]) >= 30
    assert {x.method for x in before[None]} == {"trackernet", "inferred"}
    assert not any(x.stop_id.startswith("490") for x in before[None])  # buses never trained on

    out = history.drop_exported(session, "tfl", NOW, keep_days=1, pause_s=0, archive=archive)
    assert out["days"] == ["2026-11-09", "2026-11-10"]
    assert session.query(Prediction).filter(Prediction.polled_at < datetime(2026, 11, 11)).count() == 0
    for day in out["days"]:  # each day's training sample went to the store first
        assert archive.exists(history.key_for("tfl", "predictions_sample", day))
    assert [w for *_, w in evaluate.training_days(session, "tfl", archive)] == ["store", "store", "db"]

    after = {m: evaluate.load_daily(session, "tfl", m, archive=archive) for m in (None, ("trackernet",))}
    for m in before:
        assert key(after[m]) == key(before[m])  # exactly what training read before

    # without the sample file, the whole day from the store gives the same sample too
    (archive.root / history.key_for("tfl", "predictions_sample", "2026-11-09")).unlink()
    assert key(evaluate.load_daily(session, "tfl", None, archive=archive)) == key(before[None])


def test_a_day_the_store_cant_read_is_left_out_not_fatal(session, three_days):
    archive = three_days
    history.drop_exported(session, "tfl", NOW, keep_days=1, pause_s=0, archive=archive)
    for f in archive.root.rglob("2026-11-09.parquet"):
        f.unlink()
    days = {x.day for x in evaluate.load_daily(session, "tfl", None, archive=archive)}
    assert days == {"2026-11-10", "2026-11-11"}


def test_the_database_keeps_three_days_unless_told_otherwise(monkeypatch):
    monkeypatch.delenv("PAXEN_DB_KEEP_DAYS", raising=False)
    assert history.db_keep_days() == 3
    monkeypatch.setenv("PAXEN_DB_KEEP_DAYS", "0")  # used to mean "keep everything": the disk can't
    assert history.db_keep_days() == 3
    monkeypatch.setenv("PAXEN_DB_KEEP_DAYS", "7")
    assert history.db_keep_days() == 7


def test_training_reads_at_most_the_most_recent_days(session, three_days, monkeypatch):
    monkeypatch.setattr(evaluate, "TRAIN_MAX_DAYS", 2)
    history.drop_exported(session, "tfl", NOW, keep_days=1, pause_s=0, archive=three_days)
    assert [str(a.date()) for a, *_ in evaluate.training_days(session, "tfl", three_days)] == ["2026-11-10",
                                                                                             "2026-11-11"]


# ------------------------------------------------------------------ buses: live only
def test_buses_are_never_recorded(session):
    from paxen.domain import Arrival
    from paxen.providers.base import FetchResult
    from paxen.recorder import record_once, storable

    t = NOW
    bus = Arrival("LX11", "490000077A", "Stop K", "25", "25", "bus", "outbound", "Oxford Circus", t, 300, t)
    train = Arrival("201", "940GZZLUFBY", "Fulham Broadway", "district", "District", "tube", "eastbound",
                    "Upminster", t, 300, t)
    assert not storable(bus) and storable(train)

    polled = []

    class Provider:
        name = "tfl"

        def line_statuses(self, now, line_ids=None):
            return FetchResult([], "[]", "/Line/Mode/tube/Status", 200, 5)

        def arrivals(self, stop_id, now, max_age_s=0):
            polled.append(stop_id)
            return FetchResult([bus, train], "[]", f"/StopPoint/{stop_id}/Arrivals", 200, 5)

    session.add_all([WatchedStop(stop_id="490000077A", last_needed_at=t.replace(tzinfo=None)),
                     WatchedStop(stop_id="940GZZLUFBY", last_needed_at=t.replace(tzinfo=None))])
    session.commit()
    record_once(session, Provider(), t, modes=[])
    assert polled == ["940GZZLUFBY"]  # the bus stop isn't polled at all
    assert {p.mode for p in session.query(Prediction)} == {"tube"}


def test_bus_modes_cant_be_switched_back_on(monkeypatch):
    from paxen.config import Settings

    monkeypatch.setenv("PAXEN_RECORD_MODES", "tube,bus")
    assert Settings().record_modes == ["tube"]


def test_the_stored_bus_history_is_removed_once(session, tmp_path):
    for d in DAYS:
        a_day(session, d, n=6)
    archive = LocalArchive(str(tmp_path / "store"))
    for day, names in (("2026-11-09", ["mode-bus-080000", "road_disruptions-081500", "stops-080000"]),
                       ("2026-11-10", ["mode-bus-090000", "trackernet-090000"])):
        for n in names:
            archive.put(f"raw/tfl/{day}/08/{n}.json.gz", b"x")
    out = history.remove_bus_history(session, "tfl", archive, pause_s=0, max_days=1)
    assert out["database_rows"] == 6  # three bus predictions and three bus arrivals
    assert session.query(Prediction).filter(Prediction.mode == "bus").count() == 0
    assert session.query(ObservedArrival).filter(ObservedArrival.stop_id.startswith("490")).count() == 0
    assert session.query(Prediction).count() > 0  # trains untouched
    assert out["archive_days"] == ["2026-11-09"] and out["archive_objects"] == 2  # one day per run (max_days)
    assert archive.list_keys("raw/tfl/2026-11-09/") == ["raw/tfl/2026-11-09/08/stops-080000.json.gz"]
    again = history.remove_bus_history(session, "tfl", archive, pause_s=0, max_days=1)
    assert "database_rows" not in again and again["archive_days"] == ["2026-11-10"]
    assert archive.list_keys("raw/tfl/2026-11-10/") == ["raw/tfl/2026-11-10/08/trackernet-090000.json.gz"]
    history.remove_bus_history(session, "tfl", archive, pause_s=0, max_days=1)
    import json

    state = json.loads(session.get(AppSecret, history.BUS_HISTORY).value)
    assert state["database_done"] and state["archive_done"] and state["archive_objects"] == 3
    assert history.remove_bus_history(session, "tfl", archive, pause_s=0) == {}  # finished: nothing more to do
    assert session.query(ExportedDay).count() == 0  # (nothing else touched)


# ------------------------------------------------------------------ a nearly full disk (Postgres only)
def test_tables_holding_only_safe_old_days_are_emptied_in_one_go(session, three_days):
    """Recovering a full disk: everything left in the database is old and safely stored, so the tables are emptied
    with TRUNCATE (instant, almost no write-ahead log) after the training samples are saved; training still reads
    exactly the same samples."""
    if session.get_bind().dialect.name != "postgresql":
        pytest.skip("TRUNCATE is used on Postgres only")
    archive = three_days
    before = evaluate.load_daily(session, "tfl", None, archive=archive)
    later = datetime(2026, 11, 20, 9, 0, tzinfo=timezone.utc)  # every recorded day is now older than 3 days
    out = history.drop_exported(session, "tfl", later, keep_days=3, archive=archive)
    # predictions: all old and stored, so emptied at once. Arrivals: the last day's late train arrived at 00:06 on
    # a day not in the store yet, so that table is cleared day by day instead and the late arrival stays.
    assert out["emptied"] == ["predictions"]
    assert out["days"] == ["2026-11-09", "2026-11-10", "2026-11-11"] and out["deleted"] > 0
    assert session.query(Prediction).count() == 0
    assert [a.vehicle_id for a in session.query(ObservedArrival)] == ["late"]
    assert key(evaluate.load_daily(session, "tfl", None, archive=archive)) == key(before)
    assert history.vacuum(session)  # paced VACUUM runs (autocommit) without error


def test_a_table_with_any_recent_or_unsafe_row_is_not_emptied(session, three_days):
    if session.get_bind().dialect.name != "postgresql":
        pytest.skip("TRUNCATE is used on Postgres only")
    a_day(session, datetime(2026, 11, 12, 6, 0, tzinfo=timezone.utc), n=3)  # today: not in the store yet
    out = history.drop_exported(session, "tfl", NOW, keep_days=1, pause_s=0, archive=three_days)
    assert out["emptied"] == [] and out["days"] == ["2026-11-09", "2026-11-10"]
    assert session.query(Prediction).filter(Prediction.polled_at >= datetime(2026, 11, 11)).count() > 0
