select
    patient_id,
    birth_date,
    death_date,
    gender
from {{ source('synthea_source', 'patients') }}
