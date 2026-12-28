# Internal Fleet Management Guide

## 1. Configuration
1. Enable `enable_internal_transport` and `enable_fleet_management` in `Logistics Company Settings`.
2. Configure `default_cost_center`, `default_expense_account`, `fuel_expense_account`, and `default_fuel_warehouse`.

## 2. Operations
1. Register company `Vehicle` records (optionally linked to ERPNext `Asset` records), `Trailer` records, and `Driver` records.
2. Dispatch internal `Logistics Trip` records for material movements or staff transport without creating `Customer` or `Sales Invoice` documents.
3. Record `Fuel Log` (station purchases or `Stock Entry` issues from `default_fuel_warehouse`), `Transport Expense`, `Fleet Maintenance Job`, `Tyre` / `Tyre Movement Log`, and `Compliance Document`.
4. Monitor departmental utilisation and cost per kilometre in **Internal Vehicle Utilisation**, **Fuel Consumption Analysis**, and **Tyre Performance**.
