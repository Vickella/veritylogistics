# Changelog

All notable changes to **VerityLogistics** will be documented in this file.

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
