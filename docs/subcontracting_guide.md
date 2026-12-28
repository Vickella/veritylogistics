# Subcontracting & Transport Brokerage Guide

## 1. Configuration
1. Enable `enable_subcontracted_transport` (with or without `enable_freight_transport` or `enable_fleet_management`) in `Logistics Company Settings`.
2. Configure `brokerage_income_account`, `subcontractor_expense_account`, and `default_subcontract_item`.
3. Register external transporters as ERPNext `Supplier` records (`is_external_transporter = 1`) and optionally register their external `Vehicle` and `Driver` records (never linked to company fixed `Asset` records).

## 2. Brokerage Workflow
1. Create a `Freight Booking` and `Transport Load` for the customer.
2. Assign the external transporter on the `Logistics Trip` / `Transport Load`.
3. Record agreed transporter cost via `Purchase Order` and `Purchase Invoice`.
4. Bill the customer via `Sales Invoice` and reconcile customer/supplier payments via `Payment Entry`.
5. Analyse brokerage margins in the **Transporter Profitability** and **Accounting Reconciliation** reports.
