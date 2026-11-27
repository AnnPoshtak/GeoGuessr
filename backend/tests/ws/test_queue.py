import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.core.scheduler import scheduler
from app.core import room_rep, queue_rep
from app.models import Player
from app.ws.util import join_game_currently_in


@pytest.mark.asyncio
async def test_queue_join_empty(sio_client, sio_url, mocker, u):
    mocker.patch.object(queue_rep, 'join_queue', return_value=None)
    mocker.patch.object(queue_rep, 'get_queue_key', return_value='testqueue')
    
    mocker.patch.object(queue_rep, 'get_queue', return_value=[u.firebase_uid])
    mocker.patch.object(queue_rep, 'get_player_queue', return_value=None)
    mocker.patch('app.ws.util.get_current_user', return_value=u)
    await sio_client.connect(sio_url, namespace='/queue')
    await sio_client.emit('join', {
        'player_count': 2,
    })
    e = await sio_client.receive()
    assert 'queue_joined' == e[0]


@pytest.mark.asyncio
async def test_queue_join_empty_no_args(sio_client, sio_url, mocker):
    
    await sio_client.connect(sio_url, namespace='/queue')
    await sio_client.emit('join')
    resp = await sio_client.receive()
    assert resp[1] == 'Please select the queue you wish to join'


@pytest.mark.asyncio
async def test_queue_join_wrong_player_count_type(sio_client, sio_url, mocker):
    
    await sio_client.connect(sio_url, namespace='/queue')
    await sio_client.emit('join', {
        'player_count': 'string'
    })
    resp = await sio_client.receive()
    assert resp[1] == 'You have tried to join the wrong queue!'


@pytest.mark.asyncio
async def test_queue_join_wrong_player_count(sio_client, sio_url, mocker):
    
    await sio_client.connect(sio_url, namespace='/queue')
    await sio_client.emit('join', {
        'player_count': 16
    })
    resp = await sio_client.receive()
    assert resp[1] == 'You have tried to join the wrong queue!'


@pytest.mark.asyncio
async def test_queue_join_in_game(sio_client, sio_url, mocker, u):
    
    game_key = 'test'
    mocker.patch.object(room_rep, 'get_current_game', return_value=game_key)
    mocker.patch.object(room_rep, 'get_player', return_value=Player(
        firebase_uid=u.firebase_uid,
        team='test',
        is_connected=False,
    ))
    await sio_client.connect(sio_url, namespace='/queue')
    await sio_client.emit('join', {
        'player_count': 2
    })
    resp = await sio_client.receive()
    assert resp[0] == 'game_joined'
    resp = await sio_client.receive()
    assert resp[0] == 'message'
    assert resp[1] == "You can't join a queue when you are in active game"


@pytest.mark.asyncio
async def test_queue_join_non_empty(sio_client, sio_url, mocker, u):
    mocker.patch.object(queue_rep, 'join_queue', return_value='test')
    mocker.patch.object(queue_rep, 'get_queue_key', return_value='testqueue')
    
    mocker.patch.object(queue_rep, 'get_queue', return_value=[u.firebase_uid])
    mocker.patch.object(queue_rep, 'get_player_queue', return_value=None)
    await sio_client.connect(sio_url, namespace='/queue')
    await sio_client.emit('join', {
        'player_count': 2,
    })
    resp = await sio_client.receive()
    assert resp[0] == 'game_started'
    assert resp[1]['game_key'] == 'test'


@pytest.mark.asyncio
async def test_queue_join_leave(sio_client, sio_url, mocker, client):
    leave_spy = mocker.spy(queue_rep, 'leave_queue')
    
    mocker.patch.object(queue_rep, 'get_queue', return_value=[])
    mocker.patch.object(queue_rep, 'get_player_queue', return_value=None)
    await sio_client.connect(sio_url, namespace='/queue')
    await sio_client.emit('join', {'player_count': 2})
    resp = await sio_client.receive()
    assert 'queue_joined' == resp[0]
    mocker.patch.object(queue_rep, 'get_player_queue', return_value='gamequeue:2')
    await sio_client.emit('leave')
    resp = await sio_client.receive()
    assert 'queue_left' == resp[0]
    assert leave_spy.call_count == 1
    assert resp[1]['queue'] == []


