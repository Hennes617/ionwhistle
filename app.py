import asyncio
import base64
import csv
import hmac
import io
import json
import os
import re
import shutil
import threading
import time
import urllib.request
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from urllib.parse import urlsplit

import psutil
from fastapi import (
    APIRouter,
    FastAPI,
    HTTPException,
    Query,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from dsp import LABELS, SHORT, Settings
from receiver import Receiver
from storage import FIELDS, METEOR, Store, utc

VERSION = "0.1.0-alpha.2"
REPO = "Hennes617/ionwhistle"


class Review(BaseModel, extra="forbid"):
    classification: str | None = None
    favorite: bool = False
    notes: str = Field("", max_length=4000)


def safe_cell(value):
    """Stop spreadsheet formula evaluation on text notes or legacy imports."""
    if isinstance(value, str) and value.lstrip().startswith(
        ("=", "+", "-", "@", "＝", "＋", "－", "＠")
    ):
        return "'" + value
    return value


def fetch_update():
    """Only invoked after opt-in. Accept stable numeric tags and construct trusted links."""
    url = f"https://api.github.com/repos/{REPO}/releases/latest"
    with urllib.request.urlopen(url, timeout=6) as result:
        release = json.loads(result.read(256000))
    tag = release["tag_name"]
    if (
        release.get("draft")
        or release.get("prerelease")
        or not re.fullmatch(r"v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", tag)
    ):
        return None
    version = tag.removeprefix("v")
    stable = tuple(map(int, version.split(".")))
    current = tuple(map(int, VERSION.partition("-")[0].split(".")))
    if stable < current or (stable == current and "-" not in VERSION):
        return None
    return dict(
        version=version,
        notes=(release.get("body") or "")[:4000],
        url=f"https://github.com/{REPO}/releases/tag/{tag}",
    )


def timestamp(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return utc(value.timestamp())


def observation_buckets(sessions, cutoff, now, period, fmt):
    """Split UTC sessions at calendar boundaries without counting gaps or overlaps."""
    exposure = defaultdict(float)
    last = cutoff
    for session in sessions:
        cursor = max(last, session["start"])
        end = min(now, session["end"])
        while cursor < end:
            start = datetime.fromtimestamp(cursor, timezone.utc)
            hour = start.replace(minute=0, second=0, microsecond=0)
            midnight = hour.replace(hour=0)
            if period == "hourly":
                boundary = hour + timedelta(hours=1)
            elif period == "daily":
                boundary = midnight + timedelta(days=1)
            elif period == "weekly":
                # SQLite %W starts week 00 at New Year, then uses Mondays.
                boundary = min(
                    midnight + timedelta(days=7 - midnight.weekday()),
                    midnight.replace(year=start.year + 1, month=1, day=1),
                )
            elif period == "monthly":
                boundary = (midnight.replace(day=1) + timedelta(days=32)).replace(day=1)
            else:
                boundary = midnight.replace(year=start.year + 1, month=1, day=1)
            stop = min(end, boundary.timestamp())
            exposure[start.strftime(fmt)] += stop - cursor
            cursor = stop
        last = max(last, end)
    return exposure


def create(path="data/station.db", start=True):
    station = Store(path)
    rx = Receiver(station)

    def active():
        return station.for_source(station.config().source)

    def current():
        return rx.source == station.config().source

    def frame():
        return rx.live if current() else None

    @asynccontextmanager
    async def life(app):
        if start:
            rx.thread.start()
        yield
        rx.stop.set()
        rx.wake.set()
        if start:
            rx.thread.join(10)

    app = FastAPI(
        title="Ionwhistle",
        version=VERSION,
        lifespan=life,
        docs_url=None,
        redoc_url=None,
    )
    api = APIRouter(prefix="/api/v1")
    hosts = {"localhost", "127.0.0.1", "::1"}
    if not start:
        hosts.add("testserver")
    hosts.update(
        h.strip().lower()
        for h in os.getenv("STATION_HOSTS", "").split(",")
        if h.strip()
    )
    password = os.getenv("STATION_PASSWORD")
    auth = b"Basic " + base64.b64encode(f"station:{password}".encode())
    limits = defaultdict(deque)

    def permitted(conn):
        try:
            host = conn.headers.get("host", "")
            parsed = urlsplit("//" + host)
            if parsed.hostname not in hosts or parsed.username or parsed.path:
                return False
            origin = conn.headers.get("origin")
            return not origin or origin in ("http://" + host, "https://" + host)
        except ValueError:
            return False

    def authorized(conn):
        return not password or hmac.compare_digest(
            conn.headers.get("authorization", "").encode(), auth
        )

    def limited(conn, kind, count):
        now = time.monotonic()
        client = conn.client.host if conn.client else "-"
        if len(limits) > 4096:
            limits.clear()
        q = limits[client, kind]
        while q and q[0] < now - 60:
            q.popleft()
        if len(q) >= count:
            return True
        q.append(now)
        return False

    @app.middleware("http")
    async def origin(request: Request, call_next):
        if not permitted(request):
            return Response(status_code=403)
        if request.url.path != "/api/v1/health" and not authorized(request):
            if limited(request, "auth", 20):
                return Response(status_code=429)
            return Response(
                status_code=401,
                headers={
                    "WWW-Authenticate": 'Basic realm="Ionwhistle", charset="UTF-8"'
                },
            )
        if request.method not in ("GET", "HEAD"):
            if request.headers.get("x-station") != "1":
                return Response(status_code=403)
            if limited(request, "write", 60):
                return Response(status_code=429)
            if (
                request.headers.get("transfer-encoding")
                or not request.headers.get("content-length", "0").isdigit()
                or int(request.headers.get("content-length", "0")) > 65536
            ):
                return Response(status_code=413)
        if request.url.path == "/api/v1/devices":
            if request.headers.get("x-station") != "1":
                return Response(status_code=403)
            if limited(request, "discovery", 12):
                return Response(status_code=429)
        response = await call_next(request)
        response.headers.update(
            {
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
            }
        )
        return response

    @api.get("/health")
    def health():
        station.query("select count(*) from settings")
        if start and not rx.thread.is_alive():
            raise HTTPException(503, "Receiver stopped")
        return {"ok": True, "connected": bool(rx.since)}

    @api.get("/status")
    def status():
        store = active()
        now = time.time()
        counts = store.query(
            f"select count(*) filter(where utc>=? and {METEOR}) today,count(*) filter(where utc>=?) recent from events where utc>=?",
            (utc(now)[:10], utc(now - 3600), utc(now - 86400)),
        )[0]
        return dict(
            **counts,
            unchecked_short=store.query(
                "select count(*) n from events where classification=? and review is null",
                (SHORT,),
            )[0]["n"],
            source=station.config().source,
            configured=bool(station.query("select 1 from settings")),
            version=VERSION,
            latency_ms=rx.latency_ms if current() else None,
            disconnects=rx.disconnects,
            free=shutil.disk_usage(store.path.parent).free,
            connected=bool(current() and rx.since and now - rx.last < 4),
            error=rx.error if current() or not rx.since else None,
            since=rx.since if current() else None,
            cpu=psutil.cpu_percent(interval=0.1),
            ram=psutil.virtual_memory().percent,
            rss=psutil.Process().memory_info().rss,
            storage=store.size(),
            utc=utc(now),
        )

    @api.get("/settings")
    def settings() -> Settings:
        return station.config()

    @api.get("/defaults")
    def defaults() -> Settings:
        return Settings()

    @api.post("/validate")
    def validate(c: Settings) -> Settings:
        """Validate a draft without persisting it or opening a receiver."""
        return c

    @api.put("/settings")
    def change(c: Settings):
        station.change(c)
        rx.wake.set()
        return c

    @api.post("/settings/test")
    def test():
        """Check the active receiver without opening a second RTL client."""
        if not rx.since:
            rx.wake.set()
        return {
            "connected": bool(current() and rx.since and time.time() - rx.last < 4),
            "error": rx.error if current() or not rx.since else None,
            "latency_ms": rx.latency_ms if current() else None,
        }

    @api.get("/spectrum")
    def spectrum():
        return frame()

    @api.websocket("/live")
    async def live(ws: WebSocket):
        if not permitted(ws) or not authorized(ws) or limited(ws, "socket", 60):
            await ws.close()
            return
        await ws.accept()
        try:
            while True:
                await ws.send_json(await asyncio.to_thread(frame))
                await asyncio.sleep(0.1 if rx.live else 1)
        except (WebSocketDisconnect, OSError):
            pass

    @api.get("/decisions")
    def decisions(limit: int = Query(50, ge=1, le=1000)):
        """Most recent detection decisions. Repeated rejections are rate-limited per reason."""
        return active().query(
            "select * from decisions order by seq desc limit ?", (limit,)
        )

    @api.get("/events")
    def events(
        day: date | None = None,
        classification: str = Query(
            "",
            description="Effective class or Meteor for both meteor candidate classes",
        ),
        include_short: bool = Query(
            True, description="Include unreviewed short signals"
        ),
        confidence: float | None = Query(None, ge=0, le=1),
        q: str = Query("", max_length=200),
        favorite: bool | None = None,
        reviewed: bool | None = None,
        min_duration: float | None = Query(None, ge=0, le=86400),
        max_duration: float | None = Query(None, ge=0, le=86400),
        min_doppler: float | None = Query(None, ge=-1000000, le=1000000),
        max_doppler: float | None = Query(None, ge=-1000000, le=1000000),
        after: datetime | None = None,
        before: datetime | None = None,
        sort: Literal["utc", "duration", "max_snr", "doppler"] = "utc",
        order: Literal["asc", "desc"] = "desc",
        snr: float = Query(-200, ge=-300, le=300),
        limit: int = Query(50, ge=1, le=1000),
        offset: int = Query(0, ge=0),
        format: Literal["page", "json", "csv"] = "page",
    ):
        """UTC day, effective classification, minimum confidence and peak SNR in dB."""
        source = station.config().source
        store = station.for_source(source)
        sql = f"select {FIELDS},json_extract(parameters,'$.source') as source from events where max_snr>=?"
        args = [snr]
        for expression, value in (
            ("confidence>=", confidence),
            ("duration>=", min_duration),
            ("duration<=", max_duration),
            ("doppler>=", min_doppler),
            ("doppler<=", max_doppler),
            ("favorite=", favorite),
            ("(review is not null)=", reviewed),
            ("utc>=", timestamp(after) if after else None),
            ("utc<", timestamp(before) if before else None),
        ):
            if value is not None:
                sql += f" and {expression}?"
                args.append(value)
        if q:
            sql += " and instr(lower(id||' '||notes||' '||coalesce(review,classification)||' '||coalesce(reason,'')),lower(?))>0"
            args.append(q)
        if day:
            sql += " and utc>=? and utc<?"
            args.extend([str(day), str(day) + "Z"])
        if not include_short:
            sql += " and coalesce(review,classification)<>?"
            args.append(SHORT)
        if classification == "Meteor":
            sql += f" and {METEOR}"
        elif classification:
            sql += " and coalesce(review,classification)=?"
            args.append(classification)
        sql += f" order by {sort} {order},id"
        if format == "page":
            return store.query(sql + " limit ? offset ?", args + [limit, offset])
        from fastapi.responses import StreamingResponse

        def export():
            with store.db() as db:
                cur = db.execute(sql, args)
                if format == "json":
                    yield "["
                    for i, r in enumerate(cur):
                        yield ("," if i else "") + json.dumps(dict(r))
                    yield "]"
                else:
                    buf = io.StringIO()
                    writer = csv.writer(buf)
                    writer.writerow([d[0] for d in cur.description])
                    yield buf.getvalue()
                    for r in cur:
                        buf.seek(0)
                        buf.truncate()
                        writer.writerow(map(safe_cell, r))
                        yield buf.getvalue()

        archive = source if source in ("demo", "replay") else "live"
        return StreamingResponse(
            export(),
            media_type="application/json" if format == "json" else "text/csv",
            headers={
                "Content-Disposition": f"attachment; filename={archive}-events.{format}"
            },
        )

    @api.get("/events/{key}")
    def detail(key: str):
        return get_event(active(), key)

    def get_event(store, key):
        rows = store.query(
            f"select {FIELDS},parameters,trace from events where id=?", (key,)
        )
        if not rows:
            raise HTTPException(404)
        return dict(
            rows[0],
            parameters=json.loads(rows[0]["parameters"] or "{}"),
            trace=json.loads(rows[0]["trace"]),
        )

    @api.patch("/events/{key}")
    def review(key: str, r: Review):
        if r.classification is not None and r.classification not in LABELS:
            raise HTTPException(422)
        store = active()
        fields = r.model_dump(exclude_unset=True)
        if not fields:
            raise HTTPException(422)
        if "classification" in fields:
            fields["review"] = fields.pop("classification")
        columns = ",".join(f"{field}=?" for field in fields)
        store.query(f"update events set {columns} where id=?", (*fields.values(), key))
        return get_event(store, key)

    @api.get("/events/{key}/{kind}")
    def asset(key: str, kind: Literal["png", "audio", "iq"]):
        rows = active().query(f"select {kind} from events where id=?", (key,))
        if not rows or not rows[0][kind]:
            raise HTTPException(404)
        return Response(
            rows[0][kind],
            media_type=dict(
                png="image/png", audio="audio/wav", iq="application/octet-stream"
            )[kind],
        )

    @api.get("/stats/{period}")
    def stats(
        period: Literal["hourly", "daily", "weekly", "monthly", "yearly"],
        days: int = Query(30, ge=1, le=3650),
    ):
        fmt = dict(
            hourly="%Y-%m-%dT%H",
            daily="%Y-%m-%d",
            weekly="%Y-W%W",
            monthly="%Y-%m",
            yearly="%Y",
        )[period]
        store = active()
        now = time.time()
        cutoff = now - days * 86400
        rows = store.query(
            f"""select strftime(?,utc) bucket,count(*) total,
        sum(review is null and {METEOR}) candidates,sum(review is not null and {METEOR}) confirmed
        from events where utc>=? and utc<=? group by 1 order by 1""",
            (fmt, utc(cutoff), utc(now)),
        )
        sessions = store.query(
            "select start,end from sessions where end>=? order by start", (cutoff,)
        )
        exposure = observation_buckets(sessions, cutoff, now, period, fmt)
        buckets = {row["bucket"]: row for row in rows}
        for key in exposure:
            buckets.setdefault(
                key, dict(bucket=key, total=0, candidates=0, confirmed=0)
            )
        for key, row in buckets.items():
            row["observed"] = exposure[key]
            row["candidates_per_hour"] = (
                (row["candidates"] + row["confirmed"]) * 3600 / exposure[key]
                if exposure[key]
                else None
            )
        return [buckets[k] for k in sorted(buckets)]

    @api.get("/gaps")
    def gaps(limit: int = Query(100, ge=1, le=5000)):
        """UTC outages after a recorded session. Null end means still offline."""
        rows = active().query(
            """select end,reason,lead(start) over(order by start) resumed
                            from sessions order by start desc limit ?""",
            (limit + 1,),
        )
        return [
            dict(
                start=utc(r["end"]),
                end=utc(r["resumed"]) if r["resumed"] else None,
                reason=r["reason"],
            )
            for r in rows
            if r["reason"]
        ][:limit]

    @api.get("/analytics")
    def analytics(days: int = Query(30, ge=1, le=3650)):
        now = time.time()
        store = active()
        cutoff = now - days * 86400
        sessions = store.query(
            "select start,end,reason from sessions where end>=? order by start",
            (cutoff,),
        )
        observed = sum(
            observation_buckets(sessions, cutoff, now, "yearly", "%Y").values()
        )
        hist = {}
        for column, width in [("max_snr", 5), ("duration", 0.25), ("doppler", 100)]:
            hist[column] = store.query(
                f"select floor({column}/?)*? bucket,count(*) total from events where utc>=? group by 1 order by 1",
                (width, width, utc(cutoff)),
            )
        heat = store.query(
            f"select strftime('%w',utc) weekday, substr(utc,12,2) hour,count(*) total from events where utc>=? and {METEOR} group by 1,2",
            (utc(cutoff),),
        )
        return dict(
            quality=store.query(
                """select strftime('%Y-%m-%dT%H:%M',bucket,'unixepoch') as bucket,
                round(noise,2) as noise,clipping,carriers,samples
                from quality where bucket>=? order by quality.bucket desc limit 144""",
                (cutoff - 600,),
            )[::-1],
            observed=observed,
            candidates_per_hour=(
                store.query(
                    f"select count(*) n from events where utc>=? and {METEOR}",
                    (utc(cutoff),),
                )[0]["n"]
                * 3600
                / observed
                if observed
                else None
            ),
            coverage=min(1, observed / (days * 86400)),
            hist=hist,
            heat=heat,
            sessions=sessions[-100:],
        )

    @api.get("/devices")
    def devices():
        from usb import discover

        try:
            return discover()
        except OSError:
            raise HTTPException(
                503, "Install librtlsdr and check device permissions"
            ) from None

    @api.get("/calibration")
    def calibration():
        return rx.calibration if current() else None

    @api.get("/diagnostics")
    def diagnostics():
        """Allowlist only. No raw receiver errors, addresses, identifiers or observations."""
        info = status()
        return {
            key: info[key]
            for key in (
                "version",
                "connected",
                "source",
                "cpu",
                "ram",
                "rss",
                "storage",
                "free",
                "disconnects",
                "latency_ms",
            )
        }

    @api.get("/storage")
    def storage():
        store = active()
        recent = store.query(
            "select count(*) events, coalesce(sum(coalesce(length(png),0)+coalesce(length(audio),0)+coalesce(length(iq),0)),0) media from events where utc>=?",
            (utc(time.time() - 86400),),
        )[0]
        return dict(
            last_24h=recent,
            total=store.size(),
            media=store.media_usage(),
            limits_mb=store.media_limits(station.config()),
            free=shutil.disk_usage(store.path.parent).free,
        )

    cache = {}
    update_lock = threading.Lock()

    @api.get("/updates")
    def updates():
        if not station.config().updates:
            return None
        with update_lock:
            if time.monotonic() >= cache.get("next", 0):
                try:
                    result = fetch_update()
                    cache.update(
                        next=time.monotonic() + 86400, value=result, error=False
                    )
                except (ValueError, OSError, KeyError, TypeError):
                    cache.update(next=time.monotonic() + 3600, error=True)
            if cache.get("error"):
                raise HTTPException(503, "Release check unavailable")
            return cache["value"]

    app.include_router(api)
    app.mount("/", StaticFiles(directory="dist", html=True, check_dir=False))
    return app


def factory():
    return create(os.environ.get("STATION_DB", "data/station.db"))
