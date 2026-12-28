# Passenger, Commuter & Charter Operations User Guide

## 1. Scheduled Passenger Operations
1. Configure `Logistics Route` with `Route Stop` entries and `Passenger Fare Rule` pricing.
2. Create a `Passenger Schedule` for recurring departures.
3. Create a `Logistics Trip` linked to a passenger `Vehicle` and `Driver` / conductor (`Driver` with conductor type).
4. Issue `Passenger Booking` tickets. Capacity is locked transactionally against the vehicle's `seating_capacity`, with optional segment-based occupancy (`enable_segment_capacity_mode`).

## 2. Commuter & VerityPOS Operations
1. Open a `Logistics Trip` and `Trip Ticketing Shift`.
2. Sell walk-in tickets via native ticketing or VerityPOS (`pos_next` integration when `enable_veritypos_ticketing` is enabled).
3. Ticketing automatically closes when `tickets_sold` reaches `seating_capacity` (when `auto_close_ticketing_at_capacity` is enabled), or can be closed manually for early departure.
4. At the end of the day, reconcile all trips in `Conductor Daily Settlement` (`Conductor Settlement Trip`), accounting for cash/electronic collections, shortages (`cash_shortage_account`), and clearing (`conductor_cash_clearing_account`).

## 3. Charter & Institutional Operations
1. Enable `enable_charter_transport` in `Logistics Company Settings`.
2. Create a `Transport Contract` with the institutional customer and run `Logistics Trip` journeys without requiring individual passenger ticketing.
3. Bill periodically via `Sales Invoice` against the contract.
