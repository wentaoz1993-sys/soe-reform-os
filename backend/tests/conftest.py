import pytest

from backend.app.main import create_app
from backend.tests.client import TestClient


@pytest.fixture
def pack(tmp_path, monkeypatch):
    monkeypatch.setenv("LVZHI_POINTER_FILE", str(tmp_path / "pointer"))
    monkeypatch.delenv("LVZHI_DATA_ROOT", raising=False)
    return tmp_path / "履职台"


@pytest.fixture
def client(pack):
    application = create_app(pack)
    with TestClient(application) as test_client:
        yield test_client
