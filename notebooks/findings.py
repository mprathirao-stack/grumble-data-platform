import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium", app_title="Grumble findings")


@app.cell
def _():
    import altair as alt
    import duckdb
    import marimo as mo

    from grumble import paths, stats

    return alt, duckdb, mo, paths, stats


@app.function
def num(n: float | int | None) -> str:
    """12,345 (or a dash when there is nothing to count)."""
    return "\u2013" if n is None else f"{round(n):,}"


@app.function
def pct(part: float | int | None, whole: float | int | None, digits: int = 1) -> str:
    """part / whole as a percentage, or a dash when the whole is zero."""
    if not whole or part is None:
        return "\u2013"
    return f"{100 * part / whole:.{digits}f}%"


@app.function
def points(x: float) -> str:
    """A difference of two shares in percentage points: +3.2 points."""
    return f"{100 * x:+.1f} points"


@app.function
def span(low: float, high: float, unit: str = "%") -> str:
    """A 95% interval for a share, as "10.80% to 10.87%": the fewest decimals (1 to 3) at which the
    two ends differ. With unit="points", a signed change in percentage points."""
    for digits in (1, 2, 3):
        a, b = f"{100 * low:.{digits}f}", f"{100 * high:.{digits}f}"
        if a != b:
            break
    if unit == "points":
        return f"{float(a):+.{digits}f} to {float(b):+.{digits}f} points"
    return f"{a}% to {b}%"


@app.function
def times(x: float) -> str:
    """A ratio: 1.98, or 0.004 when it is small."""
    return f"{x:.2f}" if x >= 0.1 else f"{x:.3f}"


@app.function
def method(text: str) -> str:
    """The line under a finding that names how its interval was computed."""
    return f"<small>Method: {text}</small>"


@app.function
def from_iso(iso: str):
    """A date from its ISO text."""
    from datetime import date

    return date.fromisoformat(iso)


@app.function
def day(d) -> str:
    """Dec 9, 2026."""
    return "\u2013" if d is None else f"{d:%b} {d.day}, {d.year}"


@app.function
def prose(text: str) -> str:
    """Join each paragraph's lines into one, so a computed number that happens to start a line
    ("2024. Any ...") is never read as a numbered list. Bullets, tables and headings are kept."""
    blocks = []
    for block in text.strip().split("\n\n"):
        lines = [line.strip() for line in block.strip().splitlines()]
        if any(line.startswith(("- ", "|", "#")) for line in lines):
            blocks.append("\n".join(lines))
        else:
            blocks.append(" ".join(lines))
    return "\n\n".join(blocks)


@app.function
def table(head: list[str], align: list[str], rows: list[list[str]]) -> str:
    """A Markdown table; align is "l" or "r" per column."""
    rule = ["---:" if a == "r" else ":---" for a in align]
    return "\n".join("| " + " | ".join(r) + " |" for r in [head, rule, *rows])


@app.cell
def _(alt):
    # The site's own colours: teal for everyone but the credit bureaus, violet for the bureaus.
    TEAL, VIOLET, BLUE, INK, MUTED = "#00978a", "#7855df", "#008bc7", "#1f1916", "#6a615b"

    def quiet(chart: alt.Chart) -> alt.Chart:
        """Recessive axes and grid, no border: the data carries the chart."""
        return (
            chart.configure_view(stroke=None)
            .configure_axis(
                labelColor=MUTED, titleColor=MUTED, gridColor="#e7e1d8", domain=False, ticks=False
            )
            .configure_legend(labelColor=INK, titleColor=MUTED, orient="top")
            .configure_title(color=INK, anchor="start")
        )

    return BLUE, TEAL, VIOLET, quiet


@app.cell
def _(duckdb, paths):
    con = duckdb.connect(str(paths.WAREHOUSE), read_only=True)
    snapshots = [
        r[0]
        for r in con.sql(
            "select distinct snapshot_date from silver.stg_complaint_versions order by 1"
        ).fetchall()
    ]
    first, latest = snapshots[0], snapshots[-1]
    total = con.sql("select count(*) from silver.stg_complaints").fetchall()[0][0]
    return con, first, latest, snapshots, total


