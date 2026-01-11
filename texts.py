"""
Текстовые сообщения модуля Giveaways
"""

# Кнопки
BTN_BACK = "⬅️ Назад"
BTN_CREATE = "➕ Создать розыгрыш"
BTN_LIST = "📋 Список розыгрышей"
BTN_COMPLETE = "✅ Завершить розыгрыш"
BTN_REROLL = "🔄 Реролл"
BTN_REROLL_ALL = "🔄 Реролл всех"
BTN_REROLL_PLACE = "🔄 Реролл место {place}"
BTN_DISTRIBUTE_PRIZES = "🎁 Выдать призы"
BTN_VIEW_WINNERS = "🏆 Победители"

# Меню
GIVEAWAYS_MENU_TITLE = "🎰 <b>Розыгрыши</b>\n\nВыберите действие:"

# Создание розыгрыша
CREATE_GIVEAWAY_TITLE = "🎰 <b>Создание розыгрыша</b>\n\nВыберите тип розыгрыша:"
GIVEAWAY_TYPE_ALL_USERS = "👥 Среди всех пользователей"
GIVEAWAY_TYPE_ACTIVE_SUBSCRIPTION = "✅ Среди пользователей с активной подпиской"
GIVEAWAY_TYPE_TOP_REFERRALS = "🔗 Кто больше приведёт рефералов"

# Список розыгрышей
NO_GIVEAWAYS = "📭 Розыгрышей пока нет"
GIVEAWAY_LIST_TITLE = "📋 <b>Список розыгрышей</b>"
GIVEAWAY_ITEM = (
    "{status_icon} <b>{title}</b>\n"
    "Тип: {type_name}\n"
    "Приз: {prize_info}\n"
    "Победителей: {winners_count}\n"
    "Участников: {participants_count}\n"
    "Начало: {start_at}\n"
    "Окончание: {end_at}\n"
    "Статус: {status_text}"
)

GIVEAWAY_STATUS_ACTIVE = "🟢 Активен"
GIVEAWAY_STATUS_COMPLETED = "✅ Завершён"
GIVEAWAY_STATUS_PRIZES_DISTRIBUTED = "🎁 Призы выданы"

# Победители
NO_WINNERS = "🏆 Победители ещё не выбраны"
WINNERS_LIST_TITLE = "🏆 <b>Победители розыгрыша: {title}</b>"
WINNER_ITEM = "{place}. @{username} (ID: {tg_id}) - {status}"

# Уведомления
NOTIFICATION_WINNER = (
    "🎉 <b>Поздравляем! Вы выиграли в розыгрыше!</b>\n\n"
    "Розыгрыш: <b>{title}</b>\n"
    "Ваше место: <b>{place}</b>\n"
    "Приз: {prize_info}\n\n"
    "{prize_details}"
)

NOTIFICATION_LOSER = (
    "📭 Розыгрыш завершён\n\n"
    "К сожалению, вы не выиграли в розыгрыше <b>{title}</b>\n"
    "В следующий раз обязательно повезёт! 🍀"
)

NOTIFICATION_START = (
    "🎰 <b>Начат новый розыгрыш!</b>\n\n"
    "<b>{title}</b>\n\n"
    "{description}\n\n"
    "Приз: {prize_info}\n"
    "Окончание: {end_at}\n\n"
    "Участвуйте прямо сейчас! 🍀"
)

PRIZE_INFO_BALANCE = "💰 {amount} рублей"
PRIZE_INFO_SUBSCRIPTION = "⏳ {days} дней подписки"
PRIZE_INFO_CUSTOM = "🎁 {text}"

PRIZE_DETAILS_BALANCE = "💵 Баланс добавлен на ваш счёт!"
PRIZE_DETAILS_SUBSCRIPTION = "🎫 Купон для продления подписки отправлен!"
PRIZE_DETAILS_CUSTOM = "📩 Для получения приза обратитесь в поддержку"
