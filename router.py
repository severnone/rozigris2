"""
Роутер модуля Giveaways - обработчики Telegram
"""
import asyncio
from datetime import datetime
from math import ceil
from typing import Any

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, Message
from sqlalchemy.ext.asyncio import AsyncSession

from filters.admin import IsAdminFilter
from handlers.admin.panel.keyboard import AdminPanelCallback
from handlers.utils import edit_or_send_message
from hooks.hooks import register_hook
from logger import logger

from .db import (
    create_giveaway,
    get_all_giveaways,
    get_giveaway,
    get_participants_count,
    get_winners,
    reroll_winner,
    select_winners,
    update_giveaway_status,
    update_participants_for_active_subscription,
    update_participants_for_all_users,
    update_participants_for_top_referrals,
)
from .keyboards import (
    build_giveaway_list_kb,
    build_giveaway_type_kb,
    build_giveaway_view_kb,
    build_giveaways_menu_kb,
    build_reroll_menu_kb,
)
from .models import GiveawayType, GiveawayPrizeType
from .notifications import send_completion_notifications, send_start_notification
from .prize_distribution import distribute_prize
from .texts import (
    BTN_BACK,
    CREATE_GIVEAWAY_TITLE,
    GIVEAWAY_LIST_TITLE,
    GIVEAWAYS_MENU_TITLE,
    GIVEAWAY_STATUS_ACTIVE,
    GIVEAWAY_STATUS_COMPLETED,
    GIVEAWAY_STATUS_PRIZES_DISTRIBUTED,
    NO_GIVEAWAYS,
    PRIZE_INFO_BALANCE,
    PRIZE_INFO_CUSTOM,
    PRIZE_INFO_SUBSCRIPTION,
    WINNERS_LIST_TITLE,
)


router = Router(name="giveaways")


# ==================== ИНИЦИАЛИЗАЦИЯ БД ====================

_db_initialized = False


async def ensure_db():
    """Ленивая инициализация таблиц БД"""
    global _db_initialized
    if not _db_initialized:
        from .init_db import init_giveaways_db
        await init_giveaways_db()
        _db_initialized = True


# ==================== ХУК ДЛЯ АДМИН-ПАНЕЛИ ====================

@register_hook("admin_panel")
async def add_admin_giveaways_button(admin_role: str, **kwargs):
    """Добавляет кнопку '🎰 Розыгрыши' в админ-панель"""
    return {
        "button": InlineKeyboardButton(
            text="🎰 Розыгрыши",
            callback_data="giveaways_menu"
        )
    }


# ==================== ФОНОВЫЕ ЗАДАЧИ ====================

@router.startup()
async def on_startup(bot, dispatcher):
    """Запуск фоновых задач при старте бота"""
    try:
        from database import async_session_maker
        from .background_tasks import check_completed_giveaways_loop, update_participants_loop
        
        # Инициализируем БД
        await ensure_db()
        
        # Запускаем фоновые задачи
        asyncio.create_task(update_participants_loop(async_session_maker))
        asyncio.create_task(check_completed_giveaways_loop(async_session_maker))
        
        logger.info("[Giveaways] ✅ Модуль запущен, фоновые задачи активны")
    except Exception as e:
        logger.error(f"[Giveaways] ❌ Ошибка запуска модуля: {e}", exc_info=True)


# FSM состояния для создания розыгрыша
class GiveawayCreationState(StatesGroup):
    waiting_for_type = State()
    waiting_for_title = State()
    waiting_for_description = State()
    waiting_for_prize_type = State()
    waiting_for_prize_value = State()
    waiting_for_winners_count = State()
    waiting_for_start_at = State()
    waiting_for_end_at = State()


# ==================== МЕНЮ ====================

@router.callback_query(F.data == "giveaways_menu", IsAdminFilter())
async def handle_giveaways_menu(callback: CallbackQuery, session: AsyncSession):
    """Главное меню розыгрышей"""
    await callback.answer()
    text = GIVEAWAYS_MENU_TITLE
    kb = build_giveaways_menu_kb()
    await edit_or_send_message(callback.message, text, kb.as_markup())


