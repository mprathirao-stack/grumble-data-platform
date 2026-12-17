# Decision log

Short records of the decisions that shape Grumble, newest last. Each says what was decided, what
else was on the table, and why. A decision is changed by adding a new entry, not by editing an old one.

## D1. Medallion lake, then a Kimball star schema (2026-12-09, accepted)

Bronze keeps every row exactly as the CFPB published it (all columns as text, plus the snapshot
date, the file's SHA-256 and the load time). Silver types and cleans. Gold is a star schema
(`fct_complaints` with company, product and date dimensions) plus small aggregates. Considered:
loading straight into typed tables. Rejected because a wrong type guess (a ZIP code read as a
number, a date in a new format) would silently lose data, and because bronze is what lets any
published number be traced back to one specific downloaded file.

## D2. Rust-first engines, no JVM by default (2026-12-09, accepted)

DuckDB and Polars do the work on one machine: 19.7 million rows land in bronze in about 10 seconds
and the warehouse builds in about 4. Spark is the industry default, but at this size it adds a JVM,
a cluster and minutes of start-up for no gain. The Spark API still appears in the project (planned
on Sail, a Rust engine that speaks it, with real Spark in CI) so the skills transfer.

## D3. Data tests gate publishing (2026-12-09, accepted)

`dbt build` runs every model and every test together; if any test fails, `grumble publish` is not
run and the site keeps yesterday's numbers. Reconciliation tests check that no rows are lost or
duplicated between layers (row counts and totals). A stale page is better than a wrong one.

## D4. A typed contract between the pipeline and the site (2026-12-09, accepted)

The site's data shape is a zod schema. Its JSON Schema is generated into `contracts/` and
committed, and the Python pipeline validates every file it publishes against it in CI. Considered:
hand-written docs for the JSON. Rejected because docs drift; a failing test doesn't.

## D5. Show late-arriving data instead of hiding it (2026-12-09, accepted)

The CFPB publishes a complaint once the company responds or 15 days pass, so the last two weeks
always look low and then fill in. Dropping those days hides the newest data; plotting them plainly
suggests a fall that isn't real. The site shades them as "still arriving" and leaves the partial
month out of long-run charts.

## D6. A static site with small published files (2026-12-09, accepted)

The full warehouse (several GB) stays on the pipeline machine. The site, on Cloudflare Workers'
free tier, serves only small files built by `grumble publish`, each capped at 5 MB because static
assets are downloaded whole (no range requests). Considered: a hosted database behind an API.
Rejected for cost, for the free-tier limits, and because every page view would then depend on a
service being up.

## D7. History rebuilt from stored snapshots, not dbt snapshots (2026-12-09, accepted)

Complaints change after publication (responses, categories, even the company), and the CFPB keeps
only the current version. Grumble stores every file it downloads and builds the history from them:
`stg_complaint_versions` (one row per complaint per snapshot, with a fingerprint of the fields that
can change) feeds `dim_complaint_history`, a type 2 dimension with `valid_from`/`valid_to`.
Considered: dbt snapshots, the usual tool. Rejected for this job because a dbt snapshot stamps each
change with the time the job ran, so history backfilled today would be dated today. Building from
immutable snapshot files gives the real dates and can be rebuilt from scratch at any time.
`stg_complaint_versions` is incremental and adds any snapshot it hasn't stored yet, including an
older one backfilled later, which a plain "newer than the last run" filter would miss.

## D8. Backfill history from the Internet Archive (2026-12-09, accepted)

The Wayback Machine holds 49 copies of the bulk file from 2020 to 2026. `grumble backfill`
downloads chosen copies into the same raw layout as live downloads, with a manifest marked
`internet-archive`. The snapshot date is the CFPB's own Last-Modified date recorded by the archive,
not the capture date, so a copy captured days after release is still dated by release. Older
copies have 18 columns. Bronze keeps the extra structured ones (consent, "consumer disputed") and
drops the consumer narratives: the CFPB withdrew them in 2026, and Grumble has no reason to hold
personal stories. Silver reads columns by name, so files of either shape load the same way.

## D9. Bronze as an Iceberg table, through PyIceberg with a local catalog (2026-12-10, accepted)

The first design used Lakekeeper (a Rust Iceberg REST catalog) on SeaweedFS object storage. Both need
containers, and giving the pipeline's account Docker access would effectively give it root on the
machine. PyIceberg's SQL catalog (a SQLite file) needs no server, and the tables are the same open
format, so moving to a REST catalog later is a configuration change, not a rewrite. (Later, D45: both run
without containers after all, as single binaries, and the dev lake now uses them.)

Bronze files are *registered* in the table (`add_files`), not rewritten: migrating 67.7 million
rows in four existing files took under a second. Each CFPB release is one commit, tagged with its
release date, and partitioned by it. An older file with columns the table lacks widens the schema
first (columns are always optional, since Iceberg can only add optional ones). Once a file is in a
commit it is never rewritten, so `grumble bronze` now skips snapshots already loaded. dbt reads the
table with DuckDB's Iceberg extension; DuckDB can't ask a SQLite catalog, so each commit also writes
`version-hint.text`, the convention of Iceberg's file-system catalog. Time travel is used for
reproducibility: `dbt build --vars '{lake_snapshot_id: <id>}'` rebuilds the warehouse from any past
commit. Rebuilding through Iceberg gave results identical to the Parquet-folder version.

## D10. Cold archive of raw files on Google Drive, least privilege (2026-12-09; accepted 2026-12-10)

Downloaded zips are deleted once they are in bronze (D14), so before that the `drive` step copies
each one to a Google Drive folder and keeps the newest eight there (about 3 GB of a free 15 GB
account). Each upload is checked against the local file's MD5, and a zip is deleted locally only
after the archive step succeeded or is switched off, never after it failed.

It signs in with the machine's own Google credentials (`gcloud auth application-default login`)
and Drive's `drive.file` permission, so it can see only the files it created. The first plan used
rclone with its own OAuth client, but an unpublished client's sign-in expires every 7 days and
publishing one needs a privacy policy and branding; gcloud's client is already published.
Nothing about the account is in the repository, CI or the site. The credentials stay in gcloud's
settings on the machine and the folder name comes from `GRUMBLE_DRIVE_FOLDER`. Drive's error text
is never logged (only the HTTP status), and the public status page doesn't report on the archive.
The Internet Archive's copies remain a second source for older files (D8).

## D11. A daily API pull with dlt, cross-checked against the bulk file (2026-12-10, accepted)

The bulk file is the full record, but it has no time of day and is 377 MB to fetch. The CFPB's
search API has both: exact timestamps, and a cheap way to read only recent complaints. `grumble
api` uses dlt to pull the last 30 days each run (about 625,000 complaints, in pages of 10,000
chained by the API's `search_after` cursor) and merges on complaint_id, so a complaint that changed
is updated in place. dlt keeps the newest date loaded; each run looks back 30 days from it, so a
missed day is caught up, not skipped. Hand-written paging with httpx was the alternative; dlt was
chosen for its state, schema handling and merge loads, which would otherwise be written by hand.

Because both sources come from the same database, they are compared complaint by complaint
(`agg_api_reconciliation`). Dates that disagree fail the build; rows on one side only, or responses
that differ, only warn, since either download can be a few hours newer. Building the check found a
real trap: the CFPB's dates are UTC dates, and DuckDB converts timestamps to dates in the machine's
own time zone, which moved evening complaints to the next day. The warehouse session is now pinned
to UTC. The API models build empty until the first pull, so the quickstart needs no network.

## D12. Findings as a marimo notebook, published as a static page (2026-12-10, accepted)

The findings report is a marimo notebook (`notebooks/findings.py`): a plain Python file, so it
diffs and reviews like code, and it runs headless as a script. Every number in its text is computed
from the warehouse when it runs, so the report cannot drift from the data. Headings stay neutral
and each section opens with a computed key sentence, since a typed claim could go stale with the
next release. `grumble report` exports it with the code hidden to `/data/findings/`, and refuses to
publish a page that names a local folder. CI runs it on the synthetic sample. A WebAssembly export
(the notebook running in the browser) was the alternative; it cannot reach a 2 GB warehouse, and
the static page loads instantly. Writing it turned up two pipeline issues. Parts of a total did
not add up (one complaint with a blank response). And DuckDB's default memory limit ignores other
processes on the machine, which let the build be killed. The warehouse now runs with a fixed limit
(16 GB by default, `GRUMBLE_DUCKDB_MEMORY`) and spills to disk beyond it.

## D13. A daily run on Airflow, from released code only (2026-12-10, accepted)

Airflow 3.4 schedules the daily run, in its own environment (`orchestration/`, its own lock file)
because Airflow pins many packages the pipeline also uses. Each task is a `grumble <step>` command,
so the pipeline does not depend on Airflow and every step runs by hand the same way. A systemd timer
was the lighter alternative; Airflow adds retries per step, a run history and a UI, and is the
scheduler most data teams run. The run works in a checkout moved to the newest release tag before
each run, and the deploy (portfolio-ship's `ship-data`) refuses any other checkout, so the schedule
never ships unreviewed code. Data is deployed with no approval, but only after every dbt test has
passed. A failed run still deploys its status, so the public status page shows failures, not only
successes. New site data is built in a staging folder and swapped in whole, so a failure halfway
through publishing cannot ship a mix of days. Full copies of the bulk file are taken weekly and the
API pull daily, because a daily full copy would fill the disk within weeks (see
[operations](operations.md)); the run also refuses to start with less than 15 GB free.

## D14. A same-day copy for the cross-check, and only the newest pull (2026-12-10, accepted)

With weekly full copies (D13), the API-to-file reconciliation compared today's pull with a file up
to a week old and reported every complaint published since as a difference. Each run now keeps a
same-day copy of the file only for this check (`grumble check`: one Parquet file, replaced daily,
never in the lake) and the reconciliation reads it when it exists. It also compares only what the
newest API pull returned, over the days that pull covers in full: dlt merges pulls and never
deletes, so the API table keeps complaints the CFPB has since removed. Downloading the file daily
just for the check costs about 20 seconds and no lasting disk. The alternatives were a daily full
copy, which fills the disk, or relabelling the differences as expected. That would be true, but
the check could then not catch a real disagreement for most of each week.


## D15. Enforcement actions from the CFPB's pages, with rules for the amounts (2026-12-10, accepted)

Each action's page on consumerfinance.gov has structured details (forum, docket number, filing
date, status, products) and a few paragraphs that state the money ordered, so the first version
reads the pages and not the PDF orders. Amounts are read by rules: a dollar figure is a penalty,
redress or disgorgement when the words next to it say so, and "other" otherwise (a bank's assets,
an investment in compliance). Each amount keeps the sentence it came from, so every figure can be
checked by eye, and suspended amounts are flagged and left out of the totals. Rules were chosen
over a language model because they are fast, repeatable and testable, and the pages use a small
set of phrasings. A model reading the PDF orders stays on the roadmap for the fields the pages do
not state. The records are kept as nested documents (lists of products, documents and amounts) in
DuckDB, not in a separate document database. Every question about them joins them to the
complaints, and a second database would be one more service to run with no query that needs it.

## D16. Company matches: exact names automatically, close names only after review (2026-12-10, accepted)

An action's parties are matched to complaint companies by a key: the name without case,
punctuation or legal suffixes ("Wells Fargo Bank, N.A." becomes "wells fargo bank"). The same key
is accepted. A close key is only a candidate, and a person accepts or rejects it with a reason in
`transform/seeds/enforcement_company_matches.csv`; decisions are kept on every run. A wrong match
would put another company's complaints next to an action, so a candidate is rejected when it is
not clear. Actions often name a bank and complaints its parent or brand ("JPMorgan Chase Bank,
N.A." and "JPMORGAN CHASE & CO."); those are accepted, because the brand is what consumers
complain about. The alternative, a probabilistic matcher (Splink), is planned for M6, where the
reviewed table becomes its test set.

## D17. Orders read by a local model into closed fields, each with its evidence (2026-12-14, accepted)

The enforcement orders state much more than the action pages: the laws behind the case, the
conduct, and the changes required. A local open-weights model (Qwen4-35B-A3B, Apache 2.0) reads
each order into a record whose fields are choices from fixed lists (laws, kinds of conduct, kinds
of required change) or numbers (penalty, redress, disgorgement, term), each with a quote and a
page. Fixed lists make an answer checkable without judging free text, and one
[field guide](../evals/orders/field-guide.md) defines them for the model, the answer key and any
reader. Free-text summaries were rejected for the first version: they cannot be scored fairly. A
hosted model was rejected: a fixed local model can be rerun for nothing, and its scores stay
comparable between prompt versions.

## D18. A model-made answer key, and a second model as the check (2026-12-14, accepted)

No person checks the readings. The answer key for 30 sample orders was drafted by a stronger
model (Claude) and checked by a second, independent pass of it against the final field guide; it
is labelled model-made, not hand-checked. Two passes of one model can share a blind spot, which
is the weakness of this choice; a person checking a sample later would measure it. In use, a model
from another family (Gemma 4 26B, Apache 2.0) checks every value the reading model records
against the cited pages, and only values that pass both that check and the quote check are
published; the rest are kept as unverified. The two models do not fit in memory together on the
machine used, so the verifier is started for the check and stopped after.

## D19. Each order is read once, outside the daily run (2026-12-14, accepted)

An order never changes once published; the CFPB adds a new document instead, and has filed no new
action since August 2025. So reading is a backfill plus an occasional catch-up, run by hand, not a
daily step. A reading is stored under the order and named by the document's SHA-256, the prompt's
fingerprint and the model, so a rerun reads only a new order, a replaced PDF or a new prompt.

## D20. Complaints before enforcement: actions against size-matched peers (2026-12-14, accepted)

Whether complaints rise before an action is measured as a difference in differences: each action's
company against companies never named in an action, of about the same size, over the same months.
The action is the unit, with complaints summed over every name matched to it, after a per-name
version turned a renamed bank into a false collapse. The average is reported with a bootstrap
interval over actions, as the issue asked, and the median beside it, because a few companies whose
complaints collapsed pull the average down. Peers matched on product as well as size were
considered and left for later: with fewer peers, more actions would drop out. Actions with fewer
than 50 complaints in the baseline year are left out, so the result covers larger companies only
([write-up](before-enforcement.md)).

## D21. Order search in DuckDB, with keyword and meaning search combined (2026-12-14, accepted)

The orders are searched from one DuckDB file: BM25 from its full-text extension, and passage
vectors from a small open embedding model (bge-small-en-v1.5) run on the CPU. A vector database or
search service was rejected: at about 19,000 passages an exact scan takes milliseconds, and one
file needs nothing running. Keyword and meaning rankings are merged by reciprocal rank fusion,
because on 30 test searches each failed where the other succeeded: combined found 85% of right
answers in the top five, against 78% for keywords and 72% for meaning alone. The search covers all
307 readable orders, not only the 30 sample orders the test searches are about, because a search
among 30 documents would be too easy to measure anything ([results](order-search.md)).

## D22. Cited answers scored by required facts, not by a judge model (2026-12-14, accepted)

Answers to questions about the orders come from the local reading model, given only the passages
the search returns, and must cite them. Each test question lists the facts a right answer must
contain, and an answer is supported when its cited passages contain them too. A judge model was
rejected for scoring: it would need the second model loaded on the shared machine for every run,
and its verdicts would need checking themselves. The cost is that a right fact in a muddled
sentence still scores as right, which the write-up shows with an example. Each passage is indexed
with its company's name, because most pages never name the company and questions usually do
([results](order-answers.md)).

## D23. Company pages group names by the party they were matched to (2026-12-14, accepted)

A company page needs one company from many complaint names. Grouping every name in the same action
was tried first and wrongly joined co-defendants (Bank of America with Wells Fargo and JPMorgan
Chase, from a joint action). Names are instead grouped when they were matched to the same party of
an action, across actions, so spellings of one company join and co-defendants don't. The pages are
static JSON files written by the publish step, one per company, rather than a server query: the
site has no database, and 172 small files cost nothing on the free plan ([company pages](company-pages.md)).

## D24. Closed-form intervals in the report, with what they cannot cover said up front (2026-12-14, accepted)

Every comparison in the findings report now gives its size with a 95% interval and a line naming
the method: Wilson score intervals for a share, Newcombe's hybrid score interval for a difference
of two shares, and the Katz log interval for a ratio. They are standard, need only the standard
library, and are tested against published worked examples. Bootstrapping every comparison was
rejected: it is slower and no more accurate for simple proportions; it stays where there is no
formula (the enforcement study). The complaint database is close to a full count, so the
intervals only show how much a number could move by chance; the report says so at the top, and
that they cannot correct for who chooses to complain. The API check against the bulk file is a full
count with no interval, and says so.

## D25. Fair comparisons: a tile map, holding companies, and reviewed aliases only where rules fail (2026-12-14, accepted)

States are compared per 100,000 people on a tile map rather than a geographic map: every state is
the same size, so small states are readable, and it needs no map package or shape files. Banks are
grouped under their FDIC holding company, because complaints name the company people know, and
matched to complaint names by the same clean-up the enforcement match uses, with the FDIC's
abbreviations spelled out. A reviewed seed of aliases covers the few large banks no rule can link,
and a name shared by several banks goes to the biggest only when it is ten times the next, so the
match never guesses between similar banks. Banks under $10 billion of deposits are left out: the
CFPB handles few of their complaints ([fair comparisons](fair-comparisons.md)).

## D26. The early-warning signal is reported as a failed test, with no list of companies (2026-12-14, accepted)

The signal (a company's complaint share doubling against its own year before) was backtested with a
base rate, because precision alone would flatter it: big companies get actions more often anyway.
It failed at all three thresholds tried, below the base rate each time. The write-up says so plainly
and keeps the threshold sweep, so the result can't be read as a tuning problem. The current list of
companies whose signal is on was dropped: publishing named companies as an "early warning" would
imply a forecast the backtest refutes ([results](early-warning.md)).

## D27. Tables are published whole, in Parquet and CSV, with their specs beside them (2026-12-14, accepted)

Every gold and reference table goes to the site as Parquet (small, typed, read by every data tool
and by the in-browser SQL page) and CSV (for spreadsheets). An index carries each table's
description, grain, freshness and columns from the dbt manifest, so the docs and the downloads can't
disagree. The site keeps every file under 5 MB: a CSV over that is gzip-compressed rather than
split, and the two complaint-level tables (about 20 million rows each) are listed with how to get
them instead of published. Rows are written sorted, so a rerun publishes identical files.

## D28. SQL runs in the visitor's browser, with the engine loaded from a CDN only on that page (2026-12-14, accepted)

The query page runs DuckDB compiled to WebAssembly, so there is no server to run, secure or pay
for, and visitors' queries never leave their browser. The engine is 35 MB (about 6 MB compressed),
over the free Cloudflare plan's 25 MB file limit, so it comes from the jsDelivr CDN at a pinned
version, and only the SQL page loads it. The page treats the download as something that can be slow
or fail: it shows real progress, lets a query be written and queued meanwhile, fails within seconds
with Try again and a link to the downloads, and gives up after 90 seconds. The engine's worker never
reports a failed download, so the page downloads the engine file itself and passes it on. Browser
tests answer the CDN's requests from the installed package, so CI never depends on the CDN.

## D29. MetricFlow defines the metrics; publish compiles them and runs the SQL itself (2026-12-14, accepted)

The site's three headline metrics are defined once in dbt's semantic layer, so the site and the
dashboard can't disagree on what "answered on time" means. Publish uses MetricFlow only to compile a
metric request into SQL and runs it on its own read-only DuckDB connection, rather than letting
MetricFlow open a second connection through dbt, which would conflict with the open warehouse. The
switch was accepted only after the published summary and monthly series came out identical to the
hand-written SQL they replace. A company's monthly share stays in Python: it is a share of a total
that ignores the company, which MetricFlow does not express ([semantic layer](semantic-layer.md)).

## D30. The dashboard is a page of the site, not an Evidence project (2026-12-14, accepted)

The roadmap planned the dashboard (#58) in Evidence, an open-source BI tool. Evidence's open-source
framework has had no release since February 2026 and its successor is a hosted product that needs an
account, so the dashboard is a page of the existing site instead. It reads one file of counts that
publish writes from the semantic layer, so its numbers come from the same definitions as the rest of
the site, and it needs no new tool, account or hosting. What is given up is a BI tool's authoring
experience: a new chart is a code change. Time is by year and the smaller companies are grouped,
which keeps the file under 3 MB ([semantic layer](semantic-layer.md)).

## D31. The forecast is chosen on one half-year and tested on the next, and a tie is reported as a tie (2026-12-14, accepted)

The volume forecast (#41) is picked from three statsforecast models by its error on one half-year,
then scored with the baseline, last week's numbers, on the most recent half-year. On the first run
the chosen model (MSTL) tied the baseline overall; another candidate (AutoETS) did better on the test
half-year, but switching to it after seeing that would turn the test into a second round of
choosing. The site shows the tie as it is, and describes errors within 3% of each other as "about as
good as". A day counts as complete 21 days after filing, measured by comparing older snapshots with
today's data ([forecast](forecast.md)).

## D32. The late-response model trains on the latest four months, and beats the recent-rate rule (2026-12-14, accepted)

Late answers come in company episodes, so the model (#40) is fed each company's late rate over the
three months ending two months before, and trained on only the four most recent months with final
outcomes. A model trained on a whole year scored below the simple rule (each company's recent late
rate). The four-month recipe was chosen on validation months and then scored once on later test
months, where it beat the rule (average precision 0.82 against 0.74) with more honest probabilities.
An earlier prototype was looked at on the test months; that is recorded in the write-up rather than
hidden ([late responses](late-response.md)).

## D33. Training runs are logged to MLflow in a local file, with no tracking server (2026-12-14, accepted)

Every training run (#59) needs a record of the data it saw, the code, the settings and the scores,
so a result can be traced and a new run compared with the last. MLflow is the common tool for this.
Its log is kept in a SQLite file and a folder beside the warehouse, so nothing new has to run or be
hosted: `mlflow ui` reads the file when someone wants to browse it. A hosted tracking server, or
Weights & Biases, would make the log shareable but adds a service, an account and a cost for a
project with one person training models. The data version is the lake commit and CFPB release behind
the warehouse, which the project already records, rather than a copy of the training rows. Each
late-response run registers a new model version, and the
[model card](model-card.md) describes the one that was tested.

## D34. Daily scores stay private, drift only warns, and the bins are fixed (2026-12-14, accepted)

The daily run scores the last 30 days of complaints with the newest registered model (#60), and
retrains when a newer month's outcomes are final. The scores are not published: a public list of
complaints likely to be answered late would read as a judgement of named companies, from a model
that mostly repeats each company's recent record. Because nothing published depends on it, a drift
warning is printed and logged rather than failing the run. Drift is measured by PSI over fixed,
readable bins (complaint counts by powers of ten, rates by the same bands as the risk). Deciles of
the training data were tried first and reported false drift: the credit bureaus' values sat exactly
on the cut points. The probabilities are calibrated with isotonic regression on the test months,
checked on the last of them; it helped the top of the range and hurt one middle band, which the
write-up reports ([late responses](late-response.md#scoring-every-day)).

## D35. Company names are linked with weights from checked pairs, not unsupervised training (2026-12-14, accepted)

Splink (#42) normally learns its weights without labels, by expectation maximisation. On the
CFPB's 8,265 company names it learned nothing useful: about 30 pairs in 34 million are the same
company, too few to find. The m weights come instead from 185 checked candidate pairs, with
the u weights from random pairs and from counting identical names over all pairs. One weight is set
by hand and says so: a CFPB qualifier such as "(OR)" on one name and not the other marks two
companies. The scores are cross-validated on the checked pairs (14 of 14 links right, 14 of 18
same-company pairs found). The checking was done by an AI assistant and is labelled as such. The
links are a proposal: nothing in the warehouse or the site merges companies on them, because the
cost of wrongly merging two firms' complaints is higher than that of leaving a duplicate apart
([linking company names](company-links.md)).

## D36. Company groups are chosen by stability, and named by reading them (2026-12-14, accepted)

Companies with 500 complaints or more are grouped (#61) by k-means on three equally weighted mixes:
products, issues and responses. The number of groups is the one whose grouping changes least when
the companies are resampled (adjusted Rand index), not the one with the best silhouette, because
silhouette kept rising slowly while the groups beyond five were splinters of three companies.
Five groups came back almost unchanged (0.96 on average). The groups are named by reading their
mixes and largest companies, and the code only describes them, since a name chosen by a rule
("mostly debt collection") would hide the difference that matters: two collector groups that
differ in how they close complaints ([companies grouped by their complaints](segments.md)).

## D37. Enforcement themes come from a codebook, not from clusters (2026-12-14, accepted)

The themes in the enforcement actions (#63) were first sought without guidance, by k-means on
sentence embeddings of the summaries. The groups followed the CFPB's writing style and era as much
as the conduct, and no number of groups was stable (0.69 at best under resampling, against 0.96
for the company groups), even after removing names, amounts and procedure. So each theme is a
one-sentence description of a kind of conduct, and each action gets the most similar description,
plus a second one. The unguided check is still run and saved for comparison. A codebook means a
theme says one thing, and a wrong assignment can be seen and fixed. Its cost is that the themes
are chosen, not found, and the descriptions were revised once after reading a sample. The score is
measured on a second sample read afterwards: 39 of 60 first themes right, 48 of 60 within the
first two. The reading was done by an AI assistant and is labelled as such
([themes in the enforcement actions](themes.md)).

## D38. Ask Grumble fills in a query form; it never writes SQL (2026-12-15, accepted)

Plain-English questions (#64) are answered by a local model that fills in a small form (metrics,
grouping, filters, dates, order), constrained to a JSON schema built from the semantic layer's
names. MetricFlow then writes the SQL from the same definitions the site uses. The alternative,
letting the model write SQL against the warehouse, can answer more kinds of question, but each
answer would need its own check that it counts complaints the way the site does, and a wrong
join or filter would look as confident as a right one. With a form, the model can only choose
among defined metrics, and the code can check its choices: filters that mean "any" are removed,
and so are filters the question never names, with a note for each. The cost is reach: only four
metrics and seven dimensions can be asked about. It was scored on 60 questions with known answers
(written by an AI assistant). Questions 51 to 60 were written after the last change, as a
held-out check ([Ask Grumble](ask.md)).

## D39. Company summaries are written from formatted facts and every number is checked (2026-12-15, accepted)

Each company page gets two or three sentences written by a local model (#78). The model is given
the page's facts already formatted ("1,679", "97%", "$250,000"), and every number in its text,
in figures or words, must be one of them; a summary that fails is written again or left out, and
the site build fails if a published one doesn't match. The step runs after the site's data is
promoted, so the model can never hold up or break the daily data; its summaries appear with the
next publish, and since the facts stop at the last complete month they change only monthly. The
alternatives were templated sentences, which need no model and can't be wrong but read the same
on every page, or a model given the raw data, which reads better but whose numbers can't be checked
one by one. The check covers numbers, not wording, and the page says the text was written by an
AI model ([company pages](company-pages.md)).

## D40. Copies of the bulk file are stored as their changes, checked by rebuilding them (2026-12-15, accepted)

Full copies made daily copies too big to keep (#32), so after the first, bronze stores each copy
as the complaints that are new or differ in any column, plus one row per removed complaint, and the
warehouse keeps one row per change instead of every complaint in every copy. The alternatives were
Iceberg's own row-level deletes, which would tie the lake to engines that read them correctly,
whereas a change file is a plain Parquet file any reader can open; and keeping full copies but
compacting old ones, which saves less and loses time travel to those commits. A change file is kept only after the copy rebuilt from it matched the download
column by column, so storing less can't silently lose data. The four full copies stored before
this stay as they are, and full copies may only come before change files, which keeps the warehouse
SQL simple; the cost is that an older copy can no longer be backfilled once change files exist.
The history tables came out identical to the old ones on the real data ([operations](operations.md)).

## D41. Incident drafts come from a model with read-only tools and must cite what they saw (2026-12-15, accepted)

When a run fails, a local model drafts the likely cause for the status page (#77). It investigates
through seven tools that can only read (the run log, a step's output, dbt's failures, the stored
copies, earlier runs, the sources, the disk), and every claim it makes must cite the ids of the lines
it was shown; a claim citing anything else, or with a number not in its lines, is removed before
publishing. The alternatives were giving the model the whole log in one prompt, which is simpler but
leaves nothing to check a claim against and overflows on a long traceback, or matching error
patterns with rules, which is exact on known failures and silent on new ones. The draft goes on the
status page rather than into an alert issue (alerts are parked, #47), marked as unconfirmed, and the
step never fails the run. Scored on 14 failed runs, 13 of them injected faults
([incident drafts](incidents.md)).

## D42. A missing bulk file doesn't stop the run for a week (2026-12-15, accepted)

On 15 December the CFPB's bulk file answered 404 for a few hours, and the daily run failed at its
check copy, though nothing else was wrong and the API still worked. Now `fetch` and `check` let the
run go on when the file answers 404, 410, 429 or a server error, or doesn't answer: the API keeps
adding new complaints, the histories keep the last copy, and the status page says since when the
file has been missing. After 7 days the steps fail again, so a lasting change can't go unnoticed.
The alternatives were failing every run, as before, which keeps the whole site a day behind for
every short outage, or skipping the file with no limit, which would let the histories stop quietly.
Other errors, such as a 403, still fail at once ([operations](operations.md#when-the-cfpb-bulk-file-is-missing)).

## D43. Spark runs in CI only; locally the PySpark code runs on Sail (2026-12-15, accepted)

The engine benchmark (#33) needs Spark, and Spark needs Java 17 or later, which the machine that
runs Grumble doesn't have. Rather than install Java there, the PySpark code runs locally on Sail, a
Rust engine that accepts the same program through Spark Connect, and on Spark only in CI, where
GitHub's runners install Java in seconds. CI fails unless Spark actually ran and gave the same
answers as DuckDB, Polars and Sail. The alternatives were installing a Java runtime on the machine,
which adds a large dependency for one benchmark, or a Java bundled as a Python package, which
didn't work: it leaves out a module Spark 4.3 asks for. The cost is that Spark has no timings
comparable with the others, only a check that it gives the same answers
([engine benchmark](engine-benchmark.md)).

## D44. The PySpark history job is a check of portability; dbt stays the way the history is built (2026-12-15, accepted)

The complaint history now also builds as a PySpark job (#65), on Sail here and on Spark in CI, and
matches dbt's table row for row. It doesn't replace the dbt model: on the real data dbt's SQL on
DuckDB took 19 seconds and the job on Sail 30, and running both daily would mean two versions of
the same logic to keep in step. The alternatives were moving the history to PySpark for good, which
would add an export step and a second engine to the daily run for no gain at this size, or keeping
the PySpark version as documentation only, which would drift from the model unnoticed. As a CI test
it can't drift: a change to the dbt model that the job doesn't follow fails the build
([engine benchmark](engine-benchmark.md#the-history-as-a-pyspark-job)).

## D45. The lakehouse runs as local processes, for the dev lake and CI; production stays on files (2026-12-15, accepted)

#66 puts the lake in S3 object storage (SeaweedFS) behind an Iceberg REST catalog (Lakekeeper),
the layout of a cloud lakehouse. D9 had set this aside because both seemed to need containers,
and Docker access for the pipeline's account would amount to root. Both turn out to ship as single
binaries, so they run as ordinary processes. Lakekeeper's database is Ubuntu's own Postgres 16
package, unpacked into a folder rather than installed. Three lighter options failed or didn't fit:
- PGlite, Postgres in WebAssembly, failed Lakekeeper's setup because of its single shared session.
- Postgres from PyPI wheels had no ARM build.
- Dropping the REST catalog would have missed the point of the card.

The lake picks its catalog with one setting, `GRUMBLE_CATALOG=rest`. On the dev lake, all 23
silver and gold tables built through the catalog were identical to the build from files, and CI
checks the same on the fixture every time. Production stays on files with its SQLite catalog: on
one machine the services add two more things that must be running for the 11:30 run, and nothing
that run needs ([lakehouse](lakehouse.md)).

## D46. OpenMetadata runs in CI only; the daily run's Airflow lineage stays off (2026-12-15, accepted)

#67 sends Grumble's lineage to a metadata catalog, OpenMetadata (Apache 2.0, the catalog the M8
plan named). It accepts OpenLineage events directly and shows owners, descriptions and column
lineage on one page. Its quickstart runs as containers: the Java server, Postgres, Elasticsearch
and a migration step. This machine has no Docker for the pipeline's account and no local Java (the
same reason Spark runs in CI only, D43). So the `openmetadata` workflow
starts it from OpenMetadata's own Compose file on GitHub's runner, loads the fixture build, checks
that every model, owner and column lineage arrived, and keeps the screenshots. The lineage events
themselves are made locally and on every CI run, and written to a file (`grumble lineage`). The
daily run's Airflow has the OpenLineage provider but no transport: with no catalog running next to
it, there is nowhere to send events. Turning it on is two settings ([lineage](lineage.md)).

## D47. The change replay runs on Redpanda, on demand; the daily run stays batch (2026-12-15, accepted)

#68 replays each copy's changes as Kafka events and counts complaints per company as a stream. The
broker is Redpanda, not Apache Kafka. Kafka needs Java, which this machine doesn't have (D43), so it
could only have run in CI on the small fixture. Redpanda ships as a package that unpacks into a
folder and runs as an ordinary process, so the replay runs at full size on the dev lake too: 22.1
million events, counted with 0 differences from the batch answer in every copy. Redpanda's
Community Edition licence is not open source: it is free to use but not to redistribute, so the
install script downloads it and the repository never contains it. The producer and the job use only
the Kafka protocol (confluent-kafka, Apache 2.0). The events carry each complaint's company before
and after the change, as change-data-capture events do, so the job needs no memory of individual
complaints. Each copy goes out in one transaction, and the job saves its offset with its counts, so
neither a failed publish nor a stopped job can make the counts wrong. The daily run doesn't publish:
nothing reads a live stream of Grumble's data, and the broker would be one more process that has to
be running at 11:30 ([streaming](streaming.md)).

## D48. Every scored run of an AI feature is published, with its misses (2026-12-15, accepted)

#127 puts the AI features' scores on [one page](https://grumble.mprathi.com/quality). The page reads
them from the results files in `evals/`, so a score can't be typed in or go stale, and a missing file
fails the build. It shows every run, not the latest: three identical runs of the plain-English
questions got 7, 7 and 5 of 9 held-out questions right, and any one of them alone would mislead.
Held-out scores come first, counts carry a 95% interval, and each feature shows examples it got
wrong. Considered: one overall score per feature. Rejected because the features are measured on
different things, and a single number hides how small some of the test sets are. Company summaries
have no test of their own, and the page says so.

## D49. The small model trains only on open models' labels; the Claude-made key only scores (2026-12-15, accepted)

#79 fine-tunes a small open model (Qwen3-4B-Instruct-2507) to read the enforcement orders. The
obvious labels are the 30 records in the answer key, but Claude made those (D18), and Anthropic's
terms restrict using Claude's output to build other models. Rather than judge whether a small
order reader falls under that, the training labels come only from open models: Qwen4-35B-A3B's
readings of 100 other orders, keeping the values whose quote is in the order and that Gemma also
agreed with (914 of 1,020). The answer key stays what it was, a yardstick, so the small model, its
trained version and Qwen4-35B-A3B are all scored the same way. The cost is that the labels carry
Qwen4-35B-A3B's mistakes, so the trained model can't be expected to beat it. The 30 key records would
also have been too few to train on and still keep a held-out set
([fine-tuning](order-finetune.md)).

## D50. The weekly review is published without a person reading it, and code decides what it is about (2026-12-15, accepted)

#128 publishes a review of each week written by a local model. The plan first had a person approve each
one. They are automatic instead: a review changes nothing, and a weekly approval would mostly delay it.
What replaces the approval is a set of checks: every sentence cites facts worked out by code, every
number must be in those facts, and a review that fails three times is held back with a note on the page.
Corrections are added to a review, never written over it. Drafts that lead to an action, such as a
GitHub issue, will still need a person's approval (#129). The model chose the main point at first and
got 6 of 8 held-out weeks right. The order is a fixed rule, so code applies it now and the model only
writes ([weekly review](weekly-review.md)).

## D51. A person's approval belongs to one exact text, and the site shows only totals (2026-12-15, accepted; the page was replaced in D57)

#129 adds a desk where drafts that would lead to an action wait for a person. Every decision stores a
hash of the title and text it was made on, so a draft that changes afterwards waits again, and code
that acts on drafts can only get approved text. The desk is a marimo page on the maintainer's machine,
which the project already uses for its findings. It opens on 127.0.0.1 with an access token, since
`marimo run` has none by default and other accounts on the machine could otherwise approve drafts.
Considered: GitHub issues or labels as the queue. Rejected because the drafts would be public before
anyone had read them. The site gets counts per kind. Incident drafts are the exception: they are
already public, so the status page says when a person has checked one, shows their wording if they
corrected it, and drops a draft they sent back ([approval desk](approval-desk.md)).

## D52. The morning brief is a rule-based list, and stays quiet about one odd day (2026-12-15, accepted)

#130 lists what needs attention after each daily run. Every item comes from a fixed rule, so no model
writes it. Complaint counts are compared with the forecast as it was published before those days were
complete, which means each run now saves its forecast. The range is built to hold 80% of days, so about
one day in five falls outside it when nothing is wrong. The brief mentions counts only when at least 4
of the newest 7 complete days are outside. If days were independent, that would happen by chance in
about 3% of weeks; real days are not independent, so it may happen more often. The brief runs after the
deploy to check that the live site has the new data. Airflow judges a run by its last steps, so a second
last step, `deployed`, keeps a failed deploy from being marked as a good run
([morning brief](morning-brief.md)).

## D53. A product requirement draft is accepted section by section, and the model sets no targets (2026-12-15, accepted)

#131 drafts a feature's requirements from its issue, the one-pager, the roadmap and this log. Each
section is a separate draft on the approval desk, because accepting a whole page at once would mark text
as read that nobody read. Every statement quotes its source word for word, which code checks, or is
labelled as the model's suggestion, and a suggestion with a number in it is dropped. A target gets a
number only when a source gives one; otherwise the draft says a person has to set it. Changing a target
later needs a reason, and the document lists it. Considered: marking AI text sentence by sentence.
Rejected because a person rarely rewrites one sentence without touching its neighbours, and the marks
would stop meaning much ([product requirements](prd-partner.md)).

## D54. AI reviewers give the first feedback, under their own label, and only as drafts (2026-12-15, accepted)

#132 needs feedback before Grumble has many visitors, so AI reviewers try tasks on the live site first.
Their findings are labelled, counted separately and never called feedback from people. Each must quote
words from the page it names, and code checks them. Messages can contain orders to the model, so the
model that groups them has no tools, and code writes the list of sources, refuses links and mentions, and
opens an issue only from a draft a person approved. The first visits produced a false report caused by the
tool itself, which is the case the approval is there for. Considered: opening issues directly with an
"AI" label. Rejected for the same reason ([feedback](feedback.md)).

## D55. The coding agent never runs code, and its tests run on GitHub (2026-12-15, accepted)

#133 lets a local model propose changes. Running its code here would give it the maintainer's access to
the data, the deploy and GitHub. A sandbox was tried first: bubblewrap is installed, but this machine's
security settings block the network isolation it needs, and loosening those for one feature is the
wrong trade. So the agent only reads tracked files and returns text edits, which become a diff. It can't
touch the CI, the packages, the test sets or the approval desk. A person approves the diff before a
branch exists, and only then do the tests run, on GitHub, where the workflows hold no secrets. The cost is
that the agent can't see a failing test and try again, so it suits small changes
([coding agent](coding-agent.md)).

## D56. Readers' answers go to a D1 database with a daily limit and nothing that identifies them (2026-12-15, accepted)

The reader form of #132 is the first thing on the site that stores what a visitor sends. It uses
Cloudflare's D1 on the free plan, next to the Worker that already serves the site. Only the page, yes or
no, the day and an optional comment are saved. Spam is limited by the insert itself, which stops at 200
answers a day. Considered: Cloudflare's rate limits per IP address. Rejected because they mean handling
addresses, many readers can share one, and Cloudflare's own documentation advises against using them as
keys. The account's other projects share the same free daily allowance, so the limit protects them too
([feedback](feedback.md)).

## D57. The approval desk is one page with a public example and a private server (2026-12-15, accepted)

Replaces the notebook from D51. The notebook was quick to build but didn't look like the site, and
visitors could only read about the approval step. Now the site has the page with made-up drafts, and
the maintainer runs the same page with the real ones behind a password. Considered: real drafts on
the public site, with a sign-in for deciding. Rejected because it would put unapproved drafts and a way
to change them on the internet, for one person who works on the machine where they are. The cost is
a small server of about 200 lines to look after. It uses only Python's standard library
([approval desk](approval-desk.md)).

## D58. The findings notebook is shown inside the site (2026-12-16, accepted)

The menu used to open the exported notebook ([D12](decisions.md)) by itself, without the site's menu,
so the only way back was the browser's button. `/findings` now shows the same file in a frame. The
export stays as it is, and so does the daily run. The page can look inside the frame because the file
is on this site: it makes the frame as tall as the notebook, so there is one scrollbar, and passes on
the site's light or dark setting. The cost is a dependence on the names marimo gives its elements, so
a new marimo version has to be checked on this page. Rewriting the report as site pages was the
alternative; it would have meant keeping the analysis in two places. The notebook can still be opened
by itself at `/data/findings/`.

## D59. A failed run is said on the page, not sent to anyone (2026-12-16, accepted)

The plan in #47 was a GitHub issue opened by each failed run and closed by the next good one. It was built
on a branch and never merged. The home page now has a notice when the newest run failed or is more than 30
hours old ([requirements](prds/155.md)), and that is enough: the site keeps its last good data, so a
failed run is not urgent. An issue per failure would also need a GitHub token on the machine that does
the runs, and could not report a run that never started. The cost is that nobody is told unless they
open the site.

## D60. Examples of common complaints are made up, marked and approved one by one (2026-12-16, accepted)

The [complaints page](complaint-patterns.md) lists the most common kinds of complaint, and a kind means
little without an example. The consumers' own words would be the obvious source, but the CFPB withdrew
them and Grumble drops them on load ([requirements](prds/158.md)). So a local model writes a short story
from the CFPB's label alone, and it stays on the [approval desk](approval-desk.md) until a person
approves it. The page marks it as made up right beside the text. Where an enforcement action is about the
same problem, the page also shows that real case with a link, paired by hand after reading the CFPB's
summary. The cost is upkeep: a kind that newly enters the list has no example until a person approves one.

## D61. The raw-to-finished page shows real complaints, chosen by rule (2026-12-17, accepted)

The Data page offered the finished tables but not what they were made from. A
[new page](https://grumble.mprathi.com/journey) follows five complaints from the CFPB's line of text to
the monthly number each is counted in. Made-up examples would have been easier to arrange, but they
can't show that the pipeline really does this. The records are the CFPB's own public ones, without the
consumers' narratives, which Grumble drops on load. Each example is the first complaint that fits a
written rule ([`journey.py`](../src/grumble/journey.py)), so nobody picks a person or a company to show.
The values are read from the stored copies and the warehouse, not worked out again for the page. The cost
is that an example can change when the data does: the removed complaint is always the newest one to go.

## D62. Every AI job runs on open models on the project's own machine (2026-12-17, accepted)

[D17 and later](order-reading.md) chose a local model one job at a time. This makes it the rule: the jobs
on the [AI quality page](https://grumble.mprathi.com/quality) use open models (Qwen4-35B-A3B, Gemma 4 26B
and bge-small-en-v1.5) hosted on one local machine, and none calls an outside AI service. Nothing the
models read leaves the machine, a test can be rerun at no charge, and scores stay comparable because a
model changes only when the project changes it. The costs are keeping the machine running and using
smaller models than the largest paid ones. The tests are outside the rule: an AI assistant, Claude, wrote
most of the questions and right answers, and the page says an outside assistant did.

## D63. The wording is neutral, as in a news report (2026-12-17, accepted)

Some sentences stated fault as fact: a company "that breaks the law", someone "treated badly", a debt "that
isn't theirs". The data can't support that. A complaint is one person's account, and many of the CFPB's orders
say the company settled without admitting the findings. So the site and the docs now follow four rules:

- What a person reports is attributed to them ("a debt they say isn't theirs").
- What the CFPB states is attributed to it ("found" or "alleged", as its own page says).
- Labels name the subject, not the fault ("Fees and charges", not "Illegal fees").
- Companies are never ranked by conduct or judged, and a closed action is not described as if it were open.

`tests/test_wording.py` fails if a listed phrase comes back. The CFPB's own category names, quoted test questions
and earlier decisions keep their original words. The theme names changed, but not the descriptions the model
compares with, so the theme scores are the same.

## D64. An action's amounts are checked against its own order when a text covers several (2026-12-17, accepted)

The CFPB sometimes announces several companies' orders in one text and puts it on each action's page. The
parser gave every company all the amounts in the text, so 22 actions had money that belonged to another one.
The amounts now come from each company's own order, as reviewed corrections with their source, and the data
test `enforcement_amounts_counted_once` fails when two actions filed on the same day count the same amount.
Considered: having the parser decide from the sentence whose amount it is. Rejected because a wrong guess
would put a false figure beside a company's name, and these cases are few enough to read.

Company pages changed too. They show the CFPB's status for each action and say when an action's amounts may be
another party's. The sentences about enforcement in each summary are written by code and leave out amounts.
