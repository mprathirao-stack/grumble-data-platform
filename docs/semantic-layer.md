# The semantic layer

The site's headline numbers are defined once, in
[`transform/models/semantic/_semantic.yml`](../transform/models/semantic/_semantic.yml), with
[dbt MetricFlow](https://docs.getdbt.com/docs/build/about-metricflow) (Apache 2.0). Before this,
each number was a line of SQL in the publish step; a second consumer, such as the dashboard
([#58](https://github.com/mprathirao-stack/grumble-data-platform/issues/58)), would have written its
own, and the two could drift apart.

## What is defined

Three semantic models describe the star schema: `complaints` (one row per complaint, from
`fct_complaints`), `companies` (`dim_company`) and `products` (`dim_product`). Their entities tell
MetricFlow how to join them, so any metric can be grouped by a company, product or time dimension
without writing the join.

| Metric | Definition | Shown on the site as |
|---|---|---|
| `complaints` | Count of complaints, dated by when the CFPB received them | Complaints on record; the monthly chart |
| `timely_response_rate` | Complaints answered within 15 days, over complaints with a response (in-progress ones have none yet) | Answered on time |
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

## Checks

- `dbt build` validates the semantic models and metrics; a broken definition fails the build.
- An end-to-end test compiles and runs every metric on the sample data, and checks the site's three
  against SQL written by hand.
- On the full data, switching the site to the semantic layer changed no published number: the
  summary and all 181 months of the monthly chart came out identical.

## Limits

- A company's share of all complaints in a month (on the company pages) is not a MetricFlow metric:
  it divides by a total that ignores the company, which MetricFlow can't express directly. It stays
  in `src/grumble/companies.py`.
- The findings report still uses its own SQL; it asks one-off questions rather than showing the
  standard metrics.
