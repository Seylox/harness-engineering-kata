from dataclasses import replace
from datetime import datetime, timedelta

from .models import CountSnapshot, EndOfDaySnapshot, Order, OrderStatus, Reservation, ReservationStatus, WarehouseSnapshot


class WarehouseState:
    def __init__(self):
        self._stock: dict[str, int] = {}
        self._reserved: dict[str, int] = {}
        self._price: dict[str, float] = {}
        self._orders: dict[str, Order] = {}
        self._reservations: dict[str, Reservation] = {}
        self._event_log: list[str] = []
        self._cash_balance = 0.0
        self._next_order_number = 1001
        self._next_reservation_number = 5001

    def seed_data(self):
        self._stock = {"PEN-BLACK": 40, "PEN-BLUE": 25, "NOTE-A5": 15, "STAPLER": 4}
        self._reserved = {"PEN-BLACK": 0, "PEN-BLUE": 0, "NOTE-A5": 0, "STAPLER": 0}
        self._price = {"PEN-BLACK": 1.5, "PEN-BLUE": 1.6, "NOTE-A5": 4.0, "STAPLER": 12.0}
        self._orders = {}
        self._reservations = {}
        self._event_log = []
        self._cash_balance = 300.0
        self._next_order_number = 1001
        self._next_reservation_number = 5001

    def receive(self, sku: str, qty: int, unit_cost: float):
        self._stock[sku] = self._stock.get(sku, 0) + qty
        self._cash_balance -= qty * unit_cost
        self._event_log.append(f"received {qty} of {sku} at {unit_cost}")

    def sell(self, customer: str, sku: str, qty: int):
        order = self._create_order(customer, sku, qty)
        if self._available(sku) < qty:
            self._orders[order.order_id] = replace(order, status=OrderStatus.BACKORDER)
            self._event_log.append(f"order {order.order_id} backordered for {customer} sku={sku} qty={qty}")
            return
        self._ship_order(order)
        total = self._price.get(sku, 0.0) * qty
        self._event_log.append(f"order {order.order_id} shipped to {customer} amount={total}")

    def cancel(self, order_id: str):
        order = self._orders.get(order_id)
        if order is None:
            self._event_log.append(f"cannot cancel {order_id} because it does not exist")
            return
        if order.status == OrderStatus.BACKORDER:
            self._orders[order_id] = replace(order, status=OrderStatus.CANCELLED)
            self._event_log.append(f"cancelled backorder {order_id}")
            return
        if order.status == OrderStatus.SHIPPED:
            self._restock_order(order)
            self._orders[order_id] = replace(order, status=OrderStatus.CANCELLED_AFTER_SHIP)
            self._event_log.append(f"cancelled shipped order {order_id} with restock")
            return
        self._event_log.append(f"order {order_id} could not be cancelled from state {order.status.value}")

    def reserve(self, customer: str, sku: str, qty: int, minutes: int, now: datetime):
        if self._available(sku) < qty:
            self._event_log.append(f"reservation rejected for {customer} sku={sku} qty={qty}")
            return
        reservation_id = self._next_reservation_id()
        self._reserved[sku] = self._reserved.get(sku, 0) + qty
        reservation = Reservation(
            reservation_id=reservation_id,
            customer=customer,
            sku=sku,
            qty=qty,
            expires_at=now + timedelta(minutes=minutes),
            status=ReservationStatus.ACTIVE,
        )
        self._reservations[reservation_id] = reservation
        self._event_log.append(f"reserved {qty} of {sku} for {customer} until {reservation.expires_at.isoformat()}")

    def confirm(self, reservation_id: str):
        reservation = self._reservations.get(reservation_id)
        if reservation is None:
            self._event_log.append(f"cannot confirm {reservation_id} because it does not exist")
            return
        if reservation.status != ReservationStatus.ACTIVE:
            self._event_log.append(
                f"reservation {reservation_id} could not be confirmed from state {reservation.status.value}"
            )
            return
        order = self._create_order(reservation.customer, reservation.sku, reservation.qty)
        self._reserved[reservation.sku] -= reservation.qty
        self._ship_order(order)
        total = self._price.get(reservation.sku, 0.0) * reservation.qty
        self._reservations[reservation_id] = replace(
            reservation,
            status=ReservationStatus.CONFIRMED,
            confirmed_order_id=order.order_id,
        )
        self._event_log.append(f"confirmed reservation {reservation_id} as order {order.order_id} amount={total}")

    def release(self, reservation_id: str):
        reservation = self._reservations.get(reservation_id)
        if reservation is None:
            self._event_log.append(f"cannot release {reservation_id} because it does not exist")
            return
        if reservation.status != ReservationStatus.ACTIVE:
            self._event_log.append(
                f"reservation {reservation_id} could not be released from state {reservation.status.value}"
            )
            return
        self._release_reservation(reservation, ReservationStatus.RELEASED, f"released reservation {reservation_id}")

    def expire_due(self, now: datetime):
        for reservation in list(self._reservations.values()):
            if reservation.status == ReservationStatus.ACTIVE and reservation.expires_at <= now:
                self._release_reservation(
                    reservation,
                    ReservationStatus.EXPIRED,
                    f"expired reservation {reservation.reservation_id}",
                )

    def count_snapshot(self, sku: str) -> CountSnapshot:
        on_hand = self._stock.get(sku, 0)
        reserved = self._reserved.get(sku, 0)
        return CountSnapshot(sku=sku, on_hand=on_hand, reserved=reserved, available=on_hand - reserved)

    def dump_snapshot(self) -> WarehouseSnapshot:
        return WarehouseSnapshot(
            stock=dict(self._stock),
            reserved=dict(self._reserved),
            orders={order_id: order.status.value for order_id, order in self._orders.items()},
            reservations={
                reservation_id: reservation.status.value
                for reservation_id, reservation in self._reservations.items()
            },
            cash_balance=self._cash_balance,
            event_log=list(self._event_log),
        )

    def end_of_day_snapshot(self) -> EndOfDaySnapshot:
        statuses = [order.status for order in self._orders.values()]
        return EndOfDaySnapshot(
            shipped=sum(1 for status in statuses if status == OrderStatus.SHIPPED),
            backorder=sum(1 for status in statuses if status == OrderStatus.BACKORDER),
            cancelled=sum(1 for status in statuses if status.value.startswith("CANCELLED")),
            cash_balance=self._cash_balance,
            low_stock=[sku for sku, qty in self._stock.items() if qty < 5],
            event_log=list(self._event_log),
        )

    def log(self, message: str):
        self._event_log.append(message)

    def _available(self, sku: str) -> int:
        return self._stock.get(sku, 0) - self._reserved.get(sku, 0)

    def _create_order(self, customer: str, sku: str, qty: int) -> Order:
        order = Order(
            order_id=f"O{self._next_order_number}",
            customer=customer,
            sku=sku,
            qty=qty,
            status=OrderStatus.SHIPPED,
        )
        self._next_order_number += 1
        return order

    def _ship_order(self, order: Order):
        self._stock[order.sku] = self._stock.get(order.sku, 0) - order.qty
        self._cash_balance += self._price.get(order.sku, 0.0) * order.qty
        self._orders[order.order_id] = replace(order, status=OrderStatus.SHIPPED)

    def _restock_order(self, order: Order):
        self._stock[order.sku] = self._stock.get(order.sku, 0) + order.qty
        self._cash_balance -= self._price.get(order.sku, 0.0) * order.qty

    def _release_reservation(self, reservation: Reservation, status: ReservationStatus, message: str):
        self._reserved[reservation.sku] -= reservation.qty
        self._reservations[reservation.reservation_id] = replace(reservation, status=status)
        self._event_log.append(message)

    def _next_reservation_id(self) -> str:
        reservation_id = f"R{self._next_reservation_number}"
        self._next_reservation_number += 1
        return reservation_id
