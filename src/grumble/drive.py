"""Cold archive: copy each downloaded bulk file to Google Drive before it is deleted locally.

The machine's own Google sign-in is used (`gcloud auth application-default login`), with Drive's
`drive.file` permission: the archive can see only the files it created, never the rest of the
Drive. No account details are in this repository: the sign-in lives in gcloud's settings on the
machine, and the folder name comes from the environment.

Nothing about the account reaches the run log or the status page: only file names (snapshot dates),
counts and HTTP status codes are printed or raised, never Google's response text.
"""

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx

SCOPE = "https://www.googleapis.com/auth/drive.file"
API = "https://www.googleapis.com/drive/v3/files"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
FOLDER = "application/vnd.google-apps.folder"


@dataclass(frozen=True)
class Remote:
    id: str
    name: str
    md5: str


class Store(Protocol):
    def folder(self, name: str) -> str: ...
    def files(self, folder_id: str) -> list[Remote]: ...
    def upload(self, path: Path, name: str, folder_id: str) -> Remote: ...
    def delete(self, file_id: str) -> None: ...


class DriveError(RuntimeError):
    """A Drive call failed. Carries only the status code: the response could name the account."""


def md5(path: Path) -> str:
    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def chunks(path: Path, size: int = 8 << 20) -> Iterator[bytes]:
    with path.open("rb") as f:
        yield from iter(lambda: f.read(size), b"")


def archive_name(zip_path: Path) -> str:
    """raw/bulk/2026-12-09/complaints.csv.zip -> complaints-2026-12-09.csv.zip"""
    return f"complaints-{zip_path.parent.name}.csv.zip"


@dataclass
class Result:
    uploaded: list[str]
    already: list[str]
    removed: list[str]


def sync(raw_dir: Path, store: Store, folder_name: str, keep: int) -> Result:
    """Make the archive hold the newest `keep` copies (0: all), local and archived together:
    upload the local zips among them that are missing or differ (checked by MD5), delete the
    rest. A local zip is never deleted here; `prune` does that afterwards."""
    folder_id = store.folder(folder_name)
    remote = {r.name: r for r in store.files(folder_id)}
    local = {archive_name(z): z for z in raw_dir.glob("*/*.zip")} if raw_dir.exists() else {}
    names = sorted(remote.keys() | local.keys())  # names sort by snapshot date
    wanted = set(names[-keep:] if keep > 0 else names)
    result = Result([], [], [])
    for name in sorted(wanted & local.keys()):
        z, have, digest = local[name], remote.get(name), md5(local[name])
        if have and have.md5 == digest:
            result.already.append(name)
            continue
        if have:  # a partial or different copy: replace it
            store.delete(have.id)
        sent = store.upload(z, name, folder_id)
        if sent.md5 != digest:
            store.delete(sent.id)
            raise DriveError(f"upload of {name} arrived damaged (checksum differs)")
        result.uploaded.append(name)
    for name in sorted(remote.keys() - wanted):
        store.delete(remote[name].id)
        result.removed.append(name)
    return result


class Drive:
    """The Drive API over httpx, signed in with the machine's application-default credentials."""

    def __init__(self) -> None:
        import google.auth
        import google.auth.exceptions
        import google.auth.transport.requests

        try:
            creds, _ = google.auth.default(scopes=[SCOPE])
            creds.refresh(google.auth.transport.requests.Request())
        except google.auth.exceptions.GoogleAuthError as error:
            # Google's text is not passed on: the status page is public
            raise DriveError(
                f"Google sign-in failed ({type(error).__name__}); "
                "run `gcloud auth application-default login` on this machine"
            ) from None
        headers = {"Authorization": f"Bearer {creds.token}"}
        quota = getattr(creds, "quota_project_id", None)
        if quota:
            headers["x-goog-user-project"] = quota
        self.http = httpx.Client(headers=headers, timeout=httpx.Timeout(60, write=600))

    def _check(self, r: httpx.Response, what: str) -> httpx.Response:
        if r.status_code >= 300:
            raise DriveError(f"Drive {what} failed (HTTP {r.status_code})")
        return r

    def folder(self, name: str) -> str:
        q = f"name = '{name}' and mimeType = '{FOLDER}' and trashed = false"
        r = self._check(self.http.get(API, params={"q": q, "fields": "files(id)"}), "folder lookup")
        found = r.json()["files"]
        if found:
            return found[0]["id"]
        body = {"name": name, "mimeType": FOLDER}
        r = self._check(self.http.post(API, json=body, params={"fields": "id"}), "folder create")
        return r.json()["id"]

    def files(self, folder_id: str) -> list[Remote]:
        q = f"'{folder_id}' in parents and trashed = false"
        out: list[Remote] = []
        token = None
        while True:
            params = {"q": q, "fields": "nextPageToken,files(id,name,md5Checksum)"}
            if token:
                params["pageToken"] = token
            page = self._check(self.http.get(API, params=params), "list").json()
            out += [Remote(f["id"], f["name"], f.get("md5Checksum", "")) for f in page["files"]]
            token = page.get("nextPageToken")
            if not token:
                return out

    def upload(self, path: Path, name: str, folder_id: str) -> Remote:
        meta = {"name": name, "parents": [folder_id]}
        start = self.http.post(
            UPLOAD,
            params={"uploadType": "resumable", "fields": "id,name,md5Checksum"},
            json=meta,
            headers={"X-Upload-Content-Type": "application/zip"},
        )
        session = self._check(start, "upload start").headers["Location"]
        size = str(path.stat().st_size)
        r = self.http.put(session, content=chunks(path), headers={"Content-Length": size})
        f = self._check(r, "upload").json()
        return Remote(f["id"], f["name"], f.get("md5Checksum", ""))

    def delete(self, file_id: str) -> None:
        self._check(self.http.delete(f"{API}/{file_id}"), "delete")

    def download(self, file_id: str, target: Path) -> None:
        """Stream one archived file to target (the restore drill)."""
        with self.http.stream("GET", f"{API}/{file_id}", params={"alt": "media"}) as r:
            self._check(r, "download")
            with target.open("wb") as out:
                for chunk in r.iter_bytes(8 << 20):
                    out.write(chunk)
