"""
Фоновые задачи модуля Giveaways
"""
import asyncio
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from logger import logger

from .db import (
    get_all_giveaways,
    get_giveaway,
    select_winners,
    update_giveaway_status,
    update_participants_for_active_subscription,
    update_participants_for_all_users,
    update_participants_for_top_referrals,
)
from .models import GiveawayType
from .notifications import send_completion_notifications
from .settings import COMPLETION_CHECK_INTERVAL, PARTICIPANTS_UPDATE_INTERVAL


async def update_participants_loop(sessionmaker: async_sessionmaker):
    """Автоматическое обновление участников каждую минуту"""
    logger.info(f"[Giveaways] Запуск фонового обновления участников (интервал: {PARTICIPANTS_UPDATE_INTERVAL} сек)")
    
    while True:
        try:
            await asyncio.sleep(PARTICIPANTS_UPDATE_INTERVAL)
            
            async with sessionmaker() as session:
                # Получаем все активные розыгрыши
                giveaways = await get_all_giveaways(session, include_completed=False)
                
                for giveaway in giveaways:
                    if not giveaway.is_active or giveaway.is_completed:
                        continue
                    
                    try:
                        if giveaway.giveaway_type == GiveawayType.ALL_USERS:
                            await update_participants_for_all_users(session, giveaway.id)
                        elif giveaway.giveaway_type == GiveawayType.ACTIVE_SUBSCRIPTION:
                            await update_participants_for_active_subscription(session, giveaway.id)
                        elif giveaway.giveaway_type == GiveawayType.TOP_REFERRALS:
                            await update_participants_for_top_referrals(session, giveaway.id)
                    except Exception as e:
                        logger.error(f"[Giveaways] Ошибка обновления участников для розыгрыша {giveaway.id}: {e}")
                
                # Commit не нужен, так как функции update_participants_for_* уже делают commit
                
        except Exception as e:
            logger.error(f"[Giveaways] Ошибка в цикле обновления участников: {e}", exc_info=True)
            await asyncio.sleep(60)  # Повтор через минуту при ошибке


async def check_completed_giveaways_loop(sessionmaker: async_sessionmaker):
    """Автоматическое завершение розыгрышей по истечении времени"""
    logger.info(f"[Giveaways] Запуск проверки завершенных розыгрышей (интервал: {COMPLETION_CHECK_INTERVAL} сек)")
    
    while True:
        try:
            await asyncio.sleep(COMPLETION_CHECK_INTERVAL)
            
            async with sessionmaker() as session:
                now = datetime.utcnow()
                
                # Получаем все активные розыгрыши
                giveaways = await get_all_giveaways(session, include_completed=False)
                
                for giveaway in giveaways:
                    if not giveaway.is_active or giveaway.is_completed:
                        continue
                    
                    # Проверяем, истёк ли срок розыгрыша
                    if now >= giveaway.end_at:
                        try:
                            logger.info(f"[Giveaways] Автоматическое завершение розыгрыша {giveaway.id}")
                            
                            # Обновляем список участников перед завершением
                            if giveaway.giveaway_type == GiveawayType.ALL_USERS:
                                await update_participants_for_all_users(session, giveaway.id)
                            elif giveaway.giveaway_type == GiveawayType.ACTIVE_SUBSCRIPTION:
                                await update_participants_for_active_subscription(session, giveaway.id)
                            elif giveaway.giveaway_type == GiveawayType.TOP_REFERRALS:
                                await update_participants_for_top_referrals(session, giveaway.id)
                            
                            # Выбираем победителей
                            winners = await select_winners(session, giveaway.id)
                            if winners is None:
                                logger.error(f"[Giveaways] Не удалось выбрать победителей для розыгрыша {giveaway.id}")
                                continue
                            
                            # Обновляем статус (функция уже делает commit)
                            await update_giveaway_status(
                                session, giveaway.id, is_completed=True, completed_at=now
                            )
                            
                            logger.info(f"[Giveaways] ✅ Розыгрыш {giveaway.id} автоматически завершён, выбрано {len(winners)} победителей")
                            
                            # Примечание: уведомления отправляются только при ручной выдаче призов через handle_giveaway_distribute
                            
                        except Exception as e:
                            logger.error(f"[Giveaways] Ошибка автоматического завершения розыгрыша {giveaway.id}: {e}", exc_info=True)
                            await session.rollback()
                
        except Exception as e:
            logger.error(f"[Giveaways] Ошибка в цикле проверки завершенных розыгрышей: {e}", exc_info=True)
            await asyncio.sleep(60)  # Повтор через минуту при ошибке
