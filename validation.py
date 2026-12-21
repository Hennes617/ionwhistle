"""Reproducible, separate sensitivity check. No station or network access."""

from collections import Counter

from dsp import LABELS, Detector, Mixer, Settings
from simulator import CASES, blocks


def validate(seed, scale):
    c = Settings()
    d, m = Detector(c), Mixer(c)
    results = [r for buf in blocks(c.rate, seed, scale) for r, _ in d.feed(m.feed(buf))]
    matches = Counter()
    for r in results:
        if r["classification"] in LABELS[:2]:
            index = next(
                (
                    i
                    for i, (start, length, *_) in enumerate(CASES[:3])
                    if start - 0.2 <= r["offset"] <= start + length
                ),
                None,
            )
            matches[str(index)] += 1
    return [matches[str(i)] for i in [0, 1, 2, None]], [
        r["classification"] for r in results
    ]


if __name__ == "__main__":
    for scale in [0.25, 0.08, 0.0]:
        for seed in range(101, 104):
            print(scale, seed, *validate(seed, scale), flush=True)
