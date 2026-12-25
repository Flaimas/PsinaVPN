from loguru import logger
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker

from src.database.repositories.user import UserRepository


async def warm_up_banned_users_cache(
    redis_client: Redis, session_factory: async_sessionmaker
):
    try:
        async with session_factory() as session:
            banned_users = await UserRepository(session).get_banned_tg_user_ids()
        async with redis_client.pipeline(transaction=True) as pipe:
            pipe.delete("banned_users")
            if banned_users:
                pipe.sadd("banned_users", *(str(uid) for uid in banned_users))
            await pipe.execute()

    except Exception:  # noqa: BLE001
        logger.exception("Не удалось прогреть кэш забаненных пользователей.")
