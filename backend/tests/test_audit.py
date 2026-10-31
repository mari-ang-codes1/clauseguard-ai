from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from openai import APIConnectionError, APIStatusError
from pydantic import ValidationError
from pypdf import PdfWriter
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models import Contract, ContractStatus, RiskLevel, User
from app.schemas.audit import ContractAudit
from app.services.ai_analyzer import AIAnalyzer, AuditError, RetryableAuditError
from app.services.demo_generator import generate_demo_pdf
from app.workers import tasks


@pytest.fixture
def audit():
    return ContractAudit(
        contract_type="SaaS",
        parties=["Pineglass Metrics LLC", "Mapleridge Workshop Inc."],
        expiration_date=date(2028, 1, 1),
        contract_value={"amount": 48000, "currency": "USD"},
        health_score=35,
        risk_level="HIGH",
        risky_clauses=[
            {
                "title": "Unilateral fee changes",
                "risk_level": "HIGH",
                "quote": "Provider may increase fees",
                "impact": "Customer faces unexpected fees.",
                "suggested_wording": "Increases require mutual written agreement.",
            }
        ],
    )


@pytest.fixture
def session_factory(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'worker.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    monkeypatch.setattr(tasks, "SessionLocal", factory)
    yield factory
    engine.dispose()


def create_contract(session_factory, pdf_path):
    with session_factory.begin() as session:
        contract = Contract(
            filename=pdf_path.name,
            file_path=str(pdf_path),
            owner=User(email="test@example.com", hashed_password="unused"),
        )
        session.add(contract)
        session.flush()
        return contract.id


@pytest.mark.parametrize("score", [-1, 101, 2.5])
def test_invalid_health_score(audit, score):
    with pytest.raises(ValidationError):
        ContractAudit.model_validate({**audit.model_dump(), "health_score": score})


def test_analyzer_checks_grounding(audit):
    client = Mock()
    client.responses.parse.return_value = SimpleNamespace(
        status="completed", output_parsed=audit
    )
    analyzer = AIAnalyzer(client)

    assert analyzer.analyze("Provider may\nincrease fees.") == audit
    assert client.responses.parse.call_args.kwargs["text_format"] is ContractAudit
    assert client.responses.parse.call_args.kwargs["store"] is False
    with pytest.raises(RetryableAuditError):
        analyzer.analyze("No fee increases are permitted.")


@pytest.mark.parametrize(
    ("status", "expected"),
    [(401, AuditError), (429, RetryableAuditError), (503, RetryableAuditError)],
)
def test_analyzer_classifies_openai_http_errors(status, expected):
    request = httpx.Request("POST", "https://api.openai.example/v1/responses")
    response = httpx.Response(status, request=request)
    client = Mock()
    client.responses.parse.side_effect = APIStatusError(
        "Provider message with private data", response=response, body=None
    )

    with pytest.raises(expected) as error:
        AIAnalyzer(client).analyze("Contract text")
    assert type(error.value) is expected
    assert "private data" not in str(error.value)


def test_analyzer_classifies_connection_error():
    client = Mock()
    client.responses.parse.side_effect = APIConnectionError(
        request=httpx.Request("POST", "https://api.openai.example/v1/responses")
    )
    with pytest.raises(RetryableAuditError, match="connection failed"):
        AIAnalyzer(client).analyze("Contract text")


def test_worker_rejects_pdf_without_text_before_openai(
    tmp_path, session_factory, openai_client
):
    path = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(path)
    contract_id = create_contract(session_factory, path)

    tasks.process_contract.apply(args=(contract_id,), throw=True).get()

    openai_client.assert_not_called()
    with session_factory() as session:
        contract = session.get(Contract, contract_id)
        assert contract.status == ContractStatus.FAILED
        assert (
            contract.error_message == "The contract PDF contains no extractable text."
        )


def test_worker_retries_and_persists_demo(
    tmp_path, monkeypatch, session_factory, audit
):
    pdf_path = tmp_path / "demo.pdf"
    pdf_path.write_bytes(generate_demo_pdf(date(2027, 1, 1)))
    contract_id = create_contract(session_factory, pdf_path)
    analyze = Mock(side_effect=[RetryableAuditError("Temporary error."), audit])
    monkeypatch.setattr(tasks.AIAnalyzer, "analyze", analyze)

    tasks.process_contract.apply(args=(contract_id,), throw=False).get()
    tasks.process_contract.apply(args=(contract_id,), throw=False).get()

    assert analyze.call_count == 2
    assert "Provider may increase fees" in analyze.call_args.args[0]
    with session_factory() as session:
        contract = session.get(Contract, contract_id)
        assert contract.status == ContractStatus.COMPLETED
        assert contract.health_score == 35
        assert contract.risk_level == RiskLevel.HIGH
        assert contract.expiration_date == date(2028, 1, 1)
        assert contract.audit_data == audit.model_dump(mode="json")


def test_worker_marks_corrupt_pdf_failed(tmp_path, monkeypatch, session_factory):
    pdf_path = tmp_path / "corrupt.pdf"
    pdf_path.write_bytes(b"not a PDF")
    contract_id = create_contract(session_factory, pdf_path)
    analyze = Mock()
    monkeypatch.setattr(tasks.AIAnalyzer, "analyze", analyze)

    tasks.process_contract.apply(args=(contract_id,), throw=False).get()

    analyze.assert_not_called()
    with session_factory() as session:
        contract = session.get(Contract, contract_id)
        assert contract.status == ContractStatus.FAILED
        assert contract.error_message == "The contract PDF could not be read."


def test_worker_marks_exhausted_retries_failed(tmp_path, monkeypatch, session_factory):
    pdf_path = tmp_path / "demo.pdf"
    pdf_path.write_bytes(generate_demo_pdf())
    contract_id = create_contract(session_factory, pdf_path)
    analyze = Mock(side_effect=RetryableAuditError("OpenAI temporarily unavailable."))
    monkeypatch.setattr(tasks.AIAnalyzer, "analyze", analyze)

    tasks.process_contract.apply(args=(contract_id,), throw=False).get()

    assert analyze.call_count == 4
    with session_factory() as session:
        contract = session.get(Contract, contract_id)
        assert contract.status == ContractStatus.FAILED
        assert contract.error_message == "OpenAI temporarily unavailable."
