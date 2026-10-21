from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models import ContractStatus, RiskLevel


class ContractSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    status: ContractStatus
    health_score: int | None
    risk_level: RiskLevel | None
    expiration_date: date | None
    created_at: datetime


class ContractDetail(ContractSummary):
    error_message: str | None
    audit_data: dict[str, Any] | None


class ContractPage(BaseModel):
    items: list[ContractSummary]
    total: int
    page: int
    page_size: int


class ContractAccepted(BaseModel):
    contract_id: int
    job_id: str
    status: ContractStatus = ContractStatus.PENDING


class DashboardMetrics(BaseModel):
    total_contracts: int
    average_health_score: float | None
    risk_distribution: dict[RiskLevel, int]
    upcoming_expirations: list[ContractSummary] = Field(
        description="Completed contracts expiring within 30 days, inclusive."
    )
    processing_rate: float = Field(
        description="Percentage of contracts that have completed or failed processing."
    )
