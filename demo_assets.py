"""Generate the public playground entirely from deterministic synthetic IQ."""

import json
from itertools import islice
from pathlib import Path

import numpy as np

from app import VERSION, create
from dsp import Detector, Mixer, Settings
from receiver import Calibration
from simulator import demo_blocks


def build(root):
    root.mkdir(exist_ok=True, parents=True)
    config = Settings(audio=True, iq=True)
    mixer, detector, calibration = Mixer(config), Detector(config), Calibration()
    frames, events = [], []
    for i, raw in enumerate(islice(demo_blocks(config), 210)):
        for event, media in detector.feed(mixer.feed(raw)):
            key = str(len(events))
            for suffix, blob in zip(("png", "wav", "cf32"), media):
                if blob:
                    (root / f"{key}.{suffix}").write_bytes(blob)
            events.append(
                dict(
                    event,
                    key=key,
                    has_audio=int(bool(media[1])),
                    has_iq=int(bool(media[2])),
                    has_png=1,
                    ready=i,
                )
            )
        quality = calibration.update(raw, detector)
        if detector.live:
            frames.append(dict(detector.live, tick=i))
    assert frames and events and quality
    payload = dict(
        version=VERSION,
        settings=config.model_dump(),
        schema=Settings.model_json_schema()["properties"],
        frames=frames,
        events=events,
        quality=quality,
    )
    (root / "sky.json").write_text(
        json.dumps(
            payload,
            default=lambda n: n.item() if isinstance(n, np.generic) else str(n),
            allow_nan=False,
            separators=(",", ":"),
        )
    )
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        schema = create(Path(tmp) / "station.db", start=False).openapi()
        (root / "openapi.json").write_text(json.dumps(schema))


if __name__ == "__main__":
    build(Path("docs/demo/samples"))
