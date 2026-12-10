"""The cold archive uploads each zip once, verifies it, keeps the newest few, and leaks nothing."""

import hashlib
from pathlib import Path

import httpx
import pytest

from grumble import drive


class FakeDrive:
    """Drive in memory: folders by name, files by id."""

    def __init__(self, damage: bool = False) -> None:
        self.folders: dict[str, str] = {}
        self.stored: dict[str, tuple[str, str, bytes]] = {}  # id -> (folder, name, bytes)
        self.damage = damage
        self.uploads = 0

    def folder(self, name: str) -> str:
        return self.folders.setdefault(name, f"folder-{len(self.folders)}")

    def files(self, folder_id: str) -> list[drive.Remote]:
        return [
            drive.Remote(i, n, hashlib.md5(b, usedforsecurity=False).hexdigest())
            for i, (f, n, b) in self.stored.items()
            if f == folder_id
        ]

    def upload(self, path: Path, name: str, folder_id: str) -> drive.Remote:
        self.uploads += 1
        data = path.read_bytes() + (b"!" if self.damage else b"")
        file_id = f"file-{self.uploads}"
        self.stored[file_id] = (folder_id, name, data)
        return drive.Remote(file_id, name, hashlib.md5(data, usedforsecurity=False).hexdigest())

    def delete(self, file_id: str) -> None:
        del self.stored[file_id]

    def names(self) -> list[str]:
        return sorted(n for _, n, _ in self.stored.values())


def snapshot(raw: Path, day: str, body: bytes = b"zip bytes") -> Path:
    folder = raw / day
    folder.mkdir(parents=True)
    (folder / "complaints.csv.zip").write_bytes(body + day.encode())
    (folder / "manifest.json").write_text("{}")
    return folder / "complaints.csv.zip"


def test_uploads_each_zip_once_and_skips_matching_copies(tmp_path):
    raw, store = tmp_path / "raw", FakeDrive()
    snapshot(raw, "2026-12-01")
    snapshot(raw, "2026-12-08")
    first = drive.sync(raw, store, "archive", keep=8)
    assert first.uploaded == ["complaints-2026-12-01.csv.zip", "complaints-2026-12-08.csv.zip"]
    again = drive.sync(raw, store, "archive", keep=8)
    assert again.uploaded == [] and len(again.already) == 2
    assert store.uploads == 2
    assert all(p.exists() for p in raw.glob("*/*.zip"))  # never deletes local files


def test_replaces_a_copy_that_differs(tmp_path):
    raw, store = tmp_path / "raw", FakeDrive()
    z = snapshot(raw, "2026-12-01")
    drive.sync(raw, store, "archive", keep=8)
    z.write_bytes(b"a different download of the same day")
    result = drive.sync(raw, store, "archive", keep=8)
    assert result.uploaded == ["complaints-2026-12-01.csv.zip"]
    assert store.names() == ["complaints-2026-12-01.csv.zip"]  # one copy, the new one


def test_keeps_only_the_newest_copies_and_never_uploads_older_ones(tmp_path):
    raw, store = tmp_path / "raw", FakeDrive()
    for day in ["2026-11-10", "2026-11-17", "2026-11-24", "2026-12-01"]:
        snapshot(raw, day)
    drive.sync(raw, store, "archive", keep=2)
    assert store.names() == ["complaints-2026-11-24.csv.zip", "complaints-2026-12-01.csv.zip"]
    assert store.uploads == 2  # older local zips are not uploaded just to be deleted
    again = drive.sync(raw, store, "archive", keep=2)
    assert again.uploaded == [] and again.removed == [] and store.uploads == 2


def test_a_new_copy_pushes_the_oldest_archived_one_out(tmp_path):
    raw, store = tmp_path / "raw", FakeDrive()
    old = snapshot(raw, "2026-11-24")
    snapshot(raw, "2026-12-01")
    drive.sync(raw, store, "archive", keep=2)
    old.unlink()  # pruned locally; its archived copy stays
    snapshot(raw, "2026-12-08")
    result = drive.sync(raw, store, "archive", keep=2)
    assert result.uploaded == ["complaints-2026-12-08.csv.zip"]
    assert result.removed == ["complaints-2026-11-24.csv.zip"]


def test_a_damaged_upload_fails_and_is_removed(tmp_path):
    raw, store = tmp_path / "raw", FakeDrive(damage=True)
    snapshot(raw, "2026-12-01")
    with pytest.raises(drive.DriveError, match="checksum"):
        drive.sync(raw, store, "archive", keep=8)
    assert store.stored == {}


def test_errors_carry_only_the_status_code_never_googles_text():
    api = object.__new__(drive.Drive)  # no sign-in needed to test the error path
    body = '{"error": {"message": "owner someone@example.com has no space"}}'
    r = httpx.Response(403, text=body, request=httpx.Request("GET", drive.API))
    with pytest.raises(drive.DriveError) as caught:
        api._check(r, "upload")
    assert str(caught.value) == "Drive upload failed (HTTP 403)"
    assert "@" not in str(caught.value)


def test_no_folder_set_is_an_error_not_a_silent_success(monkeypatch, capsys):
    from grumble import cli

    monkeypatch.delenv("GRUMBLE_DRIVE_FOLDER", raising=False)
    monkeypatch.delenv("GRUMBLE_RUN_ID", raising=False)
    assert cli.main(["drive"]) == 2
    assert "GRUMBLE_DRIVE_FOLDER" in capsys.readouterr().err
