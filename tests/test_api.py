import io
import json
import sqlite3
import time
import zipfile

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import app
from dsp import LABELS, SHORT, Settings
from maintenance import run
from storage import Store

BASE = "/api/v1/"
HEAD = {"X-Station": "1"}


def sample(store, c, age=0, label=LABELS[1], media=(b"png", None, None)):
    event = dict(
        offset=0,
        duration=0.5,
        max_snr=27,
        mean_snr=21,
        frequency=143050001,
        doppler=1,
        slope=2,
        classification=label,
        confidence=None,
        trace=[[0, 1, 25], [0.2, 2, 27]],
    )
    return store.save(time.time() - age, event, media, c)


def test_separated_sources_and_reviews(tmp_path):
    path = tmp_path / "station.db"
    s = Store(path)
    c = Settings()
    ids = [
        sample(s.for_source(source), Settings(source=source))
        for source in ("demo", "tcp", "replay")
    ]
    with TestClient(app.create(path, False), headers=HEAD) as client:
        for i, source in enumerate(("demo", "tcp", "replay")):
            assert (
                client.put(BASE + "settings", json={"source": source}).status_code
                == 200
            )
            assert [r["id"] for r in client.get(BASE + "events").json()] == [ids[i]]
            assert client.get(BASE + "events/" + ids[(i + 1) % 3]).status_code == 404
            assert client.get(BASE + "events/" + ids[i]).json()["trace"][1][2] == 27
        client.put(BASE + "settings", json=c.model_dump())
        url = BASE + "events/" + ids[0]
        assert client.patch(url, json={"favorite": True, "notes": " =99+12"}).json()[
            "favorite"
        ]
        assert (
            client.patch(url, json={"classification": "Unknown"}).json()["notes"]
            == " =99+12"
        )
        assert (
            client.patch(url, json={"favorite": False, "unknown": 0}).status_code == 422
        )
        assert client.patch(url, json={"notes": "x" * 4001}).status_code == 422
        assert "' =99+12" in client.get(BASE + "events?format=csv").text
        assert (
            client.get(
                BASE
                + "events?q=99&reviewed=true&favorite=true&min_duration=0.4&max_doppler=2"
            ).json()[0]["id"]
            == ids[0]
        )
        for query in (
            "favorite=false",
            "reviewed=false",
            "min_snr=100&snr=30",
            "min_doppler=10",
            "max_duration=0.4",
            "after=2098-01-01",
            "before=2000-01-01",
        ):
            assert client.get(BASE + "events?" + query).json() == []
        assert client.get(BASE + "events?sort=review").status_code == 422
        assert client.get(BASE + "stats/yearly").json()[0]["confirmed"] == 0


def test_access_controls(tmp_path, monkeypatch):
    monkeypatch.setenv("STATION_PASSWORD", "test-only")
    with TestClient(app.create(tmp_path / "s.db", False)) as client:
        assert client.get(BASE + "health").status_code == 200
        assert client.get(BASE + "settings").status_code == 401
        with (
            pytest.raises(WebSocketDisconnect),
            client.websocket_connect(BASE + "live"),
        ):
            pass
        client.auth = ("station", "test-only")
        assert client.get(BASE + "settings").status_code == 200
        assert (
            client.get(
                BASE + "settings", headers={"Host": "invalid.example"}
            ).status_code
            == 403
        )
        assert (
            client.put(
                BASE + "settings",
                headers=HEAD | {"Origin": "https://invalid.example"},
                json={},
            ).status_code
            == 403
        )
        assert client.put(BASE + "settings", json={}).status_code == 403
        assert (
            client.put(
                BASE + "settings", headers=HEAD, json={"location": "A" * 66000}
            ).status_code
            == 413
        )
        assert (
            client.put(
                BASE + "settings",
                headers=HEAD,
                json={"station": "Hidden", "serial": "Private"},
            ).status_code
            == 200
        )
        diag = client.get(BASE + "diagnostics")
        assert (
            diag.status_code == 200
            and "Hidden" not in diag.text
            and "Private" not in diag.text
        )
        assert "frame-ancestors 'none'" in diag.headers["content-security-policy"]
        client.auth = None
        assert [client.get(BASE + "settings").status_code for _ in range(21)][-1] == 429


def test_media_and_favorites(tmp_path):
    store = Store(tmp_path / "s.db").for_source("demo")
    c = Settings(short_days=1, days=3, image_mb=1, iq_mb=1, audio_mb=1, iq=True)
    media = (bytes(600000),) * 3
    key = sample(store, c, age=7 * 86400, media=media)
    store.query("update events set favorite=1 where id=?", (key,))
    sample(store, c, age=2 * 86400, label=SHORT, media=media)
    sample(store, c, age=5 * 86400, media=media)
    fresh = sample(store, c, media=media)
    store.cleanup(c)
    assert store.media_usage() == dict(png=600000, iq=600000, audio=600000)
    assert {r["id"] for r in store.query("select id from events")} == {key, fresh}
    assert (
        store.query("select length(iq) n from events where id=?", (key,))[0]["n"]
        == 600000
    )


