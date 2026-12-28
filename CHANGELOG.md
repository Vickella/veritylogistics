# Changelog

All notable changes to **VerityLogistics** will be documented in this file.

## [1.1.0] - 2026-12-28 (Phase II)

### Added
- **Nature of Transport Operations**: Redesigned `Logistics Settings` and `Logistics Company Settings` with company-level activation for Freight, Scheduled Passenger, Commuter Bus, Charter, Internal Fleet, and Subcontracted operations, conditional visibility, and strict server-side enforcement.
- **Dedicated Passenger Trip & Ticketing Shift**: Extended `Logistics Trip` with independent `passenger_trip_status` and `ticketing_status`, added `Trip Ticketing Shift` with automatic closure at capacity (`Sold Out / Auto Closed`), manual early closure, and manager-only reopening.
- **VerityPOS (`pos_next`) Integration & Mobile Ticketing**: Added `passenger_pos_service.py` and the `passenger-ticketing` Desk Page for fast, non-stock passenger ticket sales linked to `POS Profile` / `POS Opening Shift` without duplicating Sales Invoices.
- **Conductor Daily Settlement & Maker-Checker**: Added `Conductor Daily Settlement` (`Conductor Settlement Trip`) consolidating shifts, separating cash vs. electronic collections, enforcing maker-checker approval, and posting balanced cash remittance & shortage/overage Journal Entries.
- **Driver Advance & Report Security Hardening**: Prohibited Cash/Bank accounts as `driver_advance_account`, enforced approval before advance payment, added `get_report_company_clause` across all 12 Script Reports, and added `Conductor Daily Collections`, `Conductor Cash Variance Analysis`, `Passenger Trip Register`, and `Accounting Reconciliation`.

## [1.0.0] - 2026-12-28

### Added
- Initial enterprise release of **VerityLogistics** for Frappe Framework v15 and ERPNext v15.
- **Configuration & Multi-Company Isolation**: `Logistics Settings` (Single) and `Logistics Company Settings` with company-specific feature toggles, accounts, warehouses, cost centres, and tolerances.
- **Fleet, Trailers & Drivers**: Native `Vehicle` and `Driver` extensions via Custom Fields, `Vehicle Type` master, `Vehicle Status Log`, `Trailer` register, `Trailer Assignment Log`, `Vehicle Inspection`, `Tyre`, and `Fleet Maintenance Job`.
- **Freight, Rate Engine & Dispatch**: `Logistics Location`, `Logistics Route` (`Route Stop`), `Transport Contract` (`Transport Rate Rule`), `Transport Rate Policy`, `Freight Booking` (`Freight Booking Item`), `Transport Load`, `Logistics Trip` (`Trip Load`, `Trip Stop`), and `Proof of Delivery`.
- **Passenger & Commuter Operations**: `Passenger Schedule` (`Passenger Fare Rule`), `Passenger Booking` with concurrent seat locking, and `Commuter Daily Shift` with consolidated revenue posting.
- **Fuel, Expenses, Advances & Compliance**: `Fuel Log` with efficiency metrics and anomaly detection, `Driver Advance` with clearing-account settlement, `Transport Expense`, `Compliance Document` with dispatch blocking, and `Logistics Incident`.
- **ERPNext Financial Integration**: Idempotent Sales Invoice, Purchase Invoice, Stock Entry, and Journal Entry generation with `on_cancel` reversal synchronization and weighted shared-cost allocation.
- **Workspaces, Number Cards & Script Reports**: `VerityLogistics` workspace, 6 operational number cards, and 8 analytical Script Reports.
- **Automated Test Suite**: Unit, integration, financial reconciliation, concurrency, and E2E acceptance tests covering Scenarios A–J.
