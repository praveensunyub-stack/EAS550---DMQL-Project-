select
    e.encounter_id,
    e.patient_id,
    e.organization_id,
    e.start_time,
    e.stop_time,
    (e.start_time at time zone 'UTC')::date as encounter_date,
    e.encounter_class,
    e.base_encounter_cost,
    extract(epoch from (e.stop_time - e.start_time)) as duration_seconds,
    coalesce(
        (e.start_time at time zone 'UTC')::date > p.death_date,
        false
    ) as is_after_death
from {{ ref('stg_encounters') }} as e
left join {{ ref('dim_patients') }} as p
    on e.patient_id = p.patient_id
