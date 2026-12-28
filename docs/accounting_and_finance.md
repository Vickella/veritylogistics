# Accounting and Financial Integration Guide

## 1. Authoritative Ledger Principle
ERPNext remains the single authoritative source of General Ledger, Accounts Receivable, Accounts Payable, Inventory, and Fixed Assets. VerityLogistics generates native ERPNext documents idempotently.

## 2. Revenue & Receivables
- **Freight Operations**: `Transport Load.generate_sales_invoice()` creates a native `Sales Invoice` linked via `logistics_load`, `logistics_booking`, `logistics_trip`, and `logistics_vehicle`.
- **Commuter Operations**: `Commuter Daily Shift.post_consolidated_revenue()` creates a consolidated `Sales Invoice` for daily cash and electronic fare collections.
- **Reversals**: Cancelling a `Sales Invoice` automatically triggers `on_sales_invoice_cancel`, restoring `Transport Load.billing_status` to `Not Billed`.
- **Internal Operations**: Bookings/Loads marked `is_internal_operation = 1` are blocked from generating customer Sales Invoices.

## 3. Subcontracting & Payables
- `Logistics Trip.generate_subcontractor_invoice()` creates a native `Purchase Invoice` against the External Transporter (`Supplier`).
- External/hired vehicles are blocked from linking to ERPNext Fixed `Asset` records.

## 4. Driver Advances & Expense Clearing
1. **Disbursement**: `Driver Advance.pay_advance()` posts a `Journal Entry`:
   - Dr Driver Advance Clearing Account
   - Cr Cash / Bank Account
   *(No expense is recognized upon cash issuance.)*
2. **Settlement**: `Driver Advance.settle_advance()` posts a balanced `Journal Entry`:
   - Dr Transport Expense Account (for accounted expenses)
   - Dr Cash / Bank Account (if unused cash is returned)
   - Cr Driver Advance Clearing Account (for paid advance)
   - Cr Cash / Bank Account (if driver is reimbursed for excess spend)

## 5. Fuel Inventory vs. External Fuel
- Fuel issued from a company tank (`Fuel Log.issue_from_company_tank()`) creates a `Stock Entry` (`Material Issue`) from the fuel warehouse to the fuel expense account.
- External fuel purchases are tracked without double-counting against stock issues.

## 6. Shared Cost Allocation
When multiple customer loads share a single `Logistics Trip`, `allocate_trip_costs_to_loads()` distributes `total_direct_cost` across loads by `Weight`, `Volume`, `Revenue`, `Quantity`, or `Equal`, with remainder rounding applied to the final load so the sum of allocated costs equals 100% of the trip's direct cost.
