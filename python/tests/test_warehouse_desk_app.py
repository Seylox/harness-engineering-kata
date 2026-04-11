from datetime import datetime, timedelta
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from warehouse.warehouse_desk_app import WarehouseDeskApp


class WarehouseDeskAppTest(unittest.TestCase):
    def test_reserve_reduces_available_stock_and_returns_reservation_id(self):
        app = WarehouseDeskApp()
        app.seed_data()

        app.process_line("RESERVE;alice;PEN-BLACK;5;30")
        app.process_line("COUNT;PEN-BLACK")

        self.assertEqual("R2001", app._last_reservation_id)
        self.assertEqual(40, app._stock["PEN-BLACK"])
        self.assertEqual(5, app._reserved["PEN-BLACK"])
        self.assertEqual(
            "count PEN-BLACK onHand=40 reserved=5 available=35",
            app._event_log[-1],
        )

    def test_reserve_rejects_request_when_available_stock_is_insufficient(self):
        app = WarehouseDeskApp()
        app.seed_data()

        app.process_line("RESERVE;alice;STAPLER;5;30")
        app.process_line("COUNT;STAPLER")

        self.assertIsNone(app._last_reservation_id)
        self.assertEqual({}, app._reservations)
        self.assertEqual(4, app._stock["STAPLER"])
        self.assertEqual(0, app._reserved["STAPLER"])
        self.assertEqual(
            "count STAPLER onHand=4 reserved=0 available=4",
            app._event_log[-1],
        )

    def test_confirm_turns_reservation_into_shipped_order(self):
        app = WarehouseDeskApp()
        app.seed_data()

        app.process_line("RESERVE;alice;PEN-BLACK;5;30")
        app.process_line("CONFIRM;R2001")
        app.process_line("COUNT;PEN-BLACK")

        self.assertEqual("SHIPPED", app._order_status["O1001"])
        self.assertEqual("PEN-BLACK", app._order_sku["O1001"])
        self.assertEqual(5, app._order_qty["O1001"])
        self.assertEqual(35, app._stock["PEN-BLACK"])
        self.assertEqual(0, app._reserved["PEN-BLACK"])
        self.assertEqual(
            "count PEN-BLACK onHand=35 reserved=0 available=35",
            app._event_log[-1],
        )

    def test_release_returns_reserved_stock_to_availability(self):
        app = WarehouseDeskApp()
        app.seed_data()

        app.process_line("RESERVE;alice;PEN-BLACK;5;30")
        app.process_line("RELEASE;R2001")
        app.process_line("COUNT;PEN-BLACK")

        self.assertEqual("RELEASED", app._reservations["R2001"]["status"])
        self.assertEqual(40, app._stock["PEN-BLACK"])
        self.assertEqual(0, app._reserved["PEN-BLACK"])
        self.assertEqual({}, app._order_status)
        self.assertEqual(
            "count PEN-BLACK onHand=40 reserved=0 available=40",
            app._event_log[-1],
        )

    def test_expired_reservation_returns_stock_to_availability(self):
        app = WarehouseDeskApp()
        app.seed_data()
        current_time = datetime(2026, 1, 1, 9, 0, 0)
        app._now_provider = lambda: current_time

        app.process_line("RESERVE;alice;PEN-BLACK;5;30")
        current_time = current_time + timedelta(minutes=31)
        app.process_line("COUNT;PEN-BLACK")

        self.assertEqual("EXPIRED", app._reservations["R2001"]["status"])
        self.assertEqual(40, app._stock["PEN-BLACK"])
        self.assertEqual(0, app._reserved["PEN-BLACK"])
        self.assertEqual(
            "count PEN-BLACK onHand=40 reserved=0 available=40",
            app._event_log[-1],
        )


if __name__ == "__main__":
    unittest.main()
