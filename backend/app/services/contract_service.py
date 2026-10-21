import logging
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from fastapi import HTTPException, status
from kombu.exceptions import OperationalError
from redis.exceptions import RedisError
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Contract, ContractStatus
from app.schemas.contracts import ContractAccepted
from app.workers.tasks import process_contract

logger = logging.getLogger(__name__)
MAX_PDF_BYTES = 20 * 1024 * 1024
READ_SIZE = 64 * 1024


def remove_pdf(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("Could not remove stored contract PDF.", exc_info=True)


def ingest_contract(
    db: Session, user_id: int, filename: str, source: BinaryIO
) -> ContractAccepted:
    first_chunk = source.read(READ_SIZE)
    if not first_chunk.startswith(b"%PDF-"):
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "A PDF file is required."
        )

    upload_dir = get_settings().upload_dir.resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)
    path = upload_dir / f"{uuid4().hex}.pdf"
    output = path.open("xb")
    try:
        with output:
            chunk = first_chunk
            size = 0
            while chunk:
                size += len(chunk)
                if size > MAX_PDF_BYTES:
                    raise HTTPException(
                        status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "PDF exceeds 20 MiB."
                    )
                output.write(chunk)
                chunk = source.read(READ_SIZE)
        contract = Contract(user_id=user_id, filename=filename, file_path=str(path))
        db.add(contract)
        db.flush()
        contract_id = contract.id
        db.commit()
    except Exception:
        db.rollback()
        remove_pdf(path)
        raise

    try:
        job = process_contract.apply_async(
            args=(contract_id,), kwargs={"expected_file_path": str(path)}
        )
    except (OperationalError, RedisError, OSError, RuntimeError):
        logger.warning("Could not confirm dispatch for contract %s.", contract_id)
        db.execute(
            update(Contract)
            .where(
                Contract.id == contract_id,
                Contract.file_path == str(path),
                Contract.status == ContractStatus.PENDING,
            )
            .values(
                status=ContractStatus.FAILED,
                error_message="Audit queue is unavailable.",
            )
        )
        db.commit()
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "message": "Audit queue is unavailable.",
                "contract_id": contract_id,
            },
        ) from None
    return ContractAccepted(contract_id=contract_id, job_id=job.id)
