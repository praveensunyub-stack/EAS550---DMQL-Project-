# AI Use and Accountability

## AI Tools and Purpose

Team: Praveen, Akshitha and Thomas.

**Phase 1 and Phase 2:** We used ChatGPT to get some help in fixing Python code errors, PostgreSQL connection issues, data loading, dbt tests and SQL queries. We also took suggestions from ChatGPT while working on database design, ingestion code, dbt models, tests and CI setup. We used it to check whether the logic we followed was correct or not.

**Phase 3:** We took help from ChatGPT while working with FastAPI and setting up Neon and Render. We mainly used it for fixing errors and checking whether API filters and read-only database access were working properly.

## Prompt Summaries

1. How to solve Python, PostgreSQL connection and data loading issues?
2. How to check whether dbt tests, encounter count and SQL query logic are correct?
3. How to solve FastAPI connection errors and check filter validation and read-only access?

## Testing and Verification

We have done the below checks in all three phases:

**Phase 1:** We loaded the data two times to check whether we are getting the same results. In both runs, we got the same row count, row hashes, total cost and duration. [Rerun comparison](../evidence/recorded/rerun_comparison.json)

**Phase 2:** All 20 dbt tests passed when we used the full dataset. We removed one visit from the fixture to see whether the count test was failing or not. Once we added the missing visit back, all 20 tests passed again. We corrected two SQL formatting errors and fixed one dependency issue by using `chardet==5.2.0`. We also checked the monthly report with and without the date index, and in both cases we got the same 248 rows. [Build](../evidence/phase2/recorded/full/checks.json) | [Fixture test](../evidence/phase2/recorded/fixture/failure_demonstration.json) | [Plan comparison](../evidence/phase2/recorded/performance/comparison.json)

**Phase 3:** We checked the [FastAPI documentation](https://fastapi.tiangolo.com/tutorial/query-params-str-validations/) to understand filter validation and the [PostgreSQL documentation](https://www.postgresql.org/docs/18/libpq-ssl.html) for TLS settings. We gave an invalid month to the API and got HTTP 422 as the response. We also made sure that the read-only user was not able to write anything to the database. In a separate test database, we increased the cost by $1 to check the API result. The result changed from $126 to $127. When we changed the cost back, we got $126 again. [Local checks](../README.md#local-verification-on-7-december-2026) | [Hosted checks](integration_notes.md#15-december-2026--public-api-check)

## Team Accountability

All three of us are responsible for understanding the database design, code, SQL queries, tests, application and the results which we submitted in all three phases. The work done by each team member and our reviews are mentioned in the [team contributions record](contributions.md).
