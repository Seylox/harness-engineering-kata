from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable

from warehouse.commands import (
    CancelCommand,
    Command,
    ConfirmCommand,
    CountCommand,
    DumpCommand,
    InvalidCommand,
    ReceiveCommand,
    ReleaseCommand,
    ReserveCommand,
    SellCommand,
)
from warehouse.inventory import Inventory
from warehouse.models import Order, OrderStatus, Reservation, ReservationStatus
from warehouse.snapshots import OrderSnapshot, ReservationSnapshot, WarehouseSnapshot


Clock = Callable[[], datetime]
FIRST_ORDER_NUMBER = 1001
FIRST_RESERVATION_NUMBER = 2001
INITIAL_CASH_BALANCE = 300.0
INITIAL_STOCK = {"PEN-BLACK": 40, "PEN-BLUE": 25, "NOTE-A5": 15, "STAPLER": 4}
INITIAL_PRICES = {"PEN-BLACK": 1.5, "PEN-BLUE": 1.6, "NOTE-A5": 4.0, "STAPLER": 12.0}


@dataclass
class Accounting:
    cash_balance: float = INITIAL_CASH_BALANCE
    next_order_number: int = FIRST_ORDER_NUMBER
    next_reservation_number: int = FIRST_RESERVATION_NUMBER


