package com.kata.warehouse;

import java.time.Clock;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

public class WarehouseDeskApp {
    private static final String ACTIVE = "ACTIVE";
    private static final String RELEASED = "RELEASED";
    private static final String EXPIRED = "EXPIRED";
    private static final String CONFIRMED = "CONFIRMED";
    private static final String SHIPPED = "SHIPPED";
    private static final String BACKORDER = "BACKORDER";
    private static final String CANCELLED = "CANCELLED";
    private static final String CANCELLED_AFTER_SHIP = "CANCELLED_AFTER_SHIP";
    private static final long MILLIS_PER_MINUTE = 60_000L;

    private final Map<String, Integer> stockBySku = new HashMap<>();
    private final Map<String, Integer> reservedBySku = new HashMap<>();
    private final Map<String, Double> priceBySku = new HashMap<>();
    private final Map<String, String> orderStatus = new HashMap<>();
    private final Map<String, String> orderSku = new HashMap<>();
    private final Map<String, Integer> orderQty = new HashMap<>();
    private final Map<String, Reservation> reservations = new HashMap<>();
    private final List<String> eventLog = new ArrayList<>();
    private final Clock clock;
    private double cashBalance;
    private int nextOrderNumber;
    private int nextReservationNumber;

    public WarehouseDeskApp() {
        this(Clock.systemUTC());
    }

    public WarehouseDeskApp(Clock clock) {
        this.clock = clock;
    }

    public void seedData() {
        stockBySku.clear();
        reservedBySku.clear();
        priceBySku.clear();
        orderStatus.clear();
        orderSku.clear();
        orderQty.clear();
        reservations.clear();
        eventLog.clear();

        stockBySku.put("PEN-BLACK", 40);
        stockBySku.put("PEN-BLUE", 25);
        stockBySku.put("NOTE-A5", 15);
        stockBySku.put("STAPLER", 4);

        reservedBySku.put("PEN-BLACK", 0);
        reservedBySku.put("PEN-BLUE", 0);
        reservedBySku.put("NOTE-A5", 0);
        reservedBySku.put("STAPLER", 0);

        priceBySku.put("PEN-BLACK", 1.5);
        priceBySku.put("PEN-BLUE", 1.6);
        priceBySku.put("NOTE-A5", 4.0);
        priceBySku.put("STAPLER", 12.0);

        cashBalance = 300.0;
        nextOrderNumber = 1001;
        nextReservationNumber = 1;
    }

    public void runDemoDay() {
        List<String> commands = List.of(
            "RESERVE;alice;PEN-BLACK;5;10",
            "COUNT;PEN-BLACK",
            "CONFIRM;R1",
            "DUMP"
        );
        for (String command : commands) {
            processLine(command);
        }
        printEndOfDayReport();
    }

    public void processLine(String line) {
        expireReservations();
        String[] parts = line.split(";");
        String type = parts[0];

        if ("RECV".equals(type)) {
            receive(parts);
        } else if ("SELL".equals(type)) {
            sell(parts);
        } else if ("CANCEL".equals(type)) {
            cancel(parts);
        } else if ("COUNT".equals(type)) {
            count(parts);
        } else if ("DUMP".equals(type)) {
            dump();
        } else if ("RESERVE".equals(type)) {
            reserve(parts);
        } else if ("CONFIRM".equals(type)) {
            confirm(parts[1].trim());
        } else if ("RELEASE".equals(type)) {
            release(parts[1].trim());
        } else {
            eventLog.add("unknown command: " + line);
        }
    }

    public int getAvailableStock(String sku) {
        return stockBySku.getOrDefault(sku, 0) - reservedBySku.getOrDefault(sku, 0);
    }

    public String getReservationStatus(String reservationId) {
        Reservation reservation = reservations.get(reservationId);
        return reservation == null ? null : reservation.status;
    }

    public String getOrderStatus(String orderId) {
        return orderStatus.get(orderId);
    }

