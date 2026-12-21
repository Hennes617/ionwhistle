"""Offline deployment checks never invoke Docker or make network connections."""

import hashlib
import socket

import pytest

from scripts import station


def test_port_selection_skips_busy_port():
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 8080))
        except OSError:
            pass
        assert 8080 < station.choose_port() < 8180


def test_settings_are_private_and_preserve_host_options(tmp_path, monkeypatch):
    config = tmp_path / ".env"
    monkeypatch.setattr(station, "ENV", config)
    config.write_text("STATION_HOSTS=localhost\nION_PORT=8080\n")
    station.setting("ION_PORT", "8081")
    assert config.read_text() == "STATION_HOSTS=localhost\nION_PORT=8081\n"
    assert config.stat().st_mode & 0o077 == 0


@pytest.mark.parametrize("valid", [False, True])
def test_archive_integrity_required_before_loading(monkeypatch, valid):
    payload = b"synthetic release"
    checksum = hashlib.sha256(payload).hexdigest()
    filename = "ionwhistle-arm64.tar.gz"
    files = {
        "latest": b'{"tag_name":"v1.2.3"}',
        filename: payload if valid else b"corrupted",
        "SHA256SUMS": f"{checksum}  {filename}\n".encode(),
    }
    calls = []

    def fetch(url, stream):
        stream.write(files[url.rsplit("/", 1)[-1]])

    def docker(*args, **kwargs):
        calls.append(args[0])
        return "arm64"

    monkeypatch.setattr(station, "fetch", fetch)
    monkeypatch.setattr(station, "docker", docker)
    if valid:
        assert station.verified_release("arm64").endswith(":1.2.3")
        assert calls == ["load", "image"]
    else:
        with pytest.raises(ValueError, match="SHA-256"):
            station.verified_release("arm64")
        assert not calls


def test_backup_never_overwrites_or_keeps_partial_files(tmp_path, monkeypatch):
    def fail(action, stdout):
        stdout.write(b"incomplete")
        raise OSError("no space")

    monkeypatch.setattr(station, "maintenance", fail)
    path = tmp_path / "test.zip"
    with pytest.raises(OSError, match="no space"):
        station.backup(path)
    assert not path.exists()
    path.write_text("existing")
    with pytest.raises(FileExistsError):
        station.backup(path)
    assert path.read_text() == "existing"


def test_offline_maintenance_on_compose_226(monkeypatch):
    commands = []
    monkeypatch.setattr(station, "compose", lambda *args: commands.append(args))
    station.maintenance("check")
    assert commands[0][0] == "run"
    assert "--pull" not in commands[0]
    assert "pull_policy: never" in (station.ROOT / "compose.yaml").read_text()
