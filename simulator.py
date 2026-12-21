"""Deterministic CU8 fixtures, demo mode and loopback-only RTL-TCP source."""

import argparse
import socket
import struct
import time

import numpy as np

from dsp import Detector, Mixer, Settings

CASES = [
    (3, 0.23, 310, -190, 0.003),
    (5, 0.65, -460, 110, 0.04),
    (7, 1.8, 170, -75, 0.015),
    (10, 6.5, -720, 23, 0.02),
]


def signal(t, rng, gain=1):
    x = 0.04 * (rng.standard_normal(len(t)) + 1j * rng.standard_normal(len(t)))
    x += 0.03 * np.exp(2j * np.pi * 840 * t)
    for start, length, f, d, a in CASES:
        u = t - start
        m = (u >= 0) & (u < length)
        v = u[m]
        x[m] += gain * a * np.exp(-v / length + 2j * np.pi * (f * v + d * v * v / 2))
    m = (t >= 18) & (t < 18.03)
    x[m] += 0.28 * (rng.standard_normal(m.sum()) + 1j * rng.standard_normal(m.sum()))
    return x


def blocks(rate, seed=1, scale=1):
    rng = np.random.default_rng(seed)
    n = rate // 10
    for i in range(210):
        x = signal((np.arange(n) + i * n) / rate, rng, scale)
        x.reshape(-1, 4)[:] *= [1, 1j, -1, -1j]
        yield np.clip(x.view("d") * 128 + 127.5, 0, 255).astype("u1").tobytes()


def demo_blocks(c):
    """Repeat the synthetic sky with independent noise, timed by Receiver."""
    rng = np.random.default_rng(42)
    n = c.rate // 10
    t = np.arange(n) / c.rate
    # Offset follows the same hardware tuning convention as the real receiver.
    rotor = np.exp(2j * np.pi * c.shift_hz * t)
    rotor.reshape(-1, 4)[:] *= [1, 1j, -1, -1j]
    for cycle in range(1_000_000_000):
        for i in range(210):
            x = signal(t + i / 10, rng)
            if i == 40:
                m = t < 0.012
                x[m] += 0.006 * np.exp(-2j * np.pi * 870 * t[m])
            x *= rotor * np.exp(2j * np.pi * c.shift_hz * (i % 10) / 10)
            yield np.clip(x.view("d") * 128 + 127.5, 0, 255).astype("u1").tobytes()
        if c.demo_drop:
            raise EOFError("Simulated disconnect")


def serve(port, disconnect):
    with socket.create_server(("127.0.0.1", port)) as server:
        while True:
            conn, _ = server.accept()
            with conn:
                try:
                    conn.sendall(struct.pack(">4sII", b"RTL0", 5, 29))
                    cmds = dict(
                        struct.iter_unpack(">BI", conn.recv(25, socket.MSG_WAITALL))
                    )
                    while True:
                        start = time.monotonic()
                        for i, buf in enumerate(blocks(cmds[2])):
                            conn.sendall(buf)
                            time.sleep(max(0, start + (i + 1) / 10 - time.monotonic()))
                        if disconnect:
                            break
                except (OSError, struct.error):
                    pass


def replay(path, rate):
    with open(path, "rb") as source:
        while block := source.read(rate // 5):
            yield block


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=12345)
    p.add_argument("--disconnect", action="store_true")
    p.add_argument("--replay", help="CU8, 2.4 MS/s, center 142450000 Hz")
    p.add_argument("--benchmark", action="store_true")
    args = p.parse_args()
    if args.replay or args.benchmark:
        c = Settings()
        for seed in range(1, 6 if args.benchmark else 2):
            mix, det = Mixer(c), Detector(c)
            if args.replay:
                source = replay(args.replay, c.rate)
            else:
                source = blocks(c.rate, seed)
            for raw in source:
                if len(raw) < c.rate // 5:
                    break
                for event, _ in det.feed(mix.feed(raw)):
                    print(
                        seed,
                        event["classification"],
                        *[
                            round(event[k], 2)
                            for k in (
                                "offset",
                                "duration",
                                "max_snr",
                                "doppler",
                                "slope",
                            )
                        ],
                        flush=True,
                    )
    else:
        serve(args.port, args.disconnect)
