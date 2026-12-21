"""Offline operations. Only restore trusted archives from this installation."""

import os
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path


def check(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("pragma trusted_schema=off")
        version = db.execute("pragma user_version").fetchone()[0]
        if (
            version not in (1, 2, 3, 4)
            or db.execute("pragma integrity_check").fetchone()[0] != "ok"
        ):
            raise ValueError("Invalid archive or unsupported database version")
        db.execute("select start,end,reason from sessions limit 0")
        db.execute("select id,classification,utc,parameters,review from events limit 0")
        if version >= 3:
            db.execute("select seq from decisions limit 0")
        if version >= 4:
            db.execute("select favorite,notes,trace from events limit 0")
        from dsp import Settings

        for row in db.execute("select value from settings"):
            Settings.model_validate_json(row[0])


def snapshot(path, target):
    with (
        closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as src,
        closing(sqlite3.connect(target)) as dst,
    ):
        src.backup(dst)
        dst.execute("pragma journal_mode=delete")
    check(target)


def run(action, path, stream=None):
    path = Path(path).resolve()
    files = {
        name: path.with_stem(path.stem + suffix)
        for name, suffix in (
            ("station.db", ""),
            ("station-demo.db", "-demo"),
            ("station-replay.db", "-replay"),
        )
    }
    if action == "check":
        for src in files.values():
            if src.exists():
                check(src)
        return
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        folder = Path(tmp)
        if action == "backup":
            if not path.is_file():
                raise FileNotFoundError("Start the application once before backup")
            with zipfile.ZipFile(stream, "w") as archive:
                for name, src in files.items():
                    if src.is_file():
                        snapshot(src, folder / name)
                        archive.write(folder / name, name)
                        (folder / name).unlink()
        elif action == "restore":
            with tempfile.TemporaryFile(dir=folder) as incoming:
                shutil.copyfileobj(stream, incoming)
                incoming.seek(0)
                with zipfile.ZipFile(incoming) as archive:
                    names = archive.namelist()
                    if (
                        "station.db" not in names
                        or len(names) != len(set(names))
                        or set(names) - files.keys()
                    ):
                        raise ValueError("Unexpected archive contents")
                    for name in names:
                        info = archive.getinfo(name)
                        if (
                            info.compress_type != zipfile.ZIP_STORED
                            or info.file_size + 128_000_000
                            > shutil.disk_usage(folder).free
                        ):
                            raise ValueError(
                                "Invalid compression or inadequate free space"
                            )
                        with (
                            archive.open(name) as src,
                            (folder / name).open("wb") as target,
                        ):
                            shutil.copyfileobj(src, target)
                        check(folder / name)
            # Validate the entire set before changing anything. Move old files
            # aside on the same filesystem for rollback if a rename fails.
            moved = []
            installed = []
            try:
                for name, dst in files.items():
                    if dst.exists():
                        with closing(sqlite3.connect(dst)) as old:
                            old.execute("pragma journal_mode=delete")
                        previous = folder / (name + ".old")
                        os.replace(dst, previous)
                        moved.append((previous, dst))
                    if name in names:
                        os.replace(folder / name, dst)
                        installed.append(dst)
            except BaseException:
                for dst in installed:
                    dst.unlink()
                for previous, dst in moved:
                    os.replace(previous, dst)
                raise
        else:
            raise ValueError("Expected backup, restore or check")


if __name__ == "__main__":
    action = sys.argv[1]
    run(
        action,
        os.getenv("STATION_DB", "data/station.db"),
        sys.stdout.buffer if action == "backup" else sys.stdin.buffer,
    )