    public double getCashBalance() {
        return cashBalance;
    }

    public List<String> getEventLog() {
        return new ArrayList<>(eventLog);
    }

    private void receive(String[] parts) {
        String sku = parts[1].trim();
        int qty = parseInt(parts[2]);
        double unitCost = parseDouble(parts[3]);
        stockBySku.put(sku, stockBySku.getOrDefault(sku, 0) + qty);
        cashBalance = cashBalance - (qty * unitCost);
        eventLog.add("received " + qty + " of " + sku + " at " + unitCost);
    }

    private void sell(String[] parts) {
        String customer = parts[1].trim();
        String sku = parts[2].trim();
        int qty = parseInt(parts[3]);
        String orderId = nextOrderId();
        orderSku.put(orderId, sku);
        orderQty.put(orderId, qty);

        if (getAvailableStock(sku) < qty) {
            orderStatus.put(orderId, BACKORDER);
            eventLog.add("order " + orderId + " backordered for " + customer + " sku=" + sku + " qty=" + qty);
            return;
        }
        shipOrder(orderId, customer, sku, qty);
    }

    private void cancel(String[] parts) {
        String orderId = parts[1].trim();
        String status = orderStatus.get(orderId);
        if (status == null) {
            eventLog.add("cannot cancel " + orderId + " because it does not exist");
            return;
        }
        if (BACKORDER.equals(status)) {
            orderStatus.put(orderId, CANCELLED);
            eventLog.add("cancelled backorder " + orderId);
            return;
        }
        if (SHIPPED.equals(status)) {
            restockOrder(orderId);
            return;
        }
        eventLog.add("order " + orderId + " could not be cancelled from state " + status);
    }

    private void count(String[] parts) {
        String sku = parts[1].trim();
        int onHand = stockBySku.getOrDefault(sku, 0);
        int reserved = reservedBySku.getOrDefault(sku, 0);
        int available = onHand - reserved;
        eventLog.add("count " + sku + " onHand=" + onHand + " reserved=" + reserved + " available=" + available);
    }

    private void dump() {
        Map<String, String> reservationStates = new HashMap<>();
        for (Map.Entry<String, Reservation> entry : reservations.entrySet()) {
            reservationStates.put(entry.getKey(), entry.getValue().status);
        }
        System.out.println("---- dump ----");
        System.out.println("stock=" + stockBySku);
        System.out.println("reserved=" + reservedBySku);
        System.out.println("orders=" + orderStatus);
        System.out.println("reservations=" + reservationStates);
        System.out.println("cashBalance=" + cashBalance);
    }

    private void reserve(String[] parts) {
        String customer = parts[1].trim();
        String sku = parts[2].trim();
        int qty = parseInt(parts[3]);
        int minutes = parseInt(parts[4]);
        if (getAvailableStock(sku) < qty) {
            eventLog.add("reservation rejected for " + customer + " sku=" + sku + " qty=" + qty);
            return;
        }
        String reservationId = "R" + nextReservationNumber;
        nextReservationNumber = nextReservationNumber + 1;
        changeReserved(sku, qty);
        reservations.put(
            reservationId,
            new Reservation(reservationId, customer, sku, qty, clock.millis() + (minutes * MILLIS_PER_MINUTE), ACTIVE)
        );
        eventLog.add("reserved " + qty + " of " + sku + " for " + customer + " id=" + reservationId);
    }

    private void confirm(String reservationId) {
        Reservation reservation = activeReservation(reservationId);
        if (reservation == null) {
            return;
        }
        changeReserved(reservation.sku, -reservation.qty);
        reservation.status = CONFIRMED;
        shipOrder(nextOrderId(), reservation.customer, reservation.sku, reservation.qty);
        eventLog.add("reservation " + reservation.reservationId + " confirmed");
    }

    private void release(String reservationId) {
        Reservation reservation = activeReservation(reservationId);
        if (reservation != null) {
            closeReservation(reservation, RELEASED, "released");
        }
    }

