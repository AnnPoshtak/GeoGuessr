from app import app
import pytest
from fastapi.testclient import TestClient
from app.config import settings
from app.core import queue_rep
from app.models import BaseModel, GameRoom, Player, Team
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
import pytest_asyncio
import fakeredis
import json
import re
import redis
from typing import Generator, Any
from itsdangerous import TimestampSigner
from base64 import b64encode
from sqlalchemy.ext.asyncio import AsyncSession

class FakeRedis(fakeredis.aioredis.FakeRedis):
    models = {model.Meta.index_name: model for model in (GameRoom, Player, Team)}
    tag_expression = re.compile(r'@([\w.]+):\{([^}]*)\}')

    async def execute_command(self, *args, **options):
        command = args[0].decode() if isinstance(args[0], bytes) else str(args[0])
        command_name = command.split()[0].lower()
        if command_name == 'ft.search':
            return await self._search(args[1:])
        if command_name in ('ft.create', 'ft.dropindex'):
            return True
        if command_name == 'ft.info':
            raise redis.ResponseError('Unknown index name')
        return await super().execute_command(*args, **options)

    async def _search(self, args):
        index_name = args[0].decode() if isinstance(args[0], bytes) else str(args[0])
        query = args[1].decode() if isinstance(args[1], bytes) else str(args[1])
        model = self.models.get(index_name)
        if model is None:
            return [0]
        conditions = self.tag_expression.findall(query)
        keys = await super().keys(f'{model.make_key("")}*')
        documents = []
        for key in keys:
            document = await super().json().get(key)
            if all(str(document.get(field)) == value for field, value in conditions):
                documents.append((key, document))
        result = [len(documents)]
        for key, document in documents:
            result += [key, ['$', json.dumps(document)]]
        return result

@pytest.fixture(scope='session')
def create_session_cookie():
    def _create_cookie(data) -> str:
        signer = TimestampSigner(str(settings.SECRET_KEY))
        
        return signer.sign(
            b64encode(json.dumps(data).encode('utf-8')),
        ).decode('utf-8')
    return _create_cookie

@pytest.fixture(scope='session')
def test_engine():
    TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

    engine = create_async_engine(
        TEST_DATABASE_URL,
    )
    return engine

@pytest.fixture(scope='session')
def testing_session_factory(test_engine) -> Generator[AsyncSession, Any, Any]:
    AsyncTestingSessionLocal = async_sessionmaker(bind=test_engine, expire_on_commit=False)
    yield AsyncTestingSessionLocal

@pytest.fixture(scope='function')
def client() -> Generator[TestClient, Any, Any]:
    with TestClient(app) as c:
        yield c

@pytest.fixture(scope='session')
def create_factory(testing_session_factory):
    async def _create(factory_class, **kwargs):
        async with testing_session_factory() as session:
            obj = factory_class.build(**kwargs)
            session.add(obj)
            await session.commit()
            return obj

    return _create

@pytest_asyncio.fixture
async def u(create_factory):
    from app.factories import UserFactory

    return await create_factory(
        UserFactory,
        firebase_uid='test-user',
        email='test@example.com',
        username='Test User',
    )

@pytest_asyncio.fixture(scope='function', autouse=True)
async def fake_redis(monkeypatch):
    fake_redis = FakeRedis(decode_responses=True)
    monkeypatch.setattr("app.core.redis", fake_redis)
    monkeypatch.setattr(queue_rep, "redis", fake_redis)
    for model in (GameRoom, Player, Team):
        monkeypatch.setattr(model._meta, "database", fake_redis)
    yield fake_redis

@pytest_asyncio.fixture(autouse=True)
async def reset_db(test_engine):
    # Setups db and drops it after each test, so tests can run in isolation
    async with test_engine.begin() as conn:
        await conn.run_sync(BaseModel.metadata.drop_all)
        await conn.run_sync(BaseModel.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(BaseModel.metadata.drop_all)