@app.cell
def _(first, latest, mo, snapshots, total):
    mo.md(
        prose(f"""
        # What the complaints show

        **Grumble findings, from the CFPB file of {day(latest)}.** {num(total)} complaints in the
        newest file, and {len(snapshots)} stored copies of it from {day(first)} to {day(latest)}.

        Every number below is computed from Grumble's warehouse when this report is built; none is
        typed in by hand. The source is the
        [CFPB Consumer Complaint Database](https://www.consumerfinance.gov/data-research/consumer-complaints/)
        (public domain). Complaints are not a statistical sample, and a complaint is not proof that
        a company did anything wrong: these findings describe the database, not the companies in it.

        Each comparison gives its size with a 95% interval, and a line under it names the method.
        The intervals treat each complaint as an independent draw from the process that produced
        it, so they show how much a number could move by chance alone. They cannot correct for who
        chooses to complain.
        """)
    )


@app.cell
def _(con):
    yearly = con.sql("""
        select year(month_start) as year,
               case when is_credit_bureau then 'Credit bureaus' else 'Everyone else' end as who,
               sum(complaints)::bigint as complaints
        from gold.agg_monthly_by_family
        group by all order by year, who
    """).pl()
    by_year = con.sql("""
        select year(month_start) as year, sum(complaints)::bigint as complaints,
               coalesce(sum(complaints) filter (where is_credit_bureau), 0)::bigint as bureaus
        from gold.agg_monthly_by_family group by 1 order by 1
    """).fetchall()
    return by_year, yearly


@app.cell
def _(by_year, latest, mo, stats):
    _rows = {y: (n, b) for y, n, b in by_year}
    _y = latest.year
    _now, _prev, _old = _rows.get(_y), _rows.get(_y - 1), _rows.get(_y - 2)
    if not (_now and _prev and _old):
        _body = "Not enough years in this warehouse to compare."
    else:
        _growth = _now[0] - _old[0]
        _bureau_growth = _now[1] - _old[1]
        _shift = stats.difference(_now[1], _now[0], _old[1], _old[0])
        _body = f"""
        **{num(_old[0])} complaints were received in {_y - 2}, {num(_prev[0])} in {_y - 1} and
        {num(_now[0])} in {_y}** (a partial year, to {day(latest)}).

        The three credit bureaus, Equifax, Experian and TransUnion, account for
        {pct(_bureau_growth, _growth)} of that growth, and for {pct(_now[1], _now[0])} of {_y}'s
        complaints against {pct(_old[1], _old[0])} in {_y - 2}, a change of
        {points(_shift.estimate)} (95% interval {span(_shift.low, _shift.high, "points")}). Any
        company comparison has to take them out first, or every other company looks flat; the site
        charts them separately.

        {method("difference of two proportions, with Newcombe's hybrid score interval.")}
        """
    mo.md(prose(f"## 1. Complaint growth, by company\n\n{_body}"))


@app.cell
def _(TEAL, VIOLET, alt, latest, quiet, yearly):
    _chart = (
        alt.Chart(
            yearly,
            title=f"Complaints received per year ({latest.year} is partial, to {day(latest)})",
        )
        .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, stroke="white", strokeWidth=2)
        .encode(
            x=alt.X("year:O", title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("complaints:Q", title="Complaints", axis=alt.Axis(format="~s")),
            color=alt.Color(
                "who:N",
                title=None,
                scale=alt.Scale(domain=["Everyone else", "Credit bureaus"], range=[TEAL, VIOLET]),
            ),
            order=alt.Order("who:N", sort="descending"),
            tooltip=[
                alt.Tooltip("year:O", title="Year"),
                alt.Tooltip("who:N", title="Who"),
                alt.Tooltip("complaints:Q", title="Complaints", format=","),
            ],
        )
        .properties(width="container", height=280)
    )
    quiet(_chart)


@app.cell
def _(con, snapshots):
    # Complaints "In progress" in the first stored copy, and where each one is in the next copy.
    fate = (
        con.sql(
            """
            with v as (
                select complaint_id, snapshot_date, company_response
                from silver.stg_complaint_versions
            ),
            start as (
                select complaint_id from v
                where snapshot_date = $first and company_response = 'In progress'
            )
            select
                count(*) as in_progress,
                count(*) filter (where n.complaint_id is null) as removed,
                count(*) filter (where n.company_response = 'In progress') as still_open,
                -- "is distinct from" counts a blank response too, so the three parts add up
                count(*) filter (
                    where n.complaint_id is not null
                      and n.company_response is distinct from 'In progress'
                ) as closed
            from start s
            left join (select * from v where snapshot_date = $next) n using (complaint_id)
            """,
            params={"first": snapshots[0], "next": snapshots[1]},
        ).fetchall()[0]
        if len(snapshots) > 1
        else None
    )
    return (fate,)


