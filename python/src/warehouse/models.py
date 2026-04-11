from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

ZERO_CASH = float()


class OrderStatus(StrEnum):
    BACKORDER = "BACKORDER"
    CANCELLED = "CANCELLED"
    CANCELLED_AFTER_SHIP = "CANCELLED_AFTER_SHIP"
    EXPIRED = "EXPIRED"
    RELEASED = "RELEASED"
    SHIPPED = "SHIPPED"


@dataclass(frozen=True)
class Reservation:
    reservation_id: str
    customer: str
    sku: str
    qty: int
    expires_at: datetime


@dataclass
class WarehouseState:
    stock: dict[str, int] = field(default_factory=dict)
    reserved: dict[str, int] = field(default_factory=dict)
    price: dict[str, float] = field(default_factory=dict)
    order_status: dict[str, OrderStatus] = field(default_factory=dict)
    order_sku: dict[str, str] = field(default_factory=dict)
    order_qty: dict[str, int] = field(default_factory=dict)
    reservations: dict[str, Reservation] = field(default_factory=dict)
    event_log: list[str] = field(default_factory=list)
    cash_balance: float = ZERO_CASH
    next_order_number: int = 1001
    next_reservation_number: int = 2001


@dataclass(frozen=True)
class WarehouseSnapshot:
    stock: dict[str, int]
    reserved: dict[str, int]
    orders: dict[str, str]
    reservations: dict[str, str]
    cash_balance: float
    events: list[str]


@dataclass(frozen=True)
class EndOfDayReport:
    shipped: int
    backorder: int
    cancelled: int
    cash_balance: float
    low_stock: list[str]
    events: list[str]
