from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import jwt
import pytest
from fastapi.testclient import TestClient
from kombu.exceptions import OperationalError
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.main as main
from app.core.config import get_settings
from app.core.database import get_db
from app.models import Contract, ContractStatus, RiskLevel
from app.schemas.audit import ContractAudit
from app.services import contract_service
from app.services.demo_generator import generate_demo_pdf
from app.workers import tasks

JWT_SECRET = "phase-three-test-only-secret-0123456789"
PASSWORD = "test-password-123"


@pytest.fixture
def api(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'api.db'}")
    factory = sessionmaker(engine, expire_on_commit=False)
    uploads = tmp_path / "uploads"
    settings = get_settings()
    monkeypatch.setattr(settings, "upload_dir", uploads)
    monkeypatch.setattr(settings, "jwt_secret_key", SecretStr(JWT_SECRET))
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(tasks, "SessionLocal", factory)

    def get_test_db():
        with factory() as session:
            yield session

    monkeypatch.setitem(main.app.dependency_overrides, get_db, get_test_db)
    dispatch = Mock(return_value=SimpleNamespace(id="celery-job"))
    monkeypatch.setattr(contract_service.process_contract, "apply_async", dispatch)
    with TestClient(main.app) as client:
        yield client, factory, uploads, dispatch
    engine.dispose()


def authenticate(client, email):
    response = client.post(
        "/api/auth/register", json={"email": email, "password": PASSWORD}
    )
    assert response.status_code == 201
    assert "hashed_password" not in response.json()
    response = client.post(
        "/api/auth/login", data={"username": email, "password": PASSWORD}
    )
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_authentication_and_cors(api):
    client, _, _, _ = api
    headers = authenticate(client, "Owner@example.com")
    assert (
        client.get("/api/auth/me", headers=headers).json()["email"]
        == "owner@example.com"
    )
    assert (
        client.post(
            "/api/auth/register",
            json={"email": "owner@example.com", "password": PASSWORD},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/auth/login", data={"username": "Owner@example.com", "password": "bad"}
        ).status_code
        == 401
    )

    now = datetime.now(UTC)
    expired = jwt.encode(
        {
            "sub": "1",
            "iat": now - timedelta(minutes=2),
            "exp": now - timedelta(minutes=1),
        },
        JWT_SECRET,
        algorithm="HS256",
    )
    response = client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {expired}"}
    )
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"

    origin = "http://localhost:5173"
    response = client.options(
        "/api/contracts/demo",
        headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
    )
    assert response.headers["Access-Control-Allow-Origin"] == origin


def test_ingestion_reports_dashboard_and_tenant_isolation(api):
    client, factory, _, dispatch = api
    owner = authenticate(client, "owner@example.com")
    outsider = authenticate(client, "other@example.com")

    def dispatch_after_commit(args, kwargs):
        with factory() as session:
            contract = session.get(Contract, args[0])
            assert contract.status == ContractStatus.PENDING
            assert kwargs["expected_file_path"] == contract.file_path
            assert Path(contract.file_path).read_bytes().startswith(b"%PDF-")
        return SimpleNamespace(id="celery-job")

    dispatch.side_effect = dispatch_after_commit
    uploaded = client.post(
        "/api/contracts/upload",
        headers=owner,
        files={"file": ("../Vendor.pdf", generate_demo_pdf(), "application/pdf")},
    )
    demo = client.post("/api/contracts/demo", headers=owner)
    assert uploaded.status_code == demo.status_code == 202
    assert demo.json()["job_id"] == "celery-job"
    contract_id = uploaded.json()["contract_id"]
    url = f"/api/contracts/{contract_id}"
    assert client.get(url + "/report", headers=owner).status_code == 409
    assert client.get(url, headers=outsider).status_code == 404
    assert client.get(url + "/report", headers=outsider).status_code == 404
    assert client.delete(url, headers=outsider).status_code == 404
    assert client.get("/api/contracts", headers=outsider).json()["total"] == 0
    assert (
        client.get("/api/dashboard/metrics", headers=outsider).json()["total_contracts"]
        == 0
    )

    expiration = (datetime.now(UTC) + timedelta(days=5)).date()
    with factory.begin() as session:
        contract = session.get(Contract, contract_id)
        pdf_path = Path(contract.file_path)
        contract.status = ContractStatus.COMPLETED
        contract.health_score = 64
        contract.risk_level = RiskLevel.HIGH
        contract.expiration_date = expiration
        contract.audit_data = {
            "contract_type": "SaaS",
            "parties": ["Vendor", "Customer"],
            "expiration_date": expiration.isoformat(),
            "contract_value": {"amount": 12000, "currency": "USD"},
            "risk_level": "HIGH",
            "health_score": 64,
            "risky_clauses": [
                {
                    "title": "Renewal",
                    "risk_level": "HIGH",
                    "quote": "Automatically renews.",
                    "impact": "Locks in the customer.",
                    "suggested_wording": "Renew by mutual agreement.",
                }
            ],
        }

    listing = client.get(
        "/api/contracts",
        headers=owner,
        params={
            "status": "COMPLETED",
            "risk_level": "HIGH",
            "q": "vendor",
            "page_size": 1,
        },
    ).json()
    assert listing["total"] == 1
    assert listing["items"][0]["filename"] == "Vendor.pdf"
    assert client.get(url, headers=owner).json()["audit_data"]["health_score"] == 64
    json_report = client.get(url + "/report?format=json", headers=owner)
    assert json_report.json()["health_score"] == 64
    assert json_report.headers["Content-Disposition"].endswith('.json"')
    markdown_report = client.get(url + "/report", headers=owner)
    assert markdown_report.headers["Content-Type"].startswith("text/markdown")
    assert "Renew by mutual agreement." in markdown_report.text

    metrics = client.get("/api/dashboard/metrics", headers=owner).json()
    assert metrics["average_health_score"] == 64
    assert metrics["risk_distribution"] == {
        "LOW": 0,
        "MEDIUM": 0,
        "HIGH": 1,
        "CRITICAL": 0,
    }
    assert metrics["upcoming_expirations"][0]["id"] == contract_id
    assert metrics["processing_rate"] == 50
    assert client.delete(url, headers=owner).status_code == 204
    assert not pdf_path.exists()


