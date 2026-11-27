import pytest
from app.core import queue_rep, room_rep
import random


    
async def test_game_queue_join_empty(fake_redis):
    key = 'gamequeue:2'
    q = await queue_rep.get_queue(key)
    assert len(q) == 0
    await queue_rep.join_queue(1, 2)
    assert int(await fake_redis.lpop(key)) == 1
    

async def test_game_queue_join_game_start(fake_redis):
    key = 'gamequeue:2'
    await fake_redis.lpush(key, 1)
    game_key = await queue_rep.join_queue(2, 2)
    assert await fake_redis.llen(key) == 0
    assert await room_rep.get_game(game_key) is not None
    

async def test_join_queue_while_in_another_queue(fake_redis):
    key1 = 'gamequeue:4'
    await queue_rep.join_queue(1, 4)
    key2 = 'gamequeue:2'
    await queue_rep.join_queue(1, 2)
    assert await fake_redis.llen(key1) == 1
    assert await fake_redis.llen(key2) == 0

def test_form_teams(mocker):
    teams = {
        0: 'team1',
        1: 'team2',
    }
    players = [12, 17]
    mocker.patch.object(random, 'shuffle', return_value=players)
    players = queue_rep.form_teams(players, teams)
    assert len(players) == 2
    assert players[0].team == teams[0]
    assert players[1].team == teams[1]

def test_form_teams_uneven_player_count(mocker):
    teams = {
        0: 'team1',
        1: 'team2',
    }
    players = [12, 17, 6, 13, 19]
    mocker.patch.object(random, 'shuffle', return_value=players)
    players = queue_rep.form_teams(players, teams)
    assert len(players) == 5
    assert players[0].team == teams[0]
    assert players[1].team == teams[0]
    assert players[2].team == teams[0]
    assert players[3].team == teams[1]
    assert players[4].team == teams[1]

def test_form_teams_not_enough_players():
    players = [18]
    with pytest.raises(ValueError, match='At least two players are required to form teams!'):
        queue_rep.form_teams(players, {})

def test_form_teams_not_teams():
    players = [18, 19]
    with pytest.raises(ValueError, match='At least two teams have to be provided!'):
        queue_rep.form_teams(players, {})
        

async def test_leave_queue(fake_redis):
    key = 'gamequeue:2'
    await queue_rep.join_queue(1, 2)
    assert int(await fake_redis.lpop(key)) == 1
    await queue_rep.leave_queue(1, key)
    assert await fake_redis.llen(key) == 0
    

async def test_is_player_in_queue(fake_redis):
    await queue_rep.join_queue(1, 2)
    assert await queue_rep.is_player_in_queue(1)