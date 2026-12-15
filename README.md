# EAS 550 | Patient visits and costs

In this project, we used PostgreSQL, dbt and FastAPI to check the number of patient visits, cost and visit duration across different organisations.

[Open our app](https://eas550-visits.onrender.com/docs) · [Run locally](#run-on-windows) · [Integration notes](docs/integration_notes.md) · [Team contributions](docs/contributions.md)

## API requests and findings

Open `GET /visits/monthly` in Swagger and click **Try it out**. Give the month value as `1` for January and click **Execute**. After that, change the month value to `12` and run it once again. If the app is not used for some time, it may take around one minute to start.

| Question | Try the request | What we found |
| --- | --- | --- |
| How many patient visits were there in January and December 2026? | [January](https://eas550-visits.onrender.com/visits/monthly?month=1) and [December](https://eas550-visits.onrender.com/visits/monthly?month=12) | In January, there were 29 visits across 20 organisations with a total cost of $3,321.22. There were no visits in December, so we got HTTP 200 with an empty list `[]`. |
| How does the cost and visit duration differ based on visit class and gender? | [Ambulatory visits](https://eas550-visits.onrender.com/visits/by-class?encounter_class=ambulatory) | For patients recorded as F, the average cost was $108.77 and duration was 71.64 minutes. For M, the average cost was $104.80 and duration was 86.75 minutes. |
| Which patient had the highest total base cost in one organisation? | [Top rank at Le & Chang](https://eas550-visits.onrender.com/patients/cost-ranks?organization_id=01bde980-bf89-3138-8912-7360dff33247&top=1) | The highest total cost we got was $285.16 from two visits. If patients have the same total cost, they will get the same rank. |

We counted every visit only once. All the cost values are base costs in US dollars. For calculating the average duration, we considered only the visits which had a stop time. The last month having visits in 2026 was October, so the full year data is not available.

## Data and design

For this project, we used the [Synthea sample](data/phase1_subset.zip) which was given as part of our course. [MITRE allows unrestricted use of this synthetic data](https://synthetichealth.github.io/synthea/). We kept all the rows from the given dataset and selected only [15 columns](data/subset_manifest.json). Whatever results we got are based on this sample data only.

![How our API reads the PostgreSQL tables](docs/phase3_architecture.svg)

- **Phase 1.** We loaded 111 patients, 267 organisations and 5,059 encounters into the database. Every encounter has its own ID and is connected to one patient and one organisation. [ER diagram](docs/erd.svg) · [Schema](schema.sql) · [Design note](docs/design_note.md)
- **Phase 2.** In this phase, we created three staging views, two dimension tables and one fact table. Each row in `fact_encounters` is one patient visit and is connected to one patient and one organisation. [Star schema](docs/star_schema.svg) · [dbt tests and SQL commands](README_PHASE2.md) · [Query plans](docs/phase2_performance_note.md)
- **Phase 3.** We created a [FastAPI app](visit_api.py) which runs the [three SQL queries](sql/) on Neon PostgreSQL. We are passing the filter values as SQL parameters. For database connection, the app uses TLS and a [read-only login](scripts/phase3_reader.sql) to access the three reporting tables.

## Run on Windows

We used Python 3.12, PostgreSQL 18.6 and OpenSSL which comes with Git for Windows. First, add PostgreSQL tools to `PATH`. Open PowerShell from the project repository folder. Set all the required variables in the same PowerShell window. The variable names are given in [`.env.example`](.env.example). Do not keep any passwords in Git.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-phase2.txt -r requirements-phase3.txt
~~~

### 1. Start PostgreSQL

Take a new folder and use a port which is not already in use. Give the owner password when `initdb` asks for it.

~~~powershell
$pgdir = Join-Path $env:LOCALAPPDATA 'EAS550-Phase3-PG'
initdb -D $pgdir -U eas550_owner --auth=scram-sha-256 --encoding=UTF8 --pwprompt
$openssl = Join-Path $env:ProgramFiles 'Git\usr\bin\openssl.exe'
& $openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 30 -subj '/CN=localhost' -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1' -keyout "$pgdir\server.key" -out "$pgdir\server.crt"
pg_ctl -D $pgdir -l "$pgdir\server.log" -o "-p 55432 -c listen_addresses=127.0.0.1 -c ssl=on" -w start
~~~

### 2. Load the data and build the reports

Create a new database for the project. If any command fails, do not continue with the next command. The data loader replaces the existing source rows. First, enter the owner password and in the last step, give a different password for `eas550_reader`.

~~~powershell
$env:PGHOST = '127.0.0.1'
$env:PGPORT = '55432'
$env:PGDATABASE = 'eas550_visits'
$env:PGUSER = 'eas550_owner'
$env:PGSSLMODE = 'verify-full'
$env:PGSSLROOTCERT = "$pgdir\server.crt"
$env:PGPASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'Owner password' -AsSecureString)).Password
createdb -w -h $env:PGHOST -p $env:PGPORT -U $env:PGUSER $env:PGDATABASE
.\.venv\Scripts\python.exe -m scripts.phase2_checks --dataset full --initialize-source --output-dir evidence/phase2/reproduced/phase3-full
psql -X -v ON_ERROR_STOP=1 -f scripts/phase3_reader.sql
psql -X -c '\password eas550_reader'
~~~

If we are running the build again, there is no need to run `createdb`. Remove `--initialize-source` and give a new output folder. Once dbt finishes rebuilding the tables, run the reader script again.

### 3. Start and test the API

Give the reader password when it asks for the password.

~~~powershell
$env:APP_DB_HOST = $env:PGHOST
$env:APP_DB_PORT = $env:PGPORT
$env:APP_DB_NAME = $env:PGDATABASE
$env:APP_DB_ROOT_CERT = $env:PGSSLROOTCERT
$env:APP_DB_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'Reader password' -AsSecureString)).Password
Remove-Item Env:PGPASSWORD
.\.venv\Scripts\python.exe -m uvicorn visit_api:app --host 127.0.0.1 --port 8000
~~~

Open [local Swagger](http://127.0.0.1:8000/docs) to access the API. For running the check, open another PowerShell window from the same project folder and run the below command.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.check_phase3 --base-url http://127.0.0.1:8000
~~~

To stop the API, press Ctrl+C. For stopping the local database, run `pg_ctl -D $pgdir -m fast -w stop` in the first PowerShell window.

## Run Phase 1 separately

For running the [two-load check](src/run_acceptance.py), we need a new database and a new output folder. Once the packages are installed, open a new PowerShell window from the project folder. Give your local PostgreSQL port and username. In the below example, we used port 5432.

~~~powershell
$env:PGHOST = '127.0.0.1'
$env:PGPORT = '5432'
$env:PGDATABASE = 'eas550_phase1'
$env:PGUSER = 'postgres'
$env:PGSSLMODE = 'disable'
$env:PGPASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'Local PostgreSQL password' -AsSecureString)).Password
createdb -h $env:PGHOST -p $env:PGPORT -U $env:PGUSER $env:PGDATABASE
.\.venv\Scripts\python.exe -m src.prepare_data --bundled --out data/raw
.\.venv\Scripts\python.exe -m src.run_acceptance --data-dir data/raw --manifest data/subset_manifest.json --output-dir evidence/reproduced/phase1
~~~

