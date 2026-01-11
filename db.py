"""
Функции работы с БД для модуля Giveaways
"""
import random
import string
from datetime import datetime

from sqlalchemy import and_, delete, desc, func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import Key, Referral, User
from logger import logger

from .models import Giveaway, GiveawayParticipant, GiveawayWinner, GiveawayType


# ==================== Giveaway ====================

async def create_giveaway(
    session: AsyncSession,
    title: str,
    description: str,
    giveaway_type: str,
    prize_type: str,
    prize_value: str,
    winners_count: int,
    start_at: datetime,
    end_at: datetime,
) -> Giveaway | None:
    """Создать розыгрыш"""
    try:
        giveaway = Giveaway(
            title=title,
            description=description,
            giveaway_type=giveaway_type,
            prize_type=prize_type,
            prize_value=prize_value,
            winners_count=winners_count,
            start_at=start_at,
            end_at=end_at,
            is_active=True,
            is_completed=False,
            winners_selected=False,
            prizes_distributed=False,
        )
        session.add(giveaway)
        await session.commit()
        await session.refresh(giveaway)
        logger.info(f"[Giveaways] ✅ Создан розыгрыш: {giveaway.id} - {title}")
        return giveaway
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"[Giveaways] ❌ Ошибка при создании розыгрыша: {e}")
        return None


async def get_giveaway(session: AsyncSession, giveaway_id: int) -> Giveaway | None:
    """Получить розыгрыш по ID"""
    result = await session.execute(select(Giveaway).where(Giveaway.id == giveaway_id))
    return result.scalar_one_or_none()


async def get_all_giveaways(session: AsyncSession, include_completed: bool = True) -> list[Giveaway]:
    """Получить все розыгрыши"""
    stmt = select(Giveaway)
    if not include_completed:
        stmt = stmt.where(Giveaway.is_completed == False)
    stmt = stmt.order_by(desc(Giveaway.created_at))
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def update_giveaway_status(session: AsyncSession, giveaway_id: int, **kwargs) -> bool:
    """Обновить статус розыгрыша"""
    try:
        await session.execute(update(Giveaway).where(Giveaway.id == giveaway_id).values(**kwargs))
        await session.commit()
        return True
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"[Giveaways] ❌ Ошибка при обновлении статуса розыгрыша {giveaway_id}: {e}")
        return False


# ==================== GiveawayParticipant ====================

async def get_participants_count(session: AsyncSession, giveaway_id: int) -> int:
    """Получить количество участников розыгрыша"""
    result = await session.execute(
        select(func.count()).select_from(GiveawayParticipant).where(GiveawayParticipant.giveaway_id == giveaway_id)
    )
    return result.scalar() or 0


async def get_participants(session: AsyncSession, giveaway_id: int) -> list[GiveawayParticipant]:
    """Получить список участников розыгрыша"""
    result = await session.execute(
        select(GiveawayParticipant).where(GiveawayParticipant.giveaway_id == giveaway_id)
    )
    return list(result.scalars().all())


async def update_participants_for_all_users(session: AsyncSession, giveaway_id: int) -> int:
    """Обновить список участников для типа 'all_users'"""
    try:
        # Получаем всех пользователей
        users_result = await session.execute(select(User.tg_id))
        all_user_ids = {row[0] for row in users_result.all()}
        
        # Получаем текущих участников
        participants_result = await session.execute(
            select(GiveawayParticipant.tg_id).where(GiveawayParticipant.giveaway_id == giveaway_id)
        )
        current_participant_ids = {row[0] for row in participants_result.all()}
        
        # Добавляем новых участников
        new_participants = all_user_ids - current_participant_ids
        for tg_id in new_participants:
            participant = GiveawayParticipant(giveaway_id=giveaway_id, tg_id=tg_id)
            session.add(participant)
        
        await session.commit()
        logger.info(f"[Giveaways] Обновлены участники розыгрыша {giveaway_id}: добавлено {len(new_participants)}")
        return len(new_participants)
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"[Giveaways] ❌ Ошибка при обновлении участников: {e}")
        return 0


async def update_participants_for_active_subscription(session: AsyncSession, giveaway_id: int) -> int:
    """Обновить список участников для типа 'active_subscription'"""
    try:
        current_time_ms = int(datetime.utcnow().timestamp() * 1000)
        
        # Получаем пользователей с активной подпиской
        active_users_result = await session.execute(
            select(Key.tg_id).where(Key.expiry_time > current_time_ms).distinct()
        )
        active_user_ids = {row[0] for row in active_users_result.all()}
        
        # Получаем текущих участников
        participants_result = await session.execute(
            select(GiveawayParticipant.tg_id).where(GiveawayParticipant.giveaway_id == giveaway_id)
        )
        current_participant_ids = {row[0] for row in participants_result.all()}
        
        # Добавляем новых участников (не удаляем старых, как указано в требованиях)
        new_participants = active_user_ids - current_participant_ids
        for tg_id in new_participants:
            participant = GiveawayParticipant(giveaway_id=giveaway_id, tg_id=tg_id)
            session.add(participant)
        
        await session.commit()
        logger.info(f"[Giveaways] Обновлены участники розыгрыша {giveaway_id}: добавлено {len(new_participants)}")
        return len(new_participants)
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"[Giveaways] ❌ Ошибка при обновлении участников: {e}")
        return 0


