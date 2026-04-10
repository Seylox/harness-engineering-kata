from datetime import datetime, timedelta
import io
import unittest
from contextlib import redirect_stdout

from src.warehouse.warehouse_desk_app import WarehouseDeskApp


class TestClock:
    def __init__(self, now: datetime):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, *, minutes: int):
        self.now += timedelta(minutes=minutes)


def capture_output(action):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        action()
    return buffer.getvalue()


class ReservationFeatureTests(unittest.TestCase):
    def setUp(self):
        self.clock = TestClock(datetime(2026, 4, 10, 9, 0, 0))
        self.app = WarehouseDeskApp(clock=self.clock)
        self.app.seed_data()

    def test_reserve_reduces_available_stock_without_shipping(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;5;30")

        snapshot = self.app.snapshot()
        report = capture_output(self.app.print_end_of_day_report)

        self.assertEqual(snapshot.stock["PEN-BLACK"], 40)
        self.assertEqual(snapshot.reserved["PEN-BLACK"], 5)
        self.assertEqual(snapshot.reservations["R5001"], "ACTIVE")
        self.assertEqual(snapshot.orders, {})
        self.assertIn("reserved 5 of PEN-BLACK for alice until 2026-04-10T09:30:00", report)

    def test_reserve_rejects_when_available_stock_is_too_low(self):
        self.app.process_line("RESERVE;bob;STAPLER;5;15")

        snapshot = self.app.snapshot()
        report = capture_output(self.app.print_end_of_day_report)

        self.assertEqual(snapshot.reserved["STAPLER"], 0)
        self.assertEqual(snapshot.reservations, {})
        self.assertIn("reservation rejected for bob sku=STAPLER qty=5", report)

    def test_confirm_turns_reservation_into_shipped_order(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;5;30")
        self.app.process_line("CONFIRM;R5001")

        snapshot = self.app.snapshot()
        report = capture_output(self.app.print_end_of_day_report)

        self.assertEqual(snapshot.stock["PEN-BLACK"], 35)
        self.assertEqual(snapshot.reserved["PEN-BLACK"], 0)
        self.assertEqual(snapshot.reservations["R5001"], "CONFIRMED")
        self.assertEqual(snapshot.orders["O1001"], "SHIPPED")
        self.assertEqual(snapshot.cash_balance, 307.5)
        self.assertIn("confirmed reservation R5001 as order O1001 amount=7.5", report)

    def test_release_returns_reserved_stock_to_availability(self):
        self.app.process_line("RESERVE;alice;NOTE-A5;3;30")
        self.app.process_line("RELEASE;R5001")

        snapshot = self.app.snapshot()
        report = capture_output(self.app.print_end_of_day_report)

        self.assertEqual(snapshot.stock["NOTE-A5"], 15)
        self.assertEqual(snapshot.reserved["NOTE-A5"], 0)
        self.assertEqual(snapshot.reservations["R5001"], "RELEASED")
        self.assertIn("released reservation R5001", report)

    def test_active_reservation_expires_on_next_command_after_deadline(self):
        self.app.process_line("RESERVE;alice;PEN-BLUE;4;10")
        self.clock.advance(minutes=11)

        self.app.process_line("COUNT;PEN-BLUE")

        snapshot = self.app.snapshot()
        report = capture_output(self.app.print_end_of_day_report)

        self.assertEqual(snapshot.reserved["PEN-BLUE"], 0)
        self.assertEqual(snapshot.reservations["R5001"], "EXPIRED")
        self.assertIn("expired reservation R5001", report)
        self.assertIn("count PEN-BLUE onHand=25 reserved=0 available=25", report)

    def test_confirm_rejects_non_active_reservation(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;2;10")
        self.app.process_line("RELEASE;R5001")
        self.app.process_line("CONFIRM;R5001")

        snapshot = self.app.snapshot()
        report = capture_output(self.app.print_end_of_day_report)

        self.assertEqual(snapshot.orders, {})
        self.assertIn("reservation R5001 could not be confirmed from state RELEASED", report)

    def test_invalid_command_shape_is_logged_deterministically(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;abc;10")

        report = capture_output(self.app.print_end_of_day_report)

        self.assertIn("invalid command: RESERVE;alice;PEN-BLACK;abc;10", report)


if __name__ == "__main__":
    unittest.main()
