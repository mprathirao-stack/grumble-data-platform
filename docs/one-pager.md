# One-pager: Grumble

## Problem

A team that builds on a public dataset inherits its problems. The CFPB complaint database is a good
example: 19.7 million rows, records that change after publication, old versions that are not kept,
product categories renamed several times since 2011, and an API that can disagree with the bulk
file. Without tests between layers and a record of every run, nobody can say whether a number on a
dashboard is right, or when it last changed.

## Users

| User                    | What they need                                                                                                        |
| ----------------------- | --------------------------------------------------------------------------------------------------------------------- |
| **Platform owner**      | A pipeline that runs every day without attention, publishes nothing when a test fails, and shows what ran and when.  |
| **Analyst**             | Numbers that reconcile from the raw file to the chart, and a history of how each complaint changed.                   |
| **Reader of the site**  | What consumers complain about and which companies they name, with incomplete recent days marked as such.              |

## Success metrics

- **Fresh data:** the site's data comes from a run that finished in the last 30 hours.
- **Runs that succeed:** 95% of daily runs over 30 days.
- **Nothing untested is published:** all 77 dbt data tests pass before new data reaches the site.
- **Sources agree:** the daily API pull and a same-day copy of the bulk file match complaint for
  complaint on the days both cover.
- **Traceable numbers:** every published figure leads back to a downloaded file (by SHA-256) and an
  Iceberg commit.

The status page publishes the first two, including the runs that fail.

## Scope

**In:** a daily copy of the bulk file, stored as its changes, and a daily pull from the CFPB API (dlt); bronze as an Apache
Iceberg table; silver and gold built by dbt on DuckDB, with a type 2 history of every complaint;
older copies backfilled from the Internet Archive; the API cross-check; a data contract between
pipeline and site; a findings report (marimo); a daily Airflow run with a status page and
postmortems; a cold archive of raw files on Google Drive.

**Not now:** a cluster (Kubernetes), paid cloud services, visitor uploads, consumer narratives, and
any claim about a company beyond what the data shows. Enforcement actions, in-browser SQL and
modelling are later milestones in the [roadmap](roadmap.md), which also lists the risks.
