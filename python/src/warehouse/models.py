from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class OrderStatus(str, Enum):
    BACKORDER = "BACKORDER"
    SHIPPED = "SHIPPED"
    CANCELLED = "CANCELLED"
    CANCELLED_AFTER_SHIP = "CANCELLED_AFTER_SHIP"


class ReservationStatus(str, Enum):
    ACTIVE = "ACTIVE"
    CONFIRMED = "CONFIRMED"
    RELEASED = "RELEASED"
    EXPIRED = "EXPIRED"


@dataclass
class Order:
    customer: str
    sku: str
    qty: int
    status: OrderStatus


@dataclass
class Reservation:
    customer: str
    sku: str
    qty: int
    expires_at: datetime
    status: ReservationStatus
