import pytest_asyncio
from app.core import room_rep
from app.schemas import CreatePlayer, StreetViewLocation

@pytest_asyncio.fixture
async def test_game_room(mocker, fake_redis):
    players = [
        CreatePlayer(firebase_uid='1', team='red'),
        CreatePlayer(firebase_uid='2', team='blue'),
    ]
    loc = StreetViewLocation(lat=46.3, lng=46.4, heading=269)
    mocker.patch('app.core.room_repository.get_random_location', return_value=loc)
    game_key = await room_rep.create_game(players)
    return await room_rep.get_game(game_key)
