# VerityLogistics Operations User Guide

## 1. Freight Operations Workflow
1. Create a **Freight Booking** with Customer, Route, Cargo Lines, Pricing Basis, and Agreed Rate.
2. Click **Actions → Confirm & Create Load** to generate the **Transport Load**.
3. Create a **Logistics Trip**, link the Vehicle, Trailer (if applicable), Driver, Route, and Loads.
4. Click **Dispatch → Assign Resources**, then **Dispatch → Dispatch Trip**.
5. Record **Fuel Log**, **Transport Expense**, and **Driver Advance** during the trip.
6. Record **Proof of Delivery** on arrival.
7. Generate **Sales Invoice** from the delivered **Transport Load** and click **Dispatch → Complete Trip** to finalize profitability and shared cost allocation.

## 2. Passenger & Commuter Operations
- **Scheduled Bus**: Create a **Passenger Schedule**, create a **Logistics Trip**, and issue **Passenger Booking** tickets (with concurrent seat-locking).
- **Commuter Omnibus**: Record a **Commuter Daily Shift** with trips, passenger count, cash/electronic collections, fuel, and expenses, then click **Billing → Post Consolidated Revenue**.

## 3. Fleet Maintenance & Compliance
- **Compliance Document**: Track vehicle/driver licences, fitness certificates, and insurance. Expired mandatory documents automatically block trip dispatch.
- **Fleet Maintenance Job**: Starting a job sets the Vehicle to `Under Maintenance` (blocking dispatch); completing it restores `Available` and updates the next service odometer and date.
