import os

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.persistence.db import Base, get_db
from app.persistence.models import User
from app.persistence.seed import seed_personas, seed_users
from app.providers.base import ProviderResult
from app.security import create_access_token


def _build_engine():
    test_db_url = os.environ.get("TEST_DATABASE_URL")
    if test_db_url:
        return create_engine(test_db_url, future=True)
    return create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )


@pytest.fixture()
def test_db():
    engine = _build_engine()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    with testing_session() as db:
        seed_personas(db)
        seed_users(db)
        yield db
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def auth_headers(test_db):
    def _headers(role: str) -> dict[str, str]:
        user = test_db.query(User).filter(User.username == role).first()
        assert user is not None, f"Seeded user '{role}' not found"
        token, _ = create_access_token(user.id, user.username, user.role)
        return {"Authorization": f"Bearer {token}"}

    return _headers


@pytest_asyncio.fixture()
async def anon_client(test_db):
    def override_get_db():
        yield test_db

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture()
async def client(test_db, auth_headers):
    """Authenticated Admin client used by functional API tests."""

    def override_get_db():
        yield test_db

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers=auth_headers("admin"),
    ) as ac:
        yield ac
    app.dependency_overrides.clear()


class StubProvider:
    """Configurable deterministic fake provider for guardrail unit tests."""

    mode = "mock"
    model = "stub-v1"

    def __init__(self, handler):
        self._handler = handler
        self.calls: list[dict] = []

    async def generate(self, role: str, messages: list[dict], scenario: str | None = None) -> ProviderResult:
        self.calls.append({"role": role, "messages": messages, "scenario": scenario})
        return await self._handler(role, messages, scenario, len(self.calls))
