"""A cloud-style lakehouse on one machine: S3 object storage and an Iceberg REST catalog (#66).

In the cloud, an Iceberg lake usually keeps its files in object storage (S3) and its table list
and commit history in a catalog service that every engine asks over HTTP (the Iceberg REST
protocol). This runs the same two pieces as ordinary local processes, so the lake can live there
instead of in plain files with a SQLite catalog:

- **SeaweedFS** (`weed mini`): object storage with an S3 API, bucket `lake`.
- **Lakekeeper**: the Iceberg REST catalog, warehouse `grumble` in that bucket.
- **Postgres** (15 or later): Lakekeeper's own database (it supports no other).

All three listen on 127.0.0.1 only, and their data and logs live in $GRUMBLE_LAKEHOUSE_HOME.
`scripts/lakehouse-install.sh` installs them there; `grumble lakehouse up` starts them (setting
up the database, catalog and warehouse the first time); `down` stops them.

The lake uses them when GRUMBLE_CATALOG=rest (lake.py; dbt reads through the catalog too). The
default, `file`, is the lake as before: production runs that way (docs/decisions.md, D45).
"""

from __future__ import annotations

import contextlib
import json
import os
import platform
import secrets
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

WAREHOUSE = "grumble"
BUCKET = "lake"
REGION = "us-east-1"  # SeaweedFS ignores it, but S3 clients need one
PROJECT = "00000000-0000-0000-0000-000000000000"  # Lakekeeper's default project
DEFAULT_PORT_BASE = 18300


def home() -> Path:
    default = Path.home() / ".local" / "share" / "grumble" / "lakehouse"
    return Path(os.environ.get("GRUMBLE_LAKEHOUSE_HOME", default))


def is_on() -> bool:
    """The lake goes through the REST catalog and S3 (GRUMBLE_CATALOG=rest), not plain files."""
    return os.environ.get("GRUMBLE_CATALOG", "file") == "rest"


@dataclass(frozen=True)
class Ports:
    """Every port the three programs open, from one base (GRUMBLE_LAKEHOUSE_PORT_BASE), so a
    second set (the tests') can run beside the first. SeaweedFS also opens each of its HTTP
    ports + 10000 for gRPC."""

    base: int

    @classmethod
    def from_env(cls) -> Ports:
        return cls(int(os.environ.get("GRUMBLE_LAKEHOUSE_PORT_BASE", DEFAULT_PORT_BASE)))

    @property
    def postgres(self) -> int:
        return self.base

    @property
    def s3(self) -> int:
        return self.base + 1

    @property
    def catalog(self) -> int:
        return self.base + 2

    @property
    def catalog_metrics(self) -> int:
        return self.base + 3

    @property
    def master(self) -> int:
        return self.base + 4

    @property
    def volume(self) -> int:
        return self.base + 5

    @property
    def filer(self) -> int:
        return self.base + 6

    @property
    def admin(self) -> int:
        return self.base + 7


@dataclass(frozen=True)
class Keys:
    """The S3 key pair and Lakekeeper's encryption key: made on the first start, kept in the
    lakehouse folder (readable by this user only), never in the repo."""

    access_key: str
    secret_key: str
    encryption_key: str


def keys(folder: Path | None = None) -> Keys:
    folder = folder or home()
    path = folder / "keys.json"
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        made = Keys("grumble", secrets.token_urlsafe(24), secrets.token_urlsafe(24))
        path.touch(mode=0o600)
        path.write_text(json.dumps(made.__dict__))
    return Keys(**json.loads(path.read_text()))


def catalog_uri(ports: Ports | None = None) -> str:
    return f"http://127.0.0.1:{(ports or Ports.from_env()).catalog}/catalog"


def s3_endpoint(ports: Ports | None = None) -> str:
    return f"http://127.0.0.1:{(ports or Ports.from_env()).s3}"


def pyiceberg_properties() -> dict[str, str]:
    """PyIceberg's settings for the REST catalog. Its own PyArrow S3 client reads and writes the
    files with the local keys (Lakekeeper hands out no temporary credentials here)."""
    k = keys()
    return {
        "uri": catalog_uri(),
        "warehouse": WAREHOUSE,
        "py-io-impl": "pyiceberg.io.pyarrow.PyArrowFileIO",
        "s3.endpoint": s3_endpoint(),
        "s3.access-key-id": k.access_key,
        "s3.secret-access-key": k.secret_key,
        "s3.region": REGION,
        "s3.force-virtual-addressing": "false",
    }


def dbt_env() -> dict[str, str]:
    """What dbt's `lakehouse` target reads (transform/profiles.yml); nothing when it is off."""
    if not is_on():
        return {}
    k = keys()
    ports = Ports.from_env()
    return {
        "GRUMBLE_CATALOG_URI": catalog_uri(ports),
        "GRUMBLE_S3_ENDPOINT": f"127.0.0.1:{ports.s3}",
        "GRUMBLE_S3_KEY": k.access_key,
        "GRUMBLE_S3_SECRET": k.secret_key,
    }


