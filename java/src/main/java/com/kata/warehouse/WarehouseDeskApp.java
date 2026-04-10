package com.kata.warehouse;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.time.LocalDateTime;
import java.util.function.Supplier;

public class WarehouseDeskApp {
    private final Map<String, Integer> stockBySku = new HashMap<>();
    private final Map<String, Integer> reservedBySku = new HashMap<>();
    private final Map<String, Double> priceBySku = new HashMap<>();
    private final Map<String, String> orderStatus = new HashMap<>();
    private final Map<String, String> orderSku = new HashMap<>();
    private final Map<String, Integer> orderQty = new HashMap<>();
    private final Map<String, Reservation> reservations = new HashMap<>();
    private final List<String> eventLog = new ArrayList<>();
    private final Supplier<LocalDateTime> clock;
    private double cashBalance;
    private int nextOrderNumber;
    private int nextReservationNumber;

    public WarehouseDeskApp() {
        this(LocalDateTime::now);
    }

    public WarehouseDeskApp(Supplier<LocalDateTime> clock) {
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
        nextReservationNumber = 5001;
    }

    public void runDemoDay() {
        List<String> commands = List.of(
            "RECV;NOTE-A5;5;2.20",
            "SELL;alice;PEN-BLACK;10",
            "SELL;bob;STAPLER;5",
            "CANCEL;O1002",
            "COUNT;STAPLER",
            "SELL;carol;STAPLER;2",
            "SELL;dan;NOTE-A5;14",
            "COUNT;NOTE-A5",
            "DUMP"
        );

        for (String command : commands) {
            processLine(command);
        }
        printEndOfDayReport();
    }

    public void processLine(String line) {
        expireDueReservations();
        String[] parts = line.split(";");
        String type = parts[0];

        if ("RECV".equals(type)) {
            receive(parts);
            return;
        }

        if ("SELL".equals(type)) {
            sell(parts);
            return;
        }

        if ("CANCEL".equals(type)) {
            cancel(parts[1]);
            return;
        }

        if ("RESERVE".equals(type)) {
            reserve(parts);
            return;
        }

        if ("CONFIRM".equals(type)) {
            confirm(parts[1]);
            return;
        }

        if ("RELEASE".equals(type)) {
            release(parts[1], "RELEASED", "released");
            return;
        }

        if ("COUNT".equals(type)) {
            count(parts[1]);
            return;
        }

        if ("DUMP".equals(type)) {
            dump();
            return;
        }

        eventLog.add("unknown command: " + line);
    }

    int stockFor(String sku) {
        return stockBySku.getOrDefault(sku, 0);
    }

    int reservedFor(String sku) {
        return reservedBySku.getOrDefault(sku, 0);
    }

    String reservationStatus(String reservationId) {
        Reservation reservation = reservations.get(reservationId);
        return reservation == null ? null : reservation.status();
    }

    String orderStatus(String orderId) {
        return orderStatus.get(orderId);
    }

    double cashBalance() {
        return cashBalance;
    }

    List<String> eventLog() {
        return List.copyOf(eventLog);
    }

    private void receive(String[] parts) {
        String sku = parts[1];
        int qty = parseInt(parts[2]);
        double unitCost = parseDouble(parts[3]);
        stockBySku.put(sku, stockFor(sku) + qty);
        cashBalance = cashBalance - (qty * unitCost);
        eventLog.add("received " + qty + " of " + sku + " at " + unitCost);
    }

    private void sell(String[] parts) {
        String customer = parts[1];
        String sku = parts[2];
        int qty = parseInt(parts[3]);
        String orderId = "O" + nextOrderNumber;
        nextOrderNumber = nextOrderNumber + 1;
        orderSku.put(orderId, sku);
        orderQty.put(orderId, qty);

        if (availableStock(sku) < qty) {
            orderStatus.put(orderId, "BACKORDER");
            eventLog.add("order " + orderId + " backordered for " + customer + " sku=" + sku + " qty=" + qty);
            return;
        }

        stockBySku.put(sku, stockFor(sku) - qty);
        double orderTotal = priceBySku.getOrDefault(sku, 0.0) * qty;
        cashBalance = cashBalance + orderTotal;
        orderStatus.put(orderId, "SHIPPED");
        eventLog.add("order " + orderId + " shipped to " + customer + " amount=" + orderTotal);
    }

