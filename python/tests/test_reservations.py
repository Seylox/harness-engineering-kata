import unittest

from src.warehouse.warehouse_desk_app import WarehouseDeskApp


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def advance_minutes(self, minutes: int):
        self.now += minutes * 60


class ReservationFeatureTest(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.app = WarehouseDeskApp(clock=self.clock)
        self.app.seed_data()

    def test_confirm_ships_reserved_stock(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;5;10")
        self.app.process_line("CONFIRM;R1")
        self.assertEqual(self.app.get_reservation_status("R1"), "CONFIRMED")
        self.assertEqual(self.app.get_order_status("O1001"), "SHIPPED")
        self.assertEqual(self.app.get_available_stock("PEN-BLACK"), 35)
        self.assertEqual(self.app.get_cash_balance(), 307.5)

    def test_release_returns_stock_to_availability(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;5;10")
        self.app.process_line("RELEASE;R1")
        self.assertEqual(self.app.get_reservation_status("R1"), "RELEASED")
        self.assertEqual(self.app.get_available_stock("PEN-BLACK"), 40)

    def test_expired_reservation_is_released_automatically(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;5;1")
        self.clock.advance_minutes(1)
        self.app.process_line("COUNT;PEN-BLACK")
        self.assertEqual(self.app.get_reservation_status("R1"), "EXPIRED")
        self.assertEqual(self.app.get_available_stock("PEN-BLACK"), 40)


if __name__ == "__main__":
    unittest.main()