    private void expireReservations() {
        long now = clock.millis();
        for (Reservation reservation : reservations.values()) {
            if (ACTIVE.equals(reservation.status) && reservation.expiresAtMillis <= now) {
                closeReservation(reservation, EXPIRED, "expired");
            }
        }
    }

    private Reservation activeReservation(String reservationId) {
        Reservation reservation = reservations.get(reservationId);
        if (reservation == null) {
            eventLog.add("reservation " + reservationId + " does not exist");
            return null;
        }
        if (!ACTIVE.equals(reservation.status)) {
            eventLog.add("reservation " + reservationId + " is not active");
            return null;
        }
        return reservation;
    }

    private void closeReservation(Reservation reservation, String status, String action) {
        changeReserved(reservation.sku, -reservation.qty);
        reservation.status = status;
        eventLog.add("reservation " + reservation.reservationId + " " + action);
    }

    private void restockOrder(String orderId) {
        String sku = orderSku.get(orderId);
        int qty = orderQty.getOrDefault(orderId, 0);
        stockBySku.put(sku, stockBySku.getOrDefault(sku, 0) + qty);
        cashBalance = cashBalance - (priceBySku.getOrDefault(sku, 0.0) * qty);
        orderStatus.put(orderId, CANCELLED_AFTER_SHIP);
        eventLog.add("cancelled shipped order " + orderId + " with restock");
    }

    private void shipOrder(String orderId, String customer, String sku, int qty) {
        double orderTotal = priceBySku.getOrDefault(sku, 0.0) * qty;
        stockBySku.put(sku, stockBySku.getOrDefault(sku, 0) - qty);
        cashBalance = cashBalance + orderTotal;
        orderStatus.put(orderId, SHIPPED);
        eventLog.add("order " + orderId + " shipped to " + customer + " amount=" + orderTotal);
    }

    private void changeReserved(String sku, int delta) {
        reservedBySku.put(sku, reservedBySku.getOrDefault(sku, 0) + delta);
    }

    private String nextOrderId() {
        String orderId = "O" + nextOrderNumber;
        nextOrderNumber = nextOrderNumber + 1;
        return orderId;
    }

    private int parseInt(String value) {
        return Integer.parseInt(value.trim());
    }

    private double parseDouble(String value) {
        return Double.parseDouble(value.trim());
    }

    public void printEndOfDayReport() {
        int shipped = 0;
        int backorder = 0;
        int cancelled = 0;
        for (String status : orderStatus.values()) {
            if (SHIPPED.equals(status)) {
                shipped = shipped + 1;
            } else if (BACKORDER.equals(status)) {
                backorder = backorder + 1;
            } else if (status.startsWith(CANCELLED)) {
                cancelled = cancelled + 1;
            }
        }

        List<String> lowStock = new ArrayList<>();
        for (Map.Entry<String, Integer> item : stockBySku.entrySet()) {
            if (item.getValue() < 5) {
                lowStock.add(item.getKey());
            }
        }

        System.out.println();
        System.out.println("==== end of day ====");
        System.out.println("orders shipped: " + shipped);
        System.out.println("orders backordered: " + backorder);
        System.out.println("orders cancelled: " + cancelled);
        System.out.println("cash balance: " + String.format("%.2f", cashBalance));
        System.out.println("low stock skus: " + lowStock);
        System.out.println();
        System.out.println("events:");
        for (String event : eventLog) {
            System.out.println(" - " + event);
        }
    }

    private static final class Reservation {
        private final String reservationId;
        private final String customer;
        private final String sku;
        private final int qty;
        private final long expiresAtMillis;
        private String status;

        private Reservation(String reservationId, String customer, String sku, int qty, long expiresAtMillis, String status) {
            this.reservationId = reservationId;
            this.customer = customer;
            this.sku = sku;
            this.qty = qty;
            this.expiresAtMillis = expiresAtMillis;
            this.status = status;
        }
    }
}
