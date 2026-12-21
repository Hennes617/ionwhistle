"""Optional synchronous receive-only librtlsdr backend."""

import ctypes as ct
from contextlib import contextmanager
from ctypes.util import find_library


def library():
    try:
        lib = ct.CDLL(find_library("rtlsdr") or "librtlsdr.so.0")
    except OSError:
        raise OSError("Install librtlsdr with support for your tuner") from None
    lib.rtlsdr_get_device_name.restype = ct.c_char_p
    return lib


def discover():
    """Only invoked by explicit scan. Never change configured tuner settings."""
    lib = library()
    results = []
    for idx in range(lib.rtlsdr_get_device_count()):
        fields = [ct.create_string_buffer(256) for _ in range(3)]
        status = lib.rtlsdr_get_device_usb_strings(idx, *fields)
        manufacturer, product, serial = (
            field.value.decode("utf8", "replace") for field in fields
        )
        name = (lib.rtlsdr_get_device_name(idx) or b"RTL-SDR").decode("utf8", "replace")
        item = dict(
            index=idx,
            name=product or name,
            manufacturer=manufacturer,
            serial=serial,
            rates=[1200000, 1800000, 2400000],
            gains=[],
            status="unavailable",
        )
        results.append(item)
        if status:
            item["status"] = "permission or busy"
            continue
        ptr = ct.c_void_p()
        if lib.rtlsdr_open(ct.byref(ptr), idx):
            item["status"] = "busy or kernel driver"
            continue
        try:
            n = lib.rtlsdr_get_tuner_gains(ptr, None)
            if 0 < n <= 512:
                gains = (ct.c_int * n)()
                if lib.rtlsdr_get_tuner_gains(ptr, gains) == n:
                    item["gains"] = [v / 10 for v in gains]
            item["status"] = "available" if serial else "missing serial"
        finally:
            lib.rtlsdr_close(ptr)
    for item in results:
        if (
            item["serial"]
            and sum(other["serial"] == item["serial"] for other in results) > 1
        ):
            item["status"] = "duplicate serial"
    return results


class USB:
    def __init__(self, lib, dev):
        self.lib, self.dev = lib, dev
        self.pending = bytearray()
        self.block = ct.create_string_buffer(16384)

    def recv_into(self, view):
        if not self.pending:
            count = ct.c_int()
            if (
                self.lib.rtlsdr_read_sync(
                    self.dev, self.block, len(self.block), ct.byref(count)
                )
                or count.value <= 0
            ):
                raise OSError("USB read failed")
            self.pending.extend(self.block.raw[: count.value])
        n = min(len(view), len(self.pending))
        view[:n] = self.pending[:n]
        del self.pending[:n]
        return n


@contextmanager
def device(c, serial):
    lib = library()
    matches = []
    for i in range(lib.rtlsdr_get_device_count()):
        value = ct.create_string_buffer(256)
        if (
            not lib.rtlsdr_get_device_usb_strings(i, None, None, value)
            and value.value == serial.encode()
        ):
            matches.append(i)
    if len(matches) > 1:
        raise OSError("Duplicate RTL-SDR serial numbers")
    if not matches:
        raise OSError("RTL-SDR not found. Check USB permissions and device mapping")
    idx = matches[0]
    ptr = ct.c_void_p()
    if idx < 0 or lib.rtlsdr_open(ct.byref(ptr), idx):
        raise OSError("RTL-SDR busy. Close other clients and check DVB kernel driver")
    try:
        # USB indices can change between enumeration and open on hotplug.
        identity = ct.create_string_buffer(256)
        if (
            lib.rtlsdr_get_usb_strings(ptr, None, None, identity)
            or identity.value != serial.encode()
        ):
            raise OSError("USB device changed during selection. Rescan devices")
        for name, value in [
            ("sample_rate", c.rate),
            ("center_freq", c.frequency - c.rate // 4 - c.shift_hz),
            ("freq_correction", c.ppm),
            ("tuner_gain_mode", 1),
            ("tuner_gain", round(c.gain * 10)),
        ]:
            result = getattr(lib, "rtlsdr_set_" + name)(ptr, value)
            if result and not (name == "freq_correction" and result == -2):
                raise OSError(name)
        if lib.rtlsdr_reset_buffer(ptr):
            raise OSError("USB reset failed")
        yield USB(lib, ptr)
    finally:
        lib.rtlsdr_close(ptr)
