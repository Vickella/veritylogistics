# VerityLogistics Manual Commercial Browser UAT Checklist

**Target Site**: `https://logistics.veritypack.cloud`

1. **Owned & Shared Freight**: Open *Freight Transport* → create `Freight Booking` → *Confirm & Create Load* → create `Logistics Trip` → *Assign Resources* → *Dispatch* → record `Fuel Log`, `Transport Expense`, `Proof of Delivery` → generate `Sales Invoice` → *Complete Trip* → verify *Trip Profitability*.
2. **Subcontracted & Brokerage**: Open *Freight Transport* → select `External Transporter` (`Supplier`) → create `Freight Booking` & `Logistics Trip` (`is_subcontracted = 1`, `0` owned vehicles) → generate `Purchase Invoice` & `Sales Invoice` → verify *Transporter Profitability*.
3. **Commuter & VerityPOS (`/pos`)**: Log in as `conductor.demo@veritypack.cloud` → open *Passenger Transport* → click **Sell Tickets (VerityPOS)** → verify `/pos` opens in Passenger Mode → *Open POS Shift* → *Start Trip* → sell tickets (Cash & Mobile Money) → *Record Drop-off* → sell released seats → *Complete Trip* → *Start Next Trip* → *Day-End Settlement* → *Close POS Shift* → verify `0` Stock Ledger Entries.
4. **Scheduled Passenger & Charter**: Open *Passenger Transport* → create `Passenger Schedule` / `Passenger Booking` (advance reservation) → verify shared capacity with `/pos` → create `Transport Contract` & Charter `Logistics Trip` → generate Charter `Sales Invoice`.
5. **Internal Fleet & Hybrid**: Open *Fleet Management* → dispatch `Internal Fleet` trip → record `Fuel Log` & `Fleet Maintenance Job` → verify `0` customer invoices and check *Internal Vehicle Utilisation* & *Accounting Reconciliation*.