# ---- running the three programs -------------------------------------------------------------


def _bin(name: str) -> Path:
    return home() / "bin" / name


def postgres_bin() -> Path:
    """Postgres 15 or later (Lakekeeper's minimum): GRUMBLE_PG_BIN, else the newest installed in
    Debian and Ubuntu's usual place, else the one scripts/lakehouse-install.sh unpacked."""
    if os.environ.get("GRUMBLE_PG_BIN"):
        return Path(os.environ["GRUMBLE_PG_BIN"])
    for root in (Path("/usr/lib/postgresql"), home() / "postgres" / "usr" / "lib" / "postgresql"):
        versions = [d for d in root.glob("*") if d.name.isdigit() and int(d.name) >= 15]
        for version in sorted(versions, key=lambda d: int(d.name), reverse=True):
            if (version / "bin" / "pg_ctl").exists():
                return version / "bin"
    raise FileNotFoundError("no Postgres 15 or later: run scripts/lakehouse-install.sh")


def _postgres_env() -> dict[str, str]:
    """An unpacked Postgres finds its own libpq only when told where it is."""
    lib = home() / "postgres" / "usr" / "lib" / f"{platform.machine()}-linux-gnu"
    found = os.environ.get("LD_LIBRARY_PATH", "")
    return {**os.environ, "LD_LIBRARY_PATH": f"{lib}:{found}" if found else str(lib)}


def _lakekeeper_env(ports: Ports) -> dict[str, str]:
    return {
        **os.environ,
        "LAKEKEEPER__PG_DATABASE_URL_WRITE": (
            f"postgres://postgres@127.0.0.1:{ports.postgres}/postgres?sslmode=disable"
        ),
        "LAKEKEEPER__PG_ENCRYPTION_KEY": keys().encryption_key,
        "LAKEKEEPER__BIND_IP": "127.0.0.1",
        "LAKEKEEPER__LISTEN_PORT": str(ports.catalog),
        "LAKEKEEPER__METRICS_PORT": str(ports.catalog_metrics),
    }


def _pid(name: str) -> int | None:
    """The process id of a program started by `up`, if it is still running."""
    path = home() / "run" / f"{name}.pid"
    if not path.exists():
        return None
    pid = int(path.read_text())
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    return pid


def _start(name: str, args: list[str], env: dict[str, str] | None = None) -> None:
    (home() / "run").mkdir(parents=True, exist_ok=True)
    (home() / "logs").mkdir(parents=True, exist_ok=True)
    with (home() / "logs" / f"{name}.log").open("a") as log:
        process = subprocess.Popen(
            args, stdout=log, stderr=subprocess.STDOUT, env=env, start_new_session=True
        )
    (home() / "run" / f"{name}.pid").write_text(str(process.pid))


def _wait(url: str, what: str, seconds: float = 60) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        with contextlib.suppress(httpx.HTTPError):
            if httpx.get(url, timeout=2).status_code < 500:
                return
        time.sleep(0.5)
    raise RuntimeError(f"{what} did not start: see {home() / 'logs'}")


def _postgres_up(ports: Ports) -> None:
    data = home() / "postgres-data"
    pg = postgres_bin()
    env = _postgres_env()
    if not (data / "PG_VERSION").exists():
        subprocess.run(
            [str(pg / "initdb"), "-D", str(data), "-U", "postgres", "--auth=trust",
             "-E", "UTF8", "--locale=C.UTF-8"],
            check=True, capture_output=True, env=env,
        )  # fmt: skip
    status = subprocess.run(
        [str(pg / "pg_ctl"), "-D", str(data), "status"], capture_output=True, env=env, check=False
    )
    if status.returncode == 0:
        return
    (home() / "logs").mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [str(pg / "pg_ctl"), "-D", str(data), "-w", "-l", str(home() / "logs" / "postgres.log"),
         "-o", f"-p {ports.postgres} -k {data} -c listen_addresses=127.0.0.1", "start"],
        check=True, capture_output=True, env=env,
    )  # fmt: skip


