from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta

from warehouse.warehouse_desk_app import WarehouseDeskApp

BACKORDER = "BACKORDER"
CANCELLED = "CANCELLED"
CANCELLED_AFTER_SHIP = "CANCELLED_AFTER_SHIP"
EXPIRED = "EXPIRED"
NOTE_A5 = "NOTE-A5"
ORDER_ONE = "O1001"
PEN_BLACK = "PEN-BLACK"
PEN_BLUE = "PEN-BLUE"
RELEASED = "RELEASED"
RESERVATION_ONE = "R2001"
SEED_CASH_BALANCE = 300.0
SEEDED_YEAR = 2026
SHIPPED = "SHIPPED"
STAPLER = "STAPLER"
STOCK_AFTER_CONFIRM = 20
STOCK_AFTER_RECEIVE = 20
STOCK_AFTER_SELL = 30
STOCK_RESTOCKED = 40
CASH_AFTER_CONFIRM = 308.0
CASH_AFTER_RECEIVE = 289.0
CASH_AFTER_SELL = 315.0
EXPIRY_ADVANCE_MINUTES = 11


class FakeClock:
    def __init__(self, now: datetime):
        self._now = now

    def __call__(self) -> datetime:
        return self._now

    def advance(self, *, minutes: int) -> None:
        self._now += timedelta(minutes=minutes)


class WarehouseDeskAppTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock(datetime(SEEDED_YEAR, 1, 1, 9, 0, 0))
        self.app = WarehouseDeskApp(clock=self.clock)
        self.app.seed_data()

    def test_seed_data_exposes_snapshot(self) -> None:
        snapshot = self.app.snapshot()

        self.assertEqual({PEN_BLACK: 40, PEN_BLUE: 25, NOTE_A5: 15, STAPLER: 4}, snapshot.stock)
        self.assertEqual({PEN_BLACK: 0, PEN_BLUE: 0, NOTE_A5: 0, STAPLER: 0}, snapshot.reserved)
        self.assertEqual({}, snapshot.orders)
        self.assertEqual({}, snapshot.reservations)
        self.assertEqual(SEED_CASH_BALANCE, snapshot.cash_balance)

    def test_receive_updates_stock_cash_and_event_log(self) -> None:
        self.app.process_line("RECV;NOTE-A5;5;2.20")

        snapshot = self.app.snapshot()

        self.assertEqual(STOCK_AFTER_RECEIVE, snapshot.stock[NOTE_A5])
        self.assertEqual(CASH_AFTER_RECEIVE, snapshot.cash_balance)
        self.assertEqual("received 5 of NOTE-A5 at 2.2", snapshot.events[-1])

    def test_sell_ships_when_stock_is_available(self) -> None:
        self.app.process_line("SELL;alice;PEN-BLACK;10")

        snapshot = self.app.snapshot()

        self.assertEqual(SHIPPED, snapshot.orders[ORDER_ONE])
        self.assertEqual(STOCK_AFTER_SELL, snapshot.stock[PEN_BLACK])
        self.assertEqual(CASH_AFTER_SELL, snapshot.cash_balance)
        self.assertEqual(f"order {ORDER_ONE} shipped to alice amount=15.0", snapshot.events[-1])

    def test_sell_backorders_when_stock_is_not_available(self) -> None:
        self.app.process_line("SELL;bob;STAPLER;5")

        snapshot = self.app.snapshot()

        self.assertEqual(BACKORDER, snapshot.orders[ORDER_ONE])
        self.assertEqual(4, snapshot.stock[STAPLER])
        self.assertEqual(SEED_CASH_BALANCE, snapshot.cash_balance)

    def test_cancel_handles_unknown_order(self) -> None:
        self.app.process_line("CANCEL;O4040")

        self.assertEqual("cannot cancel O4040 because it does not exist", self.app.snapshot().events[0])

    def test_cancel_transitions_backordered_order(self) -> None:
        self.app.process_line("SELL;bob;STAPLER;5")
        self.app.process_line(f"CANCEL;{ORDER_ONE}")

        snapshot = self.app.snapshot()

        self.assertEqual(CANCELLED, snapshot.orders[ORDER_ONE])
        self.assertEqual(f"cancelled backorder {ORDER_ONE}", snapshot.events[-1])

    def test_cancel_restocks_shipped_order_and_then_rejects_repeat_cancel(self) -> None:
        self.app.process_line("SELL;alice;PEN-BLACK;2")
        self.app.process_line(f"CANCEL;{ORDER_ONE}")
        self.app.process_line(f"CANCEL;{ORDER_ONE}")

        snapshot = self.app.snapshot()

        self.assertEqual(CANCELLED_AFTER_SHIP, snapshot.orders[ORDER_ONE])
        self.assertEqual(STOCK_RESTOCKED, snapshot.stock[PEN_BLACK])
        self.assertEqual(SEED_CASH_BALANCE, snapshot.cash_balance)
        self.assertEqual(
            f"order {ORDER_ONE} could not be cancelled from state {CANCELLED_AFTER_SHIP}",
            snapshot.events[-1],
        )

    def test_count_and_unknown_command_append_events(self) -> None:
        self.app.process_line("COUNT;STAPLER")
        self.app.process_line("NOPE")

        snapshot = self.app.snapshot()

        self.assertEqual("count STAPLER onHand=4 reserved=0 available=4", snapshot.events[0])
        self.assertEqual("unknown command: NOPE", snapshot.events[1])

    def test_dump_prints_snapshot_state(self) -> None:
        output = io.StringIO()

        with redirect_stdout(output):
            self.app.process_line("DUMP")

        rendered = output.getvalue()
        self.assertIn("---- dump ----", rendered)
        self.assertIn("stock={'PEN-BLACK': 40", rendered)
        self.assertIn("reservations={}", rendered)
        self.assertIn(f"cashBalance={SEED_CASH_BALANCE}", rendered)

    def test_end_of_day_report_summarizes_current_state(self) -> None:
        self.app.process_line("SELL;alice;PEN-BLACK;10")
        self.app.process_line("SELL;bob;STAPLER;5")
        self.app.process_line("CANCEL;O1002")

        report = self.app.end_of_day_report()

        self.assertEqual(1, report.shipped)
        self.assertEqual(0, report.backorder)
        self.assertEqual(1, report.cancelled)
        self.assertEqual(CASH_AFTER_SELL, report.cash_balance)
        self.assertIn(STAPLER, report.low_stock)

    def test_print_end_of_day_report_renders_summary(self) -> None:
        self.app.process_line("SELL;alice;PEN-BLACK;10")

        output = io.StringIO()

        with redirect_stdout(output):
            self.app.print_end_of_day_report()

        self.assertIn("orders shipped: 1", output.getvalue())

    def test_run_demo_day_prints_report(self) -> None:
        output = io.StringIO()

        with redirect_stdout(output):
            self.app.run_demo_day()

        rendered = output.getvalue()
        self.assertIn("==== end of day ====", rendered)
        self.assertIn("orders shipped: 3", rendered)
        self.assertIn("orders cancelled: 1", rendered)
        self.assertIn(f"order {ORDER_ONE} shipped to alice amount=15.0", rendered)

    def test_reserve_tracks_customer_and_reserved_stock(self) -> None:
        self.app.process_line("RESERVE;alice;PEN-BLUE;5;30")

        reserved_snapshot = self.app.snapshot()

        self.assertEqual(5, reserved_snapshot.reserved[PEN_BLUE])
        self.assertEqual("alice", reserved_snapshot.reservations[RESERVATION_ONE])
        self.assertEqual(f"reserved 5 of {PEN_BLUE} for alice as {RESERVATION_ONE}", reserved_snapshot.events[-1])

    def test_confirm_turns_reservation_into_shipment(self) -> None:
        self.app.process_line("RESERVE;alice;PEN-BLUE;5;30")
        self.app.process_line(f"CONFIRM;{RESERVATION_ONE}")

        confirmed_snapshot = self.app.snapshot()

        self.assertEqual(SHIPPED, confirmed_snapshot.orders[RESERVATION_ONE])
        self.assertEqual(STOCK_AFTER_CONFIRM, confirmed_snapshot.stock[PEN_BLUE])
        self.assertEqual(0, confirmed_snapshot.reserved[PEN_BLUE])
        self.assertEqual(CASH_AFTER_CONFIRM, confirmed_snapshot.cash_balance)
        self.assertNotIn(RESERVATION_ONE, confirmed_snapshot.reservations)

    def test_release_restores_available_stock(self) -> None:
        self.app.process_line("RESERVE;bob;NOTE-A5;3;15")
        self.app.process_line("RELEASE;R2001")

        released_snapshot = self.app.snapshot()

        self.assertEqual(RELEASED, released_snapshot.orders[RESERVATION_ONE])
        self.assertEqual(0, released_snapshot.reserved[NOTE_A5])
        self.assertEqual("released reservation R2001", released_snapshot.events[-1])

    def test_snapshot_expires_due_reservations_automatically(self) -> None:
        self.app.process_line("RESERVE;carol;PEN-BLACK;4;10")
        self.clock.advance(minutes=EXPIRY_ADVANCE_MINUTES)

        expired_snapshot = self.app.snapshot()

        self.assertEqual(EXPIRED, expired_snapshot.orders[RESERVATION_ONE])
        self.assertEqual(0, expired_snapshot.reserved[PEN_BLACK])
        self.assertNotIn(RESERVATION_ONE, expired_snapshot.reservations)
        self.assertEqual("expired reservation R2001", expired_snapshot.events[-1])

    def test_reserve_rejects_insufficient_stock(self) -> None:
        self.app.process_line("RESERVE;bob;STAPLER;5;20")

        snapshot = self.app.snapshot()

        self.assertEqual({}, snapshot.reservations)
        self.assertEqual("reservation rejected for bob sku=STAPLER qty=5", snapshot.events[0])

    def test_confirm_and_release_reject_inactive_reservations(self) -> None:
        self.app.process_line("CONFIRM;R2999")
        self.app.process_line("RELEASE;R2999")

        snapshot = self.app.snapshot()

        self.assertEqual("cannot confirm R2999 because it is not active", snapshot.events[0])
        self.assertEqual("cannot release R2999 because it is not active", snapshot.events[1])


if __name__ == "__main__":
    unittest.main()