def test_invalid_upload_and_queue_failure(api):
    client, factory, uploads, dispatch = api
    headers = authenticate(client, "owner@example.com")
    invalid = client.post(
        "/api/contracts/upload",
        headers=headers,
        files={"file": ("invalid.pdf", b"not a PDF", "application/pdf")},
    )
    assert invalid.status_code == 415
    dispatch.assert_not_called()
    assert not uploads.exists()

    dispatch.side_effect = OperationalError("broker offline")
    failed = client.post("/api/contracts/demo", headers=headers)
    assert failed.status_code == 503
    with factory() as session:
        contract = session.get(Contract, failed.json()["detail"]["contract_id"])
        assert contract.status == ContractStatus.FAILED
        assert Path(contract.file_path).exists()


def test_old_job_cannot_claim_reused_contract_id(api):
    client, factory, _, dispatch = api
    headers = authenticate(client, "owner@example.com")
    first = client.post("/api/contracts/demo", headers=headers).json()
    old_kwargs = dispatch.call_args.kwargs["kwargs"]
    assert (
        client.delete(
            f"/api/contracts/{first['contract_id']}", headers=headers
        ).status_code
        == 204
    )
    second = client.post("/api/contracts/demo", headers=headers).json()
    assert second["contract_id"] == first["contract_id"]
    tasks.process_contract.run(first["contract_id"], **old_kwargs)
    with factory() as session:
        assert (
            session.get(Contract, second["contract_id"]).status
            == ContractStatus.PENDING
        )


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/auth/me"),
        ("POST", "/api/contracts/demo"),
        ("GET", "/api/contracts"),
        ("GET", "/api/contracts/1"),
        ("GET", "/api/contracts/1/report"),
        ("DELETE", "/api/contracts/1"),
        ("GET", "/api/dashboard/metrics"),
    ],
)
def test_protected_routes_require_bearer_token(api, method, path):
    client, _, _, dispatch = api
    response = client.request(method, path)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    dispatch.assert_not_called()


def test_oversized_upload_leaves_no_file_or_contract(api, monkeypatch):
    client, _, uploads, dispatch = api
    headers = authenticate(client, "owner@example.com")
    monkeypatch.setattr(contract_service, "MAX_PDF_BYTES", 16)
    response = client.post(
        "/api/contracts/upload",
        headers=headers,
        files={"file": ("large.pdf", generate_demo_pdf(), "application/pdf")},
    )

    assert response.status_code == 413
    assert list(uploads.iterdir()) == []
    assert client.get("/api/contracts", headers=headers).json()["total"] == 0
    dispatch.assert_not_called()


def test_demo_job_runs_worker_and_exports_only_to_owner(
    api, openai_client, monkeypatch
):
    client, _, _, dispatch = api
    owner = authenticate(client, "owner@example.com")
    outsider = authenticate(client, "other@example.com")
    accepted = client.post("/api/contracts/demo", headers=owner)
    assert accepted.status_code == 202
    body = accepted.json()
    assert body["status"] == "PENDING"
    args, kwargs = (
        dispatch.call_args.kwargs["args"],
        dispatch.call_args.kwargs["kwargs"],
    )
    assert args == (body["contract_id"],)
    assert body["job_id"] == "celery-job"

    audit = ContractAudit(
        contract_type="SaaS",
        parties=["Pineglass Metrics LLC", "Mapleridge Workshop Inc."],
        expiration_date=None,
        contract_value={"amount": 48_000, "currency": "USD"},
        health_score=41,
        risk_level=RiskLevel.HIGH,
        risky_clauses=[
            {
                "title": "Fee changes",
                "risk_level": "HIGH",
                "quote": "Provider may increase fees",
                "impact": "Fees are unpredictable.",
                "suggested_wording": "Require Customer approval for increases.",
            }
        ],
    )
    monkeypatch.setattr(get_settings(), "openai_api_key", SecretStr("mock"))
    sdk = Mock()
    openai_client.side_effect = None
    openai_client.return_value = nullcontext(sdk)
    sdk.responses.parse.return_value = SimpleNamespace(
        status="completed", output_parsed=audit
    )
    tasks.process_contract.apply(args=args, kwargs=kwargs, throw=True).get()

    sdk.responses.parse.assert_called_once()
    assert "Provider may increase fees" in sdk.responses.parse.call_args.kwargs["input"]
    assert sdk.responses.parse.call_args.kwargs["text_format"] is ContractAudit
    url = f"/api/contracts/{body['contract_id']}"
    detail = client.get(url, headers=owner).json()
    assert detail["status"] == "COMPLETED"
    assert detail["audit_data"] == audit.model_dump(mode="json")
    assert (
        client.get(url + "/report?format=json", headers=owner).json()["health_score"]
        == 41
    )
    assert client.get(url + "/report?format=json", headers=outsider).status_code == 404