# ==================== СПИСОК РОЗЫГРЫШЕЙ ====================

@router.callback_query(F.data.startswith("giveaways_list|"), IsAdminFilter())
async def handle_giveaways_list(callback: CallbackQuery, session: AsyncSession):
    """Список розыгрышей с пагинацией"""
    await callback.answer()
    
    try:
        page = int(callback.data.split("|")[1])
    except (IndexError, ValueError):
        page = 1
    
    giveaways = await get_all_giveaways(session, include_completed=True)
    per_page = 10
    total_pages = max(1, ceil(len(giveaways) / per_page))
    page = max(1, min(page, total_pages))
    
    start = (page - 1) * per_page
    end = start + per_page
    page_giveaways = giveaways[start:end]
    
    if not page_giveaways:
        text = NO_GIVEAWAYS
        kb = build_giveaways_menu_kb()
    else:
        text = GIVEAWAY_LIST_TITLE
        kb = build_giveaway_list_kb(page_giveaways, page, total_pages)
    
    await edit_or_send_message(callback.message, text, kb.as_markup())


@router.callback_query(F.data == "giveaways_list_nop", IsAdminFilter())
async def handle_giveaways_list_nop(callback: CallbackQuery):
    """Заглушка для кнопки текущей страницы"""
    await callback.answer()


# ==================== СОЗДАНИЕ РОЗЫГРЫША ====================

@router.callback_query(F.data == "giveaways_create_type", IsAdminFilter())
async def handle_create_giveaway_type(callback: CallbackQuery, state: FSMContext):
    """Выбор типа розыгрыша"""
    await callback.answer()
    await state.set_state(GiveawayCreationState.waiting_for_type)
    text = CREATE_GIVEAWAY_TITLE
    kb = build_giveaway_type_kb()
    await edit_or_send_message(callback.message, text, kb.as_markup())


@router.callback_query(F.data.startswith("giveaways_type|"), IsAdminFilter())
async def handle_giveaway_type_selected(callback: CallbackQuery, state: FSMContext):
    """Обработка выбранного типа розыгрыша"""
    await callback.answer()
    giveaway_type = callback.data.split("|")[1]
    await state.update_data(giveaway_type=giveaway_type)
    await state.set_state(GiveawayCreationState.waiting_for_title)
    
    text = "📝 <b>Введите название розыгрыша:</b>"
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=BTN_BACK, callback_data="giveaways_create_type"))
    
    await edit_or_send_message(callback.message, text, kb.as_markup())


@router.message(GiveawayCreationState.waiting_for_title, IsAdminFilter())
async def handle_giveaway_title(message: Message, state: FSMContext):
    """Обработка названия розыгрыша"""
    title = message.text.strip()
    if not title:
        await message.answer("❌ Название не может быть пустым!")
        return
    
    await state.update_data(title=title)
    await state.set_state(GiveawayCreationState.waiting_for_description)
    
    text = "📄 <b>Введите описание розыгрыша (можно оставить пустым, отправьте \"-\"):</b>"
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=BTN_BACK, callback_data="giveaways_create_type"))
    
    await message.answer(text, reply_markup=kb.as_markup())


@router.message(GiveawayCreationState.waiting_for_description, IsAdminFilter())
async def handle_giveaway_description(message: Message, state: FSMContext):
    """Обработка описания розыгрыша"""
    description = message.text.strip() if message.text.strip() != "-" else ""
    await state.update_data(description=description)
    await state.set_state(GiveawayCreationState.waiting_for_prize_type)
    
    text = "🎁 <b>Выберите тип приза:</b>\n\n💰 Баланс\n⏳ Дни подписки (через купон)\n🎁 Кастомный приз"
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="💰 Баланс", callback_data="giveaways_prize_type|balance"))
    kb.row(InlineKeyboardButton(text="⏳ Дни подписки", callback_data="giveaways_prize_type|subscription_days"))
    kb.row(InlineKeyboardButton(text="🎁 Кастомный", callback_data="giveaways_prize_type|custom"))
    kb.row(InlineKeyboardButton(text=BTN_BACK, callback_data="giveaways_create_type"))
    
    await message.answer(text, reply_markup=kb.as_markup())


