"""We check the SQL code, load the documented source data, run the dbt build and tests, and save the results as evidence.

The optional failure test runs only on a separate local fixture database. 
After the test, we attempt to restore the original valid fixture data.
"""

import argparse
from datetime import datetime, timezone
import csv
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote

from sqlalchemy import text

from src.create_schema import create_schema
from src.db import get_engine
from src.ingest_data import load
from src.prepare_data import prepare
from src.verify_ingestion import verify, write_json


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "dbt_project"
FIXTURE = ROOT / "tests" / "fixtures" / "valid"
CI_SETTINGS = {
    "PGHOST": "127.0.0.1", "PGPORT": "5432", "PGDATABASE": "eas550_ci",
    "PGUSER": "phase2_ci", "PGPASSWORD": "phase2_ci_test_only", "PGSSLMODE": "disable",
}


class CheckFailure(RuntimeError):
    """A concise, non-secret-bearing explanation of a failed pipeline check."""


def now():
    return datetime.now(timezone.utc).isoformat()


def redact(text_value):
    """Keep credentials out of subprocess logs without recording the environment."""
    for key in ("PGPASSWORD", "DBT_ENV_SECRET_PGPASSWORD"):
        secret = os.environ.get(key)
        if secret:
            text_value = text_value.replace(secret, "[REDACTED]")
            text_value = text_value.replace(quote(secret, safe=""), "[REDACTED]")
    return text_value


def dbt_executable():
    sibling = Path(sys.executable).parent / ("dbt.exe" if os.name == "nt" else "dbt")
    executable = str(sibling) if sibling.is_file() else shutil.which("dbt")
    if not executable:
        raise CheckFailure("dbt executable is missing; install requirements-phase2.txt in this Python environment.")
    return executable


def command(args, label, output, summary):
    """Run without a shell and preserve the complete, redacted command output."""
    started = time.monotonic()
    environment = os.environ.copy()
    environment.update({"DBT_SEND_ANONYMOUS_USAGE_STATS": "false", "PYTHONUTF8": "1"})
    result = subprocess.run(
        [str(arg) for arg in args], cwd=ROOT, env=environment,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace", check=False,
    )
    log_name = label + ".log"
    (output / log_name).write_text(redact(result.stdout), encoding="utf-8")
    shown_command = [Path(str(args[0])).name, *[str(arg) for arg in args[1:]]]
    step = {
        "name": label, "command": shown_command, "exit_code": result.returncode,
        "elapsed_seconds": round(time.monotonic() - started, 3), "log": log_name,
    }
    summary["commands"].append(step)
    print(f"{label}: exit {result.returncode}; log {output / log_name}", flush=True)
    return result.returncode


def run_dbt(action, target, expected, label, output, summary):
    artifact = PROJECT / "target" / "run_results.json"
    if action == ["build"] and artifact.is_file():
        artifact.unlink()
    args = [
        dbt_executable(), "--no-use-colors", "--no-partial-parse", *action,
        "--project-dir", str(PROJECT), "--profiles-dir", str(PROJECT),
        "--target", target, "--vars", json.dumps({"expected_encounter_count": expected}),
    ]
    return command(args, label, output, summary)


def retain_results(output, filename):
    path = PROJECT / "target" / "run_results.json"
    if not path.is_file():
        raise CheckFailure("dbt did not produce run_results.json; inspect the retained command log.")
    payload = path.read_bytes()
    (output / filename).write_bytes(payload)
    return json.loads(payload)


def results_summary(artifact):
    results = artifact.get("results", [])
    tests = [row for row in results if row.get("unique_id", "").startswith("test.")]
    models = [row for row in results if row.get("unique_id", "").startswith("model.")]
    return {
        "invocation_id": artifact.get("metadata", {}).get("invocation_id"),
        "test_count": len(tests), "model_count": len(models),
        "test_statuses": {row["unique_id"]: row["status"] for row in tests},
        "all_nodes_successful": bool(results) and all(
            row["status"] in {"pass", "success"} for row in results
        ),
    }


def require_successful_build(code, artifact):
    details = results_summary(artifact)
    if code != 0 or not details["all_nodes_successful"] or details["test_count"] < 6:
        raise CheckFailure("dbt build did not pass at least six tests and all selected nodes.")
    return details


def validate_fixture_target():
    if os.environ.get("PGHOST", "").lower() not in {"localhost", "127.0.0.1", "::1"}:
        raise CheckFailure("Deliberate failure requires a local isolated fixture database.")
    if not os.environ.get("PGDATABASE", "").endswith(("_fixture", "_ci")):
        raise CheckFailure("For deliberate failure, use a dedicated database whose name ends in _fixture or _ci.")


