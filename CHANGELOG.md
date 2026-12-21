# Changelog

## 0.1.0 · Local observatory

- First stable channel for synthetic observations, dashboard, event review, export and local archive operations. The maintenance scripts verify image checksums and support rollback.
- Explore the bilingual [browser demo](https://ionwhistle.waldrand.dev/demo/) with real detector output from a fixed synthetic recording. History repeats this sample. Settings do not retune the recording. Edits are tab-local.
- Refresh the host scripts and Compose file together before upgrading from alpha on Debian 13. Compose 2.26 reads the offline maintenance policy from the manifest. Use a dedicated volume for new installations.
- Live hardware, replay and classification remain experimental. No physical tuner or field accuracy claims. Bind to loopback and use trusted data. Review [remaining OS advisories](SECURITY.md).

## 0.1.0-alpha.2 · Observer controls

- Store named, validated drafts on a trusted browser and switch distance and antenna units.
- Shorten retention by effective classification while preserving favorites and the general time limit.
- Reuse waterfall rows between frames, label synthetic captures and show track duration and media units.
- Add a reproducible whole-station benchmark. See the [verification report](VERIFICATION.md) for the initial baseline.

## 0.1.0-alpha.1 · Experimental preview

- Added isolated synthetic, recorded and live station archives with a local setup wizard and bilingual monitoring UI.
- Introduced receiver diagnostics, calibrated display controls, rule explanations and trace review. Retained the 2.4 MS/s acquisition path.
- Added private configuration validation, retention budgets, protected favorites, local authentication, backup and recovery tools.
- Added offline documentation, installation guides, deployment manifests and automated checks.

Do not attach an existing station volume to an alpha build.
