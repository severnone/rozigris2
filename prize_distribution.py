"""
Логика выдачи призов розыгрышей
"""
import secrets
import string
from datetime import datetime

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from bot import bot
from config import SUPPORT_CHAT_URL
from database import create_coupon
from database.coupons import get_coupon_by_code
from database.models import User
from database.users import update_balance
from logger import logger

from .models import Giveaway, GiveawayWinner, GiveawayPrizeType
from .texts import PRIZE_DETAILS_BALANCE, PRIZE_DETAILS_CUSTOM, PRIZE_DETAILS_SUBSCRIPTION


async def generate_coupon_code() -> str:
    """Генерирует уникальный код купона"""
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(12))


async def distribute_prize(session: AsyncSession, giveaway: Giveaway, winner: GiveawayWinner) -> bool:
    """Выдать приз победителю"""
    try:
        if giveaway.prize_type == GiveawayPrizeType.BALANCE:
            # Выдача баланса
            amount = float(giveaway.prize_value)
            await update_balance(session, winner.tg_id, amount)
            await session.execute(
                update(GiveawayWinner)
                .where(GiveawayWinner.id == winner.id)
                .values(balance_added=True, prize_distributed=True, prize_distributed_at=datetime.utcnow())
            )
            await session.commit()
            logger.info(f"[Giveaways] ✅ Выдан баланс {amount} пользователю {winner.tg_id}")
            return True
        
        elif giveaway.prize_type == GiveawayPrizeType.SUBSCRIPTION_DAYS:
            # Выдача дней подписки через купон
            days = int(giveaway.prize_value)
            coupon_code = await generate_coupon_code()
            
            # Проверяем уникальность кода
            max_attempts = 10
            for _ in range(max_attempts):
                existing = await get_coupon_by_code(session, coupon_code)
                if not existing:
                    break
                coupon_code = await generate_coupon_code()
            else:
                logger.error(f"[Giveaways] ❌ Не удалось сгенерировать уникальный код купона")
                return False
            
            # Создаём купон
            success = await create_coupon(session, coupon_code, amount=0, usage_limit=1, days=days)
            if not success:
                logger.error(f"[Giveaways] ❌ Не удалось создать купон {coupon_code}")
                return False
            
            # Обновляем победителя
            await session.execute(
                update(GiveawayWinner)
                .where(GiveawayWinner.id == winner.id)
                .values(coupon_code=coupon_code, prize_distributed=True, prize_distributed_at=datetime.utcnow())
            )
            await session.commit()
            logger.info(f"[Giveaways] ✅ Создан купон {coupon_code} для пользователя {winner.tg_id}")
            return True
        
        elif giveaway.prize_type == GiveawayPrizeType.CUSTOM:
            # Кастомный приз - только отправка уведомления
            await session.execute(
                update(GiveawayWinner)
                .where(GiveawayWinner.id == winner.id)
                .values(notification_sent=True, prize_distributed=True, prize_distributed_at=datetime.utcnow())
            )
            await session.commit()
            logger.info(f"[Giveaways] ✅ Отправлено уведомление о кастомном призе пользователю {winner.tg_id}")
            return True
        
        return False
    except Exception as e:
        await session.rollback()
        logger.error(f"[Giveaways] ❌ Ошибка при выдаче приза: {e}")
        return False


async def send_winner_notification(winner: GiveawayWinner, giveaway: Giveaway) -> bool:
    """Отправить уведомление победителю"""
    try:
        from .texts import NOTIFICATION_WINNER, PRIZE_INFO_BALANCE, PRIZE_INFO_SUBSCRIPTION, PRIZE_INFO_CUSTOM
        
        # Формируем информацию о призе
        if giveaway.prize_type == GiveawayPrizeType.BALANCE:
            prize_info_text = PRIZE_INFO_BALANCE.format(amount=giveaway.prize_value)
            prize_details_text = PRIZE_DETAILS_BALANCE
        elif giveaway.prize_type == GiveawayPrizeType.SUBSCRIPTION_DAYS:
            prize_info_text = PRIZE_INFO_SUBSCRIPTION.format(days=giveaway.prize_value)
            prize_details_text = PRIZE_DETAILS_SUBSCRIPTION
            if winner.coupon_code:
                prize_details_text += f"\n\n🎫 Код купона: <code>{winner.coupon_code}</code>"
        else:
            prize_info_text = PRIZE_INFO_CUSTOM.format(text=giveaway.prize_value)
            prize_details_text = PRIZE_DETAILS_CUSTOM
        
        text = NOTIFICATION_WINNER.format(
            title=giveaway.title,
            place=winner.place,
            prize_info=prize_info_text,
            prize_details=prize_details_text,
        )
        
        # Добавляем кнопку поддержки для кастомных призов
        from aiogram.types import InlineKeyboardButton
        from aiogram.utils.keyboard import InlineKeyboardBuilder
        
        keyboard = None
        if giveaway.prize_type == GiveawayPrizeType.CUSTOM and SUPPORT_CHAT_URL:
            builder = InlineKeyboardBuilder()
            builder.row(InlineKeyboardButton(text="🔧 Написать в поддержку", url=SUPPORT_CHAT_URL))
            keyboard = builder.as_markup()
        
        await bot.send_message(winner.tg_id, text, reply_markup=keyboard)
        logger.info(f"[Giveaways] ✅ Отправлено уведомление победителю {winner.tg_id}")
        return True
    except Exception as e:
        logger.error(f"[Giveaways] ❌ Ошибка при отправке уведомления победителю {winner.tg_id}: {e}")
        return False


async def send_loser_notifications(session: AsyncSession, giveaway: Giveaway, winner_tg_ids: set[int]) -> int:
    """Отправить уведомления проигравшим"""
    try:
        from .texts import NOTIFICATION_LOSER
        from .db import get_participants
        
        participants = await get_participants(session, giveaway.id)
        loser_count = 0
        
        for participant in participants:
            if participant.tg_id not in winner_tg_ids:
                try:
                    await bot.send_message(participant.tg_id, NOTIFICATION_LOSER.format(title=giveaway.title))
                    loser_count += 1
                except Exception as e:
                    logger.warning(f"[Giveaways] Не удалось отправить уведомление проигравшему {participant.tg_id}: {e}")
        
        logger.info(f"[Giveaways] ✅ Отправлено {loser_count} уведомлений проигравшим")
        return loser_count
    except Exception as e:
        logger.error(f"[Giveaways] ❌ Ошибка при отправке уведомлений проигравшим: {e}")
        return 0