@app.cell
def _(fate, mo, snapshots, stats):
    if fate is None:
        _body = "Only one copy of the file is stored, so nothing can be compared yet."
    else:
        _start, _removed, _open, _closed = fate
        assert _removed + _open + _closed == _start, "the parts must add up to the whole"
        _gone_low, _gone_high = stats.wilson(_removed, _start)
        _body = f"""
        The CFPB publishes a complaint while the company is still answering it, marked
        "In progress", and later replaces the record. The CFPB does not keep the old version;
        Grumble keeps it by storing copies of the file. **Of the {num(_start)} complaints
        "In progress" on {day(snapshots[0])}, the copy of {day(snapshots[1])} shows:**

        - **{num(_closed)} closed** ({pct(_closed, _start)}): the company responded;
        - **{num(_removed)} gone** ({pct(_removed, _start)}; 95% interval
          {span(_gone_low, _gone_high)}): no longer in the database at all;
        - **{num(_open)} still "In progress"** ({pct(_open, _start, 2)}).

        Anyone counting complaints from a single download is counting some that will later
        be removed: here {pct(_removed, _start)} of the open ones never reached a final answer
        in public.

        {method("Wilson score interval for a proportion.")}
        """
    mo.md(prose(f'## 2. What happens to complaints marked "In progress"\n\n{_body}'))


@app.cell
def _(con):
    removals = con.sql("""
        with v as (
            select complaint_id, snapshot_date, company_response
            from silver.stg_complaint_versions
        ),
        pairs as (
            select snapshot_date, lead(snapshot_date) over (order by snapshot_date) as next_date
            from (select distinct snapshot_date from v)
        ),
        removed as (
            select v.*, p.next_date
            from v join pairs p using (snapshot_date)
            where p.next_date is not null
              and not exists (
                  select 1 from v later
                  where later.complaint_id = v.complaint_id and later.snapshot_date = p.next_date
              )
        )
        select snapshot_date as from_date, next_date as to_date, count(*) as removed,
               count(*) filter (where company_response = 'In progress') as were_in_progress
        from removed group by all order by 1
    """).fetchall()
    removed_by_company = con.sql("""
        with v as (
            select complaint_id, snapshot_date, company, company_response
            from silver.stg_complaint_versions
        ),
        bounds as (select min(snapshot_date) as first, max(snapshot_date) as last from v),
        before as (select v.* from v, bounds where snapshot_date = first),
        after as (select complaint_id from v, bounds where snapshot_date = last),
        removed as (
            select company, count(*) as removed
            from (select * from before anti join after using (complaint_id))
            group by 1
        ),
        -- complaints open at the start, and whether each was gone by the end
        open_fate as (
            select b.company, count(*) as open,
                   count(*) filter (where a.complaint_id is null) as open_removed
            from before b left join after a using (complaint_id)
            where b.company_response = 'In progress'
            group by 1
        ),
        by_company as (
            select coalesce(r.company, o.company) as company,
                   coalesce(r.removed, 0) as removed,
                   coalesce(o.open, 0) as open,
                   coalesce(o.open_removed, 0) as open_removed
            from removed r full join open_fate o using (company)
        ),
        ranked as (
            select *,
                   sum(open) over ()::bigint as all_open,
                   sum(open_removed) over ()::bigint as all_open_removed,
                   row_number() over (order by removed desc, company) as rank_removed,
                   row_number() over (order by open desc, company) as rank_open
            from by_company
        )
        -- the five with the most removed, and the three with the most open complaints
        select company, removed, open, open_removed, all_open, all_open_removed
        from ranked where rank_removed <= 5 or rank_open <= 3
        order by removed desc
    """).pl()
    return removals, removed_by_company


