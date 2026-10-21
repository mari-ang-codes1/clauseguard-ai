from pathlib import Path

from celery import Task
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from sqlalchemy import update

from app.core.database import SessionLocal
from app.models import Contract, ContractStatus
from app.services.ai_analyzer import AIAnalyzer, AuditError, RetryableAuditError
from app.workers.celery_app import celery_app

ACTIVE_STATUSES = (ContractStatus.PENDING, ContractStatus.PROCESSING)


class DocumentError(Exception):
    """The document cannot be audited."""


def extract_pdf_text(file_path: str | None) -> str:
    if not file_path:
        raise DocumentError("The contract has no PDF file.")
    try:
        with Path(file_path).open("rb") as source:
            reader = PdfReader(source)
            if reader.is_encrypted:
                raise DocumentError("The contract PDF is encrypted.")
            text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
    except (OSError, PyPdfError, ValueError, KeyError, TypeError, IndexError):
        raise DocumentError("The contract PDF could not be read.") from None
    if not text:
        raise DocumentError("The contract PDF contains no extractable text.")
    return text


def _finish_contract(contract_id: int, file_path: str | None, **values: object) -> None:
    with SessionLocal.begin() as session:
        session.execute(
            update(Contract)
            .where(
                Contract.id == contract_id,
                Contract.file_path == file_path,
                Contract.status == ContractStatus.PROCESSING,
            )
            .values(**values)
        )


@celery_app.task(bind=True, name="contracts.process", max_retries=3, ignore_result=True)
def process_contract(
    self: Task, contract_id: int, *, expected_file_path: str | None = None
) -> None:
    filters = [Contract.id == contract_id, Contract.status.in_(ACTIVE_STATUSES)]
    if expected_file_path is not None:
        filters.append(Contract.file_path == expected_file_path)

    # Release the database transaction before extracting text or calling OpenAI.
    with SessionLocal.begin() as session:
        claimed = session.execute(
            update(Contract)
            .where(*filters)
            .values(status=ContractStatus.PROCESSING, error_message=None)
            .returning(Contract.file_path)
        ).one_or_none()
        if claimed is None:
            return
        file_path = claimed.file_path

    try:
        audit = AIAnalyzer().analyze(extract_pdf_text(file_path))
    except (DocumentError, AuditError) as exc:
        if (
            isinstance(exc, RetryableAuditError)
            and self.request.retries < self.max_retries
        ):
            raise self.retry(countdown=5 * 2**self.request.retries) from None
        _finish_contract(
            contract_id, file_path, status=ContractStatus.FAILED, error_message=str(exc)
        )
        return

    _finish_contract(
        contract_id,
        file_path,
        status=ContractStatus.COMPLETED,
        health_score=audit.health_score,
        risk_level=audit.risk_level,
        expiration_date=audit.expiration_date,
        audit_data=audit.model_dump(mode="json"),
        error_message=None,
    )
