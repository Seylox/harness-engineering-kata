from datetime import datetime

from .commands import CancelCommand, CommandError, ConfirmCommand, CountCommand, DumpCommand, ReleaseCommand, ReserveCommand, ReceiveCommand, SellCommand, parse_command
from .rendering import render_count, render_dump, render_end_of_day
from .state import WarehouseState


class WarehouseDeskApp:
    def __init__(self, clock=None):
        self._clock = clock or datetime.now
        self._state = WarehouseState()

    def seed_data(self):
        self._state.seed_data()

    def run_demo_day(self):
        commands = [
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
        for command in commands:
            self.process_line(command)
        self.print_end_of_day_report()

    def process_line(self, line: str):
        now = self._clock()
        self._state.expire_due(now)
        try:
            command = parse_command(line)
        except CommandError as error:
            self._state.log(str(error))
            return

        if isinstance(command, ReceiveCommand):
            self._state.receive(command.sku, command.qty, command.unit_cost)
            return
        if isinstance(command, SellCommand):
            self._state.sell(command.customer, command.sku, command.qty)
            return
        if isinstance(command, CancelCommand):
            self._state.cancel(command.order_id)
            return
        if isinstance(command, CountCommand):
            self._state.log(render_count(self._state.count_snapshot(command.sku)))
            return
        if isinstance(command, ReserveCommand):
            self._state.reserve(command.customer, command.sku, command.qty, command.minutes, now)
            return
        if isinstance(command, ConfirmCommand):
            self._state.confirm(command.reservation_id)
            return
        if isinstance(command, ReleaseCommand):
            self._state.release(command.reservation_id)
            return
        if isinstance(command, DumpCommand):
            print(render_dump(self._state.dump_snapshot()))

    def snapshot(self):
        return self._state.dump_snapshot()

    def print_end_of_day_report(self):
        print(render_end_of_day(self._state.end_of_day_snapshot()))
