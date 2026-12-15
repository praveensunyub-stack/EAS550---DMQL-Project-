# Integration notes

## Phase 1. Source data

### 12 November 2026 — load and rerun

Initially, we loaded two patients, two organisations and three visits. First, we loaded the patients and organisations, then loaded their visits within the same transaction. In both full runs, we got 111 patients, 267 organisations and 5,059 visits. The keys, row hashes, costs and durations were the same in both runs. No corrections or rejections were found.

There were ten visits which started after the recorded death date of the patients. In the original CSV file, these visits were mentioned as “Death Certification”. So, we kept the original dates without changing them and flagged those visits. [Verification](../evidence/recorded/verify2.json) · [Rerun results](../evidence/recorded/rerun_comparison.json)

## Phase 2. dbt and SQL

### 18 November 2026 — tests and query plans

We ran all 20 [dbt tests](../evidence/phase2/recorded/full/checks.json) and all the tests passed successfully. The total base cost came to $609,964.59, and the total duration was 89,458,859 seconds.

For checking the failure case, we removed one visit from a copy of our sample which had three visits. Only the `fact_expected_row_count` test failed. After loading back all three visits, we ran the tests again and all 20 tests passed. [Failure and recovery](../evidence/phase2/recorded/fixture/failure_demonstration.json)

We checked the monthly query both with and without the date index. In both cases, we got the same 248 rows. We ran the query five times for each case. The median time without the index was 1.871 ms and with the index it was 1.554 ms. There was some overlap in the execution time ranges also. [Plan comparison](../evidence/phase2/recorded/performance/comparison.json)

### 27 November–1 December 2026 — GitHub checks

We added all the SQL queries, dbt models and tests to our GitHub repository. The [GitHub Actions](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/actions/runs/46783581479) checks passed for commit [`be328b2`](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/commit/be328b2eefef04384be08f9e686e859e60a272c0).

## Phase 3. Application

### 7 December 2026 — local checks

We built six models and ran the FastAPI application locally on laptop. To check whether the API was showing the updated data, we changed a cost value in the test database and [verified the result in the API](../README.md#local-verification-on-7-december-2026). We also checked a group where stop times were not available. For that group, the average duration came as `null`.

### 12 December 2026 — deployment checks

We moved the source and reporting tables to Neon. After moving the data, we checked the row hashes and they matched for all six tables. We deployed the FastAPI application on Render using the SQL from commit `be328b2`. The application and requirements were provided through the service settings in Render.

### 13 December 2026 — demonstration

We recorded the [Swagger demo](https://eas550-visits.onrender.com/docs) to show how the API works. In the first row for January, we got one visit with a cost of $136.80. For December, the API returned an empty list.

### 15 December 2026 — public API check

We ran the [API checks](../scripts/check_phase3.py) on the application deployed in Render. For the database connection, we used TLS and a read-only login. All three reports passed the checks. When we gave invalid filter values, the API returned HTTP 422. [API results](../README.md#api-requests-and-findings)

The [SQL and dbt checks](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/actions/runs/49525021015) also passed for [PR #31](https://github.com/praveensunyub-stack/EAS550---DMQL-Project-/pull/31). The details of our team members' work and reviews are available here: [Team contributions and reviews](contributions.md#phase-3-pull-requests-and-reviews).
