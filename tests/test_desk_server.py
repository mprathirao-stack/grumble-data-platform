import http.client
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from grumble import cli, desk, desk_server

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
SECRET = "correct horse"


@pytest.fixture
def client(tmp_path: Path, monkeypatch) -> Iterator[httpx.Client]:
    monkeypatch.setattr(desk_server, "WRONG_PASSWORD_WAIT", 0)
    page = tmp_path / "page"
    page.mkdir()
    (page / "index.html").write_text("<title>desk</title>")
    (tmp_path / "secret.txt").write_text("not a page")
    desk.add(tmp_path, "issue", "issue-1", "Add a filter", "Add one.", ["a quote"], "m", NOW)
    with desk_server.server(tmp_path, page, "127.0.0.1", 0, SECRET) as running:
        threading.Thread(target=running.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{running.server_port}"
        with httpx.Client(base_url=url, headers={"Origin": url}) as opened:
            yield opened
        running.shutdown()


def sign_in(client: httpx.Client) -> None:
    assert client.post("/api/login", json={"password": SECRET}).status_code == 200


def decision(**changes: object) -> dict[str, object]:
    seen = desk.sha("Add a filter", "Add one.")
    made: dict[str, object] = {"id": "issue-1", "seen": seen, "decision": "approved"}
    return made | {"title": "Add a filter", "text": "Add one.", "reason": "", **changes}


def test_nothing_is_shown_or_decided_without_the_password(client: httpx.Client, tmp_path: Path):
    assert client.get("/").text == "<title>desk</title>"  # the page itself holds no drafts
    assert client.get("/api/desk").status_code == 401
    assert client.post("/api/decide", json=decision()).status_code == 401
    assert client.post("/api/login", json={"password": "guess"}).status_code == 403
    assert client.post("/api/login", json={}).status_code == 403
    client.cookies.set("desk", "made-up")
    assert client.get("/api/desk").status_code == 401
    assert desk.decisions(tmp_path) == []


def test_a_signed_in_person_reads_and_decides(client: httpx.Client, tmp_path: Path):
    sign_in(client)
    [draft] = client.get("/api/desk").json()["drafts"]
    assert (draft["title"], draft["state"]) == ("Add a filter", "waiting")
    fix = decision(decision="changed", text="Add two.", reason="One isn't enough")
    assert client.post("/api/decide", json=fix).status_code == 200
    [draft] = client.get("/api/desk").json()["drafts"]
    assert (draft["text"], draft["state"]) == ("Add two.", "changed")
    stale = client.post("/api/decide", json=decision())  # on the wording from before
    assert stale.status_code == 409 and "changed after you opened it" in stale.json()["message"]


def test_the_rules_come_from_the_desk(client: httpx.Client, tmp_path: Path):
    sign_in(client)
    for bad in (
        decision(decision="sent back"),
        decision(decision="published"),
        decision(id="../password"),
        decision(id="gone"),
    ):
        assert client.post("/api/decide", json=bad).status_code == 409
    assert client.post("/api/decide", json=decision(title=None)).status_code == 400
    assert desk.decisions(tmp_path) == []


def test_another_site_cannot_decide(client: httpx.Client, tmp_path: Path):
    sign_in(client)
    for origin in ("http://other.test", "null"):
        sent = client.post("/api/decide", json=decision(), headers={"Origin": origin})
        assert sent.status_code == 403
    assert desk.decisions(tmp_path) == []


def test_only_the_built_files_are_served(client: httpx.Client):
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/desk/password", "/index.html/"):
        assert client.get(path).status_code == 404
    assert client.post("/api/login", content=b"x").status_code == 400
    raw = http.client.HTTPConnection(client.base_url.host, client.base_url.port or 80)
    raw.putrequest("POST", "/api/login")
    raw.putheader("Origin", str(client.base_url).rstrip("/"))
    raw.putheader("Content-Length", "9999999")  # only announced: refused before it is read
    raw.endheaders()
    assert raw.getresponse().status == 413


def test_the_password_is_made_once_for_this_user_only(tmp_path: Path):
    made = desk_server.password(tmp_path)
    path = tmp_path / "desk" / "password"
    assert len(made) >= 16 and path.stat().st_mode & 0o777 == 0o600
    assert desk_server.password(tmp_path) == made
    path.write_text("\n")
    with pytest.raises(ValueError, match="is empty"):
        desk_server.password(tmp_path)


def test_the_page_gets_what_its_schema_names(client: httpx.Client):
    sign_in(client)
    found = client.get("/api/desk").json()
    names = {"id", "kind", "title", "text", "evidence", "model", "drafted_at"}
    assert set(found["drafts"][0]) == names | {"state", "reason", "seen"}
    assert isinstance(found["brief"], str)


def test_the_desk_opens_on_this_machine_only_unless_told_otherwise(monkeypatch):
    asked: list[tuple[str, int]] = []
    monkeypatch.setattr(desk_server, "run", lambda _, host, port: asked.append((host, port)) or 0)
    assert cli.main(["desk"]) == 0
    assert asked == [("127.0.0.1", 2719)]
