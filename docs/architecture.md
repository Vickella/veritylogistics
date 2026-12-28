# VerityLogistics Architecture & Data Model

## 1. Design Philosophy
VerityLogistics is built as a native Frappe v15 / ERPNext v15 application that extends ERPNext rather than duplicating core accounting, fixed assets, inventory, purchasing, or sales ledgers.

## 2. Native ERPNext DocTypes Reused & Extended
- **Company**: Multi-company isolation via `Logistics Company Settings` and `permission_query_conditions`.
- **Vehicle**: Extended with `fleet_number`, `vehicle_type`, `ownership_type`, `company`, `branch`, `external_transporter`, `asset` (restricted to Company Owned / Financed), `load_capacity_weight`, `seating_capacity`, `operational_status`, `maintenance_status`, `assigned_driver`, `service_interval_km`, `service_interval_days`.
- **Driver**: Extended with `company`, `driver_type` (Employee, Contract, External Transporter, Relief, Conductor, Assistant), `availability_status`, `assigned_vehicle`, `medical_expiry_date`, `defensive_driving_expiry`, `max_driving_hours_per_day`, `min_rest_hours`.
- **Customer & Supplier**: Extended with logistics customer types, billing policies, and `is_external_transporter`.
- **Sales Invoice, Purchase Order, Purchase Invoice, Payment Entry, Journal Entry, Stock Entry**: Extended with `logistics_trip`, `logistics_load`, `logistics_booking`, `logistics_vehicle` and synchronized via `doc_events` (`on_submit` / `on_cancel`).

## 3. VerityLogistics DocTypes
| Domain | DocTypes |
| :--- | :--- |
| **Configuration & Masters** | `Logistics Settings`, `Logistics Company Settings`, `Vehicle Type`, `Logistics Location`, `Logistics Route`, `Route Stop`, `Transport Contract`, `Transport Rate Rule`, `Transport Rate Policy` |
| **Fleet, Trailers & Compliance** | `Trailer`, `Trailer Assignment Log`, `Vehicle Status Log`, `Compliance Document`, `Vehicle Inspection`, `Fleet Maintenance Job`, `Maintenance Part Item`, `Tyre`, `Logistics Incident` |
| **Freight & Dispatch** | `Freight Booking`, `Freight Booking Item`, `Transport Load`, `Logistics Trip`, `Trip Load`, `Trip Stop`, `Proof of Delivery` |
| **Passenger & Commuter** | `Passenger Schedule`, `Passenger Fare Rule`, `Passenger Booking`, `Commuter Daily Shift` |
| **Fuel, Expenses & Advances** | `Fuel Log`, `Driver Advance`, `Transport Expense` |