@pytest.mark.asyncio
async def test_queue_leave_in_game(sio_client, sio_url, client):
    
    await sio_client.connect(sio_url, namespace='/queue')
    await sio_client.emit('leave')
    resp = await sio_client.receive()
    assert resp[1] == 'You have to be in the queue to leave it!'


@pytest.mark.asyncio
async def test_queue_leave_player_not_in_queue(sio_client, sio_url, mocker, client):
    mocker.patch.object(queue_rep, 'is_player_in_queue', return_value=False)
    
    await sio_client.connect(sio_url, namespace='/queue')
    await sio_client.emit('leave')
    resp = await sio_client.receive()
    assert resp[1] == 'You have to be in the queue to leave it!'


@pytest.mark.asyncio
async def test_queue_leave_success(sio_client, sio_url, mocker, u):
    mocker.patch.object(queue_rep, 'is_player_in_queue', return_value=False)
    mocker.patch.object(queue_rep, 'join_queue', return_value=None)
    mocker.patch.object(queue_rep, 'get_queue_key', return_value='testqueue')
    mocker.patch.object(queue_rep, 'get_queue', return_value=[u.firebase_uid])
    mocker.patch.object(queue_rep, 'get_player_queue', return_value=None)
    await sio_client.connect(sio_url, namespace='/queue')
    await sio_client.emit('join', {'player_count': 2})
    resp = await sio_client.receive()
    assert 'queue_joined' == resp[0]

    mocker.patch.object(queue_rep, 'is_player_in_queue', return_value=True)
    mocker.patch.object(queue_rep, 'get_player_queue', return_value='testqueue')
    mocker.patch.object(queue_rep, 'get_queue', return_value=[])
    await sio_client.emit('leave')
    resp = await sio_client.receive()
    assert resp[0] == 'queue_left'
    assert resp[1]['queue'] == []


@pytest.mark.asyncio
async def test_queue_quick_reconnect(sio_client, sio_url, mocker, u):
    
    mocker.patch.object(queue_rep, 'join_queue', return_value=None)
    mocker.patch.object(queue_rep, 'get_queue_key', return_value='testqueue')
    mocker.patch.object(queue_rep, 'get_queue', return_value=[u.firebase_uid])
    await sio_client.connect(sio_url, namespace='/queue')
    await sio_client.emit('join', {
        'player_count': 2
    })
    resp = await sio_client.receive()
    assert resp[0] == 'queue_joined'
    assert resp[1]['queue'] == [u.firebase_uid]

    mocker.patch.object(queue_rep, 'get_player_queue', return_value='testqueue')
    await sio_client.disconnect()
    await asyncio.sleep(0.2)
    assert scheduler.get_job(f'send_queue_leave_event:{u.firebase_uid}')
    await sio_client.connect(sio_url, namespace='/queue')
    assert not scheduler.get_job(f'send_queue_leave_event:{u.firebase_uid}')

    resp = await sio_client.receive()
    assert resp[0] == 'queue_joined'
    assert resp[1]['queue'] == [u.firebase_uid]


@pytest.mark.asyncio
async def test_join_game_currently_in_handles_missing_player(mocker):
    sid = 'sid'
    current_user = SimpleNamespace(firebase_uid='user-1')
    mocker.patch('app.ws.util.get_user_by_sid', new=AsyncMock(return_value=current_user))
    mocker.patch.object(room_rep, 'get_current_game', return_value='game-1')
    mocker.patch.object(room_rep, 'get_player', return_value=None)
    mocker.patch('app.ws.util.join_game', new=AsyncMock(return_value=None))
    mocker.patch('app.ws.util.safe_remove_job')
    mocker.patch('app.ws.util.sio.emit', new=AsyncMock(return_value=None))

    result = await join_game_currently_in(sid, '/queue')

    assert result is True
