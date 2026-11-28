select
    organization_id,
    name,
    city,
    state
from {{ source('synthea_source', 'organizations') }}
