"""We execute all three queries and then compare their performance with or without a date index.

We create an index for testing within a transaction and then undo the transaction once testing is completed. 
We execute one non-representative query for warming up, and then five queries for performance testing using EXPLAIN.
"""

import argparse
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import platform
import statistics
import uuid

from sqlalchemy import text

from src.db import get_engine


ROOT = Path(__file__).resolve().parents[1]
INDEX_NAME = "phase2_trial_encounter_date_idx"
INDEX_SQL = (
    f"CREATE INDEX {INDEX_NAME} ON analytics.fact_encounters (encounter_date)"
)
RELATIONS = ("fact_encounters", "dim_patients", "dim_organizations")


def encode(value):
    if isinstance(value, (Decimal, uuid.UUID)):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"Unsupported evidence value: {type(value).__name__}")


def write_json(path, payload):
    path.write_text(json.dumps(payload, default=encode, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def fingerprint(rows):
    payload = json.dumps(rows, default=encode, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def result(connection, sql):
    return [dict(row) for row in connection.execute(text(sql)).mappings()]


def sizes(connection):
    return result(connection, """
        SELECT c.relname AS relation, c.reltuples::bigint AS analyzed_rows,
               pg_relation_size(c.oid) AS heap_bytes,
               pg_indexes_size(c.oid) AS index_bytes,
               pg_total_relation_size(c.oid) AS total_bytes
        FROM pg_class AS c
        JOIN pg_namespace AS n ON n.oid = c.relnamespace
        WHERE n.nspname = 'analytics'
          AND c.relname IN ('fact_encounters', 'dim_patients', 'dim_organizations')
        ORDER BY c.relname
    """)


def walk_plan(node, depth=0):
    fields = (
        "Node Type", "Relation Name", "Index Name", "Join Type", "Plan Rows",
        "Actual Rows", "Actual Loops", "Rows Removed by Filter",
        "Shared Hit Blocks", "Shared Read Blocks",
    )
    yield {"depth": depth, **{key: node[key] for key in fields if key in node}}
    for child in node.get("Plans", []):
        yield from walk_plan(child, depth + 1)


def measure(connection, sql, repetitions):
    explain = "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql
    connection.execute(text(explain)).scalar_one()  # excluded warm-up
    plans = [connection.execute(text(explain)).scalar_one()[0] for _ in range(repetitions)]
    times = [plan["Execution Time"] for plan in plans]
    return plans, {
        "execution_ms": times,
        "planning_ms": [plan["Planning Time"] for plan in plans],
        "median_execution_ms": statistics.median(times),
        "mean_execution_ms": statistics.mean(times),
        "min_execution_ms": min(times), "max_execution_ms": max(times),
        "first_plan_nodes": list(walk_plan(plans[0]["Plan"])),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=5)
    args = parser.parse_args()
    if args.repetitions < 3:
        parser.error("At least three measured executions per version are required.")
    output = args.output_dir.resolve()
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        parser.error("Choose a new or empty evidence directory.")
    output.mkdir(parents=True, exist_ok=True)
    queries = {path.name: path.read_text(encoding="utf-8") for path in sorted((ROOT / "sql").glob("0[123]_*.sql"))}
    if len(queries) != 3:
        parser.error("Exactly three numbered analytical SQL files are required.")
    engine = get_engine()
    report = {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "passed": False, "platform": platform.platform(), "python": platform.python_version(),
        "query": "sql/01_organization_monthly.sql", "index_sql": INDEX_SQL,
        "repetitions_per_version": args.repetitions, "excluded_warmups_per_version": 1,
        "order": ["baseline", "indexed"],
        "sql_sha256": {name: hashlib.sha256(sql.encode("utf-8")).hexdigest() for name, sql in queries.items()},
        "method": "Same connection and repeatable-read snapshot; share locks prevent table writes. One warm-up per version, then baseline-first measured runs; caches are not flushed. Trial index rolled back.",
    }
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SET TIME ZONE 'UTC'")
            for relation in RELATIONS:
                connection.exec_driver_sql(f"ANALYZE analytics.{relation}")
            connection.commit()
            connection = connection.execution_options(isolation_level="REPEATABLE READ")
            transaction = connection.begin()
            try:
                connection.exec_driver_sql("LOCK TABLE analytics.fact_encounters, analytics.dim_patients, analytics.dim_organizations IN SHARE MODE")
                report["postgresql"] = connection.exec_driver_sql("SELECT version()").scalar_one()
                report["settings"] = dict(connection.exec_driver_sql("""
                    SELECT name, setting FROM pg_settings
                    WHERE name IN ('shared_buffers', 'work_mem', 'effective_cache_size',
                      'random_page_cost', 'seq_page_cost', 'jit', 'max_parallel_workers_per_gather')
                """).all())
                report["setting_units"] = dict(connection.exec_driver_sql("""
                    SELECT name, unit FROM pg_settings
                    WHERE name IN ('shared_buffers', 'work_mem', 'effective_cache_size')
                """).all())
                indexes = result(connection, """
                    SELECT indexname, indexdef FROM pg_indexes
                    WHERE schemaname = 'analytics' AND tablename = 'fact_encounters'
                    ORDER BY indexname
                """)
                if indexes:
                    raise ValueError("Baseline requires the unindexed dbt fact table. Run dbt build first; existing indexes were not removed.")
                report["baseline_sizes"] = sizes(connection)
                fact_sql = "SELECT * FROM analytics.fact_encounters ORDER BY encounter_id"
                before_fact = result(connection, fact_sql)
                if len(before_fact) != 5059:
                    raise ValueError("Use the complete pinned 5,059-encounter dataset for this comparison.")
                report["fact_rows"] = len(before_fact)
                report["fact_sha256_before"] = fingerprint(before_fact)
                query_results = {name: result(connection, sql) for name, sql in queries.items()}
                report["queries"] = {
                    name: {"row_count": len(rows), "result_sha256": fingerprint(rows)}
                    for name, rows in query_results.items()
                }
                write_json(output / "query_results.json", query_results)
                sql = queries["01_organization_monthly.sql"]
                baseline_rows = query_results["01_organization_monthly.sql"]
                before_plans, report["baseline"] = measure(connection, sql, args.repetitions)
                write_json(output / "plans_baseline.json", before_plans)
                connection.exec_driver_sql(INDEX_SQL)
                report["indexed_sizes"] = sizes(connection)
                indexed_rows = result(connection, sql)
                report["equal_query_results"] = baseline_rows == indexed_rows
                report["baseline_result_sha256"] = fingerprint(baseline_rows)
                report["indexed_result_sha256"] = fingerprint(indexed_rows)
                if not report["equal_query_results"]:
                    raise ValueError("The index comparison changed query results.")
                after_plans, report["indexed"] = measure(connection, sql, args.repetitions)
                write_json(output / "plans_indexed.json", after_plans)
                report["fact_sha256_after"] = fingerprint(result(connection, fact_sql))
                report["unchanged_fact_data"] = report["fact_sha256_before"] == report["fact_sha256_after"]
                if not report["unchanged_fact_data"]:
                    raise ValueError("Fact values changed during the comparison.")
            finally:
                transaction.rollback()  # Remove only the trial index created here.
            report["trial_index_removed"] = connection.execute(
                text("SELECT to_regclass(:name) IS NULL"), {"name": "analytics." + INDEX_NAME}
            ).scalar_one()
            report["passed"] = report["trial_index_removed"] and report["equal_query_results"] and report["unchanged_fact_data"]
            if not report["passed"]:
                raise ValueError("The comparison or trial-index cleanup check failed.")
    except Exception as exc:
        report["failure_type"] = type(exc).__name__
        raise
    finally:
        report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        write_json(output / "comparison.json", report)
        engine.dispose()
    print(f"PASS: equal results, {args.repetitions} warm runs per version, trial index removed; evidence {output}")


if __name__ == "__main__":
    main()