    private void cancel(String orderId) {
        String status = orderStatus.get(orderId);
        if (status == null) {
            eventLog.add("cannot cancel " + orderId + " because it does not exist");
            return;
        }

        if ("BACKORDER".equals(status)) {
            orderStatus.put(orderId, "CANCELLED");
            eventLog.add("cancelled backorder " + orderId);
            return;
        }

        if ("SHIPPED".equals(status)) {
            String sku = orderSku.get(orderId);
            int qty = orderQty.getOrDefault(orderId, 0);
            stockBySku.put(sku, stockFor(sku) + qty);
            cashBalance = cashBalance - (priceBySku.getOrDefault(sku, 0.0) * qty);
            orderStatus.put(orderId, "CANCELLED_AFTER_SHIP");
            eventLog.add("cancelled shipped order " + orderId + " with restock");
            return;
        }

        eventLog.add("order " + orderId + " could not be cancelled from state " + status);
    }

    private void reserve(String[] parts) {
        String customer = parts[1];
        String sku = parts[2];
        int qty = parseInt(parts[3]);
        int minutes = parseInt(parts[4]);

        if (availableStock(sku) < qty) {
            eventLog.add("reservation rejected for " + customer + " sku=" + sku + " qty=" + qty);
            return;
        }

        String reservationId = "R" + nextReservationNumber;
        nextReservationNumber = nextReservationNumber + 1;
        reservedBySku.put(sku, reservedFor(sku) + qty);
        reservations.put(reservationId, new Reservation(customer, sku, qty, clock.get().plusMinutes(minutes)));
        orderSku.put(reservationId, sku);
        orderQty.put(reservationId, qty);
        eventLog.add("reservation " + reservationId + " created for " + customer + " sku=" + sku + " qty=" + qty);
    }

    private void confirm(String reservationId) {
        Reservation reservation = reservations.get(reservationId);
        if (reservation == null) {
            eventLog.add("reservation " + reservationId + " does not exist");
            return;
        }

        if (!"ACTIVE".equals(reservation.status())) {
            eventLog.add(
                "reservation " + reservationId + " cannot be confirmed from state " + reservation.status()
            );
            return;
        }

        reservedBySku.put(reservation.sku(), reservedFor(reservation.sku()) - reservation.qty());
        stockBySku.put(reservation.sku(), stockFor(reservation.sku()) - reservation.qty());
        double orderTotal = priceBySku.getOrDefault(reservation.sku(), 0.0) * reservation.qty();
        cashBalance = cashBalance + orderTotal;
        reservation.setStatus("SHIPPED");
        orderStatus.put(reservationId, "SHIPPED");
        eventLog.add("reservation " + reservationId + " confirmed and shipped amount=" + orderTotal);
    }

    private void release(String reservationId, String newStatus, String action) {
        Reservation reservation = reservations.get(reservationId);
        if (reservation == null) {
            eventLog.add("reservation " + reservationId + " does not exist");
            return;
        }

        if (!"ACTIVE".equals(reservation.status())) {
            eventLog.add("reservation " + reservationId + " could not be " + action + " from state " + reservation.status());
            return;
        }

        reservedBySku.put(reservation.sku(), reservedFor(reservation.sku()) - reservation.qty());
        reservation.setStatus(newStatus);
        eventLog.add("reservation " + reservationId + " " + action);
    }

    private void expireDueReservations() {
        for (Map.Entry<String, Reservation> item : reservations.entrySet()) {
            Reservation reservation = item.getValue();
            if ("ACTIVE".equals(reservation.status()) && !reservation.expiresAt().isAfter(clock.get())) {
                release(item.getKey(), "EXPIRED", "expired");
            }
        }
    }

    private void count(String sku) {
        int onHand = stockFor(sku);
        int reserved = reservedFor(sku);
        int available = onHand - reserved;
        eventLog.add("count " + sku + " onHand=" + onHand + " reserved=" + reserved + " available=" + available);
    }

    private void dump() {
        System.out.println("---- dump ----");
        System.out.println("stock=" + stockBySku);
        System.out.println("reserved=" + reservedBySku);
        System.out.println("orders=" + orderStatus);
        System.out.println("cashBalance=" + cashBalance);
    }

    private int availableStock(String sku) {
        return stockFor(sku) - reservedFor(sku);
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
            if ("SHIPPED".equals(status)) {
                shipped = shipped + 1;
            } else if ("BACKORDER".equals(status)) {
                backorder = backorder + 1;
            } else if (status.startsWith("CANCELLED")) {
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
}
