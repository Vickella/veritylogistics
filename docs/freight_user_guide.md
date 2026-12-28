# Freight & Cargo Operations User Guide

## 1. End-to-End Freight Lifecycle
1. **Transport Contract & Rate Policy** (optional): Define customer rate schedules in `Transport Contract`, `Transport Rate Policy`, and `Transport Rate Rule`.
2. **Freight Booking**: Capture Customer, Route (`Logistics Route`), Cargo Lines (`Freight Booking Item`), pricing basis, and agreed rate.
3. **Transport Load**: Confirm the booking to generate one or more `Transport Load` records (supporting full truckloads, partial loads, multi-customer consolidation, and split fulfilment).
4. **Logistics Trip & Dispatch**:
   - Create a `Logistics Trip` and attach `Trip Load` rows.
   - Assign owned or hired `Vehicle`, optional `Trailer` (logged in `Trailer Assignment Log`), and qualified `Driver`.
   - Compliance checks validate non-expired `Compliance Document` records before dispatch.
5. **Loading, Weighbridge & Transit**: Record gross/tare/net weights, fuel (`Fuel Log`), tolls/expenses (`Transport Expense`), and `Driver Advance`.
6. **Delivery & Proof of Delivery**: Record delivery quantities, shortages/damages, and `Proof of Delivery`.
7. **Billing & Closure**: Generate `Sales Invoice` from delivered `Transport Load` records (or monitor `Delivered but Unbilled Loads`) and complete the trip to finalize cost allocations and profitability.