@app.cell
def _(first, latest, mo, removals, removed_by_company, stats):
    _how = method(
        "Wilson score interval for the share; for each company, the ratio of two "
        "proportions (its open complaints removed against all other companies'), with the "
        "Katz log interval."
    )
    _removed = sum(r[2] for r in removals)
    _open = sum(r[3] for r in removals)
    _rows = [[f"{day(a)} → {day(b)}", num(n), num(p), pct(p, n)] for a, b, n, p in removals]

    def _against_others(r: dict) -> str:
        """How much likelier this company's open complaints were to be removed than all others'."""
        _rest, _rest_removed = r["all_open"] - r["open"], r["all_open_removed"] - r["open_removed"]
        if not r["open"] or not _rest:
            return "\u2013"
        _e = stats.ratio(r["open_removed"], r["open"], _rest_removed, _rest)
        if _e is None:
            return "\u2013"
        return f"{times(_e.estimate)} times ({times(_e.low)} to {times(_e.high)})"

    _companies = [
        [
            r["company"],
            num(r["removed"]),
            num(r["open"]),
            pct(r["open_removed"], r["open"]),
            _against_others(r),
        ]
        for r in removed_by_company.rows(named=True)
    ]
    _low, _high = stats.wilson(_open, _removed) if _removed else (0.0, 0.0)
    mo.vstack(
        [
            mo.md(
                prose(f"""
                ## 3. Which complaints disappear

                **Of {num(_removed)} complaints removed between consecutive copies,
                {num(_open)} ({pct(_open, _removed)}; 95% interval {span(_low, _high)}) were
                still "In progress" just before they went.**
                """)
            ),
            mo.md(
                table(
                    ["Between copies", "Removed", 'Were "In progress"', "Share"],
                    ["l", "r", "r", "r"],
                    _rows,
                )
            ),
            mo.md(
                prose(f"""
                Between {day(first)} and {day(latest)}: the five companies with the most complaints
                removed, and the three with the most complaints open at the start. For each, the
                share of its complaints open at the start that were gone by the end, and that rate
                against all other companies' (1.00 times means the same rate).
                """)
            ),
            mo.md(
                table(
                    [
                        "Company",
                        "Removed",
                        "Open at the start",
                        "Of those, removed",
                        "Against other companies (95% interval)",
                    ],
                    ["l", "r", "r", "r", "r"],
                    _companies,
                )
            ),
            mo.md(
                prose(f"""
                Removals are not spread evenly: an open complaint at some companies was far
                likelier to be removed than one at others. **Why** they were removed is not in
                the data. The CFPB can withdraw complaints (duplicates, complaints filed for
                someone else, ones that do not meet its criteria), and the public file does not
                say which applied.

                {_how}
                """)
            ),
        ]
    )


@app.cell
def _(con):
    student = con.sql("""
        select year(c.date_received) as year, count(*) as complaints,
               count(*) filter (where not c.is_timely) as untimely
        from silver.stg_complaints c
        join reference.product_families f using (product)
        where f.product_family = 'Student loans' and year(c.date_received) >= 2018
        group by 1 order by 1
    """).pl()
    servicers = con.sql("""
        select c.company, count(*) as complaints,
               count(*) filter (where not c.is_timely) as untimely
        from silver.stg_complaints c
        join reference.product_families f using (product)
        where f.product_family = 'Student loans'
          and year(c.date_received)
              >= year((select max(date_received) from silver.stg_complaints)) - 2
        group by 1 having count(*) >= 1000 order by untimely desc limit 5
    """).pl()
    return servicers, student


@app.cell
def _(latest, mo, servicers, stats, student):
    _how = method(
        "difference of two proportions with Newcombe's hybrid score interval; "
        "Wilson score interval for each servicer's share."
    )
    _r = {row["year"]: row for row in student.rows(named=True)}
    _y = latest.year
    _then = _r.get(_y - 4)
    _recent = [_r[y] for y in (_y - 1, _y) if y in _r]
    _parts = [
        mo.md(
            prose("""
            ## 4. Late responses for student loans

            A company has 15 days to respond to a complaint, and across all products almost every
            response is on time, except for student loans.
            """)
        )
    ]
    if _then and _recent:
        _rates = " and ".join(
            f"{pct(r['untimely'], r['complaints'])} in {r['year']}" for r in _recent
        )
        # the last full year against the earlier one
        _full = _r.get(_y - 1)
        _compare = ""
        if _full:
            _change = stats.difference(
                _full["untimely"], _full["complaints"], _then["untimely"], _then["complaints"]
            )
            _compare = (
                f"From {_then['year']} to {_full['year']}, the last full year, that is a change "
                f"of {points(_change.estimate)} (95% interval "
                f"{span(_change.low, _change.high, 'points')})."
            )
        _parts.append(
            mo.md(
                prose(f"""
                **The share of student-loan complaints answered late was
                {pct(_then["untimely"], _then["complaints"])} in {_then["year"]}; it was {_rates}**
                ({_y} to {day(latest)}). {_compare}

                Servicers with at least 1,000 student-loan complaints since {_y - 2}, most late
                responses first:
                """)
            )
        )
        _parts.append(
            mo.md(
                table(
                    ["Servicer", "Complaints", "Answered late", "Share", "95% interval"],
                    ["l", "r", "r", "r", "r"],
                    [
                        [
                            s["company"],
                            num(s["complaints"]),
                            num(s["untimely"]),
                            pct(s["untimely"], s["complaints"]),
                            span(*stats.wilson(s["untimely"], s["complaints"])),
                        ]
                        for s in servicers.rows(named=True)
                    ],
                )
            )
        )
        _parts.append(
            mo.md(
                prose(f"""
                The CFPB counts a complaint still "In progress" as on time, so open complaints
                cannot inflate these rates; if anything they are a floor.

                {_how}
                """)
            )
        )
    else:
        _parts.append(mo.md("Not enough student-loan complaints in this warehouse to compare."))
    mo.vstack(_parts)


