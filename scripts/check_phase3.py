import argparse
import json
import re
import socket
import time
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from ipaddress import ip_address
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen


README = Path(__file__).resolve().parents[1] / "README.md"
START = "<!-- hosted-check:start -->"
END = "<!-- hosted-check:end -->"


class DirectRequests(HTTPRedirectHandler):
    """The recorded URL must serve the reports itself."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def require(condition, message):
    if not condition:
        raise SystemExit("FAILED: " + message)


def public_origin(value):
    origin = value.strip().rstrip("/")
    require(re.fullmatch(r"https://[A-Za-z0-9.-]+\.[A-Za-z]{2,}", origin),
            "Enter the public HTTPS service origin, without a path, query or credentials.")
    host = urlsplit(origin).hostname
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    require(addresses and all(ip_address(row[4][0]).is_global for row in addresses),
            "The README needs a publicly reachable host.")
    return origin


def record_result(origin, results):
    original = README.read_bytes()
    text = original.decode("utf-8")
    require(text.count(START) == text.count(END) == 1 and text.index(START) < text.index(END),
            "Keep one hosted-check block in README.md.")
    checked = datetime.now(timezone.utc).strftime("%d %B %Y at %H:%M UTC")
    lines = [
        f"**Public API** · [Swagger]({origin}/docs) · [Database health]({origin}/health) · "
        f"[January visits]({origin}/visits/monthly?month=1)",
        "",
        f"We checked {origin} on {checked}. Swagger, OpenAPI and the health check returned HTTP 200. "
        "PostgreSQL confirmed a read-only connection over TLS as `eas550_reader`.",
        "",
        f"All three reports passed. January returned {results['jan_groups']} groups and "
        f"{results['jan_visits']} visits. December returned an empty list. The class report covered "
        f"{results['visits']:,} visits and the ranking report returned {results['pairs']} pairs. "
        "The checks for invalid inputs, unknown routes and unsupported methods also passed.",
        "",
        f"Repeat the check with `python -m scripts.check_phase3 --base-url {origin}`.",
    ]
    newline = "\r\n" if "\r\n" in text else "\n"
    before, _, remaining = text.partition(START)
    after = remaining.partition(END)[2]
    updated = before + newline.join([START, *lines, END]) + after
    with NamedTemporaryFile(dir=README.parent, delete=False) as output:
        temp = Path(output.name)
        output.write(updated.encode("utf-8"))
    try:
        require(README.read_bytes() == original, "README.md changed during the update. Please retry.")
        temp.replace(README)
    finally:
        temp.unlink(missing_ok=True)
    print(f"Recorded the verified service in {README}")


def check(base_url, *, direct=False):
    base_url = base_url.rstrip("/")
    open_url = build_opener(DirectRequests()).open if direct else urlopen
    print(f"Checking {base_url}", flush=True)

    def get(path, params=None, status=200, method="GET", as_text=False):
        url = base_url + path
        if params:
            url += "?" + urlencode(params)
        request = Request(url, method=method, headers={"Accept": "application/json"})
        try:
            response = open_url(request, timeout=90)
        except HTTPError as error:
            response = error
        with response:
            raw = response.read().decode("utf-8")
            require(response.status == status, f"{path} returned {response.status}, expected {status}")
            return raw if as_text else json.loads(raw)

    # A free host can send a temporary loading page while its database wakes.
    deadline = time.monotonic() + 115
    while time.monotonic() < deadline:
        try:
            with open_url(base_url + "/health", timeout=25) as response:
                if response.status == 200 and response.headers.get_content_type() == "application/json":
                    health = json.load(response)
                    break
        except HTTPError as error:
            with error:
                if error.code not in (502, 503, 504):
                    raise
        except (URLError, TimeoutError):
            pass
        time.sleep(3)
    else:
        raise SystemExit("FAILED: PostgreSQL readiness was not confirmed within two minutes.")
    require(health == {"status": "ok", "database": "PostgreSQL", "role": "eas550_reader",
                       "tls": True, "read_only": True}, "database reader/TLS status")
    print("PASS  /health HTTP 200, PostgreSQL reader, TLS and read-only transaction")

    spec = get("/openapi.json")
    reports = ["/visits/monthly", "/visits/by-class", "/patients/cost-ranks"]
    require(all("get" in spec["paths"][path] for path in reports), "three documented GET reports")
    require("swagger-ui" in get("/docs", as_text=True).lower(), "Swagger UI")
    print("PASS  /docs and /openapi.json HTTP 200, three GET reports")
    monthly = get(reports[0])
    require(len(monthly) == 248 and sum(r["encounter_count"] for r in monthly) == 366,
            "monthly organisation groups and visits")
    require(sum(Decimal(r["total_base_encounter_cost"]) for r in monthly) == Decimal("42660.38"),
            "2026 base cost")
    january = [r for r in monthly if r["encounter_month"] == "2026-01-01"]
    january_visits = sum(r["encounter_count"] for r in january)
    require(len(january) == 20 and january_visits == 29 and get(reports[0], {"month": 1}) == january,
            "January SQL filter")
    require(get(reports[0], {"month": 12}) == [], "valid empty month")
    print(f"PASS  monthly: 248 groups, 366 visits, USD 42660.38; January: {len(january)} groups")

    grouped = get(reports[1])
    visits = sum(r["encounter_count"] for r in grouped)
    require(len(grouped) == 19 and visits == 5059, "full-sample groups")
    require(sum(Decimal(r["total_base_encounter_cost"]) for r in grouped) == Decimal("609964.59"), "base cost")
    ambulatory = [r for r in grouped if r["encounter_class"] == "ambulatory"]
    require(get(reports[1], {"encounter_class": "Ambulatory"}) == ambulatory and ambulatory, "class SQL filter")
    require(get(reports[1], {"encounter_class": "no-such-visit-class"}) == [], "valid empty class")
    print("PASS  class: 19 groups, 5059 visits, USD 609964.59; class filter and empty result")

    ranked = get(reports[2])
    require(len(ranked) == 340 and len({r["organization_id"] for r in ranked}) == 232, "ranked pairs")
    require(get(reports[2], {"top": 1}) == [r for r in ranked if r["cost_rank"] == 1], "rank filter and ties")
    org = Counter(r["organization_id"] for r in ranked).most_common(1)[0][0]
    expected = [r for r in ranked if r["organization_id"] == org and r["cost_rank"] <= 2]
    require(get(reports[2], {"organization_id": org, "top": 2}) == expected, "organisation and rank filters")
    print("PASS  ranking: 340 patient/organisation pairs, 232 organisations; rank and UUID filters")

    for path, params in [(reports[0], {"month": 13}), (reports[0], {"month": "June"}),
                         (reports[1], {"encounter_class": " "}), (reports[1], {"encounter_class": "\x00"}),
                         (reports[2], {"top": 4}),
                         (reports[2], {"organization_id": "invalid"})]:
        require("detail" in get(path, params, status=422), "validation error body")
    get("/missing-route", status=404)
    get(reports[0], method="POST", status=405)
    print("PASS  OpenAPI, Swagger, input validation, unknown route and read-only HTTP methods")
    return {"jan_groups": len(january), "jan_visits": january_visits, "visits": visits, "pairs": len(ranked)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--update-readme", action="store_true",
                        help="Record the public HTTPS URL and results only after all checks pass.")
    args = parser.parse_args()
    try:
        origin = public_origin(args.base_url) if args.update_readme else args.base_url
        results = check(origin, direct=args.update_readme)
        if args.update_readme:
            record_result(origin, results)
    except (OSError, URLError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"FAILED: {type(exc).__name__}. Check the URL, service logs and responses.") from None
