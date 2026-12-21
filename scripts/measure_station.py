"""Measure the HTTP station process under one 10 Hz WebSocket subscription."""

import asyncio
import json
import time
import urllib.request

import psutil
import websockets


async def run():
    base = "127.0.0.1:8080/api/v1/"

    def get(endpoint):
        with urllib.request.urlopen("http://" + base + endpoint, timeout=4) as response:
            return json.load(response)

    host = next(
        p
        for p in psutil.process_iter()
        if p.pid != 1
        and "app:factory" in p.cmdline()
        and p.memory_info().rss > 50000000
    )
    first = get("status")
    assert first["source"] == "demo"
    async with websockets.connect(
        "ws://" + base + "live", origin="http://127.0.0.1:8080", proxy=None
    ) as conn:
        start = time.monotonic()
        cpu = sum(host.cpu_times()[:2])
        peak = 0
        frames = 0
        while time.monotonic() - start < 42:
            frame = json.loads(await asyncio.wait_for(conn.recv(), timeout=4))
            if frame:
                assert frame["source"] == "demo"
                frames += 1
            peak = max(peak, host.memory_info().rss)
            if frames % 20 == 1:
                get("status")
                get("events?limit=6")
        elapsed = time.monotonic() - start
        cpu = sum(host.cpu_times()[:2]) - cpu
        print(
            json.dumps(
                dict(
                    system="Linux container",
                    version=first["version"],
                    elapsed_s=round(elapsed, 2),
                    frames=frames,
                    peak_RSS_MiB=round(peak / 2**20, 2),
                    cpu_percent_single_core=round(cpu * 100 / elapsed, 2),
                    disconnects=get("status")["disconnects"] - first["disconnects"],
                ),
                indent=2,
            )
        )


asyncio.run(run())
