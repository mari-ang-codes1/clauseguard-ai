from io import BytesIO
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, File, HTTPException, Query, UploadFile, status
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse, Response
from sqlalchemy import delete, func, select

from app.api.deps import CurrentUser, DatabaseSession
from app.core.config import get_settings
from app.models import Contract, ContractStatus, RiskLevel
from app.schemas.contracts import (
    ContractAccepted,
    ContractDetail,
    ContractPage,
    ContractSummary,
)
from app.services.contract_report import render_markdown
from app.services.contract_service import ingest_contract, remove_pdf
from app.services.demo_generator import DEMO_FILENAME, generate_demo_pdf

router = APIRouter(prefix="/contracts", tags=["contracts"])
ContractId = Annotated[int, PathParam(ge=1, le=2_147_483_647)]


def owned_contract(db: DatabaseSession, user_id: int, contract_id: int) -> Contract:
    contract = db.scalar(
        select(Contract).where(Contract.id == contract_id, Contract.user_id == user_id)
    )
    if contract is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Contract not found.")
    return contract


@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
def upload_contract(
    user: CurrentUser, db: DatabaseSession, file: Annotated[UploadFile, File()]
) -> ContractAccepted:
    filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    filename = "".join(char for char in filename if char.isprintable()).strip()
    return ingest_contract(db, user.id, filename[:255] or "contract.pdf", file.file)


@router.post("/demo", status_code=status.HTTP_202_ACCEPTED)
def demo_contract(user: CurrentUser, db: DatabaseSession) -> ContractAccepted:
    return ingest_contract(db, user.id, DEMO_FILENAME, BytesIO(generate_demo_pdf()))


@router.get("")
def list_contracts(
    user: CurrentUser,
    db: DatabaseSession,
    status: ContractStatus | None = None,
    risk_level: RiskLevel | None = None,
    q: Annotated[str | None, Query(min_length=1, max_length=255)] = None,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ContractPage:
    filters = [Contract.user_id == user.id]
    if status is not None:
        filters.append(Contract.status == status)
    if risk_level is not None:
        filters.append(Contract.risk_level == risk_level)
    if q is not None:
        filters.append(Contract.filename.icontains(q, autoescape=True))

    total = db.scalar(select(func.count()).select_from(Contract).where(*filters))
    items = db.scalars(
        select(Contract)
        .where(*filters)
        .order_by(Contract.created_at.desc(), Contract.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return ContractPage(
        items=[ContractSummary.model_validate(item) for item in items],
        total=total or 0,
        page=page,
        page_size=page_size,
    )


@router.get("/{contract_id}", response_model=ContractDetail)
def get_contract(
    contract_id: ContractId, user: CurrentUser, db: DatabaseSession
) -> Contract:
    return owned_contract(db, user.id, contract_id)


@router.get(
    "/{contract_id}/report",
    responses={200: {"content": {"text/markdown": {}, "application/json": {}}}},
)
def export_report(
    contract_id: ContractId,
    user: CurrentUser,
    db: DatabaseSession,
    format: Literal["markdown", "json"] = "markdown",
) -> Response:
    contract = owned_contract(db, user.id, contract_id)
    if contract.status != ContractStatus.COMPLETED or contract.audit_data is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Contract report is not available."
        )

    stem = f"clauseguard-contract-{contract.id}"
    if format == "json":
        return JSONResponse(
            content={
                "contract_id": contract.id,
                "filename": contract.filename,
                **contract.audit_data,
            },
            headers={"Content-Disposition": f'attachment; filename="{stem}.json"'},
        )
    return Response(
        render_markdown(contract.filename, contract.audit_data),
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{stem}.md"'},
    )


@router.delete("/{contract_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_contract(
    contract_id: ContractId, user: CurrentUser, db: DatabaseSession
) -> Response:
    deleted = db.execute(
        delete(Contract)
        .where(Contract.id == contract_id, Contract.user_id == user.id)
        .returning(Contract.file_path)
    ).one_or_none()
    if deleted is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Contract not found.")
    db.commit()

    if deleted.file_path:
        path = Path(deleted.file_path)
        if path.resolve().is_relative_to(get_settings().upload_dir.resolve()):
            remove_pdf(path)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
