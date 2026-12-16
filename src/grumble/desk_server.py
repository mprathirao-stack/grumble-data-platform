"""Serves the approval desk to the maintainer (#129): the site's page with the real drafts.

It runs on this machine only, unless `--host` names another private address of it. Reading the
drafts and deciding on them both need the password. `desk.decide` applies the rules; this only
passes a decision on. The public site has the same page with example drafts and no server behind it.
"""

import hmac
import json
import mimetypes
import os
import secrets
import subprocess
import threading
import time
from datetime import UTC, datetime
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from grumble import brief, desk, paths

WEB = paths.PROJECT_ROOT / "web"
LARGEST = 1_000_000  # bytes in a request: a code change is the longest draft
SESSION = 12 * 3600  # seconds until the password is asked for again
WRONG_PASSWORD_WAIT = 1.0  # seconds, one guess at a time


def build() -> Path:
    """Build the page from the site's own components."""
    command = ["bunx", "vite", "build", "--config", "vite.desk.config.ts", "--logLevel", "warn"]
    subprocess.run(command, cwd=WEB, check=True)
    return WEB / "dist" / "desk"


def password(data_dir: Path) -> str:
    """The desk's password, from a file only this user can read. Made up the first time."""
    path = desk.folder(data_dir) / "password"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(12) + "\n")
    found = path.read_text().strip()
    if not found:
        raise ValueError(f"{path} is empty: write a password in it, or delete it to get a new one")
    return found


def current(data_dir: Path, now: datetime) -> dict[str, Any]:
    """What the page shows. `seen` names the wording, so a decision on older wording is refused."""
    desk.add_incidents(data_dir)
    keep = ("id", "kind", "title", "text", "evidence", "model", "drafted_at", "state")
    return {
        "brief": brief.text(data_dir, now),
        "drafts": [
            {k: d[k] for k in keep}
            | {
                "reason": (d["decision"] or {}).get("reason", ""),
                "seen": desk.sha(d["title"], d["text"]),
            }
            for d in desk.drafts(data_dir)
        ],
    }


def server(data_dir: Path, page: Path, host: str, port: int, secret: str) -> ThreadingHTTPServer:
    # the files are listed once, so a request can only ever name one of them
    files = {f"/{p.relative_to(page).as_posix()}": p for p in page.rglob("*") if p.is_file()}
    files["/"] = page / "index.html"
    sessions: dict[str, float] = {}
    guessing, deciding = threading.Lock(), threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status: int, body: bytes, kind: str, cookie: str = "") -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data:; font-src 'self' data:;"
                " style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
            )
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(body)

        def json(self, status: int, value: dict[str, Any], cookie: str = "") -> None:
            self.reply(status, json.dumps(value).encode(), "application/json", cookie)

        def signed_in(self) -> bool:
            try:
                cookie = SimpleCookie(self.headers.get("Cookie", "")).get("desk")
            except CookieError:
                return False
            return cookie is not None and sessions.get(cookie.value, 0) > time.monotonic()

        def do_GET(self) -> None:
            if self.path == "/api/desk":
                if not self.signed_in():
                    return self.json(401, {"message": "Enter the password."})
                with deciding:
                    return self.json(200, current(data_dir, datetime.now(UTC)))
            file = files.get(self.path)
            if file is None:
                return self.json(404, {"message": "Not found."})
            kind = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            return self.reply(200, file.read_bytes(), kind)

        def do_POST(self) -> None:
            self.close_connection = True  # a refused body is never read
            if self.headers.get("Origin") != f"http://{self.headers.get('Host')}":
                return self.json(403, {"message": "Not allowed."})
            length = self.headers.get("Content-Length", "")
            if not length.isdecimal() or int(length) > LARGEST:
                return self.json(413, {"message": "That is too long."})
            try:
                sent = json.loads(self.rfile.read(int(length)))
            except ValueError:
                sent = None
            if not isinstance(sent, dict):
                return self.json(400, {"message": "That could not be read."})
            if self.path == "/api/login":
                return self.login(sent)
            if self.path != "/api/decide":
                return self.json(404, {"message": "Not found."})
            if not self.signed_in():
                return self.json(401, {"message": "Enter the password again."})
            return self.decide(sent)

        def login(self, sent: dict[str, Any]) -> None:
            with guessing:
                if not hmac.compare_digest(str(sent.get("password")).encode(), secret.encode()):
                    time.sleep(WRONG_PASSWORD_WAIT)
                    return self.json(403, {"message": "That isn't the password."})
            token = secrets.token_urlsafe(32)
            sessions[token] = time.monotonic() + SESSION
            cookie = f"desk={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={SESSION}"
            return self.json(200, {}, cookie)

        def decide(self, sent: dict[str, Any]) -> None:
            names = ("id", "seen", "decision", "title", "text", "reason")
            if not all(isinstance(sent.get(n), str) for n in names):
                return self.json(400, {"message": "That could not be read."})
            try:
                with deciding:
                    desk.decide(
                        data_dir,
                        sent["id"],
                        sent["seen"],
                        sent["decision"],
                        datetime.now(UTC),
                        reason=sent["reason"],
                        title=sent["title"],
                        text=sent["text"],
                        wrong=sent.get("wrong") is True,
                    )
            except FileNotFoundError:
                return self.json(409, {"message": "That draft isn't here any more."})
            except ValueError as error:
                return self.json(409, {"message": str(error)})
            return self.json(200, {})

        def log_message(self, format: str, *args: Any) -> None:
            pass  # requests aren't worth a line in the terminal

    return ThreadingHTTPServer((host, port), Handler)


def run(data_dir: Path, host: str, port: int) -> int:
    secret = password(data_dir)
    with server(data_dir, build(), host, port, secret) as running:
        print(f"desk: open http://{host}:{running.server_port}", flush=True)
        print(f"desk: the password is in {desk.folder(data_dir) / 'password'}", flush=True)
        try:
            running.serve_forever()
        except KeyboardInterrupt:
            print()
    return 0
