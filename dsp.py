"""Streaming downconverter and single-ridge transient detector."""

import io
import ipaddress
import wave
from collections import deque
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import numpy as np
from PIL import Image
from pydantic import BaseModel, Field, model_validator
from scipy.signal import firwin, upfirdn

FS = 12000
SHORT = "Short Signal"
LABELS = [
    "Probable Meteor",
    "Possible Meteor",
    "Aircraft-like Reflection",
    "Interference",
    "Unknown",
]


def local_address(host):
    address = ipaddress.ip_address(host)
    return any(
        address in ipaddress.ip_network(n)
        for n in ("10.0.0.0/8", "192.168.0.0/16", "172.16.0.0/12", "127.0.0.0/8")
    )


class Settings(
    BaseModel, extra="forbid", allow_inf_nan=False, str_strip_whitespace=True
):
    source: Literal["demo", "tcp", "usb", "replay"] = "demo"
    demo_drop: bool = False
    serial: str = Field("", max_length=128, pattern=r"^[^\x00-\x1f]*$")
    station: str = Field("Station", max_length=80)
    country: str = Field("", max_length=80)
    region: str = Field("", max_length=80)
    timezone: str = Field("UTC", max_length=80)
    antenna: str = Field("", max_length=80)
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    altitude: float | None = Field(None, ge=-500, le=9000)
    level: Literal["beginner", "advanced", "expert"] = "beginner"
    language: Literal["en", "de"] = "en"
    units: Literal["metric", "imperial"] = "metric"
    class_days: dict[str, int] = Field(default_factory=dict, max_length=5)
    short_days: int = Field(7, ge=1, le=3650)
    audio_mb: int = Field(512, ge=1, le=50000)
    iq_mb: int = Field(1024, ge=1, le=50000)
    image_mb: int = Field(512, ge=1, le=50000)
    updates: bool = False
    window: Literal["hann", "hamming", "blackman"] = "hann"
    noise_seconds: float = Field(8, ge=2, le=120)
    carrier_limit: float = Field(0.86, ge=0.1, le=1)
    masks: list[tuple[float, float]] = Field(default_factory=list, max_length=32)
    drift_limit: float = Field(180, ge=80, le=1500)
    strong_margin: float = Field(6, ge=0, le=40)
    filter_cutoff: float = Field(0.82, ge=0.8, le=0.9)
    shift_hz: int = Field(0, ge=-50000, le=50000)

    host: str = Field(
        "localhost",
        min_length=1,
        max_length=253,
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9.-]*$",
    )
    port: int = Field(1234, ge=1, le=65535)
    frequency: int = Field(143050000, ge=25000000, le=1700000000)
    rate: Literal[1200000, 1800000, 2400000] = 2400000
    gain: float = Field(32.8, ge=0, le=49.6)
    ppm: int = Field(0, ge=-200, le=200)
    fft: Literal[512, 1024, 2048, 4096] = 1024
    hop_ms: int = Field(20, ge=10, le=40)
    band: int = Field(1800, ge=100, le=4000)
    threshold: float = Field(13, ge=6, le=40)
    merge_ms: int = Field(240, ge=40, le=1000)
    minimum_ms: int = Field(80, ge=20, le=2000)
    limit_mb: int = Field(2048, ge=64, le=50000)
    days: int = Field(90, ge=1, le=3650)
    location: str = Field("", max_length=100)
    audio: bool = False
    iq: bool = False

    @model_validator(mode="after")
    def local(self):
        if any(
            name not in LABELS or not 1 <= days <= 3650
            for name, days in self.class_days.items()
        ):
            raise ValueError("Invalid classification or retention period")
        try:
            ZoneInfo(self.timezone)
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError("Invalid time zone") from None
        if self.host.replace(".", "").isdecimal() and not local_address(self.host):
            raise ValueError("Only private IPv4 addresses are supported")
        if self.source == "usb" and not self.serial:
            raise ValueError("Select an RTL-SDR serial number")
        if self.merge_ms < self.hop_ms or self.hop_ms * 12 > self.fft:
            raise ValueError("Invalid FFT step")
        usable = np.abs(np.fft.fftfreq(self.fft, 1 / FS)) <= self.band
        for lo, hi in self.masks:
            if not -4500 <= lo < hi <= 4500:
                raise ValueError("Mask bounds must increase within ±4500 Hz")
            f = np.fft.fftfreq(self.fft, 1 / FS)
            usable &= (f < lo) | (f > hi)
        if not usable.any():
            raise ValueError("Masks cover entire search band")
        return self


