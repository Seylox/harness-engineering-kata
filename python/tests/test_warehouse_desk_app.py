from datetime import datetime, timedelta
import unittest

from src.warehouse.warehouse_desk_app import WarehouseDeskApp


class WarehouseDeskAppTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 1, 9, 0, 0)
        self.app = WarehouseDeskApp(clock=lambda: self.now)
        self.app.seed_data()

    def test_reserve_reduces_available_stock_without_shipping(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;5;30")

        self.assertEqual(40, self.app.stock_for("PEN-BLACK"))
        self.assertEqual(5, self.app.reserved_for("PEN-BLACK"))
        self.assertEqual("ACTIVE", self.app.reservation_status("R5001"))

    def test_reserve_rejects_when_available_stock_is_too_low(self):
        self.app.process_line("RESERVE;alice;STAPLER;4;30")
        self.app.process_line("RESERVE;bob;STAPLER;1;30")

        self.assertEqual(4, self.app.stock_for("STAPLER"))
        self.assertEqual(4, self.app.reserved_for("STAPLER"))
        self.assertIsNone(self.app.reservation_status("R5002"))
        self.assertIn(
            "reservation rejected for bob sku=STAPLER qty=1",
            self.app.event_log()[-1],
        )

    def test_confirm_turns_reservation_into_shipped_order(self):
        self.app.process_line("RESERVE;alice;NOTE-A5;3;15")
        self.app.process_line("CONFIRM;R5001")

        self.assertEqual(12, self.app.stock_for("NOTE-A5"))
        self.assertEqual(0, self.app.reserved_for("NOTE-A5"))
        self.assertEqual("SHIPPED", self.app.order_status("R5001"))
        self.assertEqual("SHIPPED", self.app.reservation_status("R5001"))
        self.assertEqual(312.0, self.app.cash_balance())

    def test_release_restores_availability(self):
        self.app.process_line("RESERVE;alice;PEN-BLUE;6;20")
        self.app.process_line("RELEASE;R5001")

        self.assertEqual(25, self.app.stock_for("PEN-BLUE"))
        self.assertEqual(0, self.app.reserved_for("PEN-BLUE"))
        self.assertEqual("RELEASED", self.app.reservation_status("R5001"))

    def test_reservations_expire_automatically_before_next_command(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;8;5")

        self.now += timedelta(minutes=6)
        self.app.process_line("COUNT;PEN-BLACK")

        self.assertEqual(0, self.app.reserved_for("PEN-BLACK"))
        self.assertEqual("EXPIRED", self.app.reservation_status("R5001"))
        self.assertIn("reservation R5001 expired", self.app.event_log())

    def test_expired_reservation_cannot_be_confirmed(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;2;1")

        self.now += timedelta(minutes=2)
        self.app.process_line("CONFIRM;R5001")

        self.assertEqual("EXPIRED", self.app.reservation_status("R5001"))
        self.assertIn(
            "reservation R5001 cannot be confirmed from state EXPIRED",
            self.app.event_log()[-1],
        )


if __name__ == "__main__":
    unittest.main()