def _seaweedfs_up(ports: Ports) -> None:
    if _pid("seaweedfs"):
        return
    k = keys()
    config = home() / "s3.json"
    config.touch(mode=0o600)
    identity = {
        "name": "grumble",
        "credentials": [{"accessKey": k.access_key, "secretKey": k.secret_key}],
        "actions": ["Admin", "Read", "Write", "List", "Tagging"],
    }
    config.write_text(json.dumps({"identities": [identity]}))
    (home() / "seaweedfs").mkdir(parents=True, exist_ok=True)
    # S3 only: the extras `weed mini` starts by default are switched off
    _start("seaweedfs", [
        str(_bin("weed")), "mini", f"-dir={home() / 'seaweedfs'}",
        "-ip=127.0.0.1", "-ip.bind=127.0.0.1",
        f"-s3.port={ports.s3}", f"-master.port={ports.master}",
        f"-volume.port={ports.volume}", f"-filer.port={ports.filer}",
        f"-s3.config={config}", f"-bucket={BUCKET}",
        "-master.telemetry=false", "-admin.ui=false", f"-admin.port={ports.admin}",
        "-admin.port.legacy=0",
        "-webdav=false", "-mq.broker=false", "-s3.port.iceberg=0", "-s3.port.lance=0",
    ])  # fmt: skip


def _bucket_ready(seconds: float = 60) -> None:
    """SeaweedFS answers before the bucket exists; wait until it lists the bucket."""
    import pyarrow.fs as pafs

    k = keys()
    fs = pafs.S3FileSystem(
        access_key=k.access_key, secret_key=k.secret_key, region=REGION,
        endpoint_override=s3_endpoint(), scheme="http", force_virtual_addressing=False,
    )  # fmt: skip
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        with contextlib.suppress(OSError):
            if fs.get_file_info(BUCKET).type == pafs.FileType.Directory:
                return
        time.sleep(0.5)
    raise RuntimeError(f"SeaweedFS has no bucket {BUCKET!r}: see {home() / 'logs'}")


def _lakekeeper_up(ports: Ports) -> None:
    if _pid("lakekeeper"):
        return
    env = _lakekeeper_env(ports)
    subprocess.run([str(_bin("lakekeeper")), "migrate"], check=True, capture_output=True, env=env)
    _start("lakekeeper", [str(_bin("lakekeeper")), "serve"], env)


def _warehouse(ports: Ports) -> None:
    """Bootstrap the catalog once, and make the warehouse on the bucket if it is missing."""
    api = f"http://127.0.0.1:{ports.catalog}/management/v1"
    info = httpx.get(f"{api}/info").json()
    if not info.get("bootstrapped"):
        httpx.post(f"{api}/bootstrap", json={"accept-terms-of-use": True}).raise_for_status()
    names = [w["name"] for w in httpx.get(f"{api}/warehouse").json()["warehouses"]]
    if WAREHOUSE in names:
        return
    k = keys()
    profile = {
        "type": "s3", "bucket": BUCKET, "key-prefix": "warehouse", "region": REGION,
        "endpoint": s3_endpoint(ports), "path-style-access": True, "flavor": "s3-compat",
        # clients bring their own keys: no temporary credentials, no signing through the catalog
        "sts-enabled": False, "remote-signing-enabled": False,
    }  # fmt: skip
    credential = {
        "type": "s3", "credential-type": "access-key",
        "aws-access-key-id": k.access_key, "aws-secret-access-key": k.secret_key,
    }  # fmt: skip
    httpx.post(
        f"{api}/warehouse",
        json={"warehouse-name": WAREHOUSE, "project-id": PROJECT,
              "storage-profile": profile, "storage-credential": credential},
    ).raise_for_status()  # fmt: skip


def up() -> dict[str, Any]:
    """Start whatever isn't running, set up what is missing; safe to run again."""
    ports = Ports.from_env()
    _postgres_up(ports)
    _seaweedfs_up(ports)
    _bucket_ready()
    _lakekeeper_up(ports)
    _wait(f"http://127.0.0.1:{ports.catalog}/health", "Lakekeeper")
    _warehouse(ports)
    return status()


def down() -> None:
    """Stop the three programs (only those `up` started)."""
    for name in ("lakekeeper", "seaweedfs"):
        pid = _pid(name)
        if pid:
            os.kill(pid, signal.SIGTERM)
            for _ in range(60):
                if not _pid(name):
                    break
                time.sleep(0.25)
        (home() / "run" / f"{name}.pid").unlink(missing_ok=True)
    data = home() / "postgres-data"
    if (data / "PG_VERSION").exists():
        subprocess.run(
            [str(postgres_bin() / "pg_ctl"), "-D", str(data), "-m", "fast", "stop"],
            capture_output=True, env=_postgres_env(), check=False,
        )  # fmt: skip


def status() -> dict[str, Any]:
    ports = Ports.from_env()
    healthy = False
    with contextlib.suppress(httpx.HTTPError):
        healthy = httpx.get(f"http://127.0.0.1:{ports.catalog}/health", timeout=2).is_success
    return {
        "home": str(home()),
        "catalog": catalog_uri(ports) if healthy else None,
        "s3": s3_endpoint(ports) if _pid("seaweedfs") else None,
        "postgres": f"127.0.0.1:{ports.postgres}"
        if (home() / "postgres-data" / "postmaster.pid").exists()
        else None,
        "warehouse": WAREHOUSE,
        "bucket": BUCKET,
    }
