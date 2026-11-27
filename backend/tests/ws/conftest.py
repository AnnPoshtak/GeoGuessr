import asyncio
from types import SimpleNamespace
from typing import AsyncGenerator
import pytest_asyncio
import pytest
import socketio
from app import socket_app
from app.core.scheduler import scheduler

@pytest_asyncio.fixture(scope='function')
async def sio_server():
    from uvicorn import Config, Server

    config = Config(
        socket_app, host='127.0.0.1', port=7777, lifespan='off',
        log_level='warning',
    )
    server = Server(config=config)
    task = asyncio.create_task(server.serve())
    loop = asyncio.get_running_loop()
    deadline = loop.time() + 10

    try:
        while not server.started:
            if task.done():
                await task
                raise RuntimeError('Socket.IO test server stopped during startup')
            if loop.time() >= deadline:
                raise RuntimeError('Socket.IO test server failed to start')
            await asyncio.sleep(0.01)
        yield server
    finally:
        server.should_exit = True
        await task


@pytest_asyncio.fixture(scope='function')
async def sio_client(sio_server, fake_redis, u, monkeypatch,
                     request) -> AsyncGenerator[socketio.AsyncClient, None]:
    import app.ws.game as game_ns
    import app.ws.queue as queue_ns
    import app.ws.util as util
    from app.ws import sio

    if 'client' in request.fixturenames:
        request.getfixturevalue('client')

    from app.core import queue_rep
    from app.models import GameRoom, Player, Team
    from tests.conftest import FakeRedis

    server_redis = FakeRedis(decode_responses=True)
    monkeypatch.setattr(queue_rep, 'redis', server_redis)
    for model in (GameRoom, Player, Team):
        monkeypatch.setattr(model._meta, 'database', server_redis)

    async def fake_save_user_session(sid, auth, namespace):
        await sio.save_session(sid, {'user': u}, namespace=namespace)
        return u

    async def fake_get_user_by_sid(sid, namespace):
        try:
            data = await sio.get_session(sid, namespace=namespace)
        except KeyError:
            return None
        return (data or {}).get('user')

    for module in (util, queue_ns, game_ns):
        monkeypatch.setattr(module, 'save_user_session', fake_save_user_session)
        monkeypatch.setattr(module, 'get_user_by_sid', fake_get_user_by_sid)

    jobs = {}

    def fake_add_job(func=None, *args, **kwargs):
        job_id = kwargs.get('id')
        job = SimpleNamespace(
            id=job_id,
            func=func,
            args=kwargs.get('args', args),
            kwargs=kwargs,
            next_run_time=kwargs.get('next_run_time'),
        )
        jobs[job_id] = job
        return job

    def fake_get_job(job_id):
        return jobs.get(job_id)

    def fake_remove_job(job_id):
        jobs.pop(job_id, None)

    monkeypatch.setattr(scheduler, 'add_job', fake_add_job)
    monkeypatch.setattr(scheduler, 'get_job', fake_get_job)
    monkeypatch.setattr(scheduler, 'remove_job', fake_remove_job)

    disconnected = asyncio.Event()

    for namespace_class in (queue_ns.QueueNamespace, game_ns.GameNamespace):
        original_on_disconnect = namespace_class.on_disconnect

        async def tracked_on_disconnect(self, sid, reason=None,
                                        _original=original_on_disconnect):
            try:
                return await _original(self, sid, reason)
            finally:
                disconnected.set()

        monkeypatch.setattr(namespace_class, 'on_disconnect', tracked_on_disconnect)

    client = socketio.AsyncSimpleClient()
    yield client
    if client.connected:
        await client.disconnect()

@pytest.fixture(scope='function')
def sio_url(sio_server):
    url = f'http://{sio_server.config.host}:{sio_server.config.port}'
    return url