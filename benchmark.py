"""Measure simulated real-time cost, CPU seconds and peak RSS without radios."""

import argparse
import json
import platform
import threading
import time
from itertools import islice

import psutil

from dsp import Detector, Mixer, Settings
from receiver import Calibration
from simulator import demo_blocks


def benchmark(seconds=21, rate=2400000):
    c = Settings(rate=rate)
    proc = psutil.Process()
    done = threading.Event()
    high = proc.memory_info().rss

    def sample():
        nonlocal high
        while not done.wait(0.02):
            high = max(high, proc.memory_info().rss)

    meter = threading.Thread(target=sample, daemon=True)
    meter.start()
    start, wall = time.process_time(), time.perf_counter()
    d, m, k = Detector(c), Mixer(c), Calibration()
    labels = []
    try:
        for i, raw in enumerate(islice(demo_blocks(c), 10 * seconds)):
            for event, _ in d.feed(m.feed(raw)):
                labels.append(event["classification"])
            k.update(raw, d)
            time.sleep(max(0, wall + (i + 1) / 10 - time.perf_counter()))
    finally:
        done.set()
        meter.join()
    elapsed = time.perf_counter() - wall
    cpu = time.process_time() - start
    return dict(
        os=platform.system(),
        machine=platform.machine(),
        python=platform.python_version(),
        rate=rate,
        seconds=seconds,
        elapsed=round(elapsed, 3),
        cpu_seconds=round(cpu, 3),
        cpu_one_core_percent=round(100 * cpu / elapsed, 2),
        peak_rss_mib=round(high / 1048576, 2),
        classes=labels,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seconds", type=int, default=21)
    p.add_argument("--rate", type=int, default=2400000)
    args = p.parse_args()
    if args.seconds < 1:
        p.error("Duration must be positive")
    print(json.dumps(benchmark(args.seconds, args.rate), indent=2))
