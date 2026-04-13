import unittest

from src.warehouse.warehouse_desk_app import WarehouseDeskApp


class WarehouseDeskAppTest(unittest.TestCase):
    def test_cancelling_shipped_order_restocks_stock_and_cash(self):
        app = WarehouseDeskApp()
        app.seed_data()

        app.process_line("SELL;alice;STAPLER;2")
        app.process_line("CANCEL;O1001")

        self.assertEqual(4, app._stock["STAPLER"])
        self.assertEqual(300.0, app._cash_balance)
        self.assertEqual("CANCELLED_AFTER_SHIP", app._order_status["O1001"])
