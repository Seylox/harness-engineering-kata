from __future__ import annotations

from datetime import datetime
from typing import Callable

from .models import EndOfDayReport, OrderStatus, WarehouseSnapshot, WarehouseState
from .rendering import render_dump, render_end_of_day_report
from .warehouse_service import WarehouseService

Clock = Callable[[], datetime]

SEED_CASH_BALANCE = 300.0
SELL_COMMAND = "SELL"
COUNT_COMMAND = "COUNT"
DUMP_COMMAND = "DUMP"


class WarehouseDeskApp:
    def __init__(self, clock: Clock | None = None):
        self._clock = clock or datetime.utcnow
        self._reset_state()

    def seed_data(self):
        self._reset_state(
            stock={"PEN-BLACK": 40, "PEN-BLUE": 25, "NOTE-A5": 15, "STAPLER": 4},
            reserved={"PEN-BLACK": 0, "PEN-BLUE": 0, "NOTE-A5": 0, "STAPLER": 0},
            price={"PEN-BLACK": 1.5, "PEN-BLUE": 1.6, "NOTE-A5": 4.0, "STAPLER": 12.0},
            cash_balance=SEED_CASH_BALANCE,
        )

    def run_demo_day(self):
        for command in self._demo_commands():
            self.process_line(command)
        self.print_end_of_day_report()

    def process_line(self, line: str):
        self._service.expire_due_reservations()
        parts = line.split(";")
        handler = self._handlers(parts).get(parts[0])
        if handler is None:
            self._state.event_log.append(f"unknown command: {line}")
            return
        handler()

    def snapshot(self) -> WarehouseSnapshot:
        self._service.expire_due_reservations()
        return WarehouseSnapshot(
            stock=dict(self._state.stock),
            reserved=dict(self._state.reserved),
            orders={key: value.value for key, value in self._state.order_status.items()},
            reservations={key: value.customer for key, value in self._state.reservations.items()},
            cash_balance=self._state.cash_balance,
            events=list(self._state.event_log),
        )

    def print_end_of_day_report(self):
        for line in render_end_of_day_report(self.end_of_day_report()):
            print(line)

    def end_of_day_report(self) -> EndOfDayReport:
        self._service.expire_due_reservations()
        statuses = self._state.order_status.values()
        return EndOfDayReport(
            shipped=sum(1 for status in statuses if status == OrderStatus.SHIPPED),
            backorder=sum(1 for status in statuses if status == OrderStatus.BACKORDER),
            cancelled=sum(1 for status in statuses if status.name.startswith("CANCELLED")),
            cash_balance=self._state.cash_balance,
            low_stock=[sku for sku, qty in self._state.stock.items() if qty < 5],
            events=list(self._state.event_log),
        )

    def _reset_state(self, **values: object):
        self._state = WarehouseState(**values)
        self._service = WarehouseService(self._state, self._clock)

    def _demo_commands(self) -> list[str]:
        return [
            "RECV;NOTE-A5;5;2.20",
            "SELL;alice;PEN-BLACK;10",
            "SELL;bob;STAPLER;5",
            "CANCEL;O1002",
            "COUNT;STAPLER",
            "SELL;carol;STAPLER;2",
            "SELL;dan;NOTE-A5;14",
            "COUNT;NOTE-A5",
            "DUMP",
        ]

    def _dump(self):
        for line in render_dump(self.snapshot()):
            print(line)

    def _handlers(self, parts: list[str]) -> dict[str, Callable[[], None]]:
        return {
            "RECV": lambda: self._service.receive(parts[1], int(parts[2].strip()), float(parts[3].strip())),
            SELL_COMMAND: lambda: self._service.sell(parts[1], parts[2], int(parts[3].strip())),
            "CANCEL": lambda: self._service.cancel(parts[1]),
            COUNT_COMMAND: lambda: self._service.count(parts[1]),
            DUMP_COMMAND: self._dump,
            "RESERVE": lambda: self._service.reserve(parts[1], parts[2], int(parts[3].strip()), int(parts[4].strip())),
            "CONFIRM": lambda: self._service.confirm(parts[1]),
            "RELEASE": lambda: self._service.release(parts[1], OrderStatus.RELEASED, "released"),
        }
