import io
import unittest
from contextlib import redirect_stdout

from src.warehouse.warehouse_desk_app import WarehouseConsoleRenderer, WarehouseDeskApp


class WarehouseDeskAppTest(unittest.TestCase):
    def setUp(self):
        self.app = WarehouseDeskApp()
        self.app.seed_data()

    def test_seed_data_initializes_state(self):
        snapshot = self.app.snapshot()

        self.assertEqual(snapshot.stock["PEN-BLACK"], 40)
        self.assertEqual(snapshot.reserved["STAPLER"], 0)
        self.assertEqual(snapshot.price["NOTE-A5"], 4.0)
        self.assertEqual(snapshot.cash_balance, 300.0)
        self.assertEqual(snapshot.next_order_number, 1001)

    def test_receive_updates_stock_cash_and_event_log(self):
        self.app.process_line("RECV;NOTE-A5;5;2.20")
        snapshot = self.app.snapshot()

        self.assertEqual(snapshot.stock["NOTE-A5"], 20)
        self.assertEqual(snapshot.cash_balance, 289.0)
        self.assertEqual(self.app.events()[-1], "received 5 of NOTE-A5 at 2.2")

    def test_sell_ships_when_stock_is_available(self):
        self.app.process_line("SELL;alice;PEN-BLACK;10")
        snapshot = self.app.snapshot()
        order = snapshot.orders["O1001"]

        self.assertEqual(snapshot.stock["PEN-BLACK"], 30)
        self.assertEqual(order.status, "SHIPPED")
        self.assertEqual(order.sku, "PEN-BLACK")
        self.assertEqual(order.qty, 10)
        self.assertEqual(snapshot.cash_balance, 315.0)
        self.assertEqual(
            self.app.events()[-1],
            "order O1001 shipped to alice amount=15.0",
        )

    def test_sell_backorders_when_available_stock_is_too_low(self):
        self.app.process_line("SELL;bob;STAPLER;5")
        snapshot = self.app.snapshot()

        self.assertEqual(snapshot.stock["STAPLER"], 4)
        self.assertEqual(snapshot.orders["O1001"].status, "BACKORDER")
        self.assertEqual(
            self.app.events()[-1],
            "order O1001 backordered for bob sku=STAPLER qty=5",
        )

    def test_cancel_logs_missing_order(self):
        self.app.process_line("CANCEL;O9999")

        self.assertEqual(
            self.app.events()[-1],
            "cannot cancel O9999 because it does not exist",
        )

    def test_cancel_backorder_marks_order_as_cancelled(self):
        self.app.process_line("SELL;bob;STAPLER;5")
        self.app.process_line("CANCEL;O1001")
        snapshot = self.app.snapshot()

        self.assertEqual(snapshot.orders["O1001"].status, "CANCELLED")
        self.assertEqual(self.app.events()[-1], "cancelled backorder O1001")

    def test_cancel_shipped_order_restocks_and_reverses_cash(self):
        self.app.process_line("SELL;alice;PEN-BLACK;10")
        self.app.process_line("CANCEL;O1001")
        snapshot = self.app.snapshot()

        self.assertEqual(snapshot.stock["PEN-BLACK"], 40)
        self.assertEqual(snapshot.cash_balance, 300.0)
        self.assertEqual(snapshot.orders["O1001"].status, "CANCELLED_AFTER_SHIP")
        self.assertEqual(
            self.app.events()[-1],
            "cancelled shipped order O1001 with restock",
        )

    def test_cancel_logs_invalid_transition(self):
        self.app.process_line("SELL;bob;STAPLER;5")
        self.app.process_line("CANCEL;O1001")
        self.app.process_line("CANCEL;O1001")

        self.assertEqual(
            self.app.events()[-1],
            "order O1001 could not be cancelled from state CANCELLED",
        )

    def test_count_logs_on_hand_reserved_and_available(self):
        self.app.process_line("COUNT;NOTE-A5")

        self.assertEqual(
            self.app.events()[-1],
            "count NOTE-A5 onHand=15 reserved=0 available=15",
        )

    def test_dump_prints_current_state(self):
        stream = io.StringIO()

        with redirect_stdout(stream):
            self.app.process_line("DUMP")

        self.assertEqual(
            stream.getvalue(),
            "---- dump ----\n"
            "stock={'PEN-BLACK': 40, 'PEN-BLUE': 25, 'NOTE-A5': 15, 'STAPLER': 4}\n"
            "reserved={'PEN-BLACK': 0, 'PEN-BLUE': 0, 'NOTE-A5': 0, 'STAPLER': 0}\n"
            "orders={}\n"
            "cashBalance=300.0\n",
        )

    def test_unknown_command_is_logged(self):
        self.app.process_line("NOPE;anything")

        self.assertEqual(self.app.events()[-1], "unknown command: NOPE;anything")

    def test_missing_command_arguments_are_logged_as_invalid(self):
        self.app.process_line("SELL;alice;PEN-BLACK")

        self.assertEqual(self.app.events()[-1], "invalid command: SELL;alice;PEN-BLACK")

    def test_invalid_numeric_values_are_logged_as_invalid(self):
        self.app.process_line("RECV;NOTE-A5;five;2.20")

        self.assertEqual(self.app.events()[-1], "invalid command: RECV;NOTE-A5;five;2.20")

    def test_public_count_snapshot_reports_inventory_levels(self):
        snapshot = self.app.count_snapshot("NOTE-A5")

        self.assertEqual(snapshot.sku, "NOTE-A5")
        self.assertEqual(snapshot.on_hand, 15)
        self.assertEqual(snapshot.reserved, 0)
        self.assertEqual(snapshot.available, 15)

    def test_renderer_formats_dump_snapshot(self):
        renderer = WarehouseConsoleRenderer()

        self.assertEqual(
            renderer.render_dump(self.app.snapshot()),
            "---- dump ----\n"
            "stock={'PEN-BLACK': 40, 'PEN-BLUE': 25, 'NOTE-A5': 15, 'STAPLER': 4}\n"
            "reserved={'PEN-BLACK': 0, 'PEN-BLUE': 0, 'NOTE-A5': 0, 'STAPLER': 0}\n"
            "orders={}\n"
            "cashBalance=300.0\n",
        )

    def test_end_of_day_report_summarizes_orders_low_stock_and_events(self):
        self.app.process_line("SELL;alice;PEN-BLACK;10")
        self.app.process_line("SELL;bob;STAPLER;5")
        self.app.process_line("CANCEL;O1002")
        stream = io.StringIO()

        with redirect_stdout(stream):
            self.app.print_end_of_day_report()

        self.assertEqual(
            stream.getvalue(),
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
        )

    def test_run_demo_day_executes_scripted_flow(self):
        stream = io.StringIO()

        with redirect_stdout(stream):
            self.app.run_demo_day()

        report = stream.getvalue()
        self.assertIn("orders shipped: 3", report)
        self.assertIn("orders cancelled: 1", report)
        self.assertIn("cash balance: 384.00", report)
        self.assertIn("order O1004 shipped to dan amount=56.0", report)