@router.callback_query(F.data.startswith("giveaways_prize_type|"), IsAdminFilter())
async def handle_giveaway_prize_type(callback: CallbackQuery, state: FSMContext):
    """Обработка типа приза"""
    await callback.answer()
    prize_type = callback.data.split("|")[1]
    await state.update_data(prize_type=prize_type)
    await state.set_state(GiveawayCreationState.waiting_for_prize_value)
    
    if prize_type == "balance":
        text = "💰 <b>Введите сумму приза в рублях:</b>"
    elif prize_type == "subscription_days":
        text = "⏳ <b>Введите количество дней подписки:</b>"
    else:
        text = "🎁 <b>Введите текст кастомного приза:</b>"
    
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=BTN_BACK, callback_data="giveaways_create_type"))
    
    await edit_or_send_message(callback.message, text, kb.as_markup())


@router.message(GiveawayCreationState.waiting_for_prize_value, IsAdminFilter())
async def handle_giveaway_prize_value(message: Message, state: FSMContext):
    """Обработка значения приза"""
    data = await state.get_data()
    prize_type = data.get("prize_type")
    prize_value = message.text.strip()
    
    if prize_type in ("balance", "subscription_days"):
        try:
            value = float(prize_value) if prize_type == "balance" else int(prize_value)
            if value <= 0:
                raise ValueError
        except ValueError:
            await message.answer("❌ Введите корректное положительное число!")
            return
    
    await state.update_data(prize_value=prize_value)
    await state.set_state(GiveawayCreationState.waiting_for_winners_count)
    
    text = "👥 <b>Введите количество победителей:</b>"
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=BTN_BACK, callback_data="giveaways_create_type"))
    
    await message.answer(text, reply_markup=kb.as_markup())


@router.message(GiveawayCreationState.waiting_for_winners_count, IsAdminFilter())
async def handle_giveaway_winners_count(message: Message, state: FSMContext, session: AsyncSession):
    """Обработка количества победителей"""
    try:
        winners_count = int(message.text.strip())
        if winners_count <= 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введите корректное положительное число!")
        return
    
    await state.update_data(winners_count=winners_count)
    await state.set_state(GiveawayCreationState.waiting_for_start_at)
    
    text = "📅 <b>Введите дату и время начала (формат: ГГГГ-ММ-ДД ЧЧ:ММ):</b>\n\nПример: 2026-01-15 12:00"
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=BTN_BACK, callback_data="giveaways_create_type"))
    
    await message.answer(text, reply_markup=kb.as_markup())


@router.message(GiveawayCreationState.waiting_for_start_at, IsAdminFilter())
async def handle_giveaway_start_at(message: Message, state: FSMContext):
    """Обработка даты начала"""
    try:
        start_at = datetime.strptime(message.text.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        await message.answer("❌ Неверный формат даты! Используйте: ГГГГ-ММ-ДД ЧЧ:ММ")
        return
    
    await state.update_data(start_at=start_at)
    await state.set_state(GiveawayCreationState.waiting_for_end_at)
    
    text = "📅 <b>Введите дату и время окончания (формат: ГГГГ-ММ-ДД ЧЧ:ММ):</b>\n\nПример: 2026-01-20 12:00"
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=BTN_BACK, callback_data="giveaways_create_type"))
    
    await message.answer(text, reply_markup=kb.as_markup())


