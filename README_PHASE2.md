# Phase 2 — Patient visits, costs and duration

To analyze the number of patient visits per organization, the cost per visit, and the duration of these visits, we employed the sample data from MITRE’s Synthea.

## How we count visits

Three dbt staging views were created based on our Phase 1 tables. Each row of `analytics.fact_encounters` table refers to a single encounter, with an `encounter_id` assigned to it. The `dim_patients` table is joined on `patient_id` and `dim_organizations` table is joined on `organization_id`. Each of these two tables contains only one row per `id`. So, every encounter will be considered once after the joins are performed. The base cost in US dollars and duration in seconds are calculated. Duration is NULL if stop time is unknown. [Star schema](docs/star_schema.svg)

Our staging views keep the column names and types unchanged because Phase 1 already
renamed the columns to snake_case, cast them (UUID, TIMESTAMPTZ, NUMERIC(14,2)) and
validated them during ingestion. The staging layer gives dbt one stable interface to the
source schema without repeating that cleaning.

We prevent fanout because both dimensions are unique on their join key (tested with
`unique` and `not_null`), and the fact table joins to each dimension only through that key.
`fact_source_reconciliation` checks that the fact table matches the source encounters exactly,
and `fact_expected_row_count` checks that it has 5,059 rows, so a duplicated or missing visit
fails the build.

## Run on Windows

The project was developed using Python 3.12.14 and PostgreSQL 18.6. In order to re-run the project, one should open PowerShell from the main folder of the repository and have both phase files within the same folder. Additionally, one needs to add `createdb` and `psql` to `PATH` and set the port and username depending on one’s PostgreSQL settings. Two new local databases need to be created.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-phase2.txt

$env:PGHOST = '127.0.0.1'
$env:PGPORT = '5432'
$env:PGDATABASE = 'eas550_phase2'
$env:PGUSER = 'postgres'
$env:PGSSLMODE = 'disable'
$env:PGPASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'Local PostgreSQL password' -AsSecureString)).Password

createdb -h $env:PGHOST -p $env:PGPORT -U $env:PGUSER $env:PGDATABASE
.\.venv\Scripts\python.exe -m scripts.phase2_checks --dataset full --initialize-source --output-dir evidence/phase2/reproduced/full

$env:PGDATABASE = 'eas550_phase2_fixture'
createdb -h $env:PGHOST -p $env:PGPORT -U $env:PGUSER $env:PGDATABASE
.\.venv\Scripts\python.exe -m scripts.phase2_checks --dataset fixture --initialize-source --demonstrate-failure --output-dir evidence/phase2/reproduced/fixture

$env:PGDATABASE = 'eas550_phase2'
.\.venv\Scripts\python.exe -m scripts.phase2_performance --output-dir evidence/phase2/reproduced/performance
```

For a rerun on the same databases, skip both `createdb` commands, omit `--initialize-source` and use new output folders. The last command runs our three queries and saves the execution plans.

## What our run showed

All dbt tests succeeded in the automated run using 111 patients, 267 organisations and 5,059 visits. SQLFluff test succeeded and dbt created the documentation for six models and three sources. With the small fixture test, the count test found one missing visit. The three missing visits were restored by the script and all 20 tests succeeded. [Full run](evidence/phase2/recorded/full/checks.json) · [Index failure and restoration](evidence/phase2/recorded/fixture/failure_demonstration.json)

Our queries provide information on the monthly visits and cost per each organisation, the average cost and duration of the visits considering the class and gender and the list of patients with the highest costs per each organisation. Query plans produced the same 248 results. Each plan was executed five times. The median time was 1.871 ms for the first plan and 1.554 ms for the second plan which included the date index. Since the intervals overlapped, we cannot prove that the index improves the performance of the query. [Query analysis and SQL](docs/phase2_query_notes.md) · [Performance note and query plans](docs/phase2_performance_note.md)

[Team contributions](docs/contributions.md) · [Integration notes](docs/integration_notes.md) · [AI disclosure](docs/AI_USAGE.md)