class ReservationFeatureTest(unittest.TestCase):
    def setUp(self):
        self.now = 1_000.0
        self.app = WarehouseDeskApp(clock=self._clock)
        self.app.seed_data()

    def _clock(self):
        return self.now

    def test_reserve_holds_stock_and_logs_reservation(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;5;10")
        snapshot = self.app.snapshot()

        self.assertEqual(snapshot.reserved["PEN-BLACK"], 5)
        self.assertEqual(snapshot.reservations["R2001"].status, "ACTIVE")
        self.assertEqual(
            self.app.events()[-1],
            "reservation R2001 created for alice sku=PEN-BLACK qty=5",
        )

    def test_reserve_rejects_when_available_stock_is_insufficient(self):
        self.app.process_line("RESERVE;alice;STAPLER;5;10")
        snapshot = self.app.snapshot()

        self.assertEqual(snapshot.reserved["STAPLER"], 0)
        self.assertEqual(snapshot.reservations, {})
        self.assertEqual(
            self.app.events()[-1],
            "reservation rejected for alice sku=STAPLER qty=5",
        )

    def test_sell_respects_reserved_stock(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;35;10")
        self.app.process_line("SELL;bob;PEN-BLACK;10")
        snapshot = self.app.snapshot()

        self.assertEqual(snapshot.orders["O1001"].status, "BACKORDER")

    def test_confirm_converts_reservation_into_shipped_order(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;5;10")
        self.app.process_line("CONFIRM;R2001")
        snapshot = self.app.snapshot()
        reservation = snapshot.reservations["R2001"]

        self.assertEqual(snapshot.reserved["PEN-BLACK"], 0)
        self.assertEqual(snapshot.stock["PEN-BLACK"], 35)
        self.assertEqual(snapshot.orders["O1001"].status, "SHIPPED")
        self.assertEqual(reservation.status, "CONFIRMED")
        self.assertEqual(reservation.order_id, "O1001")
        self.assertEqual(snapshot.cash_balance, 307.5)
        self.assertEqual(
            self.app.events()[-1],
            "reservation R2001 confirmed as order O1001 amount=7.5",
        )

    def test_confirm_logs_missing_reservation(self):
        self.app.process_line("CONFIRM;R9999")

        self.assertEqual(
            self.app.events()[-1],
            "cannot confirm R9999 because it does not exist",
        )

    def test_confirm_rejects_non_active_reservation(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;5;10")
        self.app.process_line("RELEASE;R2001")
        self.app.process_line("CONFIRM;R2001")

        self.assertEqual(
            self.app.events()[-1],
            "reservation R2001 could not be confirmed from state RELEASED",
        )

    def test_release_returns_reserved_stock(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;5;10")
        self.app.process_line("RELEASE;R2001")
        snapshot = self.app.snapshot()

        self.assertEqual(snapshot.reserved["PEN-BLACK"], 0)
        self.assertEqual(snapshot.reservations["R2001"].status, "RELEASED")
        self.assertEqual(self.app.events()[-1], "released reservation R2001")

    def test_release_logs_missing_reservation(self):
        self.app.process_line("RELEASE;R9999")

        self.assertEqual(
            self.app.events()[-1],
            "cannot release R9999 because it does not exist",
        )

    def test_release_rejects_non_active_reservation(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;5;10")
        self.app.process_line("CONFIRM;R2001")
        self.app.process_line("RELEASE;R2001")

        self.assertEqual(
            self.app.events()[-1],
            "reservation R2001 could not be released from state CONFIRMED",
        )

    def test_expired_reservation_is_released_before_next_command(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;5;1")
        self.now += 61
        self.app.process_line("COUNT;PEN-BLACK")
        snapshot = self.app.snapshot()
        events = self.app.events()

        self.assertEqual(snapshot.reserved["PEN-BLACK"], 0)
        self.assertEqual(snapshot.reservations["R2001"].status, "EXPIRED")
        self.assertEqual(events[-2], "expired reservation R2001")
        self.assertEqual(
            events[-1],
            "count PEN-BLACK onHand=40 reserved=0 available=40",
        )

    def test_report_expires_reservations_automatically(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;5;1")
        self.now += 61
        stream = io.StringIO()

        with redirect_stdout(stream):
            self.app.print_end_of_day_report()

        self.assertEqual(self.app.events()[-1], "expired reservation R2001")
        self.assertIn(" - expired reservation R2001\n", stream.getvalue())

    def test_invalid_reservation_minutes_are_logged_as_invalid(self):
        self.app.process_line("RESERVE;alice;PEN-BLACK;5;soon")

        self.assertEqual(self.app.events()[-1], "invalid command: RESERVE;alice;PEN-BLACK;5;soon")

    def test_public_end_of_day_snapshot_summarizes_current_state(self):
        self.app.process_line("SELL;alice;PEN-BLACK;10")
        snapshot = self.app.end_of_day_snapshot()

        self.assertEqual(snapshot.shipped, 1)
        self.assertEqual(snapshot.backorder, 0)
        self.assertEqual(snapshot.cancelled, 0)
        self.assertEqual(snapshot.cash_balance, 315.0)
        self.assertEqual(snapshot.low_stock_skus, ["STAPLER"])
        self.assertEqual(snapshot.events[-1], "order O1001 shipped to alice amount=15.0")

    def test_renderer_formats_end_of_day_snapshot(self):
        renderer = WarehouseConsoleRenderer()
        self.app.process_line("SELL;alice;PEN-BLACK;10")

        self.assertEqual(
            renderer.render_end_of_day(self.app.end_of_day_snapshot()),
            "\n"
            "==== end of day ====\n"
            "orders shipped: 1\n"
            "orders backordered: 0\n"
            "orders cancelled: 0\n"
            "cash balance: 315.00\n"
            "low stock skus: ['STAPLER']\n"
            "\n"
            "events:\n"
            " - order O1001 shipped to alice amount=15.0\n",
        )


if __name__ == "__main__":
    unittest.main()
