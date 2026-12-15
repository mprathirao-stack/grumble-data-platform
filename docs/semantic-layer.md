# The semantic layer

The site's headline numbers and its dashboard are defined once, in
[`transform/models/semantic/_semantic.yml`](../transform/models/semantic/_semantic.yml), with
[dbt MetricFlow](https://docs.getdbt.com/docs/build/about-metricflow) (Apache 2.0). Before this,
each number was a line of SQL in the publish step; a second consumer, such as the dashboard
([#58](https://github.com/mprathirao-stack/grumble-data-platform/issues/58)), would have written its
own, and the two could drift apart. The dashboard now reads the same definitions (see below).

## What is defined

Three semantic models describe the star schema: `complaints` (one row per complaint, from
`fct_complaints`), `companies` (`dim_company`) and `products` (`dim_product`). Their entities tell
MetricFlow how to join them, so any metric can be grouped by a company, product or time dimension
without writing the join.

| Metric | Definition | Shown on the site as |
|---|---|---|
| `complaints` | Count of complaints, dated by when the CFPB received them | Complaints on record; the monthly chart |
| `timely_response_rate` | Complaints the CFPB marks as answered on time (within 15 days), over complaints where it records that flag, which today is every complaint | Answered on time |
| `credit_bureau_share` | Complaints about the three nationwide credit bureaus, over all complaints | The credit bureaus' share |

`dim_date` is the time spine: the calendar MetricFlow uses to roll days up to weeks, months and
years (`metric_time__month`).

## How the site reads them

`grumble publish` asks the semantic layer for the metrics (`src/grumble/metrics.py`). MetricFlow
compiles each request into SQL from the definitions, and publish runs that SQL on the warehouse
connection it already holds. It doesn't use MetricFlow's own connection, because publish holds the
warehouse open read-only and DuckDB allows only one process to write to a file at a time.

The same metrics can be queried from the command line, from the `transform` folder:

```sh
CFPB_DATA_DIR=$PWD/../data-dev uv run mf query --metrics complaints,credit_bureau_share \
  --group-by metric_time__year,product__product_family
```

## The dashboard

[The dashboard](https://grumble.mprathi.com/dashboard) filters the metrics by year, product family,
state and company in any combination. Publish asks the semantic layer for the counts behind the
metrics (complaints, complaints with an on-time flag, on-time complaints, credit-bureau complaints)
by those four dimensions and writes them to one file, `dashboard/cube.json`, about 2.4 MB (0.65 MB
compressed) on the full data (`src/grumble/dashboard.py`). The browser adds up the rows that match
the filters and divides at the end, so a rate is always the rate of the selection, never an average
of rates. The filters are kept in the address, so a filtered view can be shared as a link.

Two choices keep the file small. Time is by year: by month the file would be five times larger.
Companies beyond the 50 with the most complaints (about 8% of complaints) are grouped as "All other
companies"; the company pages and the downloads have every company.

## Checks

- `dbt build` validates the semantic models and metrics; a broken definition fails the build.
- An end-to-end test compiles and runs every metric on the sample data, and checks the site's three
  against SQL written by hand.
- The end-to-end test also checks that the dashboard's counts add up to the site's total, and that
  grouping the smaller companies loses no complaint.
- On the full data, switching the site to the semantic layer changed no published number: the
  summary and all 181 months of the monthly chart came out identical.

## Limits

- A company's share of all complaints in a month (on the company pages) is not a MetricFlow metric:
  it divides by a total that ignores the company, which MetricFlow can't express directly. It stays
  in `src/grumble/companies.py`.
- The findings report still uses its own SQL; it asks one-off questions rather than showing the
  standard metrics.
