import socket
import struct
import time

import numpy as np
from fastapi.testclient import TestClient

from app import create
from dsp import FS, LABELS, SHORT, Detector, Mixer, Settings
from receiver import Receiver, read
from simulator import blocks
from storage import Store


def test_full_chain():
    c = Settings(audio=True, iq=True)
    d, m = Detector(c), Mixer(c)
    found = [item for buf in blocks(c.rate, 2) for item in d.feed(m.feed(buf))]
    assert [r["classification"] for r, _ in found] == [
        LABELS[i] for i in [0, 0, 0, 2, 3]
    ]
    assert abs(found[1][0]["slope"] - 110) < 10
    png, wav, iq = found[0][1]
    assert png.startswith(b"\x89PNG") and wav.startswith(b"RIFF") and len(iq) % 8 == 0


def test_fir():
    for rate in [1200000, 1800000, 2400000]:
        c = Settings(rate=rate)
        for f in [650, 12650]:
            x = 60 * np.exp(2j * np.pi * (rate / 4 + f) * np.arange(rate // 10) / rate)
            raw = (x.view("d") + 127.5).astype("u1").tobytes()
            m = Mixer(c)
            m.feed(raw)
            y = m.feed(raw)
            assert len(y) == 1200
            if f == 650:
                assert np.argmax(abs(np.fft.fft(y))) == 65
                assert abs(y).min() > 0.45
            else:
                assert abs(y).max() < 0.003


def test_carrier():
    d = Detector(Settings())
    for i in range(220):
        assert not d.feed(np.exp(2j * np.pi * 200 * np.arange(1200) / FS).astype("F"))


def test_archive(tmp_path):
    p = tmp_path / "s.db"
    s = Store(p).for_source("demo")
    event = dict(
        offset=0,
        duration=0.5,
        max_snr=27,
        mean_snr=21,
        frequency=143050001,
        doppler=1,
        slope=2,
        classification=LABELS[1],
        confidence=0.5,
    )
    key = s.save(time.time(), event, (b"png", None, None), Settings())
    s.save(time.time() - 86400 * 100, event, (b"png", None, None), Settings())
    s.cleanup(Settings())
    with TestClient(create(p, False)) as client:
        base = "/api/v1/"
        assert len(client.get(base + "events").json()) == 1
        assert client.get(base + "events?snr=30").json() == []
        assert client.get(base + "events?format=json").json()[0]["id"] == key
        assert "max_snr" in client.get(base + "events?format=csv").text
        assert client.get(base + "events/" + key + "/png").content == b"png"
        assert (
            client.patch(
                base + "events/" + key, json={"classification": LABELS[0]}
            ).status_code
            == 403
        )
        client.headers.update({"X-Station": "1"})
        assert (
            client.patch(
                base + "events/" + key, json={"classification": LABELS[0]}
            ).status_code
            == 200
        )
        for period in ["hourly", "daily", "monthly", "weekly"]:
            assert client.get(base + "stats/" + period).json()[0]["confirmed"] == 1
        assert (
            client.get(base + "analytics").json()["hist"]["duration"][0]["total"] == 1
        )
        assert client.put(base + "settings", json={"rate": 250000}).status_code == 422
        assert client.put(base + "settings", json={"gain": 42}).status_code == 200
        assert Store(p).config().gain == 42
        assert client.get(base + "health").json()["ok"]
        with client.websocket_connect(base + "live") as ws:
            assert ws.receive_json() is None


def test_reconnect(tmp_path):
    s = Store(tmp_path / "s.db")
    with socket.create_server(("127.0.0.1", 0)) as server:
        s.change(Settings(source="tcp", host="127.0.0.1", port=server.getsockname()[1]))
        r = Receiver(s)
        r.thread.start()
        server.settimeout(6)
        try:
            for i in range(2):
                conn, _ = server.accept()
                with conn:
                    conn.sendall(b"RTL0" + bytes(8))
                    assert (
                        dict(struct.iter_unpack(">BI", read(conn, 25)))[1] == 142450000
                    )
                    conn.sendall(bytes(480000))
                    time.sleep(0.15)
        finally:
            r.stop.set()
            r.wake.set()
            r.thread.join(6)
    assert len(s.query("select * from sessions where reason is not null")) == 2


def test_quota_and_restore(tmp_path):
    import io

    from maintenance import run

    p = tmp_path / "s.db"
    s = Store(p)
    c = Settings(limit_mb=64, location="Test")
    s.change(c)
    with s.db() as db:
        for n in range(7):
            db.execute(
                "insert into events(id,utc,png) values(?,?,zeroblob(10000000))",
                (str(n), "2099-01-01"),
            )
    s.cleanup(c)
    assert 0 < len(s.query("select id from events")) < 7
    buf = io.BytesIO()
    run("backup", p, buf)
    s.change(Settings())
    buf.seek(0)
    run("restore", p, buf)
    assert Store(p).config().location == "Test"


def test_new_carrier_does_not_blind_other_bins():
    d = Detector(Settings())
    rng = np.random.default_rng(42)
    events = []
    for i in range(170):
        t = np.arange(1200) / 12000 + i * 0.1
        x = 0.002 * (rng.normal(size=1200) + 1j * rng.normal(size=1200))
        if i >= 30:
            x += 0.05 * np.exp(2j * np.pi * 350 * t)
        if 135 <= i < 140:
            x += 0.01 * np.exp(-2j * np.pi * 550 * t)
        events.extend(d.feed(x.astype("F")))
    labels = [r["classification"] for r, _ in events]
    assert [x for x in labels if x != SHORT] == [LABELS[3], LABELS[0]]
    assert all(r["hit_ms"] < 80 for r, _ in events if r["classification"] == SHORT)


def frames(values):
    c = Settings(audio=True, iq=True)
    d = Detector(c)
    d.t = 2 * FS
    d.floor = np.full(len(d.f), -91.2)
    result = []
    for db in values + [0] * 16:
        p = np.full(len(d.f), -91.2)
        p[len(d.f) // 2 - 14] += db
        d.t += d.step
        item = d.detect(p, np.zeros(d.step, "F"))
        if item:
            result.append(item)
    return c, d, result


def test_short_signal_and_decision_log(tmp_path):
    c, d, items = frames([12.5, 12.5, 16, 0, 17])
    assert len(d.notices) == 1 and "Below threshold" in d.notices[0][1]
    assert len(items) == 1
    event, media = items[0]
    assert event["hit_ms"] == 40 and event["merges"] == 1
    assert event["classification"] == SHORT
    assert c.iq and media[0] and media[1] and media[2] is None
    p = tmp_path / "s.db"
    key = (
        Store(p)
        .for_source("demo")
        .save(time.time() - 10, event, (*media[:2], b"must not persist"), c)
    )
    with TestClient(create(p, False)) as client:
        base = "/api/v1/"
        assert client.get(base + "status").json()["today"] == 0
        assert client.get(base + "stats/hourly").json()[0]["candidates"] == 0
        assert not client.get(base + "analytics").json()["heat"]
        r = client.get(base + "events", params={"classification": SHORT}).json()[0]
        assert r["review"] is None and r["id"] == key
        assert r["has_iq"] == 0 and r["has_audio"] == 1
        assert client.get(base + "events/" + key + "/iq").status_code == 404
        assert not client.get(base + "events/" + key).json()["parameters"]["iq"]
        assert client.get(base + "events/" + key + "/png").content.startswith(
            b"\x89PNG"
        )
        log = client.get(base + "decisions").json()[0]
        assert (
            log["event_id"] == key
            and "40 ms" in log["reason"]
            and "merged" in log["reason"]
        )
        client.headers.update({"X-Station": "1"})
        assert (
            client.patch(
                base + "events/" + key, json={"classification": LABELS[1]}
            ).status_code
            == 200
        )
        assert client.get(base + "stats/hourly").json()[0]["confirmed"] == 1
        assert not client.get(base + "events", params={"classification": SHORT}).json()


def test_minimum_boundary():
    for n in range(1, 5):
        _, _, items = frames([18] * n)
        assert len(items) == 1
        assert items[0][0]["classification"] == (SHORT if n < 4 else LABELS[1])
        assert bool(items[0][1][2]) == (n == 4)


def test_upgrade_from_v2(tmp_path):
    path = tmp_path / "legacy.db"
    store = Store(path)
    store.change(Settings(location="Test", iq=True))
    with store.db() as db:
        db.executescript("""
        drop table decisions;
        alter table events drop column trace;
        alter table events drop column notes;
        alter table events drop column favorite;
        drop index short_time;
        alter table events drop column hit_ms;
        alter table events drop column merges;
        alter table events drop column reason;
        insert into events(id,classification,review,png) values('historical','Possible Meteor','Unknown',x'1122');
        pragma user_version=2;
        """)
    migrated = Store(path)
    assert migrated.config().iq
    assert migrated.query("select review,png,hit_ms from events") == [
        dict(review="Unknown", png=b"\x11\x22", hit_ms=None)
    ]
    with migrated.db() as db:
        for i in range(1005):
            migrated.decision(db, time.time(), "Ignored", "Test", 10, 0)
    assert len(migrated.query("select seq from decisions")) == 1000


def test_recent_and_combined_meteor_filter(tmp_path):
    path = tmp_path / "filter.db"
    s = Store(path).for_source("demo")
    cases = [
        (LABELS[0], None),
        (LABELS[1], None),
        (SHORT, LABELS[0]),
        (LABELS[0], LABELS[3]),
        (LABELS[4], None),
        (LABELS[2], None),
    ] + [(SHORT, None)] * 7
    with s.db() as db:
        db.executemany(
            "insert into events(id,utc,classification,review,confidence,max_snr) values(?,?,?,?,?,?)",
            [
                (str(i), f"2026-12-20T14:00:{i:02d}.000Z", a, b, 0.6, 15 + i)
                for i, (a, b) in enumerate(cases)
            ],
        )
    with TestClient(create(path, False)) as client:
        base = "/api/v1/events?"

        def ids(query):
            return [r["id"] for r in client.get(base + query).json()]

        assert client.get("/api/v1/status").json()["unchecked_short"] == 7
        assert ids("limit=5&include_short=false") == ["5", "4", "3", "2", "1"]
        assert ids("classification=Meteor") == ["2", "1", "0"]
        assert ids("classification=Meteor&limit=1&offset=1") == ["1"]
        assert ids("classification=Meteor&snr=16&day=2026-12-20&format=json") == [
            "2",
            "1",
        ]
        assert (
            len(client.get(base + "classification=Meteor&format=csv").text.splitlines())
            == 4
        )
        assert len(ids("classification=Short%20Signal")) == 7
        assert len(ids("")) == len(cases)