@dataclass
class Warehouse:
    inventory: Inventory = field(default_factory=Inventory)
    orders: dict[str, Order] = field(default_factory=dict)
    reservations: dict[str, Reservation] = field(default_factory=dict)
    event_log: list[str] = field(default_factory=list)
    accounting: Accounting = field(default_factory=Accounting)
    clock: Clock = datetime.now

    def seed_data(self) -> None:
        self.inventory = Inventory(
            stock_by_sku=dict(INITIAL_STOCK),
            reserved_by_sku={sku: 0 for sku in INITIAL_STOCK},
            price_by_sku=dict(INITIAL_PRICES),
        )
        self.orders = {}
        self.reservations = {}
        self.event_log = []
        self.accounting = Accounting()

    def execute(self, command: Command) -> bool:
        self._expire_reservations()
        should_dump = False
        if isinstance(command, InvalidCommand):
            self.event_log.append(f"unknown command: {command.line}")
        elif isinstance(command, ReceiveCommand):
            self._receive(command)
        elif isinstance(command, SellCommand):
            self._sell(command)
        elif isinstance(command, CancelCommand):
            self._cancel(command)
        elif isinstance(command, CountCommand):
            self._count(command)
        elif isinstance(command, DumpCommand):
            should_dump = True
        elif isinstance(command, ReserveCommand):
            self._reserve(command)
        elif isinstance(command, ConfirmCommand):
            self._confirm(command)
        else:
            self._release(command)
        return should_dump

    def snapshot(self) -> WarehouseSnapshot:
        self._expire_reservations()
        return WarehouseSnapshot(
            stock=dict(self.inventory.stock_by_sku),
            reserved=dict(self.inventory.reserved_by_sku),
            prices=dict(self.inventory.price_by_sku),
            orders={order_id: self._order_snapshot(order) for order_id, order in self.orders.items()},
            reservations={
                reservation_id: self._reservation_snapshot(reservation)
                for reservation_id, reservation in self.reservations.items()
            },
            cash_balance=self.accounting.cash_balance,
            event_log=list(self.event_log),
            next_order_number=self.accounting.next_order_number,
            next_reservation_number=self.accounting.next_reservation_number,
        )

    def _receive(self, command: ReceiveCommand) -> None:
        self.inventory.receive(command.sku, command.qty)
        self.accounting.cash_balance -= command.qty * command.unit_cost
        self.event_log.append(f"received {command.qty} of {command.sku} at {command.unit_cost}")

    def _sell(self, command: SellCommand) -> None:
        order_id = self._next_order_id()
        if self.inventory.available_quantity(command.sku) < command.qty:
            self.orders[order_id] = Order(command.customer, command.sku, command.qty, OrderStatus.BACKORDER)
            self.event_log.append(
                f"order {order_id} backordered for {command.customer} sku={command.sku} qty={command.qty}"
            )
            return
        self.inventory.ship(command.sku, command.qty)
        total = self.inventory.unit_price(command.sku) * command.qty
        self.accounting.cash_balance += total
        self.orders[order_id] = Order(command.customer, command.sku, command.qty, OrderStatus.SHIPPED)
        self.event_log.append(f"order {order_id} shipped to {command.customer} amount={total}")

    def _cancel(self, command: CancelCommand) -> None:
        order = self.orders.get(command.order_id)
        if order is None:
            self.event_log.append(f"cannot cancel {command.order_id} because it does not exist")
            return
        if order.status is OrderStatus.BACKORDER:
            order.status = OrderStatus.CANCELLED
            self.event_log.append(f"cancelled backorder {command.order_id}")
            return
        if order.status is OrderStatus.SHIPPED:
            self.inventory.restock(order.sku, order.qty)
            self.accounting.cash_balance -= self.inventory.unit_price(order.sku) * order.qty
            order.status = OrderStatus.CANCELLED_AFTER_SHIP
            self.event_log.append(f"cancelled shipped order {command.order_id} with restock")
            return
        self.event_log.append(f"order {command.order_id} could not be cancelled from state {order.status.value}")

    def _count(self, command: CountCommand) -> None:
        reserved = self.inventory.reserved_by_sku.get(command.sku, 0)
        on_hand = self.inventory.stock_by_sku.get(command.sku, 0)
        self.event_log.append(
            f"count {command.sku} onHand={on_hand} reserved={reserved} available={self.inventory.available_quantity(command.sku)}"
        )

    def _reserve(self, command: ReserveCommand) -> None:
        if not self.inventory.reserve(command.sku, command.qty):
            self.event_log.append(
                f"reservation rejected for {command.customer} sku={command.sku} qty={command.qty}"
            )
            return
        reservation_id = self._next_reservation_id()
        expires_at = self.clock() + timedelta(minutes=command.minutes)
        self.reservations[reservation_id] = Reservation(
            customer=command.customer,
            sku=command.sku,
            qty=command.qty,
            expires_at=expires_at,
            status=ReservationStatus.ACTIVE,
        )
        self.event_log.append(
            f"reservation {reservation_id} created for {command.customer} sku={command.sku} qty={command.qty}"
        )

    def _confirm(self, command: ConfirmCommand) -> None:
        reservation = self.reservations.get(command.reservation_id)
        if reservation is None:
            self.event_log.append(f"cannot confirm {command.reservation_id} because it does not exist")
            return
        if reservation.status is not ReservationStatus.ACTIVE:
            self.event_log.append(
                f"reservation {command.reservation_id} could not be confirmed from state {reservation.status.value}"
            )
            return
        reservation.status = ReservationStatus.CONFIRMED
        self.inventory.release(reservation.sku, reservation.qty)
        self.inventory.ship(reservation.sku, reservation.qty)
        total = self.inventory.unit_price(reservation.sku) * reservation.qty
        order_id = self._next_order_id()
        self.orders[order_id] = Order(reservation.customer, reservation.sku, reservation.qty, OrderStatus.SHIPPED)
        self.accounting.cash_balance += total
        self.event_log.append(f"reservation {command.reservation_id} confirmed as order {order_id} amount={total}")

    def _release(self, command: ReleaseCommand) -> None:
        reservation = self.reservations.get(command.reservation_id)
        if reservation is None:
            self.event_log.append(f"cannot release {command.reservation_id} because it does not exist")
            return
        if reservation.status is not ReservationStatus.ACTIVE:
            self.event_log.append(
                f"reservation {command.reservation_id} could not be released from state {reservation.status.value}"
            )
            return
        reservation.status = ReservationStatus.RELEASED
        self.inventory.release(reservation.sku, reservation.qty)
        self.event_log.append(f"reservation {command.reservation_id} released")

    def _expire_reservations(self) -> None:
        now = self.clock()
        for reservation_id, reservation in self.reservations.items():
            if reservation.status is ReservationStatus.ACTIVE and reservation.expires_at <= now:
                reservation.status = ReservationStatus.EXPIRED
                self.inventory.release(reservation.sku, reservation.qty)
                self.event_log.append(f"reservation {reservation_id} expired")

    def _next_order_id(self) -> str:
        order_id = f"O{self.accounting.next_order_number}"
        self.accounting.next_order_number += 1
        return order_id

    def _next_reservation_id(self) -> str:
        reservation_id = f"R{self.accounting.next_reservation_number}"
        self.accounting.next_reservation_number += 1
        return reservation_id

    def _order_snapshot(self, order: Order) -> OrderSnapshot:
        return OrderSnapshot(customer=order.customer, sku=order.sku, qty=order.qty, status=order.status.value)

    def _reservation_snapshot(self, reservation: Reservation) -> ReservationSnapshot:
        return ReservationSnapshot(
            customer=reservation.customer,
            sku=reservation.sku,
            qty=reservation.qty,
            status=reservation.status.value,
            expires_at=reservation.expires_at,
        )
