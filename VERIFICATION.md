# Verification report · 0.1.0

Tested 21 December 2026 on [release 0.1.0](https://github.com/Hennes617/ionwhistle/releases/tag/v0.1.0). Stable scope covers local synthetic operation, review, exports and archive handling. No physical tuner or independently labelled field recording was used.

- The [release workflow](https://github.com/Hennes617/ionwhistle/actions/runs/50887567115) passed 48 Python and four model tests, frontend build, browser checks, audits and native Linux AMD64 and ARM64 container lifecycles. Scans on both architectures returned zero critical and 51 high package matches from the same 15 unfixed advisories reviewed in [SECURITY.md](SECURITY.md).
- The [live browser demo](https://ionwhistle.waldrand.dev/demo/) passed Chrome checks at 390, 820 and 1440 pixels. Tests covered all six views, zoom, pause, media loading, IQ download, review, filtering, export, language switch, simulated USB, and reset. No station API or WebSocket requests were observed. A separate two-tab check verified review isolation, reload persistence, reset and CSV formula escaping.
- Anonymous downloads of both published archives matched SHA256SUMS. The public GHCR tags `0.1.0` and `latest` resolved to the same AMD64 and ARM64 index `sha256:213318f37582499397249591689e8a7a9dde1b6ca7c884aee542a9a4d1785a92`.
- On an isolated Debian 13 ARM64 VM with Docker 26.1.5 and Compose 2.26.1, the alpha maintenance command failed because Compose lacked support for `run --pull`. The updated host tools use the manifest pull policy. An anonymous alpha.2 installation with these tools passed ZIP validation and restore. The updater fetched the stable ARM64 release, verified it, switched images and rolled back. All 148 event IDs captured before download were present after each transition.
- A second anonymous checkout of the public tag used a separate empty volume and the published ARM64 image. Initial status showed an unconfigured demo station. Configuration and events survived restart. ZIP validation, restore, health checks and uninstall succeeded. No stable-to-stable upgrade has been tested.

## Historical evidence · 0.1.0-alpha.1

Tested on 21 December 2026. These results apply to the [preview tag](https://github.com/Hennes617/ionwhistle/releases/tag/v0.1.0-alpha.1). They do not establish detection accuracy in the field.

| Check | Result and scope |
| --- | --- |
| Source isolation | Independent root commit. The input clone remained clean. Gitleaks scanned the clean tree, built UI and all 20 commits then available, including dependency branches. No matches. PNG metadata checks found no EXIF data. |
| Dependencies | npm audit and pip-audit reported no known vulnerabilities in the tested application dependencies. See [the OS layer review](SECURITY.md) for unresolved Debian advisories. |
| Local automated suite | 46 Python cases, four JavaScript tests, TypeScript build, Ruff and formatting passed. One FastAPI TestClient deprecation warning about httpx. |
| Browser | Chrome at widths 390, 820 and 1440. English demo start, German wizard, six views, display pause, review, export and network configuration draft. No physical device access. |
| Native CI | [Main verification](https://github.com/Hennes617/ionwhistle/actions/runs/50809942350) and [tag pipeline](https://github.com/Hennes617/ionwhistle/actions/runs/50809947828) passed. Native AMD64 and ARM64 installs, health, UID, backup, restore, local upgrade, rollback and uninstall were exercised. |
| Anonymous installation | A fresh unauthenticated HTTPS clone at fa722cb built in a separate Linux ARM64 VM with an empty Docker credential directory and a local Compose plugin. The service passed health checks on loopback. |
| Receiver boundary | An isolated loopback RTL-TCP simulator disconnected after one cycle. The server reconnected, archived six synthetic events and produced WAV and IQ media. Returning to demo restored the separate demo archive. |
| Public site | All 16 sections were present. The interactive example switched traces at 390 and 1280 pixels, loaded images and produced no browser errors. |
| Registry | Anonymous manifest inspection showed linux/amd64 and linux/arm64. The ARM64 image started with networking disabled, dropped capabilities, read-only root and no SDR. It generated demo events and reported healthy. |
| Release integrity | Both public Docker archives downloaded without authentication and matched the two SHA-256 values below. The digest file shares the publisher's trust boundary. |
| Resources | [DSP-only](docs/benchmark.json) and [API plus DSP](docs/station-benchmark.json) measurements have different workloads. See [instructions](DSP.md) for scope and reproduction. |

## Download fingerprints

```text
a03545d0f8911cf52dbfb93f6480ed32739ed7ba179843228c8c0e53da76091c  ionwhistle-amd64.tar.gz
e51b8256abd0d3a6af109586711f9b7ce0e6180b943bd9d7cf0d171d3da721e0  ionwhistle-arm64.tar.gz
```

The registry index digest was `sha256:bba831f7d410c652de866be56ac4db3229ba85703f464ee634323c3b5d6b8a6f`. It identifies the multi-architecture manifest, not an archive file.

## Not verified

No physical tuner, driver combination, real meteor data, long-duration disk test, field antenna or independent station was used. The network protocol fixture cannot establish hardware compatibility. No stable-to-stable update exists to test. See the [open items](TASKS.md).
