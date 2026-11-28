select
    encounter_id,
    patient_id,
    organization_id,
    start_time,
    stop_time,
    encounter_class,
    base_encounter_cost
from {{ source('synthea_source', 'encounters') }}
