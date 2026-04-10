package com.kata.warehouse;

import java.time.LocalDateTime;

public class Reservation {
    private final String customer;
    private final String sku;
    private final int qty;
    private final LocalDateTime expiresAt;
    private String status;

    public Reservation(String customer, String sku, int qty, LocalDateTime expiresAt) {
        this.customer = customer;
        this.sku = sku;
        this.qty = qty;
        this.expiresAt = expiresAt;
        this.status = "ACTIVE";
    }

    public String customer() {
        return customer;
    }

    public String sku() {
        return sku;
    }

    public int qty() {
        return qty;
    }

    public LocalDateTime expiresAt() {
        return expiresAt;
    }

    public String status() {
        return status;
    }

    public void setStatus(String value) {
        status = value;
    }
}
