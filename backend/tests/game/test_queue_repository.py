import pytest
from app.core import room_rep
from app.config import settings
from app.schemas import CreatePlayer, MapLocation, StreetViewLocation

async def test_game_create(mocker, fake_redis):
    players = [
        CreatePlayer(firebase_uid='1', team='red'),
        CreatePlayer(firebase_uid='2', team='blue'),
    ]
    loc = StreetViewLocation(lat=46.3, lng=46.4, heading=269)
    mocker.patch('app.core.room_repository.get_random_location', return_value=loc)
    game_key = await room_rep.create_game(players)
    game = await room_rep.get_game(game_key)
    assert game.pk == game_key
    assert game.target == loc
    assert await fake_redis.ttl(game.key()) == settings.gameroom_expiry_time

async def test_game_create_not_enough_players():
    players = [
        CreatePlayer(firebase_uid='1', team='red'),
    ]
    with pytest.raises(ValueError):
        await room_rep.create_game(players)


async def test_game_create_no_unique_teams():
    players = [
        CreatePlayer(firebase_uid='1', team='red'),
        CreatePlayer(firebase_uid='2', team='red'),
    ]
    with pytest.raises(ValueError):
        await room_rep.create_game(players)

async def test_set_team_health(test_game_room):
    game_key = test_game_room.pk
    team = await room_rep.get_team(game_key, 'red')
    assert team.health == settings.starting_player_health
    await room_rep.set_team_health(game_key, 'red', 2000)
    team = await room_rep.get_team(game_key, 'red')
    assert team.health == 2000

async def test_move_next_round(test_game_room, mocker):
    game_key = test_game_room.pk
    game = await room_rep.get_game(game_key)
    player = game.players[0]
    await room_rep.set_guess(game_key, player.firebase_uid, MapLocation(lat=12, lng=15))
    assert game.round == 1
    assert game.target == test_game_room.target
    loc = StreetViewLocation(lat=15, lng=16, heading=120)
    mocker.patch('app.core.room_repository.get_random_location', return_value=loc)
    await room_rep.move_next_round(game_key)
    game = await room_rep.get_game(game_key)
    assert game.round == 2
    assert game.target == loc
    player = await room_rep.get_player(game_key, player.firebase_uid)
    assert player.guess is None

async def test_end_game(test_game_room):
    game_key = test_game_room.pk
    player_ids = [p.firebase_uid for p in test_game_room.players]
    assert await room_rep.get_game(game_key) is not None
    await room_rep.end_game(game_key)
    assert await room_rep.get_game(game_key) is None
    for p in player_ids:
        assert await room_rep.get_player(game_key, p) is None

async def test_update_game_expiry(test_game_room, fake_redis):
    game_key = test_game_room.pk
    assert await fake_redis.ttl(test_game_room.key()) == settings.gameroom_expiry_time
    await fake_redis.expire(test_game_room.key(), 200)
    await room_rep.update_game_expiry(game_key)
    assert await fake_redis.ttl(test_game_room.key()) == settings.gameroom_expiry_time
