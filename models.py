"""
Модели БД для модуля Giveaways
"""
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, Column, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from database.models import Base


class GiveawayType:
    """Типы розыгрышей"""
    ALL_USERS = "all_users"  # Среди всех пользователей
    ACTIVE_SUBSCRIPTION = "active_subscription"  # Среди пользователей с активной подпиской
    TOP_REFERRALS = "top_referrals"  # Кто больше приведёт рефералов


class GiveawayPrizeType:
    """Типы призов"""
    BALANCE = "balance"  # Баланс
    SUBSCRIPTION_DAYS = "subscription_days"  # Дни подписки (через купон)
    CUSTOM = "custom"  # Кастомный приз (текст)


class Giveaway(Base):
    """Розыгрыш"""
    __tablename__ = "giveaways"

    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # Основная информация
    title = Column(String(255), nullable=False)  # Название розыгрыша
    description = Column(Text, nullable=True)  # Описание
    
    # Тип розыгрыша
    giveaway_type = Column(String(50), nullable=False)  # all_users, active_subscription, top_referrals
    
    # Призы
    prize_type = Column(String(50), nullable=False)  # balance, subscription_days, custom
    prize_value = Column(String(255), nullable=True)  # Значение приза (сумма баланса, количество дней, текст для custom)
    winners_count = Column(Integer, default=1, nullable=False)  # Количество победителей
    
    # Временные рамки
    start_at = Column(DateTime, nullable=False)  # Начало розыгрыша
    end_at = Column(DateTime, nullable=False)  # Окончание розыгрыша
    
    # Статус
    is_active = Column(Boolean, default=True, nullable=False)  # Активен ли розыгрыш
    is_completed = Column(Boolean, default=False, nullable=False)  # Завершён ли розыгрыш
    winners_selected = Column(Boolean, default=False, nullable=False)  # Выбраны ли победители
    prizes_distributed = Column(Boolean, default=False, nullable=False)  # Выданы ли призы
    
    # Для типа top_referrals
    referrals_start_count = Column(Integer, nullable=True)  # Начальное количество рефералов на момент начала конкурса
    
    # Связи
    participants = relationship("GiveawayParticipant", back_populates="giveaway", cascade="all, delete-orphan")
    winners = relationship("GiveawayWinner", back_populates="giveaway", cascade="all, delete-orphan")
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)  # Когда был завершён
    
    def __repr__(self):
        return f"<Giveaway(id={self.id}, title={self.title}, type={self.giveaway_type})>"


class GiveawayParticipant(Base):
    """Участник розыгрыша"""
    __tablename__ = "giveaway_participants"

    id = Column(Integer, primary_key=True, autoincrement=True)
    giveaway_id = Column(Integer, ForeignKey("giveaways.id", ondelete="CASCADE"), nullable=False)
    tg_id = Column(BigInteger, nullable=False, index=True)
    
    # Для типа top_referrals
    referrals_count = Column(Integer, default=0, nullable=False)  # Количество рефералов на момент участия
    
    # Метаданные
    joined_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Связи
    giveaway = relationship("Giveaway", back_populates="participants")
    
    def __repr__(self):
        return f"<GiveawayParticipant(id={self.id}, giveaway_id={self.giveaway_id}, tg_id={self.tg_id})>"


class GiveawayWinner(Base):
    """Победитель розыгрыша"""
    __tablename__ = "giveaway_winners"

    id = Column(Integer, primary_key=True, autoincrement=True)
    giveaway_id = Column(Integer, ForeignKey("giveaways.id", ondelete="CASCADE"), nullable=False)
    tg_id = Column(BigInteger, nullable=False, index=True)
    
    # Место
    place = Column(Integer, nullable=False)  # 1, 2, 3 и т.д.
    
    # Статус выдачи приза
    prize_distributed = Column(Boolean, default=False, nullable=False)  # Выдан ли приз
    prize_distributed_at = Column(DateTime, nullable=True)  # Когда был выдан приз
    
    # Для баланса
    balance_added = Column(Boolean, default=False, nullable=False)
    
    # Для купонов (дни подписки)
    coupon_code = Column(String(255), nullable=True)  # Код созданного купона
    
    # Для кастомных призов
    notification_sent = Column(Boolean, default=False, nullable=False)  # Отправлено ли уведомление
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Связи
    giveaway = relationship("Giveaway", back_populates="winners")
    
    def __repr__(self):
        return f"<GiveawayWinner(id={self.id}, giveaway_id={self.giveaway_id}, tg_id={self.tg_id}, place={self.place})>"