async def update_participants_for_top_referrals(
    session: AsyncSession, giveaway_id: int, referrals_start_count: dict[int, int] | None = None
) -> int:
    """Обновить список участников для типа 'top_referrals'"""
    try:
        # Получаем всех пользователей, у которых есть рефералы
        referrals_result = await session.execute(
            select(Referral.referrer_tg_id, func.count().label("count"))
            .group_by(Referral.referrer_tg_id)
        )
        user_referrals = {row[0]: row[1] for row in referrals_result.all()}
        
        # Получаем текущих участников
        participants_result = await session.execute(
            select(GiveawayParticipant.tg_id, GiveawayParticipant.referrals_count).where(
                GiveawayParticipant.giveaway_id == giveaway_id
            )
        )
        current_participants = {row[0]: row[1] for row in participants_result.all()}
        
        # Обновляем количество рефералов для существующих участников
        updated_count = 0
        for tg_id, referrals_count in user_referrals.items():
            if tg_id in current_participants:
                # Обновляем количество рефералов
                await session.execute(
                    update(GiveawayParticipant)
                    .where(
                        and_(
                            GiveawayParticipant.giveaway_id == giveaway_id,
                            GiveawayParticipant.tg_id == tg_id,
                        )
                    )
                    .values(referrals_count=referrals_count)
                )
                updated_count += 1
            else:
                # Добавляем нового участника
                participant = GiveawayParticipant(
                    giveaway_id=giveaway_id, tg_id=tg_id, referrals_count=referrals_count
                )
                session.add(participant)
                updated_count += 1
        
        await session.commit()
        logger.info(f"[Giveaways] Обновлены участники розыгрыша {giveaway_id}: обновлено {updated_count}")
        return updated_count
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"[Giveaways] ❌ Ошибка при обновлении участников: {e}")
        return 0


# ==================== GiveawayWinner ====================

async def select_winners(session: AsyncSession, giveaway_id: int) -> list[GiveawayWinner] | None:
    """Выбрать победителей розыгрыша"""
    try:
        giveaway = await get_giveaway(session, giveaway_id)
        if not giveaway:
            return None
        
        participants = await get_participants(session, giveaway_id)
        if not participants:
            logger.warning(f"[Giveaways] Нет участников для розыгрыша {giveaway_id}")
            return []
        
        winners_count = min(giveaway.winners_count, len(participants))
        
        if giveaway.giveaway_type == GiveawayType.TOP_REFERRALS:
            # Сортируем по количеству рефералов (по убыванию)
            sorted_participants = sorted(participants, key=lambda p: p.referrals_count, reverse=True)
            selected_participants = sorted_participants[:winners_count]
        else:
            # Случайный выбор
            selected_participants = random.sample(participants, winners_count)
        
        # Удаляем старых победителей (если был реролл)
        await session.execute(
            delete(GiveawayWinner).where(GiveawayWinner.giveaway_id == giveaway_id)
        )
        await session.commit()
        
        # Создаём новых победителей
        winners = []
        for place, participant in enumerate(selected_participants, start=1):
            winner = GiveawayWinner(
                giveaway_id=giveaway_id, tg_id=participant.tg_id, place=place
            )
            session.add(winner)
            winners.append(winner)
        
        await session.commit()
        
        # Обновляем статус розыгрыша
        await update_giveaway_status(session, giveaway_id, winners_selected=True)
        
        logger.info(f"[Giveaways] ✅ Выбраны победители розыгрыша {giveaway_id}: {len(winners)}")
        return winners
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"[Giveaways] ❌ Ошибка при выборе победителей: {e}")
        return None


async def get_winners(session: AsyncSession, giveaway_id: int) -> list[GiveawayWinner]:
    """Получить список победителей розыгрыша"""
    result = await session.execute(
        select(GiveawayWinner)
        .where(GiveawayWinner.giveaway_id == giveaway_id)
        .order_by(GiveawayWinner.place)
    )
    return list(result.scalars().all())


async def reroll_winner(session: AsyncSession, giveaway_id: int, place: int) -> GiveawayWinner | None:
    """Реролл победителя на определённом месте"""
    try:
        giveaway = await get_giveaway(session, giveaway_id)
        if not giveaway:
            return None
        
        # Получаем текущего победителя на этом месте
        old_winner_result = await session.execute(
            select(GiveawayWinner).where(
                and_(GiveawayWinner.giveaway_id == giveaway_id, GiveawayWinner.place == place)
            )
        )
        old_winner = old_winner_result.scalar_one_or_none()
        if not old_winner:
            return None
        
        # Получаем всех участников
        participants = await get_participants(session, giveaway_id)
        
        # Получаем всех текущих победителей (кроме того, кого рероллим)
        existing_winners_result = await session.execute(
            select(GiveawayWinner.tg_id).where(
                and_(
                    GiveawayWinner.giveaway_id == giveaway_id,
                    GiveawayWinner.place != place,
                )
            )
        )
        existing_winner_ids = {row[0] for row in existing_winners_result.all()}
        
        # Исключаем существующих победителей из участников
        available_participants = [p for p in participants if p.tg_id not in existing_winner_ids]
        
        if not available_participants:
            return None
        
        # Выбираем нового победителя
        if giveaway.giveaway_type == GiveawayType.TOP_REFERRALS:
            sorted_participants = sorted(available_participants, key=lambda p: p.referrals_count, reverse=True)
            new_participant = sorted_participants[0]
        else:
            new_participant = random.choice(available_participants)
        
        # Удаляем старого победителя
        await session.delete(old_winner)
        
        # Создаём нового победителя
        new_winner = GiveawayWinner(giveaway_id=giveaway_id, tg_id=new_participant.tg_id, place=place)
        session.add(new_winner)
        
        await session.commit()
        logger.info(f"[Giveaways] ✅ Реролл победителя розыгрыша {giveaway_id}, место {place}")
        return new_winner
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"[Giveaways] ❌ Ошибка при реролле победителя: {e}")
        return None
