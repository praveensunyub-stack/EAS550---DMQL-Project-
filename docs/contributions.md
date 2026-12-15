# Our team contributions

We divided the work across three phases. Our [integration notes](integration_notes.md) cover the checks and results.

## Phase 1. Database and data loading

| Member | Work | GitHub records |
| --- | --- | --- |
| Praveen | Designed the [tables and keys](../schema.sql) and prepared the [ER diagram](erd.svg) and [design note](design_note.md). | [Schema](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/commit/88a80b8e7e8e241dfce23f7e44ac435d33006753), [#12](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/12) |
| Akshitha | [Checked the CSV data](../src/validation.py) and [loaded the three tables](../src/ingest_data.py) in one transaction. | [Validation](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/commit/dfd8cac4bf4bff6fc3e95b5498101c2fe96aaa52), [loading](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/commit/f91dc6833f9f6a02f1ab7088141beb3beb1b603b) |
| Thomas | [Checked the loaded rows](../src/verify_ingestion.py) and [compared both runs](../evidence/recorded/rerun_comparison.json). | [#6](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/6), [#7](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/7), [#10](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/10) |

## Phase 2. Reports and tests

| Member | Work | Pull requests |
| --- | --- | --- |
| Praveen | Built the [dbt models](../dbt_project/models/) and prepared the [star schema](star_schema.svg). | [#20](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/20), [#21](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/21) |
| Akshitha | Set up [dbt tests](../dbt_project/tests/) and [GitHub Actions](../.github/workflows/phase2.yml). Checked that a missing visit failed the row count test. | [#19](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/19), [#23](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/23), [#27](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/27) |
| Thomas | Wrote the [three SQL queries](../sql/) and [compared the monthly query with and without an index](phase2_performance_note.md). | [#16](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/16), [#17](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/17), [#18](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/18), [#22](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/22), [#24](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/24) |

[Praveen](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/19#pullrequestreview-6095908040) and [Thomas](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/19#pullrequestreview-6099891007) reviewed Akshitha’s dbt tests. Praveen also reviewed the [test results](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/27#pullrequestreview-6141770823). Thomas reviewed the [changes to `.gitignore`](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/14#pullrequestreview-6099893061).

## Phase 3. Application and demonstration

| Member | Assigned work | Issue | 
| --- | --- | --- |
| Praveen | [Application architecture](phase3_architecture.svg), [read-only access](../scripts/phase3_reader.sql) and the [database update check](../README.md#local-verification-on-7-december-2026) | [Issue #28](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/issues/28) |
| Akshitha | [Render setup](../render.yaml), [API tests](../scripts/check_phase3.py) and the January and December filter demo | [Issue #29](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/issues/29) | 
| Thomas | [FastAPI filters](../visit_api.py), [report results](../README.md#api-requests-and-findings) and query performance | [Issue #30](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/issues/30) |

### Phase 3 pull requests and reviews

We updated [`.env.example`](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/commit/961dbb8f50077a4eacf424ee769ad5edf6065629) directly on `main` so we could use the same variable names without sharing passwords. [PR #31](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/31) covers the database permissions and architecture diagram.

| Member | GitHub activity |
| --- | --- |
| Praveen | [PRs](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pulls?q=is%3Apr+author%3Apraveensunyub-stack+created%3A%3E%3D2026-12-03) · [Reviews](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pulls?q=is%3Apr+reviewed-by%3Apraveensunyub-stack+-author%3Apraveensunyub-stack+created%3A%3E%3D2026-12-03) |
| Akshitha | [PRs](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pulls?q=is%3Apr+author%3Aakshitha2109+created%3A%3E%3D2026-12-03) · [Reviews](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pulls?q=is%3Apr+reviewed-by%3Aakshitha2109+-author%3Aakshitha2109+created%3A%3E%3D2026-12-03) |
| Thomas | [PRs](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pulls?q=is%3Apr+author%3Athomasjoseph22+created%3A%3E%3D2026-12-03) · [Reviews](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pulls?q=is%3Apr+reviewed-by%3Athomasjoseph22+-author%3Athomasjoseph22+created%3A%3E%3D2026-12-03) |
