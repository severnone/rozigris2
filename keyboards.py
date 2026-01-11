"""
Клавиатуры модуля Giveaways
"""
from aiogram.types import InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from .texts import (
    BTN_BACK,
    BTN_COMPLETE,
    BTN_CREATE,
    BTN_DISTRIBUTE_PRIZES,
    BTN_LIST,
    BTN_REROLL,
    BTN_REROLL_ALL,
    BTN_REROLL_PLACE,
    BTN_VIEW_WINNERS,
    GIVEAWAY_TYPE_ACTIVE_SUBSCRIPTION,
    GIVEAWAY_TYPE_ALL_USERS,
    GIVEAWAY_TYPE_TOP_REFERRALS,
)


def build_giveaways_menu_kb() -> InlineKeyboardBuilder:
    """Главное меню розыгрышей"""
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text=BTN_LIST, callback_data="giveaways_list|1"))
    builder.row(InlineKeyboardButton(text=BTN_CREATE, callback_data="giveaways_create_type"))
    builder.row(InlineKeyboardButton(text=BTN_BACK, callback_data="admin_panel"))
    return builder


def build_giveaway_type_kb() -> InlineKeyboardBuilder:
    """Выбор типа розыгрыша"""
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text=GIVEAWAY_TYPE_ALL_USERS, callback_data="giveaways_type|all_users"))
    builder.row(InlineKeyboardButton(text=GIVEAWAY_TYPE_ACTIVE_SUBSCRIPTION, callback_data="giveaways_type|active_subscription"))
    builder.row(InlineKeyboardButton(text=GIVEAWAY_TYPE_TOP_REFERRALS, callback_data="giveaways_type|top_referrals"))
    builder.row(InlineKeyboardButton(text=BTN_BACK, callback_data="giveaways_menu"))
    return builder


def build_giveaway_list_kb(giveaways: list, page: int, total_pages: int) -> InlineKeyboardBuilder:
    """Список розыгрышей с пагинацией"""
    builder = InlineKeyboardBuilder()
    
    for giveaway in giveaways:
        builder.row(
            InlineKeyboardButton(
                text=f"{'🟢' if giveaway.is_active and not giveaway.is_completed else '✅'} {giveaway.title}",
                callback_data=f"giveaways_view|{giveaway.id}",
            )
        )
    
    # Пагинация
    nav_buttons = []
    if page > 1:
        nav_buttons.append(InlineKeyboardButton(text="⬅️", callback_data=f"giveaways_list|{page - 1}"))
    nav_buttons.append(InlineKeyboardButton(text=f"{page}/{total_pages}", callback_data="giveaways_list_nop"))
    if page < total_pages:
        nav_buttons.append(InlineKeyboardButton(text="➡️", callback_data=f"giveaways_list|{page + 1}"))
    
    if nav_buttons:
        builder.row(*nav_buttons)
    
    builder.row(InlineKeyboardButton(text=BTN_BACK, callback_data="giveaways_menu"))
    return builder


def build_giveaway_view_kb(giveaway_id: int, is_completed: bool, winners_selected: bool, prizes_distributed: bool) -> InlineKeyboardBuilder:
    """Меню просмотра розыгрыша"""
    builder = InlineKeyboardBuilder()
    
    if not is_completed:
        builder.row(InlineKeyboardButton(text=BTN_COMPLETE, callback_data=f"giveaways_complete|{giveaway_id}"))
    
    if winners_selected and not prizes_distributed:
        builder.row(InlineKeyboardButton(text=BTN_DISTRIBUTE_PRIZES, callback_data=f"giveaways_distribute|{giveaway_id}"))
    
    if winners_selected:
        builder.row(InlineKeyboardButton(text=BTN_VIEW_WINNERS, callback_data=f"giveaways_winners|{giveaway_id}"))
        builder.row(InlineKeyboardButton(text=BTN_REROLL, callback_data=f"giveaways_reroll_menu|{giveaway_id}"))
    
    builder.row(InlineKeyboardButton(text=BTN_BACK, callback_data="giveaways_list|1"))
    return builder


def build_reroll_menu_kb(giveaway_id: int, winners_count: int) -> InlineKeyboardBuilder:
    """Меню реролла"""
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text=BTN_REROLL_ALL, callback_data=f"giveaways_reroll_all|{giveaway_id}"))
    
    # Кнопки для реролла каждого места
    for place in range(1, winners_count + 1):
        builder.row(InlineKeyboardButton(text=BTN_REROLL_PLACE.format(place=place), callback_data=f"giveaways_reroll|{giveaway_id}|{place}"))
    
    builder.row(InlineKeyboardButton(text=BTN_BACK, callback_data=f"giveaways_view|{giveaway_id}"))
    return builder
