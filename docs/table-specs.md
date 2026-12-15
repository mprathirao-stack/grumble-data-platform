# Table specs

Every table in the warehouse has a spec, including every table the website or the findings
report reads. The spec says what the table promises to the code that uses it, so a change that
would break the site is caught in review rather than on the live site.

## Where the specs live

Each spec is in the dbt project, in a `meta.spec` block on the model in
[`transform/models/staging/_staging.yml`](../transform/models/staging/_staging.yml) and
[`transform/models/marts/_marts.yml`](../transform/models/marts/_marts.yml). The published
[dbt docs](https://grumble.mprathi.com/data/dbt/) show it on the table's own page, next to its
columns and tests.

A spec has five fields:

| Field              | What it says                                                       |
| ------------------ | ------------------------------------------------------------------ |
| `grain`            | What one row is. Tests in the same file check it.                  |
| `owner`            | Who answers questions and approves changes.                        |
| `freshness`        | How often the table changes, and how old its data may be.          |
| `used_by`          | Each part of the site, report or warehouse that reads the table.   |
| `breaking_changes` | A link to the rules below.                                         |

The column definitions and the data tests are in the same files, so they are not repeated in the spec.

## What counts as a breaking change

A change is breaking if code that reads the table could give a wrong answer or fail:

- removing or renaming a column;
- changing a column's type, its units or what it means;
- changing the grain (what one row is);
- making the table change less often than its spec says.

Adding a column, or a new table, is not breaking.

A breaking change ships as a minor version. The same pull request updates every reader listed in
`used_by` and the spec itself, and the release notes name the table and what changed. The browser
tests, the data contract between the pipeline and the site, and the findings report's CI run catch
most readers that were missed.

## How the rule is enforced

`tests/test_table_specs.py` finds every `silver.` and `gold.` table named in the publish step
(`src/grumble/publish.py`) and the findings report (`notebooks/findings.py`). It fails if any of them
has no spec, or a spec with an empty field. A new table therefore cannot reach the site without one.
The same test also requires a complete spec on every dbt model, including the ones only other models
read, so every table in the data catalog has an owner ([lineage](lineage.md)).
