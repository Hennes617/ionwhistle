# Security policy

Report issues privately through [GitHub private vulnerability reporting](https://github.com/Hennes617/ionwhistle/security/advisories/new) when enabled. If unavailable, request a private contact channel without disclosing details in a public issue. Include version, affected component, impact and a minimal synthetic example. Never send station databases, identifying screenshots, tokens, device serials or raw network logs.

## Trust boundaries

- The default installation is for one trusted operator on loopback. Local processes and other users of that machine can control an unauthenticated station. Enable a strong password on shared computers. A signed-in operator can change receiver endpoints and access private recordings.
- Do not expose HTTP Basic credentials over a network without TLS. Host and origin checks and request throttling supplement access controls. They cannot isolate mutually untrusted operators. Restrict network egress to the equipment you administer.
- Containers drop capabilities and run as a numeric unprivileged user with a read-only root filesystem. Only the data volume and temporary memory filesystem are writable. No Docker socket, host networking, USB or recording mounts are required for demo mode.
- Treat exported configuration, review notes, backups, logs, local URLs and receiver metadata as sensitive. Inspect diagnostics before sharing. Only restore archives you created and trust.
- Updates run on the host at the operator's request. Optional version checks contact GitHub, revealing normal connection metadata such as the station's public IP. Package installation also contacts public registries.

## Release gate

Before a public tag, inspect the clean source history and generated assets, audit Python and npm dependencies, scan final container layers and archives, verify configuration defaults and rerun setup, recovery and browser tests. Build only from a reviewed clean tree. Keep releases immutable. Enable private vulnerability reporting, protect main and version tags, review workflow permissions and enable GitHub Pages from Actions. Verify both registry visibility and anonymous downloads independently after publication. No supported stable series exists before the first release.

## Pre-release image review, 2026-12-21

A local Linux ARM64 build was scanned with Trivy 0.77.0 against Debian 13.8. The runtime filesystem returned zero secret matches and zero critical findings. Fifteen distinct high-severity Debian advisories appeared across 51 package matches. Trivy listed no fixed Debian versions for these high findings. The scan found no vulnerable installed Python application dependencies. This is a point-in-time result for the tested build, not a guarantee about future builds or AMD64.

- SQLite findings include CVE-2026-119373, CVE-2026-119374, CVE-2026-119379, CVE-2026-119586, CVE-2026-154739 and CVE-2026-154740. The application does not implement FTS5 search, changeset import or the SQLite command-line recovery tool. Restoring arbitrary databases remains unsafe. Keep restore offline and operator-only.
- System package findings include CVE-2025-69720, CVE-2026-16742, CVE-2026-54369, CVE-2026-76642, CVE-2026-78408 through CVE-2026-78410, CVE-2026-91094 and CVE-2026-9538. The service runs without root or Linux capabilities and does not provide package management or host mount endpoints.

Rebuild with patched base packages when available. Recheck both architectures, review residual risk and test clean installs before tagging a release. CI reports high and critical vulnerabilities and fails when it finds a fixable high or critical vulnerability or a secret.

## Alpha distribution decision

The [native CI run](https://github.com/Hennes617/ionwhistle/actions/runs/50809032525) exercised installation, recovery and update on AMD64 and ARM64. Both runtime scans recorded 51 high package matches and zero critical matches. No fixable high match remained. The review found no application route for invoking mount helpers, package extraction, privilege management, curses input or home-record management. No SQL search extension, user-supplied SQL or changeset input is enabled. Offline database restoration remains a trust boundary. These controls limit exposure without eliminating the underlying vulnerabilities.

For the experimental build, keep the default loopback binding, use synthetic input or authorized devices only, and never load untrusted backups. Do not rely on this build as an internet-facing service or an unattended production station. Recheck advisories on each build. Alpha manifests must not advance the stable channel.

## 0.1.0 support boundary

Use the local station on loopback with trusted inputs and backups. The stable channel covers synthetic operation, review, export and local archive maintenance. Direct hardware, network acquisition, replay and classification are experimental. Keep this service behind an SSH tunnel when using another computer. The public browser demo serves fixed synthetic assets. It has no station backend, and tab storage is not suitable for sensitive information.

Release jobs block all critical findings, fixable high findings and detected secrets on either architecture. The OS advisories reviewed above remain a residual risk. Do not expose a station directly to the internet.
