from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DatabaseSession
from app.models import Contract, ContractStatus, RiskLevel
from app.schemas.contracts import ContractSummary, DashboardMetrics

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/metrics")
def metrics(user: CurrentUser, db: DatabaseSession) -> DashboardMetrics:
    owned = Contract.user_id == user.id
    completed = Contract.status == ContractStatus.COMPLETED
    total, finished, average = db.execute(
        select(
            func.count(),
            func.count().filter(
                Contract.status.in_((ContractStatus.COMPLETED, ContractStatus.FAILED))
            ),
            func.avg(Contract.health_score).filter(completed),
        )
        .select_from(Contract)
        .where(owned)
    ).one()

    distribution = dict.fromkeys(RiskLevel, 0)
    for risk, count in db.execute(
        select(Contract.risk_level, func.count())
        .where(owned, completed, Contract.risk_level.is_not(None))
        .group_by(Contract.risk_level)
    ):
        distribution[risk] = count

    today = datetime.now(UTC).date()
    expiring = db.scalars(
        select(Contract)
        .where(
            owned,
            completed,
            Contract.expiration_date.between(today, today + timedelta(days=30)),
        )
        .order_by(Contract.expiration_date, Contract.id)
    )
    return DashboardMetrics(
        total_contracts=total,
        average_health_score=round(float(average), 2) if average is not None else None,
        risk_distribution=distribution,
        upcoming_expirations=[
            ContractSummary.model_validate(item) for item in expiring
        ],
        processing_rate=round(100 * finished / total, 2) if total else 0.0,
    )