def demonstrate_failure(engine, target, output, summary):
    """Remove a CSV record in a temporary copy; demand a test failure; restore."""
    validate_fixture_target()
    evidence = {
        "started_at_utc": now(), "expected_encounter_count": 3,
        "mutation": "Remove the final encounter CSV record from a temporary copy of the valid fixture.",
        "original_fixture_edited": False, "passed": False, "valid_fixture_restored": False,
    }
    caught = None
    try:
        with tempfile.TemporaryDirectory(prefix="eas550_phase2_invalid_") as temporary:
            invalid_dir = Path(temporary)
            for name in ("patients", "organizations", "encounters"):
                shutil.copyfile(FIXTURE / f"{name}.csv", invalid_dir / f"{name}.csv")
            encounter_csv = invalid_dir / "encounters.csv"
            with encounter_csv.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                columns = reader.fieldnames
                rows = list(reader)
            if len(rows) != 3:
                raise CheckFailure("The deliberate-failure demonstration requires the original three-encounter fixture.")
            removed = rows.pop()
            with encounter_csv.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
            evidence["removed_encounter_id"] = removed["Id"]
            evidence["invalid_encounter_count"] = len(rows)
            loaded = load(engine, invalid_dir, output / "invalid_load.json")
            if loaded["tables"]["encounters"]["accepted_rows"] != 2:
                raise CheckFailure("The deliberately incomplete fixture did not load exactly two encounters.")
            code = run_dbt(["build"], target, 3, "invalid_dbt_build", output, summary)
            artifact = retain_results(output, "invalid_run_results.json")
            evidence["invalid_build_exit_code"] = code
            evidence["invalid_build"] = results_summary(artifact)
            row_count_tests = [
                row for row in artifact.get("results", [])
                if "fact_expected_row_count" in row.get("unique_id", "")
            ]
            unexpected = [
                row["unique_id"] for row in artifact.get("results", [])
                if row["status"] not in {"pass", "success"}
                and "fact_expected_row_count" not in row.get("unique_id", "")
            ]
            evidence["expected_failure_test_results"] = row_count_tests
            evidence["unexpected_unsuccessful_nodes"] = unexpected
            if (code != 1 or len(row_count_tests) != 1
                    or row_count_tests[0]["status"] != "fail"
                    or not row_count_tests[0].get("failures") or unexpected):
                raise CheckFailure("The invalid build did not fail only the intended expected-row-count test.")
            evidence["intended_failure_observed"] = True
    except Exception as exc:
        caught = exc
        evidence["failure_type"] = type(exc).__name__
    finally:
        try:
            load(engine, FIXTURE, output / "restored_load.json")
            restored_source = verify(engine, output / "restored_source_verify.json", FIXTURE)
            code = run_dbt(["build"], target, 3, "restored_dbt_build", output, summary)
            restored = retain_results(output, "restored_run_results.json")
            evidence["restored_build"] = require_successful_build(code, restored)
            evidence["valid_fixture_restored"] = bool(restored_source["passed"])
            if not evidence["valid_fixture_restored"]:
                raise CheckFailure("The source fixture was not successfully restored.")
            evidence["passed"] = caught is None and evidence.get("intended_failure_observed", False)
        except Exception as exc:
            evidence["restoration_failure_type"] = type(exc).__name__
            if caught is None:
                caught = exc
        evidence["completed_at_utc"] = now()
        write_json(output / "failure_demonstration.json", evidence)
    if caught is not None:
        raise CheckFailure("Failure demonstration did not complete; inspect failure_demonstration.json and retained logs.") from caught
    return {
        "passed": evidence["passed"], "valid_fixture_restored": evidence["valid_fixture_restored"],
        "report": "failure_demonstration.json",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=("full", "fixture"), default="full")
    parser.add_argument("--target", choices=("dev", "ci"), default="dev")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--initialize-source", action="store_true",
                        help="Create Phase 1 source tables; source schema must be absent")
    parser.add_argument("--demonstrate-failure", action="store_true",
                        help="Only with --dataset fixture in a dedicated local *_fixture or *_ci database")
    args = parser.parse_args()
    if args.demonstrate_failure and args.dataset != "fixture":
        parser.error("--demonstrate-failure requires --dataset fixture; full data is never deliberately damaged.")
    if args.target == "ci" and args.dataset != "fixture":
        parser.error("The ci target accepts only the small fixture.")
    if args.target == "dev" and os.environ.get("DBT_SCHEMA", "analytics") != "analytics":
        parser.error("The Phase 2 queries use schema analytics; unset DBT_SCHEMA or set it to analytics.")
    if args.target == "ci":
        os.environ.update(CI_SETTINGS)
    if args.demonstrate_failure:
        try:
            validate_fixture_target()
        except CheckFailure as exc:
            parser.error(str(exc))
    output = args.output_dir.resolve()
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        parser.error("Choose a new or empty output directory to preserve previous evidence.")
    output.mkdir(parents=True, exist_ok=True)
    expected = 3 if args.dataset == "fixture" else 5059
    summary = {
        "started_at_utc": now(), "passed": False, "dataset": args.dataset, "target": args.target,
        "expected_encounter_count": expected, "source_initialization_requested": args.initialize_source,
        "source_initialized": False,
        "commands": [], "python": platform.python_version(), "platform": platform.system(),
    }
    engine = None
    try:
        summary["packages"] = {
            name: importlib.metadata.version(name)
            for name in ("pandas", "SQLAlchemy", "psycopg", "dbt-core", "dbt-postgres", "sqlfluff")
        }
        lint_code = command(
            [sys.executable, "-m", "sqlfluff", "lint", "sql/", "--dialect", "postgres"],
            "sqlfluff", output, summary,
        )
        if lint_code:
            raise CheckFailure("SQLFluff lint failed; inspect sqlfluff.log.")
        engine = get_engine()
        if args.initialize_source:
            create_schema(engine)
            summary["source_initialized"] = True
        else:
            with engine.connect() as connection:
                exists = connection.execute(text("SELECT to_regnamespace('source') IS NOT NULL")).scalar_one()
            if not exists:
                raise CheckFailure("The source schema is missing; use --initialize-source once on an empty database.")
        if args.dataset == "full":
            data_dir = ROOT / "data" / "raw"
            manifest = ROOT / "data" / "subset_manifest.json"
            prepare(ROOT / "data" / "phase1_subset.zip", data_dir, manifest)
        else:
            data_dir, manifest = FIXTURE, None
        loaded = load(engine, data_dir, output / "source_load.json", manifest)
        source = verify(engine, output / "source_verify.json", data_dir)
        summary["source_row_counts"] = {name: values["accepted_rows"] for name, values in loaded["tables"].items()}
        if not source["passed"] or summary["source_row_counts"]["encounters"] != expected:
            raise CheckFailure("Source data did not match the documented input and expected encounter count.")
        code = run_dbt(["build"], args.target, expected, "baseline_dbt_build", output, summary)
        baseline = retain_results(output, "build_run_results.json")
        summary["baseline_build"] = require_successful_build(code, baseline)
        if args.demonstrate_failure:
            summary["failure_demonstration"] = demonstrate_failure(engine, args.target, output, summary)
        else:
            summary["failure_demonstration"] = {"requested": False}
        docs_code = run_dbt(["docs", "generate"], args.target, expected, "dbt_docs_generate", output, summary)
        catalog_path = PROJECT / "target" / "catalog.json"
        if docs_code != 0 or not catalog_path.is_file():
            raise CheckFailure("dbt docs generate did not complete successfully.")
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        summary["docs"] = {
            "generated": True, "catalog_model_count": len(catalog.get("nodes", {})),
            "catalog_source_count": len(catalog.get("sources", {})),
            "catalog_path": "dbt_project/target/catalog.json",
            "serve_command": "dbt docs serve --project-dir dbt_project --profiles-dir dbt_project",
        }
        summary["passed"] = True
    except Exception as exc:
        summary["failure_type"] = type(exc).__name__
        summary["failure_message"] = str(exc) if isinstance(exc, CheckFailure) else "A check failed; inspect retained reports and command logs."
        print(summary["failure_message"], file=sys.stderr)
    finally:
        if engine is not None:
            engine.dispose()
        summary["completed_at_utc"] = now()
        write_json(output / "checks.json", summary)
        if os.environ.get("GITHUB_ACTIONS") == "true" and all(os.environ.get(key) for key in (
            "GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID", "GITHUB_SHA",
        )):
            write_json(output / "ci_run.json", {
                "run_url": f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}",
                "tested_commit": os.environ["GITHUB_SHA"],
                "event": os.environ.get("GITHUB_EVENT_NAME"),
                "checks_passed": summary["passed"],
            })
    print(f"{'PASS' if summary['passed'] else 'FAIL'}: Phase 2 checks; evidence {output}")
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
