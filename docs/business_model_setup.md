# Business Model Setup & Onboarding Guide

VerityLogistics supports seven operational models independently or in combination via **Logistics Company Settings**.

## 1. Nature of Transport Operations

Open **Logistics Company Settings** for your Company and select one or more operational flags under **Nature of Transport Operations**:

| Operational Model | Field in `Logistics Company Settings` | Primary Workflows Exposed |
| :--- | :--- | :--- |
| **Freight & Cargo** | `enable_freight_transport` | `Freight Booking`, `Transport Load`, `Logistics Trip`, `Proof of Delivery` |
| **Scheduled Passenger** | `enable_scheduled_passenger` | `Passenger Schedule`, `Passenger Fare Rule`, `Logistics Trip`, `Passenger Booking` |
| **Commuter Bus** | `enable_commuter_transport` | `Logistics Trip`, `Trip Ticketing Shift`, `Conductor Daily Settlement`, `Commuter Daily Shift` |
| **Charter & Institutional** | `enable_charter_transport` | `Transport Contract`, `Logistics Trip` (no individual passenger ticketing required) |
| **Internal Fleet** | `enable_internal_transport` | `Logistics Trip` (internal movements, departmental/project costing, no Sales Invoice) |
| **Subcontracting & Brokerage** | `enable_subcontracted_transport` | External transporter `Supplier`, `Freight Booking`, `Purchase Order`, `Purchase Invoice` |
| **Shared Fleet Management** | `enable_fleet_management` | `Vehicle`, `Trailer`, `Driver`, `Fuel Log`, `Fleet Maintenance Job`, `Tyre`, `Compliance Document` |

## 2. Secondary Feature Configuration

- **Freight Settings**: `enable_load_management`, `enable_trailer_management`, `enable_weighbridge_recording`, `enable_partial_loading`, `enable_proof_of_delivery`, `default_billing_policy`, `invoice_generation_policy`.
- **Passenger Settings**: `enable_passenger_ticketing`, `enable_veritypos_ticketing`, `default_pos_profile`, `walk_in_passenger_customer`, `ticket_print_format`, `enable_seat_reservations`, `enable_recurring_schedules`, `enable_conductor_assignments`, `auto_close_ticketing_at_capacity`, `enable_daily_conductor_settlements`, `enable_passenger_manifests`, `enable_segment_capacity_mode`.
- **Shared Settings**: `enable_fuel_management`, `enable_fuel_inventory`, `enable_maintenance_management`, `enable_tyre_management`, `enable_driver_advances`, `enable_expense_approvals`, `enable_cargo_insurance`, `enable_multi_currency`, `fuel_variance_tolerance_pct`.

## 3. Accounting & Item Defaults

Configure `default_income_account`, `passenger_income_account`, `brokerage_income_account`, `default_expense_account`, `fuel_expense_account`, `subcontractor_expense_account`, `driver_advance_account`, `conductor_cash_clearing_account`, `cash_shortage_account`, `default_cash_account`, `default_bank_account`, `default_fuel_warehouse`, `default_freight_item`, `default_passenger_item`, and `default_subcontract_item`.

## 4. Feature Enforcement

Feature flags are enforced server-side in document controllers and APIs, and reflected in the dedicated workspaces:
- **VerityLogistics** (`/app/veritylogistics`)
- **VerityLogistics Freight** (`/app/veritylogistics-freight`)
- **VerityLogistics Passenger** (`/app/veritylogistics-passenger`)
- **VerityLogistics Fleet** (`/app/veritylogistics-fleet`)
