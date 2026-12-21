"""Local administrative commands. Never exposed to the web process."""

import argparse
import fcntl
import hashlib
import json
import os
import platform
import re
import shutil
import socket
import subprocess as sp
import sys
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env"
STATE = ROOT / ".state"
PREVIOUS = STATE / "previous.json"
PROJECT = "Hennes617/ionwhistle"
REPOSITORY = "ghcr.io/" + PROJECT.lower()


def docker(*args, capture=False, **kwargs):
    output = sp.run(
        ["docker", *args],
        cwd=ROOT,
        check=True,
        **({"stdout": sp.PIPE, "text": True} if capture else {}),
        **kwargs,
    )
    return output.stdout.strip() if capture else None


def compose(*args, **kwargs):
    return docker("compose", *args, **kwargs)


def atomic(path, content):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        f.write(content)
    os.replace(f.name, path)


def setting(key, value):
    old = ENV.read_text().splitlines() if ENV.exists() else []
    lines = [line for line in old if not line.startswith(key + "=")]
    atomic(ENV, "\n".join([*lines, f"{key}={value}", ""]))


def choose_port():
    for port in range(8080, 8180):
        with socket.socket() as test:
            try:
                test.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise ValueError("No free local port in 8080–8179. Set ION_PORT in .env.")


def up():
    compose(
        "up", "-d", "--no-build", "--pull", "never", "--wait", "--wait-timeout", "120"
    )
    port = compose("port", "station", "8080", capture=True)
    print(f"Open http://{port}/")


def maintenance(action, **kwargs):
    compose(
        "run",
        "--rm",
        "--no-deps",
        "-T",
        "--pull",
        "never",
        "station",
        "python",
        "maintenance.py",
        action,
        **kwargs,
    )


def backup(path):
    print(f"Backing up all archives to {path}", flush=True)
    with path.open("xb") as f:
        try:
            maintenance("backup", stdout=f)
            if f.tell() == 0:
                raise ValueError("Empty backup")
        except BaseException:
            path.unlink()
            raise


def restore(path):
    with path.open("rb") as f:
        maintenance("restore", stdin=f)


def timestamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def build():
    image = "ionwhistle:local-" + timestamp().lower()
    docker("build", "-t", image, ".")
    return image


def fetch(url, dest):
    with urllib.request.urlopen(url, timeout=90) as stream:
        if not stream.url.startswith("https://"):
            raise ValueError("Insecure download redirect")
        shutil.copyfileobj(stream, dest)


def verified_release(arch):
    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        metadata = folder / "release.json"
        with metadata.open("wb") as file:
            fetch(f"https://api.github.com/repos/{PROJECT}/releases/latest", file)
        tag = json.loads(metadata.read_text())["tag_name"]
        if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
            raise ValueError("Expected a stable version tag")
        base = f"https://github.com/{PROJECT}/releases/download/{tag}/"
        name = f"ionwhistle-{arch}.tar.gz"
        print(f"Fetching {tag} for {arch}", flush=True)
        for asset in ["SHA256SUMS", name]:
            with (folder / asset).open("wb") as file:
                fetch(base + asset, file)
        digest = hashlib.sha256()
        with (folder / name).open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(chunk)
        if (
            f"{digest.hexdigest()}  {name}"
            not in (folder / "SHA256SUMS").read_text().splitlines()
        ):
            raise ValueError("SHA-256 mismatch. No update was installed.")
        docker("load", "-i", str(folder / name))
        image = f"{REPOSITORY}:{tag[1:]}"
        if (
            docker("image", "inspect", "-f", "{{.Architecture}}", image, capture=True)
            != arch
        ):
            raise ValueError("Image architecture mismatch")
        return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=["install", "backup", "restore", "update", "rollback", "uninstall"],
    )
    parser.add_argument("archive", nargs="?", type=Path)
    parser.add_argument(
        "--local", action="store_true", help="Update from this source checkout"
    )
    args = parser.parse_args()
    action = args.action
    if bool(args.archive) != (action in ["backup", "restore"]) or (
        args.local and action != "update"
    ):
        parser.error(
            "Specify a ZIP path only for backup or restore. --local is for update."
        )
    if not shutil.which("docker"):
        raise ValueError(
            "Install Docker Engine and its Compose plugin, or Docker Desktop."
        )
    os.umask(0o077)
    for key in ["ION_IMAGE", "ION_PORT"]:
        os.environ.pop(key, None)
    if ENV.is_symlink() or STATE.is_symlink():
        raise ValueError("Use regular files for local settings.")
    STATE.mkdir(exist_ok=True)
    with (STATE / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        compose("version")
        target = docker(
            "info", "--format", "{{.OSType}}/{{.Architecture}}", capture=True
        )
        arch = {
            "linux/aarch64": "arm64",
            "linux/arm64": "arm64",
            "linux/x86_64": "amd64",
            "linux/amd64": "amd64",
        }.get(target)
        print(f"{platform.system()} • Docker {target}", flush=True)
        if not arch:
            raise ValueError("Select Linux containers on AMD64 or ARM64.")
        if action == "uninstall":
            compose("down")
            print(
                "Station removed. Archives, images, configuration and backups retained."
            )
            return
        if action == "install":
            if compose("ps", "-a", "-q", "station", capture=True):
                raise ValueError(
                    "Existing installation. Use ./scripts/update.sh instead."
                )
            if not ENV.exists() or not re.search("^ION_PORT=", ENV.read_text(), re.M):
                setting("ION_PORT", choose_port())
            compose("config", "-q")
            setting("ION_IMAGE", build())
            up()
            return
        if action == "restore" and not args.archive.is_file():
            raise ValueError("Select a trusted ZIP backup.")
        if action == "backup" and args.archive.exists():
            raise ValueError("Backup file already exists.")
        if action == "rollback":
            previous = json.loads(PREVIOUS.read_text())
            new = previous["image"]
            docker("image", "inspect", new, capture=True)
            args.archive = Path(previous["archive"])
            if not args.archive.is_file():
                raise ValueError("Missing rollback archive")
        if action == "update":
            new = build() if args.local else verified_release(arch)
        current = compose("config", "--images", capture=True)
        if action == "update" and new == current:
            print("Already on this release.")
            return
        saved = ROOT / "backups" / (timestamp() + ".zip")
        saved.parent.mkdir(exist_ok=True)
        compose("stop", "station")
        try:
            if action == "backup":
                backup(args.archive)
                return
            backup(saved)
            try:
                if action in ["update", "rollback"]:
                    setting("ION_IMAGE", new)
                if action in ["restore", "rollback"]:
                    restore(args.archive)
                maintenance("check")
                up()
            except BaseException:
                print(
                    "Operation failed. Recovering previous image and archives.",
                    file=sys.stderr,
                )
                compose("stop", "station")
                setting("ION_IMAGE", current)
                restore(saved)
                raise
            atomic(PREVIOUS, json.dumps({"image": current, "archive": str(saved)}))
        finally:
            up()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, sp.CalledProcessError, KeyError) as error:
        sys.exit(
            f"Ionwhistle: {error}. Check Docker permissions, free space and DEPLOYMENT.md."
        )
