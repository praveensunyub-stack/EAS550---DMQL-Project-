import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, StringConstraints
from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

ROOT = Path(__file__).resolve().parent
READER = "eas550_reader"


def report(filename: str, selection: str):
    # Both fragments are repository code. Request values are bound at execution.
    sql = (ROOT / "sql" / filename).read_text(encoding="utf-8-sig").strip().removesuffix(";")
    return text(f"SELECT * FROM (\n{sql}\n) AS report_rows\n{selection}")


MONTHLY = report("01_organization_monthly.sql", """
    WHERE CAST(:month AS integer) IS NULL
       OR EXTRACT(MONTH FROM encounter_month) = :month
    ORDER BY encounter_month, organization_id
""")
BY_CLASS = report("02_class_cost_duration.sql", """
    WHERE CAST(:visit_class AS text) IS NULL OR encounter_class = :visit_class
    ORDER BY encounter_class, gender
""")
RANKED = report("03_patient_cost_ranking.sql", """
    WHERE cost_rank <= :top
      AND (CAST(:organization AS uuid) IS NULL OR organization_id = :organization)
    ORDER BY organization_id, cost_rank, patient_id
""")


def reader_engine():
    host = os.environ.get("APP_DB_HOST", "")
    database = os.environ.get("APP_DB_NAME", "")
    password = os.environ.get("APP_DB_PASSWORD", "")
    if not host or not database or not password or host.startswith(("/", "\\")):
        raise RuntimeError("Set APP_DB_HOST, APP_DB_NAME and APP_DB_PASSWORD for the application reader.")
    try:
        port = int(os.environ.get("APP_DB_PORT", "5432"))
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        raise RuntimeError("APP_DB_PORT must be a valid TCP port.") from None
    url = URL.create("postgresql+psycopg", username=READER, password=password,
                     host=host, port=port, database=database)
    return create_engine(
        url, hide_parameters=True, pool_pre_ping=True, pool_size=3, max_overflow=0,
        pool_timeout=5, pool_recycle=300,
        connect_args={
            "sslmode": "verify-full", "sslrootcert": os.getenv("APP_DB_ROOT_CERT") or "system",
            "connect_timeout": 5, "application_name": "eas550_visit_api",
        },
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.engine = reader_engine()
    try:
        yield
    finally:
        app.state.engine.dispose()


class MonthlyVisit(BaseModel):
    organization_id: UUID
    organization_name: str
    encounter_month: date
    encounter_count: int
    total_base_encounter_cost: Decimal


class ClassSummary(BaseModel):
    encounter_class: str
    gender: str
    encounter_count: int
    completed_duration_count: int
    total_base_encounter_cost: Decimal
    mean_base_encounter_cost: Decimal
    mean_completed_duration_minutes: Decimal | None
    after_death_encounter_count: int


class PatientRank(BaseModel):
    organization_id: UUID
    organization_name: str
    patient_id: UUID
    gender: str
    cost_rank: int
    encounter_count: int
    total_base_encounter_cost: Decimal
    after_death_encounter_count: int


class DatabaseStatus(BaseModel):
    status: str
    database: str
    role: str
    tls: bool
    read_only: bool


class ServiceError(BaseModel):
    detail: str


app = FastAPI(
    title="Synthea visit analysis", version="1.0.0", lifespan=lifespan,
    description="Explore synthetic visits by organisation, encounter class and patient cost. "
                "Costs are base encounter costs in USD. Visit length is in minutes. "
                "Try a filter in an endpoint below. An empty result is an empty list.",
    responses={503: {"model": ServiceError, "description": "The analytical database is unavailable."}},
)
VisitClass = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\x00]+$")]
UNAVAILABLE = "The analytical database is unavailable. Please try again."


@contextmanager
def connection(request: Request):
    try:
        with request.app.state.engine.connect() as conn:
            yield conn
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail=UNAVAILABLE) from None


def rows(request: Request, statement, params):
    with connection(request) as conn:
        return conn.execute(statement, params).mappings().all()


@app.get("/", include_in_schema=False)
def index():
    return RedirectResponse("/docs")


@app.get("/health", response_model=DatabaseStatus, tags=["Service"])
def health(request: Request):
    """Check the reader login, TLS, read-only transaction and access to all three mart tables."""
    with connection(request) as conn:
        result = conn.execute(text("""
            SELECT current_user AS role,
                   current_setting('transaction_read_only') = 'on' AS read_only,
                   has_table_privilege('analytics.fact_encounters', 'SELECT') AND
                   has_table_privilege('analytics.dim_patients', 'SELECT') AND
                   has_table_privilege('analytics.dim_organizations', 'SELECT') AS can_read
        """)).mappings().one()
        tls = conn.connection.driver_connection.pgconn.ssl_in_use
    if result["role"] != READER or not (tls and result["read_only"] and result["can_read"]):
        raise HTTPException(status_code=503, detail=UNAVAILABLE)
    return DatabaseStatus(status="ok", database="PostgreSQL", role=result["role"],
                          tls=tls, read_only=result["read_only"])


@app.get("/visits/monthly", response_model=list[MonthlyVisit], tags=["Reports"])
def monthly_visits(
    request: Request,
    month: Annotated[int | None, Query(ge=1, le=12, description="UTC month in 2026, from 1 to 12.")] = None,
):
    """Count visits and sum base cost for each organisation and active month in 2026."""
    return rows(request, MONTHLY, {"month": month})


@app.get("/visits/by-class", response_model=list[ClassSummary], tags=["Reports"])
def visits_by_class(
    request: Request,
    encounter_class: Annotated[VisitClass | None, Query(description="A source class such as ambulatory.")] = None,
):
    """Compare mean cost and completed duration by class and recorded gender over the full sample."""
    visit_class = encounter_class.lower() if encounter_class is not None else None
    return rows(request, BY_CLASS, {"visit_class": visit_class})


@app.get("/patients/cost-ranks", response_model=list[PatientRank], tags=["Reports"])
def patient_cost_ranks(
    request: Request,
    organization_id: Annotated[UUID | None, Query(description="Restrict the result to one organisation UUID.")] = None,
    top: Annotated[int, Query(ge=1, le=3, description="Number of distinct cost totals to keep, including ties.")] = 3,
):
    """Rank synthetic patients by cumulative base visit cost within each organisation."""
    return rows(request, RANKED, {"organization": organization_id, "top": top})
