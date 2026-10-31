from unittest.mock import Mock

import pytest

from app.services import ai_analyzer


@pytest.fixture(autouse=True)
def openai_client(monkeypatch):
    """Never let a test instantiate the networked OpenAI client."""
    constructor = Mock(
        side_effect=AssertionError("Mock OpenAI before running an audit")
    )
    monkeypatch.setattr(ai_analyzer, "OpenAI", constructor)
    return constructor
