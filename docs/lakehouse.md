# The lake on S3 storage with a REST catalog

Grumble's lake normally lives in plain files. The bronze Parquet files sit in a folder, and a SQLite
file (PyIceberg's SQL catalog) records the Iceberg table's commits. In the cloud, the same kind of
lake usually keeps its files in object storage such as Amazon S3. Its tables and commits live in a
catalog service that every engine asks over HTTP, using the Iceberg REST protocol. AWS Glue, Unity
Catalog and Polaris all speak that protocol.

This runs the cloud layout on one machine (#66). With `GRUMBLE_CATALOG=rest`, the lake moves into
an S3 bucket behind a REST catalog. The pipeline and dbt read and write it the same way, and they
build the same tables.

## The three programs

| Program | What it does here | Licence |
|---|---|---|
| [SeaweedFS](https://github.com/seaweedfs/seaweedfs) 4.58 | Object storage with an S3 API; the lake's files are in bucket `lake` | Apache 2.0 |
| [Lakekeeper](https://github.com/lakekeeper/lakekeeper) 0.15.3 | The Iceberg REST catalog; warehouse `grumble` on that bucket | Apache 2.0 |
| PostgreSQL 15 or later (16 here) | Lakekeeper's own database, the only one it supports | PostgreSQL |

All three run as ordinary processes for one user, listening on 127.0.0.1 only. They need no
Docker, no root and nothing installed system-wide:

- SeaweedFS and Lakekeeper are single binaries from their GitHub releases. The install script
  checks each download against a pinned SHA-256 sum.
- Postgres is an installed one, 15 or later, if there is one (CI's Ubuntu image has one).
  Otherwise it's Ubuntu's own 16 package, downloaded with `apt-get download` and unpacked into
  the folder, not installed.
- Everything they store (bucket, database, logs, keys) lives in `~/.local/share/grumble/lakehouse`,
  or `$GRUMBLE_LAKEHOUSE_HOME`. Deleting that folder removes all of it.
- The S3 key and Lakekeeper's encryption key are made at random on the first start. They're kept
  in that folder, readable by this user only, and never in the repo.

## Run it

    scripts/lakehouse-install.sh            # once: about 350 MB of binaries, 50 MB of Postgres
    uv run grumble lakehouse up             # start (sets up the database, catalog and bucket the first time)
    GRUMBLE_CATALOG=rest uv run grumble lake    # upload and register the bronze copies
    GRUMBLE_CATALOG=rest uv run grumble build   # dbt reads the lake through the catalog
    uv run grumble lakehouse down           # stop

The ports start at 18300 (`GRUMBLE_LAKEHOUSE_PORT_BASE`): Postgres on 18300, S3 on 18301 and the
catalog on 18302. SeaweedFS's internal ports follow those.

## How the pipeline uses it

- **Writing (`lake.py`).** The bronze step still writes each copy as a local Parquet file first.
  Registering it then uploads the file into the table's own folder in the bucket and commits it
  through the catalog, one commit per CFPB release as before. Lakekeeper picks the table's folder
  (`s3://lake/warehouse/<table id>/`), the way a cloud catalog does.
- **Reading (dbt).** dbt's `lakehouse` target attaches the catalog to DuckDB (`ATTACH ... TYPE
  iceberg`), and the bronze source reads `lake.bronze.complaints`. Time travel works the same way:
  `--vars '{lake_snapshot_id: <id>}'` reads that commit through the catalog.
- **Keys.** Each client uses the local S3 key. In the cloud, the catalog would hand out short-lived
  credentials, or sign each request for the client. Here that is switched off: SeaweedFS's simple
  setup has no token service to make temporary credentials, and PyIceberg can only use signing
  through an extra package (s3fs).

## Results on the dev lake

Measured on 15 Dec 2026 with the dev lake's four full copies of the bulk file (67.7 million rows):

| Step | Result |
|---|---|
| Upload and commit all four copies through the catalog | 641 MB in 4.9 s |
| Space used | 641 MB in SeaweedFS (the same Parquet files), 44 MB of Postgres |
| dbt build, all 135 models and tests, full refresh | Passed from both lakes |
| Silver and gold tables compared, row for row | All 23 identical (84.7 million rows) |
| Build time, lake in files | 52.7 s and 25.5 s |
| Build time, lake in the REST catalog | 37.1 s and 67.1 s |

The builds alternated between the two lakes, two of each. Other work shared the machine, so the
times varied more between runs than between lakes. They show no difference either way, and none is
claimed.

## Tests

`tests/test_lakehouse.py` starts a second lakehouse of its own in a temporary folder, on ports
from 18400. It lands the two fixture copies through it and builds with dbt. It checks four things:
- the lake's files are in the bucket, and there's no SQLite catalog or table folder on disk;
- the commit history reads through the catalog, oldest first;
- every silver and gold table is identical to a build from the same copies in files;
- an older commit can be built through the catalog.

CI's `lakehouse` job runs the install script and then these tests, which fail rather than skip if
the lakehouse can't start.

## What it doesn't do

- **Production stays on files** (D45). The daily run keeps its SQLite catalog. Moving it would put
  two more long-running services under the daily job, for no gain on one machine.
- **One machine, no copies.** SeaweedFS keeps one copy of each file. On a real cluster it would
  keep several, spread across machines.
- **No access control.** The catalog runs without authentication and trusts anyone on this
  machine. A shared setup would put sign-in in front of Lakekeeper and give each user their own
  S3 keys.

## Things that didn't work

Before choosing Ubuntu's Postgres, PGlite (Postgres compiled to WebAssembly) was tried as a lighter
option. Lakekeeper's setup failed on it in three ways:
- PGlite lacked the `uuid-ossp` extension until it was loaded as an add-on.
- With a single connection allowed, Lakekeeper's second connection was refused.
- With connections shared, two connections' prepared statements clashed in the one session PGlite
  keeps.

Postgres from PyPI wheels had no Linux ARM build for this machine.
