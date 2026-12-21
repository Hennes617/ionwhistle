import logging
import socket
import struct
import threading
import time
from collections import deque
from contextlib import contextmanager

import numpy as np

from dsp import Detector, Mixer, local_address


def read(sock, n):
    buf = bytearray(n)
    view = memoryview(buf)
    while view:
        count = sock.recv_into(view)
        if not count:
            raise EOFError("RTL-TCP disconnected")
        view = view[count:]
    return buf


def connect(c):
    # Resolve once, verify the address and connect to the numeric IP. Do not
    # hand an unvalidated hostname to the second resolver in create_connection.
    for info in socket.getaddrinfo(c.host, c.port, socket.AF_INET, socket.SOCK_STREAM):
        address = info[4][0]
        if local_address(address):
            break
    else:
        raise ValueError("RTL-TCP requires a private IPv4 address")
    sock = socket.create_connection((address, c.port), timeout=4)
    try:
        if read(sock, 12)[:4] != b"RTL0":
            raise ValueError("Invalid RTL-TCP header")
        for cmd, value in [
            (2, c.rate),
            (1, c.frequency - c.rate // 4 - c.shift_hz),
            (5, c.ppm),
            (3, 1),
            (4, round(c.gain * 10)),
        ]:
            sock.sendall(struct.pack(">BI", cmd, value & 0xFFFFFFFF))
        return sock
    except Exception:
        sock.close()
        raise


class ReplayComplete(Exception):
    pass


@contextmanager
def source(c):
    """Provide one 100 ms CU8 block at a time, never silently change sources."""
    if c.source == "demo":
        from simulator import demo_blocks

        blocks = demo_blocks(c)
        yield lambda: next(blocks)
    elif c.source == "replay":
        with open("replay.cu8", "rb") as stream:

            def replay():
                raw = stream.read(c.rate // 5)
                if len(raw) < c.rate // 5:
                    raise ReplayComplete("Replay finished")
                return raw

            yield replay
    elif c.source == "usb":
        from usb import device

        with device(c, c.serial) as sock:
            yield lambda: read(sock, c.rate // 5)
    elif c.source == "tcp":
        with connect(c) as sock:
            yield lambda: read(sock, c.rate // 5)
    else:
        raise ValueError("Unknown input")


class Calibration:
    """Summarise the most recent ten seconds, never retune or change PPM."""

    def __init__(self):
        self.rails = deque(maxlen=100)
        self.peaks = deque(maxlen=100)

    def update(self, raw, det):
        values = np.frombuffer(raw, "u1")
        self.rails.append(float(np.mean((values == 0) | (values == 255))))
        if not det.live:
            return
        self.peaks.append(det.live["peak"])
        if len(self.peaks) < 10:
            return
        noise = det.live["noise"]
        strong = (det.floor > noise + 15) | (det.occupancy >= det.c.carrier_limit)
        carriers = int(np.count_nonzero(np.diff(strong.astype(int), prepend=0) > 0))
        clipping = round(100 * float(np.mean(self.rails)), 5)
        # Exclude isolated loud echoes by using the median of block peaks.
        threshold = int(np.clip(np.ceil(np.median(self.peaks) + 3), 13, 30))
        return dict(
            noise_db=noise,
            clipping_pct=clipping,
            carriers=carriers,
            threshold=threshold,
            seconds=len(self.rails) / 10,
            gain_db=det.c.gain if det.c.source in ("tcp", "usb") else None,
            quality="clipping"
            if clipping > 0.1
            else "carriers"
            if carriers
            else "nominal",
        )


class Receiver:
    def __init__(self, store):
        self.store = store
        self.source = self.calibration = self.latency_ms = None
        self.disconnects = 0
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.live = None
        self.error = None
        self.since = None
        self.last = 0
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        delay = 1
        cleanup = {}
        while not self.stop.is_set():
            self.wake.clear()
            det = None
            finished = False
            try:
                c = self.store.config()
                store = self.store.for_source(c.source)
                calibration = Calibration()
                if time.time() > cleanup.get(c.source, 0):
                    store.cleanup(c)
                    cleanup[c.source] = time.time() + 600
                mix, det = Mixer(c), Detector(c)
                opened = time.monotonic()
                with source(c) as next_block:
                    self.latency_ms = (
                        round(1000 * (time.monotonic() - opened), 1)
                        if c.source == "tcp"
                        else None
                    )
                    clock = time.monotonic()
                    blocks = 0
                    while not self.wake.is_set() and not self.stop.is_set():
                        raw = next_block()
                        if c.source in ("demo", "replay"):
                            if self.wake.wait(
                                max(0, clock + (blocks + 1) * 0.1 - time.monotonic())
                            ):
                                break
                        now = time.time()
                        if not blocks:
                            self.since = now - 0.1
                            self.source = c.source
                            store.query(
                                "insert into sessions values(?,?,NULL)",
                                (self.since, now),
                            )
                        if blocks and now - self.last > 1.5:
                            raise TimeoutError("Sample gap")
                        self.last = now
                        self.error = None
                        blocks += 1
                        if blocks % 50 == 0:
                            delay = 1
                            store.query(
                                "update sessions set end=? where start=?",
                                (now, self.since),
                            )
                            if now > cleanup[c.source]:
                                store.cleanup(c)
                                cleanup[c.source] = now + 600
                        for event, media in det.feed(mix.feed(raw)):
                            store.save(self.since, event, media, c)
                        if det.notices:
                            with store.db() as db:
                                while det.notices:
                                    offset, reason, snr, hz = det.notices.popleft()
                                    store.decision(
                                        db,
                                        self.since + offset,
                                        "Ignored",
                                        reason,
                                        snr,
                                        hz,
                                    )
                        self.live = (
                            dict(
                                det.live,
                                timestamp=now,
                                session=self.since,
                                source=c.source,
                            )
                            if det.live
                            else None
                        )
                        self.calibration = calibration.update(raw, det)
                        if blocks % 100 == 0 and self.calibration:
                            store.record_quality(now, self.calibration)
            except ReplayComplete as exc:
                self.error = str(exc)
                finished = True
            except Exception as exc:
                if self.since:
                    self.disconnects += 1
                self.error = (
                    str(exc)
                    if isinstance(
                        exc, (ValueError, TimeoutError, EOFError, PermissionError)
                    )
                    or type(exc) is OSError
                    else type(exc).__name__
                )
                logging.warning("Receiver: %s", self.error)
            finally:
                if self.since:
                    try:
                        if det and det.track:
                            t, hz, snr, _ = max(det.track, key=lambda point: point[2])
                            with store.db() as db:
                                store.decision(
                                    db,
                                    self.since + t,
                                    "Interrupted",
                                    "Receiver stopped during detection",
                                    snr,
                                    hz,
                                )
                        store.query(
                            "update sessions set end=?,reason=? where start=?",
                            (self.last, self.error or "stop/settings", self.since),
                        )
                    except Exception:
                        logging.exception("Session checkpoint")
                self.source = self.since = self.live = None
                self.calibration = self.latency_ms = None
            if finished:
                self.wake.wait()
                continue
            if self.wake.wait(delay):
                delay = 1
            else:
                delay = min(30, delay * 2)