class Mixer:
    def __init__(self, c):
        self.rotor = np.tile(np.array([1, -1j, -1, 1j], np.complex64), c.rate // 40)
        # A phase-continuous offset; phase resets each second for integer Hz.
        self.phase_step = -2j * np.pi * c.shift_hz / 10
        self.block = 0
        if c.shift_hz:
            self.rotor *= np.exp(
                -2j * np.pi * c.shift_hz * np.arange(len(self.rotor)) / c.rate
            )
        self.stages = []
        for d in (10, 5, c.rate // (50 * FS)):
            self.stages.append(
                (
                    d,
                    firwin(
                        32 * d + 1, c.filter_cutoff / d, window=("kaiser", 8)
                    ).astype("f"),
                    np.zeros(32 * d, "F"),
                )
            )

    def feed(self, raw):
        x = (np.frombuffer(raw, "u1").astype("f") - 127.5).view("F") / 128
        if len(x) != len(self.rotor):
            raise ValueError("Expected 100 ms CU8")
        x *= self.rotor
        if self.phase_step:
            x *= np.exp(self.phase_step * self.block)
            self.block = (self.block + 1) % 10
        for d, h, state in self.stages:
            y = np.concatenate((state, x))
            state[:] = y[-len(state) :]
            x = upfirdn(h, y, down=d)[32 : 32 + len(x) // d]
        return x


def media(rows, samples, c, *, short):
    v = np.clip((np.array(rows)[::-1] + 4) / 34, 0, 1)
    colors = np.array(
        [[5, 10, 26], [28, 38, 92], [69, 82, 190], [52, 201, 245], [250, 248, 203]]
    )
    out = io.BytesIO()
    if short:
        # Keep each measured time/frequency cell once, with an indexed color map.
        image = Image.fromarray(np.rint(v * 255).astype("u1"))
        palette = np.stack(
            [
                np.interp(np.linspace(0, 1, 256), np.linspace(0, 1, 5), channel)
                for channel in colors.T
            ],
            axis=-1,
        )
        image.putpalette(palette.astype("u1").tobytes())
        image.save(out, "PNG")
    else:
        rgb = np.stack(
            [np.interp(v, np.linspace(0, 1, 5), channel) for channel in colors.T],
            axis=-1,
        )
        Image.fromarray(rgb.astype("u1")).resize((800, 320)).save(out, "PNG")
    if not c.audio and (short or not c.iq):
        return out.getvalue(), None, None
    audio = None
    x = np.concatenate(samples)
    if c.audio:
        a = (x * np.exp(2j * np.pi * 2200 * np.arange(len(x)) / FS)).real
        stream = io.BytesIO()
        with wave.open(stream, "wb") as w:
            w.setparams((1, 2, FS, 0, "NONE", ""))
            w.writeframes((a * 30000 / max(abs(a).max(), 1e-8)).astype("<i2").tobytes())
        audio = stream.getvalue()
    return (
        out.getvalue(),
        audio,
        x.astype("<c8").tobytes() if c.iq and not short else None,
    )


class Detector:
    def __init__(self, c):
        self.c = c
        self.step = c.hop_ms * 12
        self.buf = np.empty(0, "F")
        self.w = {"hann": np.hanning, "hamming": np.hamming, "blackman": np.blackman}[
            c.window
        ](c.fft).astype("f")
        self.axis = np.fft.fftshift(np.fft.fftfreq(c.fft, 1 / FS))
        self.sel = abs(self.axis) <= 4500
        self.f = self.axis[self.sel]
        self.inside = abs(self.f) <= c.band
        for lo, hi in c.masks:
            self.inside &= (self.f < lo) | (self.f > hi)
        self.warm = []
        self.t = 0
        self.track = []
        self.history = deque(maxlen=400 // c.hop_ms)
        self.rows = []
        self.samples = []
        self.live = None
        self.blocked = False
        self.busy = 0
        self.notices = deque(maxlen=32)
        self.last_notice = {}
        self.merges = 0
        self.occupancy = np.zeros(len(self.f), dtype=np.float32)

    def notice(self, reason, snr, hz):
        # Bound logging even when the noise floor changes rapidly.
        if self.t - self.last_notice.get(reason, -5 * FS) >= 5 * FS:
            self.notices.append(
                (self.t / FS - self.step / FS, reason, float(snr), float(hz))
            )
            self.last_notice[reason] = self.t

    def feed(self, x):
        self.buf = np.concatenate((self.buf, x))
        events = []
        while len(self.buf) >= self.c.fft:
            frame = self.buf[: self.c.fft]
            p = 20 * np.log10(
                1e-10
                + abs(np.fft.fftshift(np.fft.fft(frame * self.w))[self.sel])
                / self.w.sum()
            )
            self.t += self.step
            event = self.detect(p, frame[: self.step].copy())
            if event:
                events.append(event)
            self.buf = self.buf[self.step :]
        return events

    def detect(self, p, chunk):
        c = self.c
        if self.t <= 2 * FS:
            self.warm.append(p)
            self.floor = np.median(self.warm, axis=0)
            return
        delta = p - self.floor
        self.floor += np.clip(delta, -5, 5) * (c.hop_ms / (1000 * c.noise_seconds))
        broad = np.mean(delta > 9) > 0.28
        # After sustained occupancy, mask only the persistent bins.
        self.occupancy += ((delta > c.threshold - 3) - self.occupancy) * (
            c.hop_ms / 4000
        )
        usable = self.inside & (self.occupancy < c.carrier_limit)
        k = np.argmax(np.where(usable, delta, -999))
        peak = float(delta[k])
        hit = (usable[k] and peak >= c.threshold) or broad
        strongest = int(np.argmax(delta))
        if delta[strongest] >= c.threshold and not usable[strongest]:
            self.notice(
                "Persistent carrier masked"
                if self.inside[strongest]
                else "Outside search band or masked",
                delta[strongest],
                self.f[strongest],
            )
        if not hit and usable[k] and peak >= c.threshold - 1 and not self.track:
            self.notice(f"Below threshold of {c.threshold:g} dB", peak, self.f[k])
        self.live = dict(
            db=p.round(1).tolist(),
            start=float(self.f[0]),
            bin=FS / c.fft,
            noise=float(np.median(self.floor)),
            peak=peak,
            marker=float(self.f[k]) if hit and not self.blocked else None,
            broad=bool(broad),
        )
        pair = (delta, chunk)
        self.history.append(pair)
        t = self.t / FS
        if self.blocked:
            if hit:
                self.busy = t
                self.notice("Holdoff after sustained signal", peak, self.f[k])
            if t - self.busy > 1:
                self.blocked = False
            return
        if hit and not self.track:
            self.merges = 0
            self.rows, self.samples = map(list, zip(*self.history))
        elif self.track:
            self.rows.append(delta)
            self.samples.append(chunk)
        if hit:
            if self.track and t - self.track[-1][0] > 1.5 * self.step / FS:
                self.merges += 1
            self.track.append((t, self.f[k], peak, broad))
        if not self.track:
            return
        if t - self.track[0][0] >= 15:
            self.blocked = True
            self.busy = t
        elif t - self.track[-1][0] < c.merge_ms / 1000:
            return
        times, f, s, b = np.array(self.track).T
        self.track = []
        # Discard isolated distant peaks before estimating the ridge slope.
        if len(s) >= 5 and not b.any():
            jumps = np.abs(np.diff(f)) > max(180, 4 * FS / c.fft)
            good = ~(np.r_[True, jumps] & np.r_[jumps, True])
            if good.sum() >= 0.75 * len(s):
                times, f, s = times[good], f[good], s[good]
        duration = times[-1] - times[0] + self.step / FS
        hit_ms = len(s) * c.hop_ms
        short = not b.any() and hit_ms < c.minimum_ms
        slope = np.polyfit(times - times[0], f, 1)[0] if len(s) > 1 else 0
        spread = np.std(f - slope * (times - times[0]))
        if short:
            label = None
        elif b.any() or (duration > 6 and np.ptp(f) < 2 * FS / c.fft):
            label = 3
        elif duration > 4 and spread < 80:
            label = 2
        elif spread > c.drift_limit or duration > 4:
            label = 4
        elif s.max() >= c.threshold + c.strong_margin and duration >= 0.12:
            label = 0
        else:
            label = 1
        event = dict(
            offset=times[0] - self.step / FS,
            duration=duration,
            max_snr=s.max(),
            mean_snr=s.mean(),
            frequency=c.frequency + np.median(f),
            doppler=np.median(f),
            slope=slope,
            classification=SHORT if short else LABELS[label],
            hit_ms=hit_ms,
            merges=self.merges,
            reason=(
                f"Too short · {hit_ms} ms below {c.minimum_ms} ms minimum"
                if short
                else "Broadband impulse"
                if b.any()
                else "Stationary carrier"
                if label == 3
                else "Long, smooth track"
                if label == 2
                else "Ambiguous track"
                if label == 4
                else "Duration and SNR met"
            ),
            confidence=None,
            trace=np.column_stack((times - times[0], f, s)).round(3).tolist(),
        )
        return event, media(self.rows, self.samples, c, short=short)
