# Running Ionwhistle

## Install from a trusted checkout

You need Git, Python 3.9 or newer, Docker with the Compose v2 plugin or newer, and permission to run Docker. Check with `python3 --version`, `docker info` and `docker compose version`. Docker runs applications in isolated containers. Compose keeps the same data volume when the container is replaced. Use a **local** Docker context. Anyone with control over Docker can access the host and station data.

- Debian, Ubuntu and 64-bit Raspberry Pi OS users can use the [Docker Engine guide](https://docs.docker.com/engine/install/) for their distribution. Choose 64-bit ARM or x86 Linux.
- On macOS use Docker Desktop or Colima. On Windows use a WSL2 Linux terminal with Docker Desktop WSL integration and Linux containers. Keep the checkout in the Linux filesystem.
- For CasaOS or Portainer after the first image release, import the corresponding `casaos.yaml` or `portainer.yaml` as a custom app or standalone stack. Confirm the image exists, the host port binds to loopback, and the volume is persistent. Manager-specific installs require their own backup and upgrade process. These manifests have been syntax-checked only.

From the project directory run

```sh
./scripts/install.sh
```

The installer builds from local source with public dependencies, checks Docker and the CPU architecture, chooses a local port between 8080 and 8179, saves its selection in a private .env file and waits for a successful health check. Follow the printed URL. The first build needs internet access. Start in Demo to check your setup. No receiver is needed. A second install refuses to overwrite an existing container. Use `docker compose up -d --wait` to restart an installed one.

To access a headless server from your computer, open a terminal on your computer and run `ssh -N -L 8080:127.0.0.1:8080 user@server`, replacing the login and port as needed. Leave that terminal open and browse to http://127.0.0.1:8080. Keep the loopback binding. Do not expose the port to the internet.

## Private configuration and devices

For a password prompt, add a unique random `STATION_PASSWORD` in the local .env file, use single quotes around the value, set `chmod 600 .env` and run `docker compose up -d --wait`. The user is `station`. This is HTTP Basic authentication. Keep the browser connection inside loopback, an SSH tunnel or HTTPS. For a trusted HTTPS reverse proxy set `STATION_HOSTS` to its comma-separated hostnames without ports. Preserve the Host and Origin headers and forward WebSocket upgrades. Use a dedicated hostname. Keep external authentication and firewall rules in place.

For a network receiver select RTL-TCP in setup. Use the actual host's LAN address as seen by Docker. Loopback inside the container points to the container itself. A typical rtl_tcp process accepts one client at a time. Never use an existing receiver without the operator's permission.

Direct USB on Linux is opt-in. The image includes Debian's librtlsdr. Confirm support for the exact tuner and driver on your host, especially for V4. Find the node with `lsusb` and verify its group and permissions with `ls -l /dev/bus/usb/BUS/DEVICE`. Use a device-specific udev rule granting your receiver group read and write access. Add these entries to .env, replacing the placeholders, then run `docker compose up -d --force-recreate --wait`.

```dotenv
COMPOSE_FILE=compose.yaml:compose.usb.yaml
RTL_DEVICE=/dev/bus/usb/BUS/DEVICE
RTL_GROUP=NUMERIC_GROUP_ID
```

Only that device node is forwarded. Recheck the path and recreate the container after hotplug. If busy, check for another radio application or DVB driver before changing anything. Avoid privileged mode, global permissions and entire USB bus mounts. On desktop VMs prefer a separate RTL-TCP host.

For file replay set `COMPOSE_FILE=compose.yaml:compose.replay.yaml` and `REPLAY_FILE` to an absolute path readable by container UID 10001. Recreate the service and choose Replay. This read-only CU8 input must match the configured hardware rate and tuning. Archived, downconverted complex float clips are a different format.

## Maintenance

Run commands inside the checkout. Backups and upgrades briefly interrupt reception. The named volume stores the live, demo and replay databases. Keep enough space for a full backup on the host and two extra copies on the Docker volume for restoration. Copy the .env and any external replay files separately. Backups can reveal location, receiver settings and recordings. Keep them private and encrypted. Periodically check backup sizes, move them off the station and remove obsolete copies yourself.

| Command | Effect |
| --- | --- |
| `./scripts/backup.sh my-station.zip` | Stops reception, snapshots the databases, validates them and restarts the station. Refuses to overwrite a file. |
| `./scripts/restore.sh my-station.zip` | Backs up the current state, validates the selected archive and replaces the databases. Only use trusted backups and check hardware configuration first. |
| `./scripts/update.sh --local` | Builds the current checkout. Obtain reviewed new sources first. |
| `./scripts/update.sh` | Downloads the latest stable image archive from GitHub after publication, verifies SHA-256 and architecture, backs up, checks the schema and waits for health. |
| `./scripts/rollback.sh` | Restores the preceding local image and saved databases. Later observations are in a fresh safety backup. Keep old images and the backups directory. |
| `./scripts/uninstall.sh` | Removes the container and network. Retains the volume, checkout and backups. |

Release checksums protect against damaged downloads. They come from the same release as the artifacts and do not authenticate a compromised publisher. Review the release notes for changes to Compose and scripts. The image updater does not modify the checkout. An interrupted update may require manual recovery. Keep the printed backup path and the previous image tag. If automatic recovery fails, stop the service and investigate disk space and permissions before restoring. Recover only with an image supporting the backed-up database schema.

## Troubleshooting

If startup fails, inspect `docker compose ps` and `docker compose logs --tail 60 station` locally. Never post raw logs or .env files. If Docker reports permission denied, check your Docker installation instead of making its socket world-writable. If the port is occupied, edit ION_PORT in .env and recreate the service. For low disk space check the host, VM volume and backup directory separately. An internet outage prevents downloads but existing containers can continue observing.

## Upgrade from an alpha on Debian 13

Compose 2.26 lacks the `run --pull` option used by the alpha maintenance scripts. In a clean checkout, review the release changes, then run `git fetch --tags` and `git switch --detach v0.1.0` to update both the scripts and Compose manifest. Keep the existing private .env and project name. Run `./scripts/backup.sh ../before-stable.zip` with an unused path, then `./scripts/update.sh`. The update also creates a rollback snapshot. Keep the old image installed.

## Published image

For an isolated demo with Docker already installed, run the following command and browse to http://127.0.0.1:8080. It uses a dedicated volume, no USB device and no Docker socket. Choose an unused host port if 8080 is occupied.

```sh
docker run --rm --init --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m --cap-drop ALL --security-opt no-new-privileges -p 127.0.0.1:8080:8080 -v ionwhistle-demo:/app/data ghcr.io/hennes617/ionwhistle:0.1.0
```

The host maintenance scripts manage Compose installations only. In a clean source checkout, use `git pull --ff-only && ./scripts/update.sh --local` after reviewing the incoming revision. Automatic stable release lookup excludes preview versions.