@app.cell
def _(BLUE, alt, quiet, student):
    _rate = student.with_columns((student["untimely"] / student["complaints"]).alias("late_share"))
    _chart = (
        alt.Chart(_rate, title="Student-loan complaints answered late, by year received")
        .mark_bar(color=BLUE, cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
        .encode(
            x=alt.X("year:O", title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("late_share:Q", title="Answered late", axis=alt.Axis(format="%")),
            tooltip=[
                alt.Tooltip("year:O", title="Year"),
                alt.Tooltip("late_share:Q", title="Answered late", format=".1%"),
                alt.Tooltip("untimely:Q", title="Late", format=","),
                alt.Tooltip("complaints:Q", title="Complaints", format=","),
            ],
        )
        .properties(width="container", height=240)
    )
    quiet(_chart)


@app.cell
def _(con):
    renames = con.sql("""
        with bounds as (
            select min(snapshot_date) as first, max(snapshot_date) as last
            from silver.stg_complaint_versions
        ),
        a as (select complaint_id, company from silver.stg_complaint_versions, bounds
              where snapshot_date = first),
        b as (select complaint_id, company from silver.stg_complaint_versions, bounds
              where snapshot_date = last)
        select a.company as before, b.company as after, count(*) as complaints
        from a join b using (complaint_id)
        where a.company <> b.company
        group by all order by complaints desc
    """).pl()
    return (renames,)


@app.cell
def _(first, latest, mo, renames):
    _moved = int(renames["complaints"].sum()) if renames.height else 0
    _from = renames["before"].n_unique() if renames.height else 0
    _to = renames["after"].n_unique() if renames.height else 0
    mo.vstack(
        [
            mo.md(
                prose(f"""
                ## 5. Company names change after publication

                **Between {day(first)} and {day(latest)}, {num(_moved)} complaints moved to a
                different company name: {num(_from)} names became {num(_to)}.** Some are mergers,
                most are clean-ups of how a name is written. The largest:
                """)
            ),
            mo.md(
                table(
                    ["Before", "After", "Complaints"],
                    ["l", "l", "r"],
                    [
                        [r["before"], r["after"], num(r["complaints"])]
                        for r in renames.head(5).rows(named=True)
                    ],
                )
            )
            if renames.height
            else mo.md("_No names changed._"),
            mo.md(
                prose("""
                A company's history therefore cannot be followed by its name alone; Grumble's
                planned company pages will resolve names to one company first.
                """)
            ),
        ]
    )


@app.cell
def _(con):
    _has_api = con.sql(
        "select count(*) from information_schema.tables where table_name = 'agg_api_reconciliation'"
    ).fetchall()[0][0]
    checks = (
        con.sql("""
            select count(*) as days, min(date_received) as first_day,
                   max(date_received) as last_day,
                   sum(in_both)::bigint as in_both,
                   sum(api_only + bulk_only)::bigint as one_side,
                   sum(date_mismatch)::bigint as date_mismatch,
                   sum(response_differs)::bigint as response_differs
            from gold.agg_api_reconciliation
        """).fetchall()[0]
        if _has_api
        else None
    )
    _top = (
        con.sql(
            "select weekday, hour_eastern, per_day from gold.agg_arrivals_by_hour "
            "order by per_day desc limit 1"
        ).fetchall()
        if _has_api
        else []
    )
    busiest = _top[0] if _top else None
    return busiest, checks


@app.cell
def _(busiest, checks, mo):
    _how = method(
        "a full count of every complaint in both sources, not an estimate, so no "
        "interval: any disagreement is real."
    )
    _days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    if not checks or not checks[0]:
        _body = "No API pull is in this warehouse, so there is nothing to cross-check yet."
    else:
        _n, _a, _b, _both, _one, _dates, _resp = checks
        _body = f"""
        Grumble reads the same database two ways: the bulk file, and a daily pull from the CFPB's
        search API. **For complaints received {day(_a)} to {day(_b)} ({_n} days), {num(_both)} are
        in both; {num(_one)} are in only one, {num(_dates)} disagree on the date and {num(_resp)}
        on the company's response.**
        """
        if _one == _dates == _resp == 0:
            _body += """
        For those days, the API and the bulk file agree on every complaint.
        """
        if busiest:
            _h = busiest[1]
            _body += f"""
        The API also has the time of day: the busiest hour is {_days[busiest[0] - 1]} from
        {_h % 12 or 12} {"a.m." if _h < 12 else "p.m."} Eastern, with about {num(busiest[2])}
        complaints an hour on average.
        """
    if checks and checks[0]:
        _body += f"""

        {_how}
        """
    mo.md(prose(f"## 6. The API pull checked against the bulk file\n\n{_body}"))


@app.cell
def _(con):
    from grumble import before_enforcement

    enforcement = before_enforcement.run(con)
    return (enforcement,)


@app.cell
def _(enforcement, mo):
    _how = method(
        "difference in differences on the log of monthly complaints; 95% intervals by "
        "resampling actions with replacement (2,000 resamples)."
    )

    def signed(x: float) -> str:
        return f"{100 * x:+.1f}%"

    _e = enforcement
    if not _e["before"]:
        _body = "No enforcement action has enough complaint history in this warehouse to study."
    else:
        _b, _a = _e["before"], _e["after"]
        _left = _e["left_out"]
        _falls = [x for x in _e["by_event"] if x["before"] <= -0.5]
        # the same rule as the site: say "no sign of a rise" only when the median is near zero
        _verdict = "No sign of a rise. " if abs(_b["median"]) < 0.1 else ""
        _body = f"""
        For each enforcement action matched to complaint companies, the company's complaints in
        the year before the filing are compared with its own baseline year (24 to 13 months
        before), against the same change for peer companies: never named in an action, of about
        the same size, over the same months (a difference in differences).

        **{_verdict}In the year before an action, the typical company's complaints moved
        with its peers' (median {signed(_b["median"])}); {_b["rose"]} of {_e["events"]} rose.** The
        average is {signed(_b["mean"])} (95% interval {signed(_b["low"])} to
        {signed(_b["high"])}, resampling actions), pulled down by {len(_falls)} companies whose
        complaints fell by more than half; the data does not say why. In the year after, the
        median is {signed(_a["median"])} and the average {signed(_a["mean"])}
        ({signed(_a["low"])} to {signed(_a["high"])}).

        The study covers {_e["actions"]} of {_e["matched_actions"]} matched actions. Left out:
        {_left["small"]} with fewer than 50 complaints in the baseline year, {_left["few_peers"]}
        with fewer than 5 peers of their size, {_left["window"]} whose months fall outside the
        data. A rise before an action, had there been one, would still be a correlation, not proof
        that complaints led to it.

        {_how}
        """
    mo.md(prose(f"## 7. Complaints before enforcement actions\n\n{_body}"))


@app.cell
def _(alt, enforcement, mo, quiet):
    import polars as pl

    def curve_chart(curve: pl.DataFrame) -> alt.LayerChart:
        x = alt.X("month:Q", title="Months from the filing", scale=alt.Scale(domain=[-24, 12]))
        y = alt.Y("low:Q", axis=alt.Axis(format="+%"), title="Against peers")
        band = alt.Chart(curve).mark_area(opacity=0.2).encode(x, y, y2="high")
        line = alt.Chart(curve).mark_line().encode(x, alt.Y("change:Q"))
        return (band + line).properties(
            width="container",
            height=240,
            title="Complaints around the filing, against peers (band: 95% interval)",
        )

    (quiet(curve_chart(pl.DataFrame(enforcement["curve"]))) if enforcement["curve"] else mo.md(""))


@app.cell
def _(con):
    from grumble import before_enforcement as _be
    from grumble import early_warning

    _, _actions, _ = _be.load(con)
    warning = early_warning.run(con, _actions)
    return (warning,)


@app.cell
def _(mo, warning):
    _how = method(
        "hit rate and precision with Wilson score intervals; precision against the base rate as "
        "a ratio of two proportions, with the Katz log interval."
    )
    _b = warning["backtest"]
    if _b is None:
        _parts = [mo.md("## 8. An early-warning signal\n\nNot enough history to backtest.")]
    else:
        _lift = _b["lift"]
        _rows = [
            [
                f"{x['ratio']:g} times",
                f"{x['hits']} of {x['actions']}",
                num(x["alerts"]),
                pct(x["alerts_followed"], x["alerts"]),
                f"{x['lift']['value']:.2f} ({x['lift']['low']:.2f} to {x['lift']['high']:.2f})"
                if x["lift"]
                else "\u2013",
            ]
            for x in warning["sensitivity"]
            if x
        ]
        _missed = "; ".join(m["company"] for m in _b["missed"][:5]).rstrip(".")
        _from, _to = day(from_iso(_b["from"])), day(from_iso(_b["to"]))
        _parts = [
            mo.md(
                prose(f"""
                ## 8. An early-warning signal

                Could rising complaints flag a company before the CFPB acts? The signal: a company's
                share of complaints (leaving out the credit bureaus) over the last 3 months is at
                least twice its share in the 12 months before, with at least 50 complaints in the 3
                months. It was run month by month from {_from} and judged on alerts up to {_to}, so
                that 24 months of outcome are known for each.

                **It does not work. It fired in the 24 months before {_b["hits"]} of
                {_b["actions"]} enforcement actions ({pct(_b["hits"], _b["actions"])}; 95%
                interval {span(_b["hit_rate"]["low"], _b["hit_rate"]["high"])}), and only
                {pct(_b["alerts_followed"], _b["alerts"])} of its {num(_b["alerts"])} alerts were
                followed by an action within 24 months, against
                {pct(_b["base_rate"], 1)} for any company-month big enough to judge: an alert made
                an action {_lift["value"]:.2f} times as likely as average
                ({_lift["low"]:.2f} to {_lift["high"]:.2f}), less likely, not more.** Missed, for
                example: {_missed}.

                The result does not depend on the threshold; none of three beats the base rate:
                """)
            ),
            mo.md(
                table(
                    [
                        "Share rise",
                        "Actions caught",
                        "Alerts",
                        "Followed by an action",
                        "Against the base rate",
                    ],
                    ["l", "r", "r", "r", "r"],
                    _rows,
                )
            ),
            mo.md(
                prose(f"""
                This agrees with section 7, which found no rise in complaints in the year before a
                typical action. Why a company's complaints jump is not in the data. A rise is still
                worth a look for its own sake; it is not a forecast of enforcement.

                {_how}
                """)
            ),
        ]
    mo.vstack(_parts)


@app.cell
def _(mo):
    mo.md(
        prose("""
        ## Limits

        - **Complaints are not a sample.** People choose to complain; volumes reflect awareness,
          campaigns and credit-repair services as much as company conduct. No finding here ranks
          companies.
        - **Changes show only between stored copies.** A complaint that changed twice between copies
          shows once. Copies are now taken weekly; the older ones come from the Internet Archive and
          are months apart.
        - **The latest year is partial**, and the most recent two weeks of any copy are still
          filling in.
        - **Removals are unexplained** in the public data.
        - **The early-warning backtest starts in 2013,** when the CFPB was still adding products;
          a new product can make a company's share jump with no change in its conduct.
        - **Enforcement matches are by name.** An action counts only the complaint names matched
          to it; complaints filed under a name the match misses are not counted.

        ## How this was made

        A [marimo](https://marimo.io) notebook (`notebooks/findings.py`) that queries Grumble's
        DuckDB warehouse: silver and gold tables built by dbt from an Apache Iceberg lake, published
        only after every data test passes. It is rebuilt with the site, and runs in CI on a small
        synthetic sample, so a warehouse change that breaks the report fails the build. Code:
        [github.com/mprathirao-stack/grumble-data-platform](https://github.com/mprathirao-stack/grumble-data-platform).
        """)
    )


if __name__ == "__main__":
    app.run()
