import pytest
from httpx import ASGITransport, AsyncClient

from src.app import create_app
from src.config import Settings
from src.storage import Store


@pytest.fixture
def settings(tmp_path):
    return Settings(
        _env_file=None,
        app_access_code="classroom-access-code",
        session_secret="test-secret-that-is-more-than-32-chars",
        cookie_secure=False,
        checkpoint_db=str(tmp_path / "runs.db"),
        openai_api_key="",
    )


@pytest.fixture
async def client(settings):
    app = create_app(settings)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
        yield client


@pytest.fixture
async def signed(client):
    r = await client.post("/api/login", json={"code": "classroom-access-code"})
    assert r.status_code == 200
    return client


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "storage.db")