def test_backup_all_or_none(tmp_path):
    path = tmp_path / "station.db"
    store = Store(path)
    store.change(Settings(station="Before"))
    sample(store.for_source("demo"), Settings())
    sample(store.for_source("replay"), Settings(source="replay"))
    target = io.BytesIO()
    run("check", path)
    run("backup", path, target)
    store.change(Settings(station="After"))
    corrupted = io.BytesIO()
    with zipfile.ZipFile(corrupted, "w") as archive, zipfile.ZipFile(target) as src:
        archive.writestr("station.db", src.read("station.db"))
        archive.writestr("station-demo.db", b"Not a database")
    corrupted.seek(0)
    with pytest.raises(sqlite3.DatabaseError):
        run("restore", path, corrupted)
    assert store.config().station == "After"
    target.seek(0)
    run("restore", path, target)
    assert store.config().station == "Before"
    for source in ("demo", "replay"):
        assert len(store.for_source(source).query("select id from events")) == 1


def test_update_check(tmp_path, monkeypatch):
    calls = []

    def release(url, timeout):
        calls.append(url)
        return io.BytesIO(
            json.dumps(dict(tag_name="v0.10.0", body="Release notes")).encode()
        )

    monkeypatch.setattr(app.urllib.request, "urlopen", release)
    with TestClient(app.create(tmp_path / "s.db", False), headers=HEAD) as client:
        assert client.get(BASE + "updates").json() is None
        assert not calls
        client.put(BASE + "settings", json={"updates": True})
        for i in range(2):
            assert client.get(BASE + "updates").json()["version"] == "0.10.0"
        assert len(calls) == 1
        client.put(BASE + "settings", json={"updates": False})
        assert client.get(BASE + "updates").json() is None


def test_calendar_exposure():
    from datetime import datetime, timezone

    end = datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp()
    sessions = [
        dict(start=end - 120, end=end - 15),
        dict(start=end - 30, end=end + 50),
        dict(start=end + 60, end=end + 75),
    ]
    for period, fmt in [
        ("hourly", "%Y-%m-%dT%H"),
        ("daily", "%Y-%m-%d"),
        ("monthly", "%Y-%m"),
        ("weekly", "%Y-W%W"),
        ("yearly", "%Y"),
    ]:
        exposure = app.observation_buckets(sessions, end - 80, end + 65, period, fmt)
        assert list(exposure.values()) == [80, 55]


def test_explicit_device_discovery(tmp_path, monkeypatch):
    import usb

    calls = []

    def mock_discovery():
        calls.append(True)
        raise OSError()

    monkeypatch.setattr(usb, "discover", mock_discovery)
    with TestClient(app.create(tmp_path / "s.db", False)) as client:
        assert client.get(BASE + "devices").status_code == 403
        assert not calls
        assert client.get(BASE + "devices", headers=HEAD).status_code == 503
        assert len(calls) == 1


def test_profile_preview_has_no_side_effects(tmp_path):
    with TestClient(
        app.create(tmp_path / "station.db", start=False), headers=HEAD
    ) as client:
        defaults = client.get(BASE + "defaults").json()
        assert defaults["source"] == "demo"
        assert client.post(BASE + "validate", json={"source": "usb"}).status_code == 422
        draft = dict(defaults, source="tcp", station="Test")
        assert client.post(BASE + "validate", json=draft).json() == draft
        assert client.get(BASE + "settings").json() == defaults
        assert not client.get(BASE + "status").json()["configured"]


def test_quality_bins_and_retention(tmp_path):
    station = Store(tmp_path / "s.db")
    store = station.for_source("demo")
    bucket = int(time.time() // 600) * 600
    for noise, clipping in [(-70, 0), (-80, 2)]:
        store.record_quality(
            bucket, dict(noise_db=noise, clipping_pct=clipping, carriers=2)
        )
    store.record_quality(
        bucket - 400 * 86400, dict(noise_db=-50, clipping_pct=1, carriers=0)
    )
    store.cleanup(Settings())
    assert len(store.query("select * from quality")) == 1
    assert station.query("select * from quality") == []
    with TestClient(app.create(tmp_path / "s.db", False)) as client:
        q = client.get(BASE + "analytics").json()["quality"][0]
        assert q["noise"] == -75 and q["clipping"] == 2 and q["samples"] == 2


@pytest.mark.parametrize(
    "tag,newer",
    [("v0.0.9", False), ("v0.1.0", True), ("v0.1.1-alpha.1", False), ("v0.2.0", True)],
)
def test_stable_after_alpha(monkeypatch, tag, newer):
    monkeypatch.setattr(app, "VERSION", "0.1.0-alpha.1")
    monkeypatch.setattr(
        app.urllib.request,
        "urlopen",
        lambda *a, **kw: io.BytesIO(json.dumps({"tag_name": tag}).encode()),
    )
    assert bool(app.fetch_update()) is newer


def test_per_class_retention_respects_review_and_favorites(tmp_path):
    store = Store(tmp_path / "s.db")
    c = Settings(days=60, class_days={"Interference": 2})
    keys = [sample(store, c, age=5 * 86400, label="Interference") for _ in range(3)]
    store.query("update events set favorite=1 where id=?", (keys[0],))
    store.query("update events set review='Unknown' where id=?", (keys[1],))
    store.cleanup(c)
    assert {e["id"] for e in store.query("select id from events")} == set(keys[:2])
    for invalid in [{"Unknown": 0}, {"Not a class": 1}, {"Unknown": 3651}]:
        with pytest.raises(ValueError):
            Settings(class_days=invalid)
