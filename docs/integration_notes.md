# Phase 1 integration notes

Our automated integration test was done using a new database in PostgreSQL 18.6. 

## Integrated design

There were three normalized tables as the sources which include Patients, Organizations and Encounters. Each encounter has its unique id and is linked to a pre-existing patient and organization. For example, if a patient returns to the same organization on different occasions, there will be separate entries for each occasion. Empty stop times will be accepted, while different encounter classes can be accepted as long as they are not null.

The validation process before loading the data involved validation of data types, missing values, ids, dates, costs, duplicates and references. For data loading, one SQLAlchemy transaction was used. Encounters will be deleted, followed by deleting the patients and organizations. The patients and organizations will be inserted and finally the encounters will be inserted. The schema and constraints will remain unchanged. 
## Corrections and results

Changes in verification process were done in order to prevent overwriting of the original comparison results. Duration totals and full row hashes were used to verify the data, as row counts and totals sometimes may not cover all the differences between datasets.

In our recording, at the beginning, a small dataset was checked that contained 2 patients, 2 organizations and 3 encounters. Later, full dataset was loaded twice, and both times the result was 111 patients, 267 organizations and 5,059 encounters with 0 corrected and 0 rejected rows. Also, the duplicates, missing references, invalid costs, pre-birth date encounters and stop times prior to start times were tested and none of those were found.

There are 10 cases where the starting time was later than the patient's death date. We retained all the records. All ten are Synthea "Death Certification" encounters, which the simulator schedules after death, so they are valid. We did not make any changes to any original value. The results are visible in the verification report.

We all three have worked together in implementing and testing this project. Sometimes we even took help from AI while debugging the code in case there were any errors. After doing the error corrections, we executed the test again and did the verification.

## Phase 2

During our full loads, we received 111 patients, 267 organizations and 5,059 encounters. There was no row correction or rejection. We also checked the keys, row hashes, total cost, and total duration and found that they match for both executions. [Verification](../evidence/recorded/verify2.json) · [Rerun comparison](../evidence/recorded/rerun_comparison.json)

In our analysis, we have come across ten visits, where the start date of the visit was later than the date of death of the patient. Since the original Synthea CSV file mentioned these ten visits as ‘Death Certification’, we left them as they are in the phase 2 fact table. [Encounter model](../dbt_project/models/marts/fact_encounters.sql)

## Phase 2 — dbt and query checks

Two databases were utilized for performing the automated tests.

- In the full sample data set, all visits have a value of `stop_time`. In the fixture data, there is one visit that does not have `stop_time` and will help us find out whether the duration of the visit is returned as `NULL`.
- All 20 dbt tests have passed on the full sample data. Total visit cost is $609,964.59 and total duration of visits with `stop_time` is 89,458,859 seconds. [Full build](../evidence/phase2/recorded/full/checks.json) · [Source totals](../evidence/recorded/verify2.json)
- One visit out of three visits in the fixture data set was removed. Only `fact_expected_row_count` test has failed. After the script inserted back this removed visit, all 20 tests have passed again. [Failure and recovery](../evidence/phase2/recorded/fixture/failure_demonstration.json)
- 248 rows were retrieved by the monthly query with both plans. Script recorded the execution time five times per each plan. When the comparison was done, the index created for testing was deleted. [Plan comparison](../evidence/phase2/recorded/performance/comparison.json)


