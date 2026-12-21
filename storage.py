import json
import logging
import shutil
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from dsp import SHORT, Settings


def utc(t):
    return (
        datetime.fromtimestamp(t, timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


FIELDS = "id,utc,duration,max_snr,mean_snr,frequency,doppler,slope,classification,confidence,review,audio is not null as has_audio,iq is not null as has_iq,hit_ms,merges,reason,favorite,notes,png is not null as has_png"
METEOR = "coalesce(review,classification) in ('Possible Meteor','Probable Meteor')"


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._stores = {}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            if not db.execute("pragma user_version").fetchone()[0]:
                db.executescript("""
                pragma auto_vacuum=incremental;
                begin;
                create table settings(value text);
                create table sessions(start real primary key,end real,reason text);
                create table events(id text primary key,utc text,duration real,max_snr real,mean_snr real,frequency real,doppler real,slope real,classification text,confidence real,review text,parameters text,png blob,audio blob,iq blob);
                create index timeline on events(utc);
                create index category on events(coalesce(review,classification),utc);
                pragma user_version=1;
                commit;
                """)
            version = db.execute("pragma user_version").fetchone()[0]
            if version == 1:
                db.executescript("""
                begin;
                create index session_end on sessions(end);
                create index review_time on events(review,utc);
                pragma user_version=2;
                commit;
                """)
                version = 2
            if version == 2:
                db.executescript("""
                begin;
                alter table events add column hit_ms integer;
                alter table events add column merges integer;
                alter table events add column reason text;
                create table decisions(seq integer primary key,utc text,action text,reason text,snr real,hz real,event_id text);
                create index short_time on events(utc) where classification='Short Signal' and review is null;
                pragma user_version=3;
                commit;
                """)
                version = 3
            if version == 3:
                db.executescript("""
                begin;
                alter table events add column favorite integer not null default 0;
                alter table events add column notes text not null default '';
                alter table events add column trace text not null default '[]';
                pragma user_version=4;
                commit;
                """)
            elif version != 4:
                raise RuntimeError(f"Unknown database version {version}")
            # Rebuildable receiver telemetry, independent of the event schema.
            db.execute("""create table if not exists quality(
                bucket integer primary key, noise real, clipping real,
                carriers integer, samples integer)""")
            db.execute("pragma journal_mode=wal")
            db.execute(
                "update sessions set reason='unexpected restart' where reason is null"
            )

    def for_source(self, source):
        """Keep live/USB, synthetic and replay observations in separate databases."""
        if source in ("usb", "tcp"):
            return self
        if source not in ("demo", "replay"):
            raise ValueError("Unknown observation source")
        with self._lock:
            if source not in self._stores:
                self._stores[source] = Store(
                    self.path.with_stem(f"{self.path.stem}-{source}")
                )
            return self._stores[source]

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def query(self, sql, params=()):
        with self.db() as db:
            return [dict(r) for r in db.execute(sql, params)]

    def config(self):
        rows = self.query("select value from settings")
        return Settings.model_validate_json(rows[0]["value"]) if rows else Settings()

    def change(self, c):
        with self.db() as db:
            db.execute("delete from settings")
            db.execute("insert into settings values(?)", (c.model_dump_json(),))

    def size(self):
        size = 0
        for p in self.path.parent.glob(self.path.name + "*"):
            try:
                size += p.stat().st_size
            except FileNotFoundError:
                pass  # checkpoint removed a WAL sidecar
        return size

    def record_quality(self, now, measurements):
        """Ten-minute bins, mean of block noise medians and peak interference."""
        self.query(
            """insert into quality values(?,?,?,?,1)
            on conflict(bucket) do update set
            noise=quality.noise+(excluded.noise-quality.noise)/(quality.samples+1),
            clipping=max(quality.clipping,excluded.clipping),
            carriers=max(quality.carriers,excluded.carriers), samples=quality.samples+1""",
            (
                int(now // 600) * 600,
                measurements["noise_db"],
                measurements["clipping_pct"],
                measurements["carriers"],
            ),
        )

    def cleanup(self, c, reserve=0):
        with self.db() as db:
            cutoff = time.time() - 86400 * c.days
            db.execute(
                "delete from sessions where end<? and reason is not null", (cutoff,)
            )
            db.execute("delete from decisions where utc<?", (utc(cutoff),))
            db.execute(
                "delete from quality where bucket<?",
                (max(cutoff, time.time() - 366 * 86400),),
            )
            db.execute(
                "delete from events where favorite=0 and (utc<? or (classification=? and review is null and utc<?))",
                (utc(cutoff), SHORT, utc(time.time() - 86400 * c.short_days)),
            )
            # A class may shorten the overall lifetime, never extend the global cap.
            # A human review takes precedence over the original automatic classification.
            for name, days in c.class_days.items():
                db.execute(
                    "delete from events where favorite=0 and coalesce(review,classification)=? and utc<?",
                    (name, utc(time.time() - 86400 * days)),
                )
            # Remove individual media in chronological order, retaining metadata.
            # Favorites count towards quotas but cannot be evicted automatically.
            for field, mb in self.media_limits(c).items():
                excess = (
                    db.execute(
                        f"select coalesce(sum(length({field})),0) from events"
                    ).fetchone()[0]
                    - mb * 1000000
                )
                if excess > 0:
                    db.execute(
                        f"""with ranked as (
                        select id, sum(length({field})) over(order by utc,id rows unbounded preceding) - length({field}) as prior
                        from events where {field} is not null and favorite=0
                    ) update events set {field}=null where id in (select id from ranked where prior<?)""",
                        (excess,),
                    )
            db.commit()

            def used():
                return (
                    db.execute("pragma page_count").fetchone()[0]
                    - db.execute("pragma freelist_count").fetchone()[0]
                ) * db.execute("pragma page_size").fetchone()[0]

            while used() + reserve > c.limit_mb * 1000000 * 0.9:
                if not db.execute(
                    "delete from events where id in (select id from events where favorite=0 order by (classification='Short Signal' and review is null) desc,utc limit 4)"
                ).rowcount:
                    break
            db.commit()
            for _ in range(256):
                if not db.execute("pragma freelist_count").fetchone()[0]:
                    break
                db.execute("pragma incremental_vacuum").fetchall()
            db.execute("pragma wal_checkpoint(passive)")
            db.execute("pragma optimize")
            if reserve and used() + reserve > c.limit_mb * 1000000:
                raise OSError("Storage limit reached; review protected events")

    @staticmethod
    def media_limits(c):
        return {"png": c.image_mb, "audio": c.audio_mb, "iq": c.iq_mb}

    def media_usage(self):
        return self.query(
            "select coalesce(sum(length(png)),0) png,coalesce(sum(length(audio)),0) audio,coalesce(sum(length(iq)),0) iq from events"
        )[0]

    @staticmethod
    def decision(db, when, action, reason, snr, hz, key=None):
        db.execute(
            "insert into decisions(utc,action,reason,snr,hz,event_id) values(?,?,?,?,?,?)",
            (utc(when), action, reason, float(snr), float(hz), key),
        )
        db.execute(
            "delete from decisions where seq <= (select max(seq)-1000 from decisions)"
        )
        logging.getLogger("uvicorn.error").info(
            "DETECT %s %s %.1f dB %+.1f Hz %s %s",
            utc(when),
            action,
            snr,
            hz,
            reason,
            key or "",
        )

    def save(self, start, event, media, c):
        # Final guard for every writer, including imports and replay.
        if event["classification"] == SHORT:
            media = (media[0], media[1], None)
            c = c.model_copy(update={"iq": False})
        # Check media independently, even when total database usage is small.
        # Avoid scanning large BLOB tables on every event until the smallest
        # active quota can be exceeded.
        limits = self.media_limits(c)
        db_size = self.size()
        if any(
            blob and db_size + len(blob) > limits[k] * 1000000
            for k, blob in zip(limits, media)
        ):
            with self.db() as db:
                media = list(media)
                for i, (k, limit) in enumerate(limits.items()):
                    if not media[i]:
                        continue
                    size = len(media[i])
                    cap = limit * 1000000
                    if size > cap:
                        media[i] = None
                        continue
                    excess = (
                        db.execute(
                            f"select coalesce(sum(length({k})),0) from events"
                        ).fetchone()[0]
                        + size
                        - cap
                    )
                    if excess > 0:
                        for row in db.execute(
                            f"select id,length({k}) from events where favorite=0 and {k} is not null order by utc,id"
                        ):
                            db.execute(
                                f"update events set {k}=null where id=?", (row[0],)
                            )
                            excess -= row[1]
                            if excess <= 0:
                                break
                        if excess > 0:
                            media[i] = None
        trace = json.dumps(event.get("trace", []), allow_nan=False)
        needed = len(trace) + sum(len(x or b"") for x in media) + 32768
        if self.size() + needed > c.limit_mb * 900000:
            self.cleanup(c, needed)
        if shutil.disk_usage(self.path.parent).free < needed + 128_000_000:
            raise OSError("Disk reserve reached")
        key = uuid.uuid4().hex
        with self.db() as db:
            db.execute(
                "insert into events values(?,?,?,?,?,?,?,?,?,?,NULL,?,?,?,?,?,?,?,0,'',?)",
                (
                    key,
                    utc(start + event["offset"]),
                    *[
                        float(event[k])
                        for k in (
                            "duration",
                            "max_snr",
                            "mean_snr",
                            "frequency",
                            "doppler",
                            "slope",
                        )
                    ],
                    event["classification"],
                    event.get("confidence"),
                    c.model_dump_json(),
                    *media,
                    event.get("hit_ms"),
                    event.get("merges"),
                    event.get("reason"),
                    trace,
                ),
            )
            if event["classification"] == SHORT:
                db.execute(
                    "delete from events where id in (select id from events where favorite=0 and classification='Short Signal' and review is null order by utc desc limit -1 offset 500)"
                )
            reason = event.get("reason", "")
            if event.get("merges"):
                reason += f" · {event['merges']}× merged"
            self.decision(
                db,
                start + event["offset"],
                event["classification"],
                reason,
                event["max_snr"],
                event["doppler"],
                key,
            )
        return key
