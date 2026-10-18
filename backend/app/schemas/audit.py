from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models import RiskLevel

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class RiskyClause(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: NonEmptyText
    risk_level: RiskLevel
    quote: NonEmptyText
    impact: NonEmptyText
    suggested_wording: NonEmptyText


class ContractValue(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    amount: Annotated[float, Field(ge=0)]
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]


class ContractAudit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_type: NonEmptyText
    parties: list[NonEmptyText]
    expiration_date: date | None
    contract_value: ContractValue | None
    health_score: Annotated[int, Field(strict=True, ge=0, le=100)]
    risk_level: RiskLevel
    risky_clauses: list[RiskyClause]