Initially, we checked three sample visits. After that, we compared both the full data loads. The keys, row hashes, cost and duration were matching in both loads. [Verification](evidence/recorded/verify2.json) · [Rerun comparison](evidence/recorded/rerun_comparison.json)

## Local verification on 7 December 2026

We did the local testing on Windows laptop. For checking whether the API is reading the updated data, we changed one cost value in a separate test database. The total cost shown by the API changed from $126 to $127. After putting back the original value, the total again came to $126. We also checked the reader permissions, and PostgreSQL did not allow the reader to modify the data. When we stopped the database, the API gave HTTP 503 without showing any database connection details.

## Deployment and checks

For hosting the database, we used Neon and for hosting our FastAPI app, we used the Render Free plan. [Deployment notes](docs/integration_notes.md#12-december-2026--deployment-checks)

1. For setting up a new Neon database, use the direct host, port `5432` and the owner login. Set `PGSSLMODE` as `verify-full` and give the trusted CA certificate file in `PGSSLROOTCERT`. Run the build command and both `psql` commands mentioned in step 2 with a new output folder.
2. In Render, create a Blueprint using [`render.yaml`](render.yaml). Set `APP_DB_HOST`, `APP_DB_NAME` and `APP_DB_PASSWORD` with the Neon host, database name and reader password.
3. Run the [API checks](scripts/check_phase3.py) using the public app address. We also have a [GitHub workflow](.github/workflows/phase2.yml) which checks SQL and dbt separately.

<!-- hosted-check:start -->
**Public API** · [Swagger](https://eas550-visits.onrender.com/docs) · [Database health](https://eas550-visits.onrender.com/health) · [January visits](https://eas550-visits.onrender.com/visits/monthly?month=1)

We tested the hosted app https://eas550-visits.onrender.com on 15 December 2026 at 09:01 UTC. Swagger, OpenAPI and the health check gave HTTP 200. From PostgreSQL, we also confirmed that the connection was read-only, using TLS and the `eas550_reader` login.

All three reports passed the checks. For January, we got 20 groups with a total of 29 visits. For December, we got an empty list as there were no visits. The class report covered 5,059 visits and the ranking report gave 340 pairs. We also checked invalid inputs, unknown routes and unsupported methods. These checks passed as well.

To run the same check again, use `python -m scripts.check_phase3 --base-url https://eas550-visits.onrender.com`.
<!-- hosted-check:end -->

## Our team

Praveen worked on the database schema, dbt models and reader permissions. Akshitha worked on data loading, testing and deployment checks. Thomas worked on rerun checks, SQL queries, performance comparison and API filters.

[Issues and reviews](docs/contributions.md#phase-3-pull-requests-and-reviews) · [AI disclosure](docs/AI_USAGE.md)
