-- Silver: one row per enforcement action and product it names (an action can name several).
with actions as (
    select slug, products
    from {{ optional_source('bronze_enforcement', 'actions', {'slug': 'varchar', 'products': 'varchar[]'}) }}
)

select slug as action_id, unnest(products) as product
from actions
