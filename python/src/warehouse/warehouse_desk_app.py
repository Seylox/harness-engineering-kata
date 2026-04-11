from __future__ import annotations

from datetime import datetime
from typing import Callable

from warehouse.commands import parse_command
from warehouse.rendering import WarehouseRenderer
from warehouse.snapshots import WarehouseSnapshot
from warehouse.warehouse import Warehouse


Clock = Callable[[], datetime]


class WarehouseDeskApp:
    def __init__(self, clock: Clock | None = None):
        self._warehouse = Warehouse(clock=clock or datetime.now)
        self._renderer = WarehouseRenderer()

    def seed_data(self) -> None:
        self._warehouse.seed_data()

    def run_demo_day(self) -> None:
        for command in _DEMO_COMMANDS:
            self.process_line(command)
        self.print_end_of_day_report()

    def process_line(self, line: str) -> None:
        command = parse_command(line)
        if self._warehouse.execute(command):
            print(self._renderer.render_dump(self.snapshot()))

    def print_end_of_day_report(self) -> None:
        print(self._renderer.render_end_of_day_report(self.snapshot()))

    def snapshot(self) -> WarehouseSnapshot:
        return self._warehouse.snapshot()


_DEMO_COMMANDS = [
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
