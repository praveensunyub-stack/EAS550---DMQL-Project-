select
    patient_id,
    birth_date,
    death_date,
    gender
from {{ ref('stg_patients') }}
