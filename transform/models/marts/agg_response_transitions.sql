-- Gold: how the company's response moved between consecutive copies, e.g. "In progress" ->
-- "Closed with explanation". Only complaints in both copies whose response changed: a "changed"
-- row is always in the copy before too, and its previous row holds the response it had there.
with events as (
    select
        complaint_id,
        snapshot_date,
        change,
        company_response,
        lag(company_response) over (partition by complaint_id order by snapshot_date)
                                       as previous_response
    from {{ ref('stg_complaint_changes') }}
)

select
    copies.previous_snapshot       as from_snapshot,
    events.snapshot_date           as to_snapshot,
    events.previous_response       as from_response,
    events.company_response        as to_response,
    count(*)                       as complaints
from events
join {{ ref('stg_copies') }} copies using (snapshot_date)
where events.change = 'changed'
  and events.previous_response <> events.company_response
group by all
