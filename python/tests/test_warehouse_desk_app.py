from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from warehouse.warehouse_desk_app import WarehouseDeskApp

TEST_TIME = datetime.fromisoformat("2026-04-11T09:00:00")
INITIAL_CASH = 300.0
POST_RECEIPT_CASH = 289.0
POST_SHIP_CASH = 315.0
POST_CONFIRM_CASH = 307.5
INITIAL_ORDER_NUMBER = 1001
INITIAL_RESERVATION_NUMBER = 2001
FIFTEEN_MINUTES = 15
SIXTEEN_MINUTES = 16
NOTE_A5_STOCK_AFTER_RECEIPT = 20
PEN_BLACK_STOCK_AFTER_SHIP = 30
PEN_BLACK_STOCK_AFTER_CONFIRM = 35
PEN_BLACK_FULL_STOCK = 40
ORDER_ID = "O1001"
RESERVATION_ID = "R2001"
PEN_BLACK = "PEN-BLACK"
NOTE_A5 = "NOTE-A5"
STAPLER = "STAPLER"
BACKORDER_STAPLER_COMMAND = "SELL;bob;STAPLER;5"
RESERVE_PEN_BLACK_COMMAND = "RESERVE;alice;PEN-BLACK;5;15"
RELEASE_RESERVATION_COMMAND = "RELEASE;R2001"


class MutableClock:
    def __init__(self) -> None:
        self._now = TEST_TIME

    def __call__(self) -> datetime:
        return self._now

    def advance_minutes(self, minutes: int) -> None:
        self._now += timedelta(minutes=minutes)


class WarehouseDeskAppTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = MutableClock()
        self.app = WarehouseDeskApp(clock=self.clock)
        self.app.seed_data()

    def test_seed_data_initializes_inventory_prices_and_cash(self) -> None:
        snapshot = self.app.snapshot()

        self.assertEqual(
            {PEN_BLACK: PEN_BLACK_FULL_STOCK, "PEN-BLUE": 25, NOTE_A5: 15, STAPLER: 4},
            snapshot.stock,
        )
        self.assertEqual(
            {PEN_BLACK: 0, "PEN-BLUE": 0, NOTE_A5: 0, STAPLER: 0},
            snapshot.reserved,
        )
        self.assertEqual(
            {PEN_BLACK: 1.5, "PEN-BLUE": 1.6, NOTE_A5: 4.0, STAPLER: 12.0},
            snapshot.prices,
        )
        self.assertEqual(INITIAL_CASH, snapshot.cash_balance)
        self.assertEqual(INITIAL_ORDER_NUMBER, snapshot.next_order_number)
        self.assertEqual(INITIAL_RESERVATION_NUMBER, snapshot.next_reservation_number)

    def test_recv_increases_stock_reduces_cash_and_logs_event(self) -> None:
        self.app.process_line("RECV;NOTE-A5;5;2.20")
        snapshot = self.app.snapshot()

        self.assertEqual(NOTE_A5_STOCK_AFTER_RECEIPT, snapshot.stock[NOTE_A5])
        self.assertEqual(POST_RECEIPT_CASH, snapshot.cash_balance)
        self.assertEqual(f"received 5 of {NOTE_A5} at 2.2", snapshot.event_log[-1])

    def test_sell_ships_when_stock_is_available(self) -> None:
        self.app.process_line("SELL;alice;PEN-BLACK;10")
        snapshot = self.app.snapshot()

        self.assertEqual(PEN_BLACK_STOCK_AFTER_SHIP, snapshot.stock[PEN_BLACK])
        self.assertEqual(PEN_BLACK, snapshot.orders[ORDER_ID].sku)
        self.assertEqual(10, snapshot.orders[ORDER_ID].qty)
        self.assertEqual("SHIPPED", snapshot.orders[ORDER_ID].status)
        self.assertEqual(POST_SHIP_CASH, snapshot.cash_balance)
        self.assertEqual(f"order {ORDER_ID} shipped to alice amount=15.0", snapshot.event_log[-1])

    def test_sell_backorders_when_available_stock_is_too_low(self) -> None:
        self.app.process_line(BACKORDER_STAPLER_COMMAND)
        snapshot = self.app.snapshot()

        self.assertEqual(4, snapshot.stock[STAPLER])
        self.assertEqual("BACKORDER", snapshot.orders[ORDER_ID].status)
        self.assertEqual(
            f"order {ORDER_ID} backordered for bob sku={STAPLER} qty=5",
            snapshot.event_log[-1],
        )

    def test_cancel_logs_when_order_does_not_exist(self) -> None:
        self.app.process_line("CANCEL;O9999")

        self.assertEqual(
            "cannot cancel O9999 because it does not exist",
            self.app.snapshot().event_log[-1],
        )

    def test_cancel_backorder_marks_order_cancelled(self) -> None:
        self.app.process_line(BACKORDER_STAPLER_COMMAND)
        self.app.process_line(f"CANCEL;{ORDER_ID}")

        self.assertEqual("CANCELLED", self.app.snapshot().orders[ORDER_ID].status)
        self.assertEqual(f"cancelled backorder {ORDER_ID}", self.app.snapshot().event_log[-1])

    def test_cancel_shipped_order_restocks_and_reverses_cash(self) -> None:
        self.app.process_line("SELL;alice;PEN-BLACK;10")
        self.app.process_line(f"CANCEL;{ORDER_ID}")
        snapshot = self.app.snapshot()

        self.assertEqual(PEN_BLACK_FULL_STOCK, snapshot.stock[PEN_BLACK])
        self.assertEqual(INITIAL_CASH, snapshot.cash_balance)
        self.assertEqual("CANCELLED_AFTER_SHIP", snapshot.orders[ORDER_ID].status)
        self.assertEqual(f"cancelled shipped order {ORDER_ID} with restock", snapshot.event_log[-1])

    def test_cancel_logs_when_order_state_cannot_be_cancelled(self) -> None:
        self.app.process_line(BACKORDER_STAPLER_COMMAND)
        self.app.process_line(f"CANCEL;{ORDER_ID}")
        self.app.process_line(f"CANCEL;{ORDER_ID}")

        self.assertEqual(
            f"order {ORDER_ID} could not be cancelled from state CANCELLED",
            self.app.snapshot().event_log[-1],
        )

    def test_count_logs_on_hand_reserved_and_available(self) -> None:
        self.app.process_line("COUNT;STAPLER")

        self.assertEqual(
            f"count {STAPLER} onHand=4 reserved=0 available=4",
            self.app.snapshot().event_log[-1],
        )

    def test_dump_prints_current_internal_state(self) -> None:
        stdout = io.StringIO()

        with redirect_stdout(stdout):
            self.app.process_line("DUMP")

        self.assertEqual(
            "---- dump ----\n"
            "stock={'PEN-BLACK': 40, 'PEN-BLUE': 25, 'NOTE-A5': 15, 'STAPLER': 4}\n"
            "reserved={'PEN-BLACK': 0, 'PEN-BLUE': 0, 'NOTE-A5': 0, 'STAPLER': 0}\n"
            "orders={}\n"
            f"cashBalance={INITIAL_CASH}\n",
            stdout.getvalue(),
        )

    def test_unknown_command_is_logged(self) -> None:
        self.app.process_line("MISSING;value")

        self.assertEqual("unknown command: MISSING;value", self.app.snapshot().event_log[-1])

    def test_invalid_command_shape_is_logged_as_unknown(self) -> None:
        self.app.process_line("SELL;alice;PEN-BLACK;many")

        self.assertEqual(
            "unknown command: SELL;alice;PEN-BLACK;many",
            self.app.snapshot().event_log[-1],
        )

    def test_end_of_day_report_summarizes_current_state(self) -> None:
        self.app.process_line("SELL;alice;PEN-BLACK;10")
        self.app.process_line(BACKORDER_STAPLER_COMMAND)
        self.app.process_line("CANCEL;O1002")
        stdout = io.StringIO()

        with redirect_stdout(stdout):
            self.app.print_end_of_day_report()

        self.assertEqual(
            "\n"
            "==== end of day ====\n"
            "orders shipped: 1\n"
            "orders backordered: 0\n"
            "orders cancelled: 1\n"
            "cash balance: 315.00\n"
            "low stock skus: ['STAPLER']\n"
            "\n"
            "events:\n"
            " - order O1001 shipped to alice amount=15.0\n"
            " - order O1002 backordered for bob sku=STAPLER qty=5\n"
            " - cancelled backorder O1002\n",
            stdout.getvalue(),
        )

    def test_reserve_marks_stock_as_reserved_and_records_expiry(self) -> None:
        self.app.process_line(RESERVE_PEN_BLACK_COMMAND)
        snapshot = self.app.snapshot()

        self.assertEqual(5, snapshot.reserved[PEN_BLACK])
        self.assertEqual("ACTIVE", snapshot.reservations[RESERVATION_ID].status)
        self.assertEqual(
            self.clock() + timedelta(minutes=FIFTEEN_MINUTES),
            snapshot.reservations[RESERVATION_ID].expires_at,
        )
        self.assertEqual(
            f"reservation {RESERVATION_ID} created for alice sku={PEN_BLACK} qty=5",
            snapshot.event_log[-1],
        )

    def test_reserve_rejects_when_available_stock_is_too_low(self) -> None:
        self.app.process_line("RESERVE;alice;STAPLER;5;15")
        snapshot = self.app.snapshot()

        self.assertEqual(0, snapshot.reserved[STAPLER])
        self.assertEqual({}, snapshot.reservations)
        self.assertEqual(
            f"reservation rejected for alice sku={STAPLER} qty=5",
            snapshot.event_log[-1],
        )

    def test_confirm_turns_an_active_reservation_into_a_shipped_order(self) -> None:
        self.app.process_line(RESERVE_PEN_BLACK_COMMAND)
        self.app.process_line(f"CONFIRM;{RESERVATION_ID}")
        snapshot = self.app.snapshot()

        self.assertEqual(PEN_BLACK_STOCK_AFTER_CONFIRM, snapshot.stock[PEN_BLACK])
        self.assertEqual(0, snapshot.reserved[PEN_BLACK])
        self.assertEqual("CONFIRMED", snapshot.reservations[RESERVATION_ID].status)
        self.assertEqual("SHIPPED", snapshot.orders[ORDER_ID].status)
        self.assertEqual(POST_CONFIRM_CASH, snapshot.cash_balance)
        self.assertEqual(
            f"reservation {RESERVATION_ID} confirmed as order {ORDER_ID} amount=7.5",
            snapshot.event_log[-1],
        )

    def test_confirm_logs_when_reservation_does_not_exist(self) -> None:
        self.app.process_line("CONFIRM;R9999")

        self.assertEqual(
            "cannot confirm R9999 because it does not exist",
            self.app.snapshot().event_log[-1],
        )

    def test_confirm_logs_when_reservation_is_not_active(self) -> None:
        self.app.process_line(RESERVE_PEN_BLACK_COMMAND)
        self.app.process_line(RELEASE_RESERVATION_COMMAND)
        self.app.process_line(f"CONFIRM;{RESERVATION_ID}")

        self.assertEqual(
            f"reservation {RESERVATION_ID} could not be confirmed from state RELEASED",
            self.app.snapshot().event_log[-1],
        )

    def test_release_returns_reserved_stock_to_availability(self) -> None:
        self.app.process_line(RESERVE_PEN_BLACK_COMMAND)
        self.app.process_line(RELEASE_RESERVATION_COMMAND)
        snapshot = self.app.snapshot()

        self.assertEqual(0, snapshot.reserved[PEN_BLACK])
        self.assertEqual("RELEASED", snapshot.reservations[RESERVATION_ID].status)
        self.assertEqual(f"reservation {RESERVATION_ID} released", snapshot.event_log[-1])

    def test_release_logs_when_reservation_does_not_exist(self) -> None:
        self.app.process_line("RELEASE;R9999")

        self.assertEqual(
            "cannot release R9999 because it does not exist",
            self.app.snapshot().event_log[-1],
        )

    def test_release_logs_when_reservation_is_not_active(self) -> None:
        self.app.process_line(RESERVE_PEN_BLACK_COMMAND)
        self.app.process_line(RELEASE_RESERVATION_COMMAND)
        self.app.process_line(RELEASE_RESERVATION_COMMAND)

        self.assertEqual(
            f"reservation {RESERVATION_ID} could not be released from state RELEASED",
            self.app.snapshot().event_log[-1],
        )

    def test_expired_reservations_are_released_automatically_before_next_command(self) -> None:
        self.app.process_line(RESERVE_PEN_BLACK_COMMAND)
        self.clock.advance_minutes(FIFTEEN_MINUTES)
        self.app.process_line(f"COUNT;{PEN_BLACK}")
        snapshot = self.app.snapshot()

        self.assertEqual(0, snapshot.reserved[PEN_BLACK])
        self.assertEqual("EXPIRED", snapshot.reservations[RESERVATION_ID].status)
        self.assertEqual(
            [
                f"reservation {RESERVATION_ID} created for alice sku={PEN_BLACK} qty=5",
                f"reservation {RESERVATION_ID} expired",
                f"count {PEN_BLACK} onHand=40 reserved=0 available=40",
            ],
            snapshot.event_log,
        )

    def test_snapshot_expires_reservations_without_a_follow_up_command(self) -> None:
        self.app.process_line(RESERVE_PEN_BLACK_COMMAND)
        self.clock.advance_minutes(SIXTEEN_MINUTES)
        snapshot = self.app.snapshot()

        self.assertEqual(0, snapshot.reserved[PEN_BLACK])
        self.assertEqual("EXPIRED", snapshot.reservations[RESERVATION_ID].status)
        self.assertEqual(f"reservation {RESERVATION_ID} expired", snapshot.event_log[-1])


if __name__ == "__main__":
    unittest.main()
