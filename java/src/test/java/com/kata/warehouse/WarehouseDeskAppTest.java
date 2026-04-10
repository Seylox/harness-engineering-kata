package com.kata.warehouse;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.LocalDateTime;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

class WarehouseDeskAppTest {
    private final AtomicReference<LocalDateTime> now = new AtomicReference<>(LocalDateTime.of(2026, 1, 1, 9, 0));
    private WarehouseDeskApp app;

    @BeforeEach
    void setUp() {
        app = new WarehouseDeskApp(now::get);
        app.seedData();
    }

    @Test
    void reserveReducesAvailabilityWithoutShipping() {
        app.processLine("RESERVE;alice;PEN-BLACK;5;30");

        assertEquals(40, app.stockFor("PEN-BLACK"));
        assertEquals(5, app.reservedFor("PEN-BLACK"));
        assertEquals("ACTIVE", app.reservationStatus("R5001"));
    }

    @Test
    void reserveRejectsWhenAvailableStockIsTooLow() {
        app.processLine("RESERVE;alice;STAPLER;4;30");
        app.processLine("RESERVE;bob;STAPLER;1;30");

        assertEquals(4, app.stockFor("STAPLER"));
        assertEquals(4, app.reservedFor("STAPLER"));
        assertNull(app.reservationStatus("R5002"));
        assertEquals("reservation rejected for bob sku=STAPLER qty=1", app.eventLog().get(app.eventLog().size() - 1));
    }

    @Test
    void confirmTurnsReservationIntoShippedOrder() {
        app.processLine("RESERVE;alice;NOTE-A5;3;15");
        app.processLine("CONFIRM;R5001");

        assertEquals(12, app.stockFor("NOTE-A5"));
        assertEquals(0, app.reservedFor("NOTE-A5"));
        assertEquals("SHIPPED", app.orderStatus("R5001"));
        assertEquals("SHIPPED", app.reservationStatus("R5001"));
        assertEquals(312.0, app.cashBalance());
    }

    @Test
    void releaseRestoresAvailability() {
        app.processLine("RESERVE;alice;PEN-BLUE;6;20");
        app.processLine("RELEASE;R5001");

        assertEquals(25, app.stockFor("PEN-BLUE"));
        assertEquals(0, app.reservedFor("PEN-BLUE"));
        assertEquals("RELEASED", app.reservationStatus("R5001"));
    }

    @Test
    void reservationsExpireAutomaticallyBeforeNextCommand() {
        app.processLine("RESERVE;alice;PEN-BLACK;8;5");

        now.set(now.get().plusMinutes(6));
        app.processLine("COUNT;PEN-BLACK");

        assertEquals(0, app.reservedFor("PEN-BLACK"));
        assertEquals("EXPIRED", app.reservationStatus("R5001"));
        assertTrue(app.eventLog().contains("reservation R5001 expired"));
    }

    @Test
    void expiredReservationCannotBeConfirmed() {
        app.processLine("RESERVE;alice;PEN-BLACK;2;1");

        now.set(now.get().plusMinutes(2));
        app.processLine("CONFIRM;R5001");

        assertEquals("EXPIRED", app.reservationStatus("R5001"));
        assertEquals(
            "reservation R5001 cannot be confirmed from state EXPIRED",
            app.eventLog().get(app.eventLog().size() - 1)
        );
    }
}
