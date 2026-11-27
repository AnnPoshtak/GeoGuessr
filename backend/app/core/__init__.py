from app.config import settings
from aredis_om import get_redis_connection

redis = get_redis_connection(url=settings.REDIS_OM_URL, decode_responses=True)

from .room_repository import GameRoomRepository
from .util import get_random_location, validate_player_count
from .queue_repository import GameQueueRepository

room_rep = GameRoomRepository()
queue_rep = GameQueueRepository(redis)

from .scheduler import scheduler