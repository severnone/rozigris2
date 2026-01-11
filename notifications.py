"""
Система уведомлений модуля Giveaways
"""
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from bot import bot
from config import SUPPORT_CHAT_URL
from logger import logger

from .db import get_participants, get_winners
from .models import Giveaway, GiveawayPrizeType
from .prize_distribution import send_loser_notifications, send_winner_notification
from .texts import (
    NOTIFICATION_LOSER,
    NOTIFICATION_START,
    PRIZE_INFO_BALANCE,
    PRIZE_INFO_CUSTOM,
    PRIZE_INFO_SUBSCRIPTION,
)


async def send_start_notification(session: AsyncSession, giveaway: Giveaway) -> int:
    """Отправить уведомление о начале розыгрыша всем участникам"""
    try:
        participants = await get_participants(session, giveaway.id)
        
        # Формируем информацию о призе
        if giveaway.prize_type == GiveawayPrizeType.BALANCE:
            prize_info = PRIZE_INFO_BALANCE.format(amount=giveaway.prize_value)
        elif giveaway.prize_type == GiveawayPrizeType.SUBSCRIPTION_DAYS:
            prize_info = PRIZE_INFO_SUBSCRIPTION.format(days=giveaway.prize_value)
        else:
            prize_info = PRIZE_INFO_CUSTOM.format(text=giveaway.prize_value)
        
        text = NOTIFICATION_START.format(
            title=giveaway.title,
            description=giveaway.description or "",
            prize_info=prize_info,
            end_at=giveaway.end_at.strftime("%d.%m.%Y %H:%M"),
        )
        
        sent_count = 0
        for participant in participants:
            try:
                await bot.send_message(participant.tg_id, text)
                sent_count += 1
            except Exception as e:
                logger.warning(f"[Giveaways] Не удалось отправить уведомление о начале {participant.tg_id}: {e}")
        
        logger.info(f"[Giveaways] ✅ Отправлено {sent_count} уведомлений о начале розыгрыша")
        return sent_count
    except Exception as e:
        logger.error(f"[Giveaways] ❌ Ошибка при отправке уведомлений о начале: {e}")
        return 0


async def send_completion_notifications(session: AsyncSession, giveaway: Giveaway) -> tuple[int, int]:
    """Отправить уведомления победителям и проигравшим"""
    try:
        winners = await get_winners(session, giveaway.id)
        winner_tg_ids = {w.tg_id for w in winners}
        
        # Отправляем уведомления победителям
        winner_count = 0
        for winner in winners:
            if await send_winner_notification(winner, giveaway):
                winner_count += 1
        
        # Отправляем уведомления проигравшим
        loser_count = await send_loser_notifications(session, giveaway, winner_tg_ids)
        
        logger.info(f"[Giveaways] ✅ Отправлено {winner_count} уведомлений победителям и {loser_count} проигравшим")
        return winner_count, loser_count
    except Exception as e:
        logger.error(f"[Giveaways] ❌ Ошибка при отправке уведомлений о завершении: {e}")
        return 0, 0
