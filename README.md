![Ionwhistle — Radio Meteor Observatory](docs/banner.png)

[![Verification](https://github.com/Hennes617/ionwhistle/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/Hennes617/ionwhistle/actions/workflows/verify.yml)
[![MIT](https://img.shields.io/badge/license-MIT-146453)](LICENSE)
[![Stage](https://img.shields.io/badge/release-0.1.0-146453)](TASKS.md)

Ionwhistle is a self-hosted radio observatory for meteor scatter. Watch a weak reflection cross the waterfall, open its spectrogram and review the evidence behind the detector's decision. Try it without hardware using synthetic signals. Live observations, replay and demo data have separate archives.

**0.1.0 · First stable release for local synthetic observations, event review, exports and archive management.** Live acquisition, recorded signal analysis and automatic classification remain experimental. There is no field validation. Start on a local machine with synthetic data. Review the [security notes](SECURITY.md) before deploying.

![Overview with synthetic signals](docs/overview.png)

[Observer’s guide and interactive demo](https://ionwhistle.waldrand.dev/) · [Release and SHA-256 files](https://github.com/Hennes617/ionwhistle/releases/tag/v0.1.0) · [Container images](https://github.com/Hennes617/ionwhistle/pkgs/container/ionwhistle)

**[Launch the browser demo](https://ionwhistle.waldrand.dev/demo/)** to explore a synthetic observation without installing anything. Review an echo, listen to its audio or export a filtered list. Settings are simulated, and edits stay in the tab.

## First observation

Install Git, Python 3.9+ and Docker with Compose. With a checkout available, run `./scripts/install.sh` inside the project. The public source installer needs no GitHub account.

```sh
git clone https://github.com/Hennes617/ionwhistle.git && cd ionwhistle && ./scripts/install.sh
```

Open the loopback address printed by the installer. Click **Try demo**. After two seconds of background estimation, watch the narrow drifting echoes and the persistent vertical line. Open **Events**, choose an event, add a note and save your review. Use **Settings → Restart setup** to configure your own input. An explicit source change may start reception. Keep your own receiver disconnected until you are ready.

[Offline guide source](docs/index.html) · [Installation, backup and recovery](DEPLOYMENT.md) · [Signal processing](DSP.md) · [Project status](TASKS.md) · [Verification report](VERIFICATION.md)

The local HTML guide opens directly in a browser. On Linux use a local Docker Engine. On a Mac use Docker Desktop or Colima. On Windows run the scripts in WSL2. The CasaOS and Portainer manifests pin the 0.1.0 image.

## What's included

- An English and German setup flow, station coordinates kept locally, two European transmitter profiles, bearing and dipole estimates, plus an opt-in signal check.
- Spectra with adjustable zoom and pan, three waterfall palettes, adaptive or fixed levels, display pause, fullscreen and PNG capture. Use Alt+1 through Alt+6 for navigation.
- Reviewable classifications, a separate short-signal count, decision logs, filters, favorites, annotations, CSV and JSON. Optional event audio and IQ. Short signals never retain IQ.
- Observation-normalized activity, manual and automatic counts, weekday heatmap, signal distributions and session gaps. Review the denominator before comparing short sessions.
- Per-archive limits, per-media budgets, two retention periods, backups, rollback and opt-in stable release checks. No station telemetry, third-party account or cloud service is required for observation.

![Reviewing a synthetic echo](docs/event.png)

## Inputs and evidence

| Input | Evidence | Important limits |
| --- | --- | --- |
| Synthetic demo | Automated DSP and browser tests | A repeatable scenario, not an estimate of field accuracy |
| CU8 file | Local file and end-of-stream tests | Match the configured sample rate and tuning offset. CF32 event clips are not raw CU8 input |
| RTL-TCP | Local protocol fixture, reconnect tests | Usually one client. Use an isolated LAN. No live hardware test |
| RTL-SDR USB | Mocked enumeration, identity and gain tests | Requires librtlsdr and explicit Linux device access. No hardware certified |

RTL-SDR Blog V3/V4, Nooelec NESDR and tuners R820T, R820T2 and R828D require individual driver and receiver checks. No SoapySDR, Airspy, SDRplay, HackRF or SDR++ Server backend is advertised. This application only receives.

## From samples to candidates

One Python receiver thread reads 100 ms of interleaved unsigned IQ at a time. A frequency shift and three stateful FIR stages reduce the stream to 12 kS/s. A windowed FFT compares each bin against its adaptive background. The detector follows the strongest eligible peak, bridges brief gaps and stores bounded event clips. Simultaneous traces can merge. A fast sweep, local carrier or aircraft can be mistaken for a meteor. The classifier returns rule-based labels without invented probabilities.

FastAPI serves the React client and reads SQLite in WAL mode. The live WebSocket is independent of the detector. Run one worker per data directory. Start with **Balanced**. Increase the threshold to suppress weaker peaks, or use Expert mode to mask a persistent narrow interferer. Check the [parameter definitions and synthetic benchmark](DSP.md) before comparing measurements.

## API examples

```sh
curl -fsS http://127.0.0.1:8080/api/v1/status
curl -fsS 'http://127.0.0.1:8080/api/v1/events?classification=Meteor&format=csv' -o candidates.csv
```

Adapt the port as needed. Read the local schema at `/openapi.json`. All writes and USB discovery require `X-Station: 1`. When a password is set use HTTP Basic with user `station` over a trusted transport. Keep configuration exports private.

## Common questions

**Why is my waterfall empty?** Check the source badge and System log. Close competing RTL-TCP clients. For USB check mapping, group access and drivers. A working receiver does not guarantee a usable transmitter geometry.

**Does a short event count?** An unreviewed short event is excluded. Its original label stays on record even if a human reclassifies it.

**Can I use this offline?** Yes, after building. Fonts and icons are bundled. Update checks are disabled by default. From a reviewed checkout run `./scripts/update.sh --local`. See [recovery procedures](DEPLOYMENT.md) before changing versions.

## Development and governance

See [Contributing](CONTRIBUTING.md), [Code of Conduct](CODE_OF_CONDUCT.md), [Security](SECURITY.md), [Roadmap](ROADMAP.md) and [Changelog](CHANGELOG.md). Released under the [MIT license](LICENSE). Bundled UI dependencies retain their [notices](public/NOTICE.txt).
