import pytest
from backend.tests.client import TestClient, authenticate
from backend.app.main import create_app

@pytest.fixture
def app(tmp_path):
    return create_app(f"sqlite:///{tmp_path / 'acceptance.db'}")

@pytest.fixture
def client(app):
    with TestClient(app) as client:
        authenticate(client)
        yield client
