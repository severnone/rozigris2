"""
Инициализация таблиц БД для модуля Giveaways
"""
from database.db import engine
from database.models import Base
from logger import logger

from .models import Giveaway, GiveawayParticipant, GiveawayWinner


async def init_giveaways_db():
    """Создать таблицы модуля Giveaways"""
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("[Giveaways] ✅ Таблицы БД инициализированы")
    except Exception as e:
        logger.error(f"[Giveaways] ❌ Ошибка при инициализации таблиц БД: {e}")
        raise
