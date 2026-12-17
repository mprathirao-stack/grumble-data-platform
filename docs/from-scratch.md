# Grumble explained from scratch

This page explains the whole project to someone who has never worked with data. It says what happens, why
each step exists, which tool does it and where to read more, in Grumble's own documents and outside them.

You don't need to know how to code. Every technical word is explained the first time it matters, and the
[glossary](#glossary) at the end repeats the important ones. Numbers are from 17 December 2026 unless a line says otherwise.

**Contents**

1. [Grumble in one minute](#1-grumble-in-one-minute)
2. [Ten words to know first](#2-ten-words-to-know-first)
3. [The whole project as a mailroom](#3-the-whole-project-as-a-mailroom)
4. [One real complaint, from start to finish](#4-one-real-complaint-from-start-to-finish)
5. [Getting the data in](#5-getting-the-data-in)
6. [Storing it](#6-storing-it)
7. [Cleaning and shaping it](#7-cleaning-and-shaping-it)
8. [Checking it](#8-checking-it)
9. [Running it every day](#9-running-it-every-day)
10. [Showing it](#10-showing-it)
11. [Finding things out from it](#11-finding-things-out-from-it)
12. [Making predictions](#12-making-predictions)
13. [Using AI](#13-using-ai)
14. [Working at a bigger scale](#14-working-at-a-bigger-scale)
15. [How the code is built and released](#15-how-the-code-is-built-and-released)
16. [Managing it as a product](#16-managing-it-as-a-product)
17. [Every data concept and where to see it](#17-every-data-concept-and-where-to-see-it)
18. [The main tools and their documentation](#18-the-main-tools-and-their-documentation)
19. [Run it yourself](#19-run-it-yourself)
20. [A plan for learning all this](#20-a-plan-for-learning-all-this)
21. [Every Grumble document](#21-every-grumble-document)
22. [Glossary](#glossary)

## 1. Grumble in one minute

When someone has a problem or a disagreement with a bank, lender or credit bureau, they can send a complaint to a US
government agency, the Consumer Financial Protection Bureau (CFPB). The CFPB sends the complaint to the company for an
answer and later publishes it, without the person's name, in one big public file. A complaint is one person's account of
what happened, not a finding about the company.

That file holds 19.9 million complaints about 8,271 companies. It is free, but hard to use:

- It is too big for a spreadsheet, which stops at about one million rows.
- The CFPB replaces it most days, and nothing in it says what changed.
- The CFPB has renamed its categories over the years, so old and new complaints don't line up.

Grumble fixes those three problems. Every day it collects the file, keeps a record of every change, cleans
it, checks it and publishes the results at [grumble.mprathi.com](https://grumble.mprathi.com), where anyone
can read charts, download tables or ask their own questions.

The project is also a worked example. Each kind of work that data teams do appears in it, on real data, and
this page walks through them in the order the data moves.

## 2. Ten words to know first

| Word | What it means |
|---|---|
| **Data** | Recorded information. Here, mostly complaints and how companies answered them. |
| **Table** | Facts arranged in a grid, like a spreadsheet. |
| **Row** and **column** | A row is one thing (one complaint). A column is one fact about every thing (the date). |
| **File** | A document on a computer. The CFPB's is a CSV file: plain text, with commas between the values. |
| **Database** | A program that stores tables and answers questions about them quickly. |
| **SQL** | The language for asking a database questions. You say what you want, and the database works out how to get it. |
| **Code** | Instructions for a computer, written as text. Grumble's are mostly in SQL and Python, with TypeScript for the website. |
| **API** | A way for one program to ask another for something. The CFPB has one for searching complaints. |
| **Pipeline** | A series of steps that data passes through, each one starting from the result of the one before. |
| **Repository** | The folder that holds a project's code and the history of every change to it. Grumble's is [on GitHub](https://github.com/mprathirao-stack/grumble-data-platform). |

### Ask your first question in SQL

A question written in SQL is called a **query**. Open the [query page](https://grumble.mprathi.com/sql), paste this
in and run it. Nothing needs installing.

```sql
select product_family, sum(complaints) as complaints
from agg_monthly_by_family
where year(month_start) = 2025
group by product_family
order by complaints desc
```

Read it aloud and it is almost English: take the monthly table, keep the 2025 rows, make one pile for each
kind of product, add up each pile, and put the biggest first. The top of the answer:

| product_family | complaints |
|---|---|
| Credit reporting | 4,810,279 |
| Debt collection | 283,192 |
| Credit cards | 89,978 |

You have just done data analysis. Most of this project exists to make that answer fast, correct and up to date.

**Learn more outside:** [SQLBolt](https://sqlbolt.com) teaches SQL in short interactive lessons.
[DuckDB's introduction](https://duckdb.org/docs/stable/sql/introduction) covers the version of SQL used here.

## 3. The whole project as a mailroom

Picture a mailroom that receives 20 million letters of complaint. Someone has to collect them, keep the
originals safe, copy them neatly onto cards, file the cards, check the filing and put a summary on the
notice board. Grumble is that mailroom, run by programs.

| In the mailroom | In Grumble | The usual name |
|---|---|---|
| Collecting the mail sack each morning | Downloading the CFPB's file | Ingestion |
| Putting the original letters in a storeroom, unopened and untouched | Keeping the data as it was published, apart from people's own words | Data lake, bronze layer |
| Copying each letter neatly onto a card | Fixing dates, blanks and codes | Cleaning, silver layer |
| Filing the cards so anyone can find them | Arranging tables around the questions people ask | Data warehouse, gold layer |
| An inspector who can stop the notice board going up | Tests that stop the site from updating | Data quality |
| The checklist and alarm clock on the wall | The program that starts each step in order | Orchestration |
| The notice board | The website | Serving, dashboards |
| Someone who studies the cards for patterns | The findings report | Data analysis |
| Someone who guesses how much mail will come next week | The forecast and the late-answer model | Data science, machine learning |
| An assistant who reads long legal letters | AI models that read legal orders | AI engineering |
| A supervisor who signs off the assistant's drafts | The approval desk | Human in the loop |

The same thing as a picture, from left to right:

```mermaid
flowchart LR
  A[CFPB file] --> B[Bronze<br/>originals, untouched]
  A2[CFPB search API] --> B
  A3[CFPB legal actions] --> B
  A4[Bank and population data] --> B
  B --> C[Silver<br/>cleaned]
  C --> D[Gold<br/>arranged for questions]
  D --> E{Tests pass?}
  E -- yes --> F[Website, downloads, report]
  E -- no --> G[Keep yesterday's site<br/>and say so on the status page]
  D --> H[Predictions and AI]
  H --> F
```

Read next: the [guide](guide.md#how-it-fits-together) has the detailed version, with the file that does each step.

## 4. One real complaint, from start to finish

This is complaint 16688048. It is public, and it was picked by a rule (an answer that changed at least twice).
The CFPB publishes it as one line of text:

```text
2025-10-20,Student loan,Federal student loan servicing,Dealing with your lender or servicer,Received bad
information about your loan,,MOHELA,IL,60607,,Web,2025-10-20,Closed with explanation,No,16688048
```

(It is a single line in the file. It is split here to fit the page.)

1. **Collected.** The line arrives with 19.9 million others. Two commas in a row mean an empty value. This
   line has two: no public comment from the company, and no tag for an older American or a servicemember.
2. **Stored.** It is kept exactly like that, as text.
3. **Cleaned.** `2025-10-20` becomes a real date, so a computer can count days. The `No` near the end
   becomes "answered on time: false". On time means within the CFPB's limit, 15 days for a first answer. The empty values are marked as missing.
4. **Compared with earlier copies.** The December 2025 copy said "In progress". In August 2026 it said "Untimely
   response", and since October 2026 it has said "Closed with explanation". The CFPB's file shows only the last
   one. Grumble keeps all three, with dates.
5. **Filed.** "Student loan" goes into the group "Student loans", which keeps its name even if the CFPB renames the
   product. The list that says which name belongs to which group is called a **mapping table**.
6. **Counted.** It is one of 1,302 student loan complaints received in October 2025. Of those, 1,027 were
   marked as answered on time. This one was marked late.
7. **Shown.** That monthly count is one point on a chart on the [home page](https://grumble.mprathi.com/#history).

The [From raw to finished](https://grumble.mprathi.com/journey) page shows this with every column, and four more complaints.

## 5. Getting the data in

**The idea.** Before you can use data you have to fetch it, and fetching goes wrong in ordinary ways: the
file hasn't changed, the website is down, the download stops halfway. Bringing data in is called **ingestion**.

Grumble collects from six places:

| Source | What it gives | How it is fetched |
|---|---|---|
| [CFPB complaint file](https://www.consumerfinance.gov/data-research/consumer-complaints/) | Every published complaint | The whole file, when a new one is out |
| [CFPB search API](https://cfpb.github.io/api/ccdb/) | The last 30 days, with the time of day | Page by page, every day |
| [CFPB enforcement actions](https://www.consumerfinance.gov/enforcement/actions/) | 386 legal actions against companies, and the orders as PDFs | One web page every 1.5 seconds, once a week |
| [Internet Archive](https://web.archive.org) | Older copies of the complaint file | On request, to fill in the past |
| [FDIC](https://api.fdic.gov/banks/docs/) | How much money each bank holds in deposits | Once a week |
| [Census Bureau](https://www.census.gov/programs-surveys/popest.html) | How many people live in each state | Checked daily, new once a year |

**Concepts you can see here**

- **Batch ingestion** is taking the whole sack of mail at once. The big file works this way.
- **Incremental loading** is taking only what is new since last time. The API pull remembers where it stopped, which is called a high-water mark.
- **Change detection** saves work. Grumble asks the server when the file was last changed before downloading it.
- **Backfill** is loading the past after the fact. Copies from the Internet Archive let the history begin before the project did.
- **Checksums** are fingerprints of files. If one letter of a file changes, so does its fingerprint, so Grumble can prove that a stored file is the one it downloaded.
- **Data comes in three shapes.** A table is *structured*. The API's nested lists are *semi-structured*. A legal order written in paragraphs is *unstructured*, and the hardest to use.

**Tools:** [httpx](https://www.python-httpx.org) downloads, [dlt](https://dlthub.com/docs/intro) handles the
API pull and [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/bs4/doc/) reads web pages.

**In Grumble:** [about the data](about-the-data.md) explains every column and what the data can't tell you.
The code is in [src/grumble/ingest/](../src/grumble/ingest/). The decisions are
[D8, D11 and D15](decisions.md), on past copies, the API and the legal actions.

## 6. Storing it

**The idea.** Keep the originals. If a cleaning step turns out to be wrong, you can go back and redo it, but
only if nobody wrote on the letters. The storeroom for untouched originals is called a **data lake**.

Grumble makes two exceptions. It removes the consumers' own words on arrival, for privacy. And after the first few
copies it stores only what changed, from which any day's file can be rebuilt.

**Three layers.** Grumble sorts its storage into three layers, a common pattern called the
[medallion architecture](https://www.databricks.com/blog/what-is-medallion-architecture):

| Layer | What is in it | Mailroom |
|---|---|---|
| **Bronze** | Data as it arrived, all as text | The original letters |
| **Silver** | Cleaned, with the right types | The neat cards |
| **Gold** | Arranged to answer questions | The filing cabinets |

The cleaned and arranged tables together are called the **data warehouse**.

**A better kind of file.** A CSV file stores one row after another. To add up one column, a computer must read
every row in full. A [Parquet](https://parquet.apache.org/docs/) file stores one *column* after another, so it
reads only the column it needs. It is also much smaller: the CFPB's newest copy takes about 175 MB as Parquet,
against 377 MB for the compressed file it comes in.

**A table that remembers.** [Apache Iceberg](https://iceberg.apache.org/docs/latest/) keeps a list of which
files make up a table, and adds an entry at every change. You can ask for the table as it was at any entry.
That is called **time travel**.

**Keeping only what changed.** Storing 175 MB every day would fill the disk. After the first copies, Grumble stores
only the differences, about a third of a megabyte a day. Before it keeps a set of differences, it rebuilds the whole
file from them and compares the result with the original, column by column.

**A backup that has been tried.** Older originals are copied to a separate place, a **cold archive**. A
backup you have never restored is only a hope, so a *restore drill* brings a file back and checks that it is identical.

**In Grumble:** [operations](operations.md) covers the storage numbers and the restore drill. The code is in
[lake.py](../src/grumble/lake.py) and [bronze.py](../src/grumble/ingest/bronze.py). The decisions are
[D1, D9, D10 and D40](decisions.md).

## 7. Cleaning and shaping it

**The idea.** Raw data is written for whoever published it. This step rewrites it for whoever asks the
questions. It is called **transformation**, and it is where most of the thinking goes.

### The simple part: cleaning

Here is real code from [stg_complaints.sql](../transform/models/staging/stg_complaints.sql), slightly shortened:

```sql
select
    cast(date_received as date)      as date_received,   -- text becomes a real date
    nullif(sub_product, '')          as sub_product,     -- an empty value is marked as missing
    case timely_response
        when 'Yes' then true
        when 'No' then false
    end                              as is_timely        -- any other value stays blank, and a test stops the build
from latest
```

### The arrangement: a star schema

Imagine one long list of events in the middle, with a few small lists around it that describe them. Drawn out,
it looks like a star, so it is called a **star schema**. A *schema* is a plan of tables and their columns.

- The middle is the **fact table**: one row for each complaint, with its date, company and product.
- Around it are **dimension tables**: one row for each company, each product and each day.

A complaint stores only a short code for its company. The company's name is written once, in the company
table. To see names, you **join** the tables on that code.

The query below starts from a ready-made table of monthly totals for each company, `agg_company_month` (`agg` is short
for *aggregate*, a summary). `dim_company` is the company table, `company_key` is the code they share, and `m` and `c`
are nicknames that save typing.

```sql
select c.company_name, sum(m.complaints) as complaints
from agg_company_month m
join dim_company c using (company_key)
where year(m.month_start) = 2025 and not c.is_credit_bureau
group by c.company_name
order by complaints desc
limit 5
```

This works on the [query page](https://grumble.mprathi.com/sql) too. The counts show how many complaints each
company received, and say nothing about how well it treats people: a bigger company has more customers. [Section 11](#11-finding-things-out-from-it) returns to this.

### The hard part: facts that no source states

- **What changed, and when.** Complaint 16688048 has three rows in the history table, one for each answer, each with
  the dates it was true. Grumble finds them by comparing each stored copy of the file with the one before. Adding a dated
  row, where most systems would overwrite the old one, has a clumsy name: a **type 2 slowly changing dimension**. The
  seven copies stored so far, the oldest from December 2025, give 22.1 million dated versions.
- **Which names are the same company.** One source writes "Bank of America, N.A." and another "BANK OF
  AMERICA, NATIONAL ASSOCIATION". Matching them is called **entity resolution**. Grumble accepts names that are
  identical once simplified, and close ones only after a review.
- **How much money a legal order involves.** The amounts are inside sentences, so rules read the words around
  each one. "A suspended penalty of $100,000" is ordered but not expected to be paid, so it is left out of the totals.

The [From raw to finished](https://grumble.mprathi.com/journey) page shows all three with real records.

### One definition for each number

If two people count "on time" differently, their charts disagree. A **semantic layer** writes each definition
down once, and every chart uses it. Grumble's covers complaints, the on-time rate and the credit bureaus' share.

**Tools:** [dbt](https://docs.getdbt.com/docs/introduction) turns SQL files into tables in the right order and
tests them. [DuckDB](https://duckdb.org/docs/stable/) is the database that runs the SQL, on one ordinary
machine. [MetricFlow](https://docs.getdbt.com/docs/build/about-metricflow) is the semantic layer.

**In Grumble:** the [table diagram](guide.md#the-warehouses-tables-and-how-they-join), the
[warehouse docs](https://grumble.mprathi.com/data/dbt/) with every column, [enforcement actions](enforcement.md),
the [semantic layer](semantic-layer.md) and the SQL in [transform/models/](../transform/models/).

**Learn more outside:** the
[Kimball Group's techniques](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/)
are the original reference for star schemas.

## 8. Checking it

**The idea.** Wrong numbers look exactly like right ones. The only defence is to check, every time, before
anyone sees them.

| Check | The question it asks | Example |
|---|---|---|
| **Data tests** | Are the values possible? | Every complaint number appears once and is never blank |
| **Volume check** | Did we get all of it? | A file with over 1% fewer complaints than the last one is refused |
| **Reconciliation** | Do two sources agree? | The API's complaints are compared with the file's, one by one |
| **Plausibility** | Is this number believable? | A penalty above $3 billion fails. This caught a typing error on a source page: "$950,000 million" for $950,000 |
| **Freshness** | Is it recent? | The site's data must be less than 30 hours old |
| **Idempotency** | Does running it twice give the same result? | A test runs the same day twice and compares everything |

**A failed check stops the update.** The site keeps yesterday's correct numbers, and the
[status page](https://grumble.mprathi.com/status) says what went wrong. 105 data tests run on every build.

**A data contract** is a written agreement between the side that makes data and the side that uses it. Here it
is a file that lists every field the website expects. If the pipeline would send anything else, the publish step fails.

**Data governance** is the set of rules about who looks after the data and how it may be used. In Grumble:

- **Specs.** Each table has a written description with an owner, what one row means and how fresh it must be.
- **Lineage.** A map shows which tables each table was made from, so you can trace a number back to its source.
- **A data catalog.** That map, the owners and the descriptions can be searched in one place.
- **Privacy.** Older copies of the file hold the consumers' own words, which the CFPB has since withdrawn. Grumble drops them on arrival and never stores them.

**Tools:** [dbt tests](https://docs.getdbt.com/docs/build/data-tests), [JSON Schema](https://json-schema.org/learn/getting-started-step-by-step)
and [zod](https://zod.dev) for the contract, [OpenLineage](https://openlineage.io/docs/) and
[OpenMetadata](https://docs.open-metadata.org) for lineage and the catalog.

**In Grumble:** [table specs](table-specs.md), [lineage](lineage.md), the [contracts](../contracts/) and the
custom tests in [transform/tests/](../transform/tests/). The decisions are [D3, D4, D5 and D46](decisions.md).

## 9. Running it every day

**The idea.** A pipeline that needs a person to start it will be forgotten. **Orchestration** means a program
starts each step, waits for the one before, tries again if it fails and records what happened.

This is the run of 17 December 2026. It started at 11:30 UTC and took about 26 minutes.

| Step | What happens | Time |
|---|---|---|
| preflight | Move to the newest released code and check the disk has room | under 1 s |
| fetch | Download the file if it changed | 5 s |
| bronze | Store what changed | 36 s |
| api | Ask the CFPB's API for the last 30 days, politely | 11.5 min |
| check | Keep a copy of today's file to compare with the API | 4 s |
| enforcement | Read the legal action pages (weekly) | 10.6 min |
| fdic, census | Check for new bank and population data | under 1 s |
| build | Clean, shape and test everything | 75 s |
| publish, report | Write the site's files and the findings report | 59 s |
| promote | Swap the new files in, all at once | under 1 s |

Most of the time goes on waiting between requests, so that the CFPB's servers aren't overloaded. All the
computing on 19.9 million complaints takes about three minutes.

After that, more steps write the status page, put the data online, score new complaints, draft summaries and
tidy up old files.

**Concepts you can see here**

- A **DAG** is the plan of steps and which one waits for which. The name is short for directed acyclic graph: arrows that never loop back.
- An **atomic swap** means the new data replaces the old completely or not at all. Nobody sees half an update.
- **Separate development and production data** means experiments can't break the real site.
- A **service-level objective** is a public promise with a number: data under 30 hours old, and 95% of runs succeeding. The second is currently missed, at 12 of 13 runs, and the status page shows that.
- A **postmortem** is a written account of a failure, without blame, that says what will change.

**Tool:** [Apache Airflow](https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/overview.html).

**In Grumble:** [operations](operations.md), the [plan of steps](../orchestration/dags/grumble_daily.py) and two
[postmortems](postmortems/). The decisions are [D13 and D59](decisions.md).

**Learn more outside:** Google's free book on reliability has chapters on
[objectives](https://sre.google/sre-book/service-level-objectives/) and [postmortems](https://sre.google/sre-book/postmortem-culture/).

## 10. Showing it

**The idea.** Data nobody can use might as well not exist. People need it in different forms, so Grumble offers several.

| You want to | Go to |
|---|---|
| See what is happening | [Home page](https://grumble.mprathi.com) |
| Filter by year, product, state or company | [Dashboard](https://grumble.mprathi.com/dashboard) |
| Know what people complain about | [Complaints](https://grumble.mprathi.com/complaints) |
| Look up one company | [Companies](https://grumble.mprathi.com/companies) |
| Read conclusions, with their limits | [Findings](https://grumble.mprathi.com/findings) |
| Take the data away | [Downloads](https://grumble.mprathi.com/tables) |
| Ask your own question | [SQL page](https://grumble.mprathi.com/sql) |

Charts and filters for people to explore are called **business intelligence**, or BI. Letting people help
themselves is called **self-serve**.

**Why the site is fast and free to run.** It has no database behind its charts. The pipeline works out the
answers in advance and publishes them as small files, so showing a chart means loading one small file.

**How the SQL page works.** The database is DuckDB, built to run inside a web browser. It downloads to your
computer and your question runs there, so there is no server to pay for or to break.

**Recent days always look low.** The CFPB publishes a complaint only after the company answers or 15 days pass.
The charts shade those days as "still arriving", so nobody reads them as a fall. This is called **late-arriving data**.

**Everyone should be able to read it.** Every chart has a table version, and pages work with a keyboard alone. Automatic
checks look for common barriers on each change.

**Tools:** [React](https://react.dev/learn) and [TanStack Start](https://tanstack.com/start/latest) for the pages,
[Tailwind CSS](https://tailwindcss.com/docs) for the styling, [Recharts](https://recharts.org) for the charts,
[DuckDB-Wasm](https://duckdb.org/docs/stable/clients/wasm/overview) for SQL in the browser and
[Cloudflare Workers](https://developers.cloudflare.com/workers/) for hosting.

**In Grumble:** [company pages](company-pages.md), [complaint patterns](complaint-patterns.md),
[publish.py](../src/grumble/publish.py) and [web/](../web/). The decisions are [D6, D27, D28 and D30](decisions.md).

## 11. Finding things out from it

**The idea.** Counting is easy. The hard part is not fooling yourself.

**Compare fairly.** California has more complaints than Wyoming because more people live there. Dividing by
population, or by a bank's deposits, makes the comparison fair. This is called **normalising**.

**Say how sure you are.** If 7 of 9 people like a film, the true share could easily be 50% or 90%. A
*confidence interval* gives the range that fits the evidence, and an *effect size* says how big a difference
is. Grumble's report gives both for its comparisons.

**Don't confuse "together" with "because".** Ice cream sales and drownings rise together, because of summer. To
look past that, compare what changed before and after an event (an *event study*), then subtract the change in a similar
group that the event didn't touch (*difference in differences*). If both groups rose by 10%, the event probably wasn't
the reason.

**Two questions Grumble asked, and the answers:**

1. *Do complaints about a company rise before the CFPB acts against it?* **No sign of it.** Of the 386 legal
   actions, 76 had a matching company with enough complaints to study. In the year before, the typical one had 4% fewer
   complaints than similar companies' changes would suggest, where a warning sign would be a clear rise.
2. *Could a jump in complaints work as a warning?* **No.** The idea was tested on past years, which is called
   **backtesting**, and it failed at all three settings that were tried.

Both are published as they came out. An honest "no" is a result, and it stops someone from building on an idea that doesn't work.

**Tools:** [marimo](https://docs.marimo.io) for the report, which mixes text, code and charts in one document, and
[Altair](https://altair-viz.github.io) for its charts.

**In Grumble:** the [findings report](https://grumble.mprathi.com/findings) and its
[source](../notebooks/findings.py), [fair comparisons](fair-comparisons.md),
[complaints before enforcement](before-enforcement.md) and [early warning](early-warning.md). The decisions are
[D12, D20, D24, D25 and D26](decisions.md).

**Learn more outside:** [Causal Inference: The Mixtape](https://mixtape.scunning.com/09-difference_in_differences)
is a free book with a chapter on difference in differences.

## 12. Making predictions

**The idea.** *Machine learning* finds patterns in past examples and uses them to make guesses about new ones. The
program that has learned from the examples is called a **model**, and the learning is called its **training**. A
good guess isn't enough: it has to beat a simple rule, called a *baseline*, that costs nothing.

| Model | The question | The simple rule | Result |
|---|---|---|---|
| **Late answers** ([classification](late-response.md)) | Will the company answer late? Only about 1 in 200 do | Use the company's recent late rate | The model wins: 0.82 against 0.74 (see below) |
| **Volume** ([forecasting](forecast.md)) | How many complaints will come each day? | Same as the same weekday last week | A tie: both miss by 5.4% |
| **Company groups** ([segmentation](segments.md)) | Which companies get similar complaints? | None: there is no right answer to check | Five groups that stay the same when the companies are resampled |
| **Duplicate names** ([record linkage](company-links.md)) | Which names are one company? | Exact names only | 14 of 14 links right, and 14 of 18 duplicates found |

The late-answer score is not the share of guesses that were right. The model sorts complaints from most to least likely
to be late, and the score says how well the truly late ones gather at the top. A random order would score about 0.005,
and a perfect one 1. Its name is *average precision*.

**Ideas that matter more than the model**

- **Rare things fool you.** A model that always says "on time" would be 99.5% right and useless. The score has to measure how well it finds the rare late answers.
- **Don't peek.** A model must be tested on data it has never seen, from later than the data it learned from. Using something that wasn't known at the time is called **leakage**, and it makes a bad model look brilliant.
- **A prediction is a range.** The forecast gives a band that should hold about 80% of days. On the test period it held 86%.

**Machine learning in daily use** has its own name, **MLOps**, because a model is never finished:

- **Experiment tracking** records the data, settings and score of every training run.
- A **model registry** numbers each version, so you know which one is in use.
- A **model card** says in one page what the model is for and where it fails.
- **Calibration** checks that "20% likely" happens about 20% of the time.
- **Drift** checks notice when new data stops looking like the data the model learned from.

**Tools:** [scikit-learn](https://scikit-learn.org/stable/user_guide.html),
[LightGBM](https://lightgbm.readthedocs.io/en/stable/), [StatsForecast](https://nixtlaverse.nixtla.io/statsforecast/),
[Splink](https://moj-analytical-services.github.io/splink/) for names and
[MLflow](https://mlflow.org/docs/latest/) for tracking.

**In Grumble:** the links in the table, the [model card](model-card.md) and [drift.py](../src/grumble/drift.py).
The decisions are [D31 to D36](decisions.md).

**Learn more outside:** [Google's Machine Learning Crash Course](https://developers.google.com/machine-learning/crash-course)
and the free book [Forecasting: Principles and Practice](https://otexts.com/fpp3/).

## 13. Using AI

**The idea.** A *large language model* (LLM) is a program trained on a huge amount of text to predict what
words come next. It can read and write well, and it can also state something false with complete
confidence, which is called a *hallucination*. So Grumble treats it like a fast new assistant: useful,
tested, and never the last word.

**The AI runs on the project's own machine.** The models are *open*, which means anyone may download and run them.
No job uses a paid AI service, so nothing the models read leaves the machine. The one exception is the tests: an outside AI
assistant wrote most of the questions and right answers, and no person has checked them.

| Model | What it does here |
|---|---|
| Qwen4-35B-A3B | Reads, writes and answers |
| Gemma 4 26B | Checks what Qwen read out of legal orders |
| Qwen3-4B | The small model in the training test |
| [bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) | Compares meanings |

**What each job teaches**

| Job | The concept | How it works, simply | Score on its test |
|---|---|---|---|
| [Read legal orders](order-reading.md) | **Extraction** | Fill in a form from a long document, with a quote for each answer. A second model checks it | Penalty right in 30 of 30 |
| [Search the orders](order-search.md) | **Embeddings**, semantic search | Turn text into numbers so that similar meanings sit close together. "A charge I didn't expect" can find "unauthorized fee" | 83% of right orders in the top five |
| [Answer questions about them](order-answers.md) | **Retrieval-augmented generation** (RAG) | An open-book exam: find the passages first, answer only from them, and say which ones | 26 of 30 right. It also refused all 10 extra questions that had no answer |
| [Ask Grumble](ask.md) | **Natural language to SQL** | The AI fills in a form, never SQL. The definitions from section 7 do the rest | 5 of 9 on questions kept aside |
| [Explain a failed run](incidents.md) | **Agents with tools** | The AI may look at logs using tools that can only read, and must cite the lines | 4 of 4 causes right |
| [Sort legal actions by theme](themes.md) | **Text classification** | Compare each action with a written description of each kind of conduct | 39 of 60 first choices right |
| [Train a small model](order-finetune.md) | **Fine-tuning** (LoRA) | Teach a small model one job by showing it 100 worked examples | Usable records rose from 4 to 28 of 30 |
| [Write the weekly review](weekly-review.md) | **Grounded writing** | Code works out the facts, and the AI only writes sentences. Every number is checked | 7 of 8 passed their checks |

Some of those scores are poor, and they are published anyway. The [AI quality page](https://grumble.mprathi.com/quality)
shows every test and the mistakes.

**How to trust an AI's work**

1. **Evaluate it.** Write questions with known answers and count how many it gets right.
2. **Keep some questions aside.** If you improve the instructions using the same questions you test on, the score flatters you.
3. **Let code check what code can check**, such as whether each number appears in the source.
4. **Let a person decide.** Drafts that would lead to an action wait on the [approval desk](https://grumble.mprathi.com/desk).

**Tools:** [vLLM](https://docs.vllm.ai) runs the models that read and write, and
[FastEmbed](https://qdrant.github.io/fastembed/) runs the one that compares meanings.

**In Grumble:** the links in the table, plus the [approval desk](approval-desk.md),
[requirement drafts](prd-partner.md), [feedback](feedback.md), the [coding agent](coding-agent.md) and the
[tests](../evals/). The decisions are [D17 to D22, D37 to D41 and D48 to D62](decisions.md).

**Learn more outside:** the free [Hugging Face LLM course](https://huggingface.co/learn/llm-course), and the
original papers on [RAG](https://arxiv.org/abs/2005.11401), [LoRA](https://arxiv.org/abs/2106.09685) and
[model cards](https://arxiv.org/abs/1810.03993).

## 14. Working at a bigger scale

**The idea.** Grumble fits on one machine, and measuring showed that one is enough. Big companies have far more
data, so the project also proves that the same work runs on the tools they use.

- **Distributed computing** splits work between many computers, like giving each clerk one sack.
  [Apache Spark](https://spark.apache.org/docs/latest/) is the best-known tool. Grumble's history job also
  runs on Spark, and its result is identical.
- **Benchmarking** means timing the choices before picking one. On copies of the file from October and
  December 2026, DuckDB answered each of four test queries in 0.1 to 1.3 seconds.
- **Object storage** is how cloud companies keep files: a huge shelf where each item has a label. Amazon S3 is the famous
  one. Grumble's test copy uses [SeaweedFS](https://github.com/seaweedfs/seaweedfs), which works the same way, with
  [Lakekeeper](https://docs.lakekeeper.io) keeping the list of tables. A lake with warehouse-style tables is called a **lakehouse**.
- **Streaming** handles each letter as it lands, where a batch waits for the whole sack.
  [Apache Kafka](https://kafka.apache.org/intro) is the standard conveyor belt. Grumble uses
  [Redpanda](https://docs.redpanda.com), a program that follows Kafka's rules. It replayed 22.1 million changes as
  events, and the running totals matched the daily ones with no differences.

These run in tests or on request. The daily run stays simple, because it doesn't need them.

**In Grumble:** [engine benchmark](engine-benchmark.md), [lakehouse](lakehouse.md) and [streaming](streaming.md).
The decisions are [D2, D43, D44, D45 and D47](decisions.md).

## 15. How the code is built and released

**The idea.** Changing a running system is risky. Teams make it safe by working in small steps that are
checked automatically and can be undone.

1. **Git** records every change to the code, who made it and why. Work happens on a **branch**, a separate copy.
2. A **pull request** asks to add the branch to the main code, with an explanation.
3. **Continuous integration** (CI) then runs automatically. It checks the style, runs the tests, builds the whole
   pipeline on a small made-up sample, clicks through the website in a real browser and scans for leaked passwords.
4. Only if everything passes is the change **merged** and given a version number, a **release**.
5. The daily run uses released code only, so half-finished work never touches the real data.

The hosting is written down as a file too, so it can be rebuilt from nothing. That is called **infrastructure as code**.

**Tools:** [Git](https://git-scm.com/book/en/v2), [GitHub Actions](https://docs.github.com/en/actions),
[uv](https://docs.astral.sh/uv/) and [Bun](https://bun.sh/docs) to install things, [Ruff](https://docs.astral.sh/ruff/)
and [Biome](https://biomejs.dev/installation/quick-start/) for style, [pytest](https://docs.pytest.org/en/stable/) and
[Playwright](https://playwright.dev/docs/intro) for tests, and [gitleaks](https://github.com/gitleaks/gitleaks) for passwords.

**In Grumble:** the [checks](../.github/workflows/ci.yml), the [tests](../tests/), the
[releases](https://github.com/mprathirao-stack/grumble-data-platform/releases) and
[rebuilding the hosting](operations.md#recreate-the-hosting).

## 16. Managing it as a product

**The idea.** Good code that solves the wrong problem is waste. Somebody has to decide what is worth building,
for whom, and how to tell whether it worked.

| Document | The question it answers |
|---|---|
| [One-pager](one-pager.md) | What is the problem, who has it and what does success look like? |
| [Roadmap](roadmap.md) | What comes in what order, and what will not be done? |
| [Decision log](decisions.md) | Why was it done this way, and what else was considered? There are 64 entries |
| [Requirements](prds/) | What must a new feature do before it counts as finished? |
| [Milestone results](milestone-results.md) | Did each stage deliver what it promised? What slipped? |
| [Issues](https://github.com/mprathirao-stack/grumble-data-platform/issues) and [board](https://github.com/users/mprathirao-stack/projects/1) | What is being worked on? |

AI drafts some of this work: parts of the requirements, tasks and small code changes. A person decides on each one.
Of the 27 decided so far, 26 were changed or sent back.
The [approval desk](https://grumble.mprathi.com/desk) page explains how, with a real example.

**Learn more outside:** [Architectural decision records](https://adr.github.io) explains the format of the decision log.

## 17. Every data concept and where to see it

Use this as a checklist. The first link is the section of this page it belongs to, and the second is the evidence.
The [guide](guide.md#data-concepts-one-by-one) has the same concepts with the release that added each one.

| Concept | Explained in | See it for yourself |
|---|---|---|
| **Data engineering** | | |
| Batch ingestion, change detection | [5](#5-getting-the-data-in) | [bulk.py](../src/grumble/ingest/bulk.py) |
| Incremental loading, high-water mark | [5](#5-getting-the-data-in) | [api.py](../src/grumble/ingest/api.py) |
| Backfill | [5](#5-getting-the-data-in) | [archive.py](../src/grumble/ingest/archive.py) |
| Web scraping, unstructured data, nested data | [5](#5-getting-the-data-in) | [enforcement.py](../src/grumble/ingest/enforcement.py) |
| Data lake, medallion layers, Parquet | [6](#6-storing-it) | [bronze.py](../src/grumble/ingest/bronze.py) |
| Table format, time travel | [6](#6-storing-it) | [lake.py](../src/grumble/lake.py) |
| Storing only changes | [6](#6-storing-it) | [operations](operations.md#the-daily-run) |
| Orchestration, retries | [9](#9-running-it-every-day) | [grumble_daily.py](../orchestration/dags/grumble_daily.py) |
| Idempotency | [8](#8-checking-it) | [test_end_to_end.py](../tests/test_end_to_end.py) |
| Distributed computing | [14](#14-working-at-a-bigger-scale) | [spark_history.py](../src/grumble/spark_history.py) |
| Object storage, lakehouse | [14](#14-working-at-a-bigger-scale) | [lakehouse](lakehouse.md) |
| Streaming, change events | [14](#14-working-at-a-bigger-scale) | [stream.py](../src/grumble/stream.py) |
| **Analytics engineering** | | |
| Transformation as code | [7](#7-cleaning-and-shaping-it) | [transform/models/](../transform/models/) |
| Star schema, facts, dimensions, joins | [7](#7-cleaning-and-shaping-it) | [fct_complaints.sql](../transform/models/marts/fct_complaints.sql) |
| Type 2 history | [7](#7-cleaning-and-shaping-it) | [dim_complaint_history.sql](../transform/models/marts/dim_complaint_history.sql) |
| Mapping tables | [7](#7-cleaning-and-shaping-it) | [product_families.csv](../transform/seeds/product_families.csv) |
| Semantic layer | [7](#7-cleaning-and-shaping-it) | [_semantic.yml](../transform/models/semantic/_semantic.yml) |
| **Data quality and governance** | | |
| Data tests, publishing only after they pass | [8](#8-checking-it) | [_marts.yml](../transform/models/marts/_marts.yml) |
| Reconciliation, volume, freshness, plausibility | [8](#8-checking-it) | [transform/tests/](../transform/tests/) |
| Data contract | [8](#8-checking-it) | [contracts/](../contracts/) |
| Lineage, catalog, owners, specs | [8](#8-checking-it) | [lineage](lineage.md), [table specs](table-specs.md) |
| Entity resolution, reviewed corrections | [7](#7-cleaning-and-shaping-it) | [match.py](../src/grumble/match.py) |
| Privacy | [8](#8-checking-it) | [bronze.py](../src/grumble/ingest/bronze.py) |
| **Platform and operations** | | |
| Objectives, status page, postmortems | [9](#9-running-it-every-day) | [status](https://grumble.mprathi.com/status) |
| Development and production, atomic swap | [9](#9-running-it-every-day) | [devcopy.py](../src/grumble/devcopy.py), [ops.py](../src/grumble/ops.py) |
| Backup and restore | [6](#6-storing-it) | [restore.py](../src/grumble/restore.py) |
| CI, releases, infrastructure as code | [15](#15-how-the-code-is-built-and-released) | [ci.yml](../.github/workflows/ci.yml) |
| Cost and performance, benchmarking | [14](#14-working-at-a-bigger-scale) | [what a run costs](operations.md#what-a-run-costs) |
| **Analysis and BI** | | |
| Dashboards, self-serve, SQL in the browser | [10](#10-showing-it) | [dashboard](https://grumble.mprathi.com/dashboard) |
| Late-arriving data, accessible charts | [10](#10-showing-it) | [latest days](https://grumble.mprathi.com/#latest) |
| Normalising | [11](#11-finding-things-out-from-it) | [fair.py](../src/grumble/fair.py) |
| Confidence intervals, effect sizes | [11](#11-finding-things-out-from-it) | [stats.py](../src/grumble/stats.py) |
| Event study, backtesting | [11](#11-finding-things-out-from-it) | [before_enforcement.py](../src/grumble/before_enforcement.py) |
| **Data science and machine learning** | | |
| Classification, rare outcomes, baselines, leakage | [12](#12-making-predictions) | [late_response.py](../src/grumble/late_response.py) |
| Forecasting | [12](#12-making-predictions) | [forecast.py](../src/grumble/forecast.py) |
| Segmentation | [12](#12-making-predictions) | [segments.py](../src/grumble/segments.py) |
| Probabilistic record linkage | [12](#12-making-predictions) | [company_links.py](../src/grumble/company_links.py) |
| Experiment tracking, registry, model card | [12](#12-making-predictions) | [tracking.py](../src/grumble/tracking.py) |
| Daily scoring, calibration, drift | [12](#12-making-predictions) | [scoring.py](../src/grumble/scoring.py) |
| **AI engineering** | | |
| Extraction, evaluation, answer keys | [13](#13-using-ai) | [order reading](order-reading.md) |
| Embeddings, semantic search, RAG | [13](#13-using-ai) | [order search](order-search.md), [answers](order-answers.md) |
| Natural language to SQL | [13](#13-using-ai) | [ask.py](../src/grumble/ask.py) |
| Agents with tools | [13](#13-using-ai) | [incident.py](../src/grumble/incident.py) |
| Fine-tuning | [13](#13-using-ai) | [fine-tuning](order-finetune.md) |
| Self-hosted models, human in the loop | [13](#13-using-ai) | [approval desk](approval-desk.md) |
| **Product and program** | | |
| Requirements, roadmap, decisions, results | [16](#16-managing-it-as-a-product) | [decision log](decisions.md) |

### What Grumble doesn't show

No single project covers everything. These are left out, mostly because this data doesn't need them:

- **Paid cloud data platforms** such as Snowflake, BigQuery and Databricks. The
  [roadmap](roadmap.md#open-source-equivalents) lists the open-source tool used in place of each.
- **Kubernetes** and clusters of machines in daily use. Spark runs only in tests.
- **A live source of events.** The streaming part replays stored changes, because the CFPB publishes about once a day.
- **Access rules for many teams**, such as who may see which rows. All the published data is public.
- **Training a large model from nothing**, and images, sound or video.
- **Experiments on users**, such as A/B tests. The site doesn't have enough visitors to learn from one.

## 18. The main tools and their documentation

Sections 5 to 15 link a few smaller tools as they come up.

"Open source" means anyone may read and use the code. All of these are open source unless marked.

| Tool | In one line | Licence | Documentation |
|---|---|---|---|
| Python | The main programming language | PSF | [docs.python.org](https://docs.python.org/3/tutorial/) |
| uv | Installs Python and its add-ons | MIT / Apache 2.0 | [docs.astral.sh/uv](https://docs.astral.sh/uv/) |
| DuckDB | The database, which runs inside another program | MIT | [duckdb.org](https://duckdb.org/docs/stable/) |
| Polars | Fast work with tables in Python | MIT | [docs.pola.rs](https://docs.pola.rs) |
| dbt Core | Builds and tests tables from SQL files | Apache 2.0 | [docs.getdbt.com](https://docs.getdbt.com/docs/introduction) |
| dlt | Loads data from APIs | Apache 2.0 | [dlthub.com](https://dlthub.com/docs/intro) |
| Apache Parquet | A file format that stores by column | Apache 2.0 | [parquet.apache.org](https://parquet.apache.org/docs/) |
| Apache Iceberg, PyIceberg | Tables with a history, made of files | Apache 2.0 | [iceberg.apache.org](https://iceberg.apache.org/docs/latest/), [PyIceberg](https://py.iceberg.apache.org) |
| Apache Airflow | Starts the daily steps in order | Apache 2.0 | [airflow.apache.org](https://airflow.apache.org/docs/apache-airflow/stable/) |
| Pydantic | Checks that records have the right shape | MIT | [pydantic.dev](https://pydantic.dev/docs/validation/latest/get-started/) |
| marimo | Reports that mix text, code and charts | Apache 2.0 | [docs.marimo.io](https://docs.marimo.io) |
| scikit-learn, LightGBM | Machine learning | BSD, MIT | [scikit-learn](https://scikit-learn.org/stable/user_guide.html), [LightGBM](https://lightgbm.readthedocs.io/en/stable/) |
| StatsForecast | Forecasting | Apache 2.0 | [nixtlaverse](https://nixtlaverse.nixtla.io/statsforecast/) |
| Splink | Finds records that mean the same thing | MIT | [Splink](https://moj-analytical-services.github.io/splink/) |
| MLflow | Records every training run | Apache 2.0 | [mlflow.org](https://mlflow.org/docs/latest/) |
| vLLM | Runs large AI models | Apache 2.0 | [docs.vllm.ai](https://docs.vllm.ai) |
| OpenLineage, OpenMetadata | A map and a catalog of the tables | Apache 2.0 | [OpenLineage](https://openlineage.io/docs/), [OpenMetadata](https://docs.open-metadata.org) |
| Apache Spark, Sail | Work split across machines, and a faster engine for the same code | Apache 2.0 | [Spark](https://spark.apache.org/docs/latest/), [Sail](https://docs.lakesail.com/sail/latest/) |
| SeaweedFS, Lakekeeper | Cloud-style storage and its list of tables | Apache 2.0 | [SeaweedFS](https://github.com/seaweedfs/seaweedfs), [Lakekeeper](https://docs.lakekeeper.io) |
| Redpanda | Passes events along, using Kafka's rules | Not open source; its code can be read | [docs.redpanda.com](https://docs.redpanda.com) |
| TypeScript, React, TanStack Start | The website | Apache 2.0, MIT, MIT | [TypeScript](https://www.typescriptlang.org/docs/), [React](https://react.dev/learn), [TanStack](https://tanstack.com/start/latest) |
| Bun, Vite | Installs and builds the website | MIT | [Bun](https://bun.sh/docs), [Vite](https://vite.dev/guide/) |
| Playwright | Tests the website in a real browser | Apache 2.0 | [playwright.dev](https://playwright.dev/docs/intro) |
| GitHub | Keeps the code and runs the checks | A company's service | [docs.github.com](https://docs.github.com/en/get-started) |
| Cloudflare Workers | Puts the site online, on the free plan | A company's service | [developers.cloudflare.com](https://developers.cloudflare.com/workers/) |

## 19. Run it yourself

You need a Mac or Linux computer, or Windows with
[WSL](https://learn.microsoft.com/en-us/windows/wsl/install). Commands go in the **terminal**, the app where you type
instructions to the computer. If that is new, the first lecture of
[The Missing Semester](https://missing.csail.mit.edu) is a good start.

**1. Install three programs:** [Git](https://git-scm.com/downloads), [uv](https://docs.astral.sh/uv/getting-started/installation/)
and [Bun](https://bun.sh/docs/installation). uv installs the right version of Python for you. If the terminal then says a command is
not found, close it and open it again.

**2. Copy the project to your computer:**

```sh
git clone https://github.com/mprathirao-stack/grumble-data-platform.git
cd grumble-data-platform
uv sync
```

Type one line at a time and wait for each to finish. `cd` moves into a folder, and `uv sync` downloads the add-ons the
project needs.

**3. Run the whole pipeline on a small made-up sample.** No download is needed. It stores, cleans, tests and
publishes the sample, then runs the same day twice to see that nothing changes. It takes a few minutes.

```sh
uv run pytest tests/test_end_to_end.py
```

A line of dots and the word `passed` mean that every step worked.

**4. Start the website on your own computer, with sample data:**

```sh
cd web
bun install
bun e2e/place.ts
bunx vite dev
```

`bun install` downloads the website's add-ons, and `bun e2e/place.ts` puts the sample data where the website looks for it.
The last command keeps running. Open the address it prints in your browser. Press Ctrl+C in the terminal to stop it, then
type `cd ..` to go back to the project's main folder. If it says port 3000 is already in use, start it
with `PORT=3001 bunx vite dev`.

**5. Use the real data, if you like.** The [README](../README.md#run-it-in-60-seconds) lists the commands. The
download is about 377 MB.

**Small things to try**

- In [product_families.csv](../transform/seeds/product_families.csv), find the three names the CFPB has used for credit reporting.
- Change `2025` to another year in the query in [section 2](#2-ten-words-to-know-first).
- Break something on purpose. On your own computer, in the project's main folder, open
  `transform/seeds/product_families.csv` in a plain text editor (a spreadsheet may change the file). Delete the line that
  starts with `Mortgage,`, save it, and run `uv run pytest tests/test_end_to_end.py -x`. The build stops, because a complaint now has a product that isn't in the
  list. Look for the word `ERROR` and the name of the test under it. Then undo your change with `git checkout transform/`.

## 20. A plan for learning all this

Each stage has one thing to learn outside and one thing to look at here. Take them in order, at any speed.

| Stage | Learn | Then look at |
|---|---|---|
| 1. Ask questions | [SQLBolt](https://sqlbolt.com), lessons 1 to 12 | The [SQL page](https://grumble.mprathi.com/sql) and its examples |
| 2. Know the data | [About the data](about-the-data.md) | [From raw to finished](https://grumble.mprathi.com/journey) |
| 3. Read code | [The Python tutorial](https://docs.python.org/3/tutorial/), chapters 3 to 5 | [bulk.py](../src/grumble/ingest/bulk.py) |
| 4. Shape data | [What is dbt?](https://docs.getdbt.com/docs/introduction) and [Kimball's techniques](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/) | [transform/models/](../transform/models/) and the [warehouse docs](https://grumble.mprathi.com/data/dbt/) |
| 5. Trust data | [dbt data tests](https://docs.getdbt.com/docs/build/data-tests) | [_marts.yml](../transform/models/marts/_marts.yml) |
| 6. Run it daily | [Airflow's overview](https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/overview.html) | [Operations](operations.md) and a [postmortem](postmortems/) |
| 7. Draw conclusions | [The Mixtape on difference in differences](https://mixtape.scunning.com/09-difference_in_differences) | The [findings report](https://grumble.mprathi.com/findings) |
| 8. Predict | [Machine Learning Crash Course](https://developers.google.com/machine-learning/crash-course) | [Late responses](late-response.md) and its [model card](model-card.md) |
| 9. Use AI | [Hugging Face LLM course](https://huggingface.co/learn/llm-course) | [AI quality](https://grumble.mprathi.com/quality), then [order reading](order-reading.md) |
| 10. Decide | [Decision records](https://adr.github.io) | The [decision log](decisions.md) |

## 21. Every Grumble document

**Start here:** this page, the [README](../README.md), the [guide](guide.md) and the [one-pager](one-pager.md).

| Topic | Documents |
|---|---|
| The data | [About the data](about-the-data.md), [enforcement actions](enforcement.md), [table specs](table-specs.md), [column definitions](../transform/models/columns.md) |
| The pipeline | [Operations](operations.md), [semantic layer](semantic-layer.md), [lineage](lineage.md), [postmortems](postmortems/) |
| Bigger scale | [Engine benchmark](engine-benchmark.md), [lakehouse](lakehouse.md), [streaming](streaming.md) |
| The site | [Company pages](company-pages.md), [complaint patterns](complaint-patterns.md), [website code](../web/README.md) |
| Analysis | [Fair comparisons](fair-comparisons.md), [complaints before enforcement](before-enforcement.md), [early warning](early-warning.md) |
| Models | [Forecast](forecast.md), [late responses](late-response.md), [model card](model-card.md), [company links](company-links.md), [segments](segments.md) |
| AI on legal orders | [Reading](order-reading.md), [searching](order-search.md), [answering](order-answers.md), [fine-tuning](order-finetune.md), [themes](themes.md) |
| AI in daily work | [Ask Grumble](ask.md), [incident drafts](incidents.md), [weekly review](weekly-review.md), [morning brief](morning-brief.md) |
| AI and product work | [Approval desk](approval-desk.md), [requirement drafts](prd-partner.md), [feedback](feedback.md), [coding agent](coding-agent.md) |
| Product | [Roadmap](roadmap.md), [decisions](decisions.md), [milestone results](milestone-results.md), [requirements](prds/) |

## Glossary

| Term | Meaning |
|---|---|
| **Agent** | An AI model that can use tools, such as reading a log, to work something out |
| **Aggregate** | A summary of many rows, such as a monthly total |
| **Baseline** | The simple rule a model has to beat |
| **Batch** | Handling a lot of data at once, on a schedule |
| **CI** | Automatic checks on every change to the code |
| **Column, row, table** | See [section 2](#2-ten-words-to-know-first) |
| **DAG** | A plan of steps showing which waits for which |
| **Data contract** | An agreed description of the data one side sends and the other expects |
| **Data lake** | Storage for original files, kept as they arrived |
| **Data warehouse** | Cleaned tables arranged for answering questions |
| **Deploy** | Put a new version online |
| **Dimension** | A table that describes something, such as companies |
| **Drift** | New data no longer looking like the data a model learned from |
| **Embedding** | A list of numbers that stands for the meaning of a text |
| **Evaluation** | Testing an AI on questions with known answers |
| **Fact table** | A table of events, such as complaints |
| **Grain** | What one row of a table stands for |
| **Hallucination** | Something an AI states that its sources don't support |
| **Human in the loop** | A person decides before an AI's work is used |
| **Idempotent** | Safe to run again, with the same result |
| **Ingestion** | Bringing data in from somewhere else |
| **Join** | Combining two tables that share a column |
| **Key** | A code that identifies one row |
| **Leakage** | Giving a model information it wouldn't have had at the time |
| **Lineage** | Where a table or column came from |
| **LLM** | Large language model, a program that reads and writes text |
| **Orchestration** | Running steps in order, on a schedule |
| **Parquet** | A file format that stores data by column |
| **Pipeline** | Steps that data passes through, one after another |
| **RAG** | Retrieval-augmented generation: an AI answers only from passages it was given |
| **Reconciliation** | Checking that two sources agree |
| **Schema** | The shape of data: its columns and their types |
| **Semantic layer** | One shared definition for each number |
| **Streaming** | Handling each event as it happens |
| **Transformation** | Turning raw data into something useful |
