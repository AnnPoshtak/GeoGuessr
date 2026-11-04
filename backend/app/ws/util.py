from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.core import game_room
from app.db import SessionLocal
from app.schemas import FullPlayerDataSchema, UserPublicSchema
from app.models import UserModel
from app.core.scheduler import scheduler
import datetime
from apscheduler.job import Job
from apscheduler.jobstores.base import JobLookupError
from app.dependencies import get_user, get_current_user
from app.schemas import UserPublicSchema
from app.ws import sio
from app.config import logger

async def get_user_by_sid(sid: str, namespace: str) -> UserModel | None:
    data = await sio.get_session(sid, namespace=namespace)
    if not data or not data['firebase_uid']:
        return
    async with SessionLocal() as session:
        user = await get_user(data['firebase_uid'], session)
    return user

async def save_user_session(sid: str, auth: dict, namespace: str) -> UserModel | None:
    try:
        async with SessionLocal() as session:
            user = await get_current_user(auth["token"], session)
        data = UserPublicSchema.model_validate(user).model_dump()
        await sio.save_session(sid, data, namespace=namespace)
        return user
    except Exception as e:
        logger.error(f'Could not save user session: {e}')
        return

async def join_game(sid: str, player_id: int, game_key: str, namespace: str):
    if not game_key:
        return
    await sio.enter_room(sid, game_key, namespace=namespace)
    await game_room.join_game(player_id, game_key)
    await sio.emit('game_joined', {
        'game_key': game_key
    }, to=game_key, namespace=namespace)

async def join_game_currently_in(sid: str, namespace: str) -> bool:
    '''Return True if user joined the game'''
    current_user: UserModel | None = await get_user_by_sid(sid, namespace)
    if not current_user:
        return False

    game_key = await game_room.get_current_game(current_user.firebase_uid)
    if not game_key:
        return False

    await join_game(sid, current_user.firebase_uid, game_key, namespace)
    player = await game_room.get_player(game_key, current_user.firebase_uid)
    safe_remove_job(f'send_disconnect_event:{current_user.firebase_uid}')

    if player:
        team = player.team
        if team:
            record_job_name = f"record_technical_defeat:{game_key}:{team}"
            if scheduler.get_job(record_job_name):
                await sio.emit(
                    'record_defeat_cancelled',
                    to=game_key,
                    namespace=namespace
                )
            safe_remove_job(record_job_name)
            await game_room.set_is_connected(game_key, current_user.firebase_uid, True)

    return True

async def get_full_player_data(game_key: str, player_id: int) -> dict:
    async with SessionLocal() as session:
        u = await session.scalar(
            select(UserModel)
            .where(UserModel.firebase_uid == player_id)
            .options(selectinload(UserModel.stats))
        )
    player = await game_room.get_player(game_key, player_id)
    player_data = player.model_dump(mode='json')
    player_data.update(UserPublicSchema.model_validate(u).model_dump())
    return FullPlayerDataSchema.model_validate(player_data).model_dump(mode='json')

def safe_remove_job(job_name: str) -> None:
    if scheduler.get_job(job_name):
        try:
            scheduler.remove_job(job_name)
        except JobLookupError as e:
            logger.info(f'An error occured when trying to remove job {job_name}: {e}', exc_info=False)

def get_job_seconds_left(job: Job) -> int | None:
    if not job:
        return
    run_time = job.next_run_time.replace(tzinfo=datetime.timezone.utc)
    seconds = round((run_time - datetime.datetime.now(tz=datetime.timezone.utc)).total_seconds())
    return seconds
