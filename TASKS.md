# Ionwhistle delivery ledger

A checked item has an implementation and local evidence. Open checks document missing capabilities or evidence. The 0.1.0 stable scope covers synthetic local operation, review, export and archive management. Hardware, replay and classification are experimental. See SECURITY.md for the publication review, DSP.md for reproducibility and DEPLOYMENT.md for operations.

## 1 · Isolation and architecture

- [x] Inventory original service, frontend, Docker files, workflows, documentation, tests, SQLite schema, USB wrapper, simulator and DSP. Build a fresh Git history, preserve the MIT notice and replace all station defaults.
- [x] Retain the three-stage FIR and FFT detector. Replace fixed confidence numbers with explicit rules. Separate control settings, live data, replay and simulation.
- [x] Use isolated local test paths, an isolated ARM64 Docker VM, synthetic fixtures and a loopback protocol server. No existing receiver, host or deployment is needed.

## 2–4 · Name, product and interface

- [x] Screen alternatives, design an SVG mark, favicon, app icon, banner and social preview. Document typography, palettes and limitations in BRAND.md.
- [x] Offline observation, no mandatory accounts, telemetry, third-party runtime scripts or remote fonts. English default, responsive navigation, shortcuts, system/light/dark themes, keyboard review dialog and native controls.
- [x] Inspect desktop and phone captures and run a three-width browser flow. Correct the half-bin frequency-axis error and trim the compact mobile table.
- [ ] Independent international trademark clearance, assistive-technology audit and physical touch-device validation remain open.

## 5 · Installation and recovery

- [x] Docker Compose, loopback defaults, platform and port detection, non-root runtime, local build, update, rollback, backup, restore and uninstall. ARM64 isolated lifecycle exercised. CasaOS, Portainer, USB and replay manifests supplied.
- [ ] End-user testing on Raspberry Pi OS, WSL2, CasaOS and Portainer. A container smoke test does not qualify every host OS.

## 6–8 · Setup, receivers and controls

- [x] Eight stages, instant synthetic demo, experience levels, station metadata, transmitter geometry, antenna estimate, reception check, summary, editable settings and restartable setup.
- [x] USB enumeration on request, identity check, gain queries, TCP host validation, latency, reconnect, single-client guidance, CU8 replay and separate storage. Diagnostics cover clipping, background, persistent peaks and threshold suggestion. PPM remains manual.
- [x] Presets, validated tuner, FFT, filter, mask, noise and class controls. JSON profile import with side-effect-free verification, export, defaults, individual reset and preview of resolution, overlap and media budget.
- [ ] Confirm V3/V4, NESDR and tuner drivers with physical devices. Inspect kernel conflicts and USB hotplug in field conditions. Docker mappings can require remapping after a device changes address.
- [ ] More backends require streaming, timestamp, gain, format and reconnect probes. SoapySDR is the preferred adapter boundary for Airspy, SDRplay and receive-only HackRF. SDR++ Server needs a separate protocol adapter. No direct support is claimed.
- [ ] Internal rate and decimation remain coupled to the validated filter bank. Do not unlock arbitrary ratios without alias and phase tests. Broader per-field explanations remain open.

## 9–10 · Observations and updates

- [x] Station summary, activity, reception, resources, separate short count, live waterfall, adaptive/manual scale, palettes, zoom, pan, speed, pointer readout, markers, pause, fullscreen, PNG and decision log.
- [x] Archive, gallery, search, UTC bounds, sorting, SNR, duration, Doppler, review and class filters, notes, favorites, CSV/JSON and adjacent event review. Event PNG, measurement metadata, SNR/Doppler traces, WAV envelope and CF32 download when present.
- [x] Hourly through yearly UTC statistics, observation-normalized rates, auto/reviewed counts, heatmap, distributions, gaps, system diagnostics, ten-minute quality summaries and sanitized export.
- [ ] A confidence filter on new records would imply unmeasured probabilities. Only legacy values can be queried by API. RTL-TCP has no sample sequence numbers. Time gaps do not establish an exact number of lost samples.
- [x] Opt-in stable version check, release notes, defer/skip, copyable host command, SHA-256, architecture and database checks, backup and rollback. No socket exposed to the web process.
- [ ] Verify a real upgrade between two published versions when both exist. Beta channel and signed provenance are future work.

## 11–14 · Measurement, language and retention

- [x] Synthetic injection, reconnect and regression tests, adaptive background, carrier masks, broadband rejection, single-ridge slope, merging, bounded duration, short-signal compact PNG and independent IQ guard. Document detection biases and sources.
- [x] White noise, variable-duration reflections, chirps, aircraft-like tracks, carrier, impulses and optional outages. Separate databases and source-labelled exports.
- [ ] Resolve overlapping tracks independently, validate weak signals against independent annotated recordings and quantify false alarms per observing hour. Synthetic fixtures cannot establish field accuracy.
- [x] English/German primary workflows, locale-aware numbers and dates, UTC and station time. Browser-local named profiles, metric and imperial distance and antenna units, total and per-media limits, per-class and short/general expiry, favorite protection, disk reserve, incremental vacuum, JSON and CSV export.
- [ ] Translate remaining raw service errors and run long-term storage and power-loss tests.

## 15–19 · Security, community, documentation and release

- [x] Validate endpoints and settings, restrict hosts/origins, require a write header, support Basic authentication and rate limits. Inspect tracked paths, binary metadata, Docker context, ignored files and workflow permissions. Run Gitleaks on source, history and frontend build and audit npm and Python dependencies.
- [x] English README, contribution and security policies, conduct, changelog, roadmap, issue/PR templates, topics and Dependabot. Local 16-topic guide with interactive synthetic trace viewer. Real application screenshots use the synthetic source.
- [x] Automated Python, model, browser, migration, mock SDR, backup, installer, updater and security checks. CI includes pinned actions, architecture-specific images, checksums, release notes, GHCR and Pages jobs.
- [x] Review remaining high-severity base image findings for each architecture. [Native scans](https://github.com/Hennes617/ionwhistle/actions/runs/50886394245) match the 15 previously reviewed advisories on each architecture. Repeat scans in release jobs.
- [x] Test anonymous GHCR pull and alpha maintenance with the revised host tools on Debian 13 ARM64 and Compose 2.26.1. Verify the backup ZIP and restore it.
- [x] Verified both stable downloads, public registry tags, a fresh Debian volume, restart, backup and restore, update from alpha and rollback. See [0.1.0 evidence](VERIFICATION.md).

## 20–21 · Evidence and handover

- [x] Record implementation, remaining gaps, local commands, screenshots and benchmark evidence. Preserve the private upstream and its installation.
- [ ] Publish field validation separately when hardware and annotated observation data are available.

## Public preview evidence

- [x] [Public repository](https://github.com/Hennes617/ionwhistle), [documentation](https://ionwhistle.waldrand.dev/), [multi-architecture container](https://github.com/Hennes617/ionwhistle/pkgs/container/ionwhistle) and [preview downloads](https://github.com/Hennes617/ionwhistle/releases/tag/v0.1.0-alpha.1) are live. Private vulnerability reporting is enabled.
- [x] Verified anonymous source installation, registry access, offline ARM64 startup, both release checksums and the hosted documentation. The [verification report](VERIFICATION.md) records limits and evidence. These results apply to the preview channel.

## Browser demo

- [x] Generate a static synthetic observation using the detector. Test all six screens, audio, downloads, review, filters, language and reset on three browser widths. Reject requests to station APIs and WebSocket connections in browser tests.