@router.message(GiveawayCreationState.waiting_for_end_at, IsAdminFilter())
async def handle_giveaway_end_at(message: Message, state: FSMContext, session: AsyncSession):
    """Обработка даты окончания и создание розыгрыша"""
    try:
        end_at = datetime.strptime(message.text.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        await message.answer("❌ Неверный формат даты! Используйте: ГГГГ-ММ-ДД ЧЧ:ММ")
        return
    
    data = await state.get_data()
    start_at = data.get("start_at")
    
    if end_at <= start_at:
        await message.answer("❌ Дата окончания должна быть позже даты начала!")
        return
    
    # Создаём розыгрыш
    giveaway = await create_giveaway(
        session=session,
        title=data["title"],
        description=data.get("description", ""),
        giveaway_type=data["giveaway_type"],
        prize_type=data["prize_type"],
        prize_value=data["prize_value"],
        winners_count=data["winners_count"],
        start_at=start_at,
        end_at=end_at,
    )
    
    if not giveaway:
        await message.answer("❌ Ошибка при создании розыгрыша!")
        await state.clear()
        return
    
    # Инициализируем участников в зависимости от типа
    if data["giveaway_type"] == GiveawayType.ALL_USERS:
        await update_participants_for_all_users(session, giveaway.id)
    elif data["giveaway_type"] == GiveawayType.ACTIVE_SUBSCRIPTION:
        await update_participants_for_active_subscription(session, giveaway.id)
    elif data["giveaway_type"] == GiveawayType.TOP_REFERRALS:
        await update_participants_for_top_referrals(session, giveaway.id)
    
    # Отправляем уведомления о начале розыгрыша
    await send_start_notification(session, giveaway)
    
    await state.clear()
    
    text = f"✅ <b>Розыгрыш создан!</b>\n\nID: {giveaway.id}\nНазвание: {giveaway.title}"
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=BTN_BACK, callback_data="giveaways_list|1"))
    
    await message.answer(text, reply_markup=kb.as_markup())


# ==================== ПРОСМОТР РОЗЫГРЫША ====================

@router.callback_query(F.data.startswith("giveaways_view|"), IsAdminFilter())
async def handle_giveaway_view(callback: CallbackQuery, session: AsyncSession):
    """Просмотр розыгрыша"""
    await callback.answer()
    
    try:
        giveaway_id = int(callback.data.split("|")[1])
    except (IndexError, ValueError):
        await callback.answer("❌ Ошибка!")
        return
    
    giveaway = await get_giveaway(session, giveaway_id)
    if not giveaway:
        await callback.answer("❌ Розыгрыш не найден!")
        return
    
    participants_count = await get_participants_count(session, giveaway_id)
    
    # Формируем информацию о типе
    type_names = {
        GiveawayType.ALL_USERS: "👥 Все пользователи",
        GiveawayType.ACTIVE_SUBSCRIPTION: "✅ С активной подпиской",
        GiveawayType.TOP_REFERRALS: "🔗 Топ рефералов",
    }
    type_name = type_names.get(giveaway.giveaway_type, giveaway.giveaway_type)
    
    # Формируем информацию о призе
    if giveaway.prize_type == GiveawayPrizeType.BALANCE:
        prize_info = PRIZE_INFO_BALANCE.format(amount=giveaway.prize_value)
    elif giveaway.prize_type == GiveawayPrizeType.SUBSCRIPTION_DAYS:
        prize_info = PRIZE_INFO_SUBSCRIPTION.format(days=giveaway.prize_value)
    else:
        prize_info = PRIZE_INFO_CUSTOM.format(text=giveaway.prize_value)
    
    # Формируем статус
    if giveaway.prizes_distributed:
        status_text = GIVEAWAY_STATUS_PRIZES_DISTRIBUTED
    elif giveaway.is_completed:
        status_text = GIVEAWAY_STATUS_COMPLETED
    else:
        status_text = GIVEAWAY_STATUS_ACTIVE
    
    text = (
        f"🎰 <b>{giveaway.title}</b>\n\n"
        f"Описание: {giveaway.description or 'Нет'}\n"
        f"Тип: {type_name}\n"
        f"Приз: {prize_info}\n"
        f"Победителей: {giveaway.winners_count}\n"
        f"Участников: {participants_count}\n"
        f"Начало: {giveaway.start_at.strftime('%d.%m.%Y %H:%M')}\n"
        f"Окончание: {giveaway.end_at.strftime('%d.%m.%Y %H:%M')}\n"
        f"Статус: {status_text}"
    )
    
    kb = build_giveaway_view_kb(
        giveaway_id, giveaway.is_completed, giveaway.winners_selected, giveaway.prizes_distributed
    )
    
    await edit_or_send_message(callback.message, text, kb.as_markup())


