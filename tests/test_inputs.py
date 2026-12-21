"""Radio tests use generated samples and mocks only."""

import socket
from types import SimpleNamespace

import numpy as np
import pytest
from pydantic import ValidationError

import usb
from dsp import SHORT, Detector, Mixer, Settings
from receiver import Calibration, ReplayComplete, connect, source


@pytest.mark.parametrize(
    "kwargs",
    [
        {"source": "usb"},
        {"host": "203.0.113.1"},
        {"timezone": "../../relative"},
        {"gain": float("inf")},
        {"masks": [(-2000, 2000)]},
        {"masks": [(100, 50)]},
        {"rate": 250000},
        {"source": "unknown"},
        {"shift_hz": 50001},
    ],
)
def test_rejected_settings(kwargs):
    with pytest.raises(ValidationError):
        Settings(**kwargs)


def test_resolve_and_reject_public_target(monkeypatch):
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *args: [(0, 0, 0, "", ("203.0.113.1", 1234))]
    )
    monkeypatch.setattr(
        socket,
        "create_connection",
        lambda *args, **kwargs: pytest.fail("No network allowed"),
    )
    with pytest.raises(ValueError):
        connect(Settings(host="radio.invalid", source="tcp"))


def test_replay_once_with_short_tail(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    c = Settings(source="replay", rate=1200000)
    block = b"\x80" * (c.rate // 5)
    (tmp_path / "replay.cu8").write_bytes(block + b"\x01")
    with source(c) as take:
        assert take() == block
        with pytest.raises(ReplayComplete):
            take()


def test_explicit_demo_never_contacts_radio(monkeypatch):
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *args: pytest.fail("No DNS in demo")
    )
    monkeypatch.setattr(usb, "library", lambda: pytest.fail("No USB in demo"))
    c = Settings(iq=True)
    m, d, k = Mixer(c), Detector(c), Calibration()
    found = []
    with source(c) as take:
        for i in range(46):
            raw = take()
            found.extend(d.feed(m.feed(raw)))
            status = k.update(raw, d)
    assert status["seconds"] == 4.6
    assert status["carriers"] >= 1 and status["gain_db"] is None
    assert all(e["trace"] and e["confidence"] is None for e, _ in found)
    assert any(
        e["classification"] == SHORT and e["offset"] > 3.7 and media[2] is None
        for e, media in found
    )
    assert any(e["classification"] == "Probable Meteor" for e, _ in found)


def test_clip_indicator():
    d = Detector(Settings())
    d.live = {"noise": -80, "peak": 15}
    d.floor = np.full(len(d.f), -80.0)
    k = Calibration()
    for _ in range(10):
        state = k.update(bytes([0, 255]) * 10, d)
    assert state["quality"] == "clipping" and state["clipping_pct"] == 100


@pytest.mark.parametrize("offset", [-1003, 1527])
def test_offset_phase_is_continuous(offset):
    c = Settings(rate=1200000, shift_hz=offset)
    m = Mixer(c)
    t = np.arange(c.rate // 5) / c.rate
    x = 50 * np.exp(2j * np.pi * (c.rate / 4 + offset + 300) * t)
    raw = (x.view("d") + 127.5).astype("u1")
    out = np.concatenate([m.feed(block) for block in np.split(raw, 2)])
    assert (
        np.max(abs(np.angle(out[101:] / out[100:-1]) - 2 * np.pi * 300 / 12000)) < 0.015
    )


def test_discovery_uses_reported_gains(monkeypatch):
    def strings(index, mfr, product, serial):
        mfr.value = b"Test"
        product.value = b"Simulator"
        serial.value = b"SYNTHETIC"
        return 0

    def gains(ptr, buf):
        if buf is not None:
            buf[0], buf[1] = 0, 328
        return 2

    lib = SimpleNamespace(
        rtlsdr_get_device_count=lambda: 1,
        rtlsdr_get_device_usb_strings=strings,
        rtlsdr_get_device_name=lambda idx: b"Test",
        rtlsdr_open=lambda *args: 0,
        rtlsdr_get_tuner_gains=gains,
        rtlsdr_close=lambda ptr: 0,
    )
    monkeypatch.setattr(usb, "library", lambda: lib)
    found = usb.discover()
    assert found[0]["gains"] == [0, 32.8]
    assert found[0]["status"] == "available"


def test_hotplug_identity_rechecked_before_tuning(monkeypatch):
    closed = []

    def serial(index, mfr, product, value):
        value.value = b"REQUESTED"
        return 0

    def changed(ptr, mfr, product, value):
        value.value = b"REPLACEMENT"
        return 0

    lib = SimpleNamespace(
        rtlsdr_get_device_count=lambda: 1,
        rtlsdr_get_device_usb_strings=serial,
        rtlsdr_open=lambda *args: 0,
        rtlsdr_get_usb_strings=changed,
        rtlsdr_close=lambda ptr: closed.append(True),
    )
    monkeypatch.setattr(usb, "library", lambda: lib)
    with pytest.raises(OSError, match="changed during selection"):
        with usb.device(Settings(source="usb", serial="REQUESTED"), "REQUESTED"):
            pytest.fail("No tuner commands permitted for changed device")
    assert closed == [True]
