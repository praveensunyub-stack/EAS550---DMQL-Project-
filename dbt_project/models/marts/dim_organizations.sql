select
    organization_id,
    name,
    city,
    state
from {{ ref('stg_organizations') }}