# ==================== ЗАВЕРШЕНИЕ РОЗЫГРЫША ====================

@router.callback_query(F.data.startswith("giveaways_complete|"), IsAdminFilter())
async def handle_giveaway_complete(callback: CallbackQuery, session: AsyncSession):
    """Завершение розыгрыша и выбор победителей"""
    await callback.answer()
    
    try:
        giveaway_id = int(callback.data.split("|")[1])
    except (IndexError, ValueError):
        await callback.answer("❌ Ошибка!")
        return
    
    giveaway = await get_giveaway(session, giveaway_id)
    if not giveaway or giveaway.is_completed:
        await callback.answer("❌ Розыгрыш не найден или уже завершён!")
        return
    
    # Обновляем список участников перед завершением
    if giveaway.giveaway_type == GiveawayType.ALL_USERS:
        await update_participants_for_all_users(session, giveaway_id)
    elif giveaway.giveaway_type == GiveawayType.ACTIVE_SUBSCRIPTION:
        await update_participants_for_active_subscription(session, giveaway_id)
    elif giveaway.giveaway_type == GiveawayType.TOP_REFERRALS:
        await update_participants_for_top_referrals(session, giveaway_id)
    
    # Выбираем победителей
    winners = await select_winners(session, giveaway_id)
    if winners is None:
        await callback.answer("❌ Ошибка при выборе победителей!")
        return
    
    # Обновляем статус
    await update_giveaway_status(session, giveaway_id, is_completed=True, completed_at=datetime.utcnow())
    
    text = f"✅ <b>Розыгрыш завершён!</b>\n\nВыбрано победителей: {len(winners)}"
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=BTN_BACK, callback_data=f"giveaways_view|{giveaway_id}"))
    
    await edit_or_send_message(callback.message, text, kb.as_markup())


# ==================== ВЫДАЧА ПРИЗОВ ====================

@router.callback_query(F.data.startswith("giveaways_distribute|"), IsAdminFilter())
async def handle_giveaway_distribute(callback: CallbackQuery, session: AsyncSession):
    """Выдача призов победителям"""
    await callback.answer("⏳ Начинаю выдачу призов...")
    
    try:
        giveaway_id = int(callback.data.split("|")[1])
    except (IndexError, ValueError):
        await callback.answer("❌ Ошибка!")
        return
    
    giveaway = await get_giveaway(session, giveaway_id)
    if not giveaway or not giveaway.winners_selected or giveaway.prizes_distributed:
        await callback.answer("❌ Розыгрыш не готов для выдачи призов!")
        return
    
    winners = await get_winners(session, giveaway_id)
    if not winners:
        await callback.answer("❌ Победители не найдены!")
        return
    
    # Выдаём призы
    distributed_count = 0
    for winner in winners:
        if await distribute_prize(session, giveaway, winner):
            distributed_count += 1
    
    # Обновляем статус
    await update_giveaway_status(session, giveaway_id, prizes_distributed=True)
    
    # Отправляем уведомления
    await send_completion_notifications(session, giveaway)
    
    text = f"✅ <b>Призы выданы!</b>\n\nВыдано призов: {distributed_count}/{len(winners)}"
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=BTN_BACK, callback_data=f"giveaways_view|{giveaway_id}"))
    
    await edit_or_send_message(callback.message, text, kb.as_markup())


# ==================== ПОБЕДИТЕЛИ ====================

