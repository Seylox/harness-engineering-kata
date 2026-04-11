from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable

from .models import OrderStatus, Reservation, WarehouseState, ZERO_CASH

Clock = Callable[[], datetime]


class WarehouseService:
    def __init__(self, state: WarehouseState, clock: Clock):
        self._state = state
        self._clock = clock

    def receive(self, sku: str, qty: int, unit_cost: float):
        self._state.stock[sku] = self._state.stock.get(sku, 0) + qty
        self._state.cash_balance -= qty * unit_cost
        self._state.event_log.append(f"received {qty} of {sku} at {unit_cost}")

    def sell(self, customer: str, sku: str, qty: int):
        order_id = self._next_id("O", "next_order_number")
        self._record_order(order_id, sku, qty)
        if self.available_stock(sku) < qty:
            self._state.order_status[order_id] = OrderStatus.BACKORDER
            self._state.event_log.append(f"order {order_id} backordered for {customer} sku={sku} qty={qty}")
            return
        self._ship(order_id, customer)

    def cancel(self, order_id: str):
        status = self._state.order_status.get(order_id)
        if status is None:
            self._state.event_log.append(f"cannot cancel {order_id} because it does not exist")
            return
        if status == OrderStatus.BACKORDER:
            self._state.order_status[order_id] = OrderStatus.CANCELLED
            self._state.event_log.append(f"cancelled backorder {order_id}")
            return
        if status == OrderStatus.SHIPPED:
            self._restock_shipped_order(order_id)
            return
        self._state.event_log.append(f"order {order_id} could not be cancelled from state {status.value}")

    def count(self, sku: str):
        on_hand = self._state.stock.get(sku, 0)
        reserved = self._state.reserved.get(sku, 0)
        self._state.event_log.append(f"count {sku} onHand={on_hand} reserved={reserved} available={on_hand - reserved}")

    def reserve(self, customer: str, sku: str, qty: int, minutes: int):
        if self.available_stock(sku) < qty:
            self._state.event_log.append(f"reservation rejected for {customer} sku={sku} qty={qty}")
            return
        reservation_id = self._next_id("R", "next_reservation_number")
        self._record_order(reservation_id, sku, qty)
        self._state.reservations[reservation_id] = Reservation(
            reservation_id=reservation_id,
            customer=customer,
            sku=sku,
            qty=qty,
            expires_at=self._clock() + timedelta(minutes=minutes),
        )
        self._state.reserved[sku] = self._state.reserved.get(sku, 0) + qty
        self._state.event_log.append(f"reserved {qty} of {sku} for {customer} as {reservation_id}")

    def confirm(self, reservation_id: str):
        reservation = self._state.reservations.get(reservation_id)
        if reservation is None:
            self._state.event_log.append(f"cannot confirm {reservation_id} because it is not active")
            return
        self._state.reserved[reservation.sku] -= reservation.qty
        self._ship(reservation_id, reservation.customer)
        del self._state.reservations[reservation_id]
        self._state.event_log.append(f"confirmed reservation {reservation_id}")

    def release(self, reservation_id: str, status: OrderStatus, action: str):
        reservation = self._state.reservations.get(reservation_id)
        if reservation is None:
            self._state.event_log.append(f"cannot release {reservation_id} because it is not active")
            return
        self._state.reserved[reservation.sku] -= reservation.qty
        self._state.order_status[reservation_id] = status
        del self._state.reservations[reservation_id]
        self._state.event_log.append(f"{action} reservation {reservation_id}")

    def expire_due_reservations(self):
        now = self._clock()
        for reservation_id in self._expired_ids(now):
            self.release(reservation_id, OrderStatus.EXPIRED, "expired")

    def available_stock(self, sku: str) -> int:
        return self._state.stock.get(sku, 0) - self._state.reserved.get(sku, 0)

    def _expired_ids(self, now: datetime) -> list[str]:
        return [
            reservation_id
            for reservation_id, reservation in self._state.reservations.items()
            if reservation.expires_at <= now
        ]

    def _next_id(self, prefix: str, field_name: str) -> str:
        number = getattr(self._state, field_name)
        setattr(self._state, field_name, number + 1)
        return f"{prefix}{number}"

    def _record_order(self, order_id: str, sku: str, qty: int):
        self._state.order_sku[order_id] = sku
        self._state.order_qty[order_id] = qty

    def _restock_shipped_order(self, order_id: str):
        sku = self._state.order_sku[order_id]
        qty = self._state.order_qty.get(order_id, 0)
        self._state.stock[sku] = self._state.stock.get(sku, 0) + qty
        self._state.cash_balance -= self._state.price.get(sku, ZERO_CASH) * qty
        self._state.order_status[order_id] = OrderStatus.CANCELLED_AFTER_SHIP
        self._state.event_log.append(f"cancelled shipped order {order_id} with restock")

    def _ship(self, order_id: str, customer: str):
        sku = self._state.order_sku[order_id]
        qty = self._state.order_qty[order_id]
        self._state.stock[sku] -= qty
        order_total = self._state.price.get(sku, ZERO_CASH) * qty
        self._state.cash_balance += order_total
        self._state.order_status[order_id] = OrderStatus.SHIPPED
        self._state.event_log.append(f"order {order_id} shipped to {customer} amount={order_total}")
