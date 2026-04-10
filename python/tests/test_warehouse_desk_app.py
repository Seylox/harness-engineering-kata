import io
import unittest
from contextlib import redirect_stdout

from src.warehouse.warehouse_desk_app import WarehouseDeskApp


def capture_output(action):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        action()
    return buffer.getvalue()


class WarehouseDeskAppRegressionTests(unittest.TestCase):
    def setUp(self):
        self.app = WarehouseDeskApp()
        self.app.seed_data()

    def test_count_reports_seeded_inventory(self):
        self.app.process_line("COUNT;PEN-BLACK")

        report = capture_output(self.app.print_end_of_day_report)

        self.assertIn("count PEN-BLACK onHand=40 reserved=0 available=40", report)
        self.assertIn("orders shipped: 0", report)
        self.assertIn("cash balance: 300.00", report)

    def test_receive_updates_stock_and_cash_dump(self):
        self.app.process_line("RECV;NOTE-A5;5;2.20")

        dump = capture_output(lambda: self.app.process_line("DUMP"))

        self.assertIn("'NOTE-A5': 20", dump)
        self.assertIn("cashBalance=289.0", dump)

    def test_sell_ships_when_stock_is_available(self):
        self.app.process_line("SELL;alice;PEN-BLACK;10")

        dump = capture_output(lambda: self.app.process_line("DUMP"))
        report = capture_output(self.app.print_end_of_day_report)

        self.assertIn("'PEN-BLACK': 30", dump)
        self.assertIn("'O1001': 'SHIPPED'", dump)
        self.assertIn("orders shipped: 1", report)
        self.assertIn("order O1001 shipped to alice amount=15.0", report)

    def test_sell_backorders_when_available_stock_is_too_low(self):
        self.app.process_line("SELL;bob;STAPLER;5")

        dump = capture_output(lambda: self.app.process_line("DUMP"))
        report = capture_output(self.app.print_end_of_day_report)

        self.assertIn("'STAPLER': 4", dump)
        self.assertIn("'O1001': 'BACKORDER'", dump)
        self.assertIn("orders backordered: 1", report)
        self.assertIn("order O1001 backordered for bob sku=STAPLER qty=5", report)

    def test_cancelled_shipped_order_restock_and_reverses_cash(self):
        self.app.process_line("SELL;alice;PEN-BLUE;2")
        self.app.process_line("CANCEL;O1001")

        dump = capture_output(lambda: self.app.process_line("DUMP"))
        report = capture_output(self.app.print_end_of_day_report)

        self.assertIn("'PEN-BLUE': 25", dump)
        self.assertIn("'O1001': 'CANCELLED_AFTER_SHIP'", dump)
        self.assertIn("cashBalance=300.0", dump)
        self.assertIn("orders cancelled: 1", report)
        self.assertIn("cancelled shipped order O1001 with restock", report)

    def test_cancelled_backorder_updates_status(self):
        self.app.process_line("SELL;bob;STAPLER;5")
        self.app.process_line("CANCEL;O1001")

        report = capture_output(self.app.print_end_of_day_report)

        self.assertIn("orders backordered: 0", report)
        self.assertIn("orders cancelled: 1", report)
        self.assertIn("cancelled backorder O1001", report)

    def test_unknown_command_is_logged(self):
        self.app.process_line("BOGUS;anything")

        report = capture_output(self.app.print_end_of_day_report)

        self.assertIn("unknown command: BOGUS;anything", report)

    def test_run_demo_day_matches_current_scenario(self):
        output = capture_output(self.app.run_demo_day)

        self.assertIn("orders shipped: 3", output)
        self.assertIn("orders backordered: 0", output)
        self.assertIn("orders cancelled: 1", output)
        self.assertIn("cash balance: 384.00", output)
        self.assertIn("order O1002 backordered for bob sku=STAPLER qty=5", output)


if __name__ == "__main__":
    unittest.main()