@router.callback_query(F.data.startswith("giveaways_winners|"), IsAdminFilter())
async def handle_giveaway_winners(callback: CallbackQuery, session: AsyncSession):
    """Просмотр победителей"""
    await callback.answer()
    
    try:
        giveaway_id = int(callback.data.split("|")[1])
    except (IndexError, ValueError):
        await callback.answer("❌ Ошибка!")
        return
    
    giveaway = await get_giveaway(session, giveaway_id)
    if not giveaway:
        await callback.answer("❌ Розыгрыш не найден!")
        return
    
    winners = await get_winners(session, giveaway_id)
    if not winners:
        text = "🏆 Победители ещё не выбраны"
    else:
        from database.models import User
        from sqlalchemy import select
        
        text = WINNERS_LIST_TITLE.format(title=giveaway.title) + "\n\n"
        for winner in winners:
            user_result = await session.execute(select(User.username).where(User.tg_id == winner.tg_id))
            username = user_result.scalar_one_or_none() or "пользователь"
            status = "✅ Приз выдан" if winner.prize_distributed else "⏳ Ожидает"
            text += f"{winner.place}. @{username} (ID: {winner.tg_id}) - {status}\n"
    
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=BTN_BACK, callback_data=f"giveaways_view|{giveaway_id}"))
    
    await edit_or_send_message(callback.message, text, kb.as_markup())


# ==================== РЕРОЛЛ ====================

@router.callback_query(F.data.startswith("giveaways_reroll_menu|"), IsAdminFilter())
async def handle_giveaway_reroll_menu(callback: CallbackQuery, session: AsyncSession):
    """Меню реролла"""
    await callback.answer()
    
    try:
        giveaway_id = int(callback.data.split("|")[1])
    except (IndexError, ValueError):
        await callback.answer("❌ Ошибка!")
        return
    
    giveaway = await get_giveaway(session, giveaway_id)
    if not giveaway or not giveaway.winners_selected:
        await callback.answer("❌ Розыгрыш не готов для реролла!")
        return
    
    text = "🔄 <b>Реролл победителей</b>\n\nВыберите действие:"
    kb = build_reroll_menu_kb(giveaway_id, giveaway.winners_count)
    
    await edit_or_send_message(callback.message, text, kb.as_markup())


@router.callback_query(F.data.startswith("giveaways_reroll|"), IsAdminFilter())
async def handle_giveaway_reroll(callback: CallbackQuery, session: AsyncSession):
    """Реролл конкретного места"""
    await callback.answer()
    
    try:
        parts = callback.data.split("|")
        giveaway_id = int(parts[1])
        place = int(parts[2])
    except (IndexError, ValueError):
        await callback.answer("❌ Ошибка!")
        return
    
    winner = await reroll_winner(session, giveaway_id, place)
    if not winner:
        await callback.answer("❌ Ошибка при реролле!")
        return
    
    text = f"✅ <b>Реролл выполнен!</b>\n\nМесто {place} теперь занято пользователем {winner.tg_id}"
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=BTN_BACK, callback_data=f"giveaways_view|{giveaway_id}"))
    
    await edit_or_send_message(callback.message, text, kb.as_markup())


@router.callback_query(F.data.startswith("giveaways_reroll_all|"), IsAdminFilter())
async def handle_giveaway_reroll_all(callback: CallbackQuery, session: AsyncSession):
    """Реролл всех победителей"""
    await callback.answer("⏳ Выполняю реролл...")
    
    try:
        giveaway_id = int(callback.data.split("|")[1])
    except (IndexError, ValueError):
        await callback.answer("❌ Ошибка!")
        return
    
    # Пересоздаём победителей
    winners = await select_winners(session, giveaway_id)
    if winners is None:
        await callback.answer("❌ Ошибка при реролле!")
        return
    
    text = f"✅ <b>Реролл всех победителей выполнен!</b>\n\nВыбрано победителей: {len(winners)}"
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text=BTN_BACK, callback_data=f"giveaways_view|{giveaway_id}"))
    
    await edit_or_send_message(callback.message, text, kb.as_markup())
