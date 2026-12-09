-- One row per product name the CFPB has ever used, mapped to a stable family across taxonomy changes.
select
    md5(product)       as product_key,
    product,
    product_family,
    taxonomy_era
from {{ ref('product_families') }}
