# VerityCore UI/UX, Automation & ERPNext Integration Standard

**Applies to**: VerityLogistics, VerityHotel, VerityFarm, VerityProperty, VerityPayroll, Learnflow, and all VerityPack ERP applications on Frappe v15 / ERPNext v15.

---

## 1. Human-Readable Record Selection
- Every user-facing master and operational DocType **must** define `title_field`, `show_title_field_in_link = 1`, and meaningful `search_fields` (e.g. Driver's `full_name`, Vehicle's `license_plate,fleet_number,make,model`, Route's `route_name,origin,destination`).
- Technical naming series IDs (e.g. `VL-TRP-2026-00001`) remain primary keys for database integrity, never the sole visible label in Link pickers.

## 2. Contextual Filtering
- Never expose unfiltered Link dropdowns across companies or roles.
- Apply `frm.set_query(...)` on client scripts **and** enforce equivalent restrictions server-side in `validate()` / `permission_query_conditions`:
  - Filter vehicles, drivers, routes, warehouses, accounts, and cost centres by `company`.
  - Filter personnel by operational role (e.g. Conductors vs Employee/Contract Drivers).
  - Filter suppliers by classification (`is_external_transporter`, `is_fuel_supplier`).

## 3. Balanced Form Layouts
- Group related fields into logical `Section Break` blocks (`General`, `Operational Configuration`, `Payments & Settlement`, collapsible `Advanced Settings`).
- Use balanced 2-column (or 3-column) layouts; place child `Table` fields in dedicated full-width or wide 2-column sections — never stack multiple child tables inside a narrow column.
- When extending native ERPNext DocTypes (`POS Profile`, `Vehicle`, `Driver`, `Sales Invoice`), insert new `Section Break` blocks cleanly after existing section boundaries so fields do not spill into upstream columns.

## 4. Conditional Field Visibility & Mode Separation
- Hide fields, sections, shortcuts, and reports that do not apply to the selected operational mode or enabled company features.
- Service operations (such as `Passenger Ticketing POS`) must **never** require or display retail inventory fields (`Warehouse`, `Item Groups`, stock validation). Use `mandatory_depends_on` and `depends_on` + client-side `set_df_property` rather than globally altering ERPNext core behavior.

## 5. Automated Data Retrieval & Downstream Linking
- Configure once and reuse everywhere: selecting a `Logistics Trip` auto-populates `company`, `vehicle`, `driver`, and `route`; selecting a `Vehicle` retrieves `seating_capacity` and `last_odometer`; selecting a `Route` retrieves `origin`, `destination`, and stop-to-stop fares.
- Automatically calculate line totals, trip margins, and settlement balances on both client and server.
- Link downstream ERPNext transactions (`Sales Invoice`, `Purchase Invoice`, `Payment Entry`, `Stock Entry`, `Journal Entry`) back to operational records without duplicating accounting ledgers.

## 6. Workflow-Driven Action Buttons
- Expose only contextually valid actions for the document's current status; disable or hide closed/completed actions (e.g. disable `Sell Ticket` and `Close Ticketing` on `Manually Closed` or `Sold Out` trips).

## 7. Workspace Consistency & Single Source of Truth
- Child workspaces under a module parent must use concise, non-redundant labels (e.g. `Freight Transport`, `Passenger Transport`, `Fleet Management` under `VerityLogistics`).
- Update `modified` timestamps on Workspace JSON fixtures and include idempotent `after_migrate` sync hooks so live sites never retain stale shortcuts.
- Never maintain two competing UIs for the same workflow: when an external module (`pos_next`) is active, workspace shortcuts must open it directly and legacy fallback pages must redirect.

## 8. Financial Integrity & Zero-Stock Service Rule
- Service transactions must use `is_stock_item = 0` and `update_stock = 0`, generating **zero** `Stock Ledger Entry` rows.
- Mark transactions `Paid` only when backed by submitted payment entries or native POS payment rows; prevent duplicate invoices, payments, and settlements.

## 9. Interactive Commercial Acceptance Testing
- Every release must pass automated regression tests **and** live verification on the target staging/production environment (including workspace shortcut resolution, live UI/API flows, and GL/stock reconciliation).
