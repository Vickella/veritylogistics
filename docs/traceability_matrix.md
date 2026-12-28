# VerityLogistics Requirement-to-Implementation Traceability Matrix

| Area | Implementation | Verification Status |
| :--- | :--- | :--- |
| **Operational Model Activation** | `Logistics Company Settings` (`Nature of Transport Operations`), server-side guards, 4 Workspaces (`VerityLogistics`, `VerityLogistics Freight`, `VerityLogistics Passenger`, `VerityLogistics Fleet`) | Automated tests + live HTTP `200 OK` |
| **Freight & Cargo Lifecycle** | `Transport Contract`, `Transport Rate Policy`, `Freight Booking`, `Transport Load`, `Logistics Trip`, `Proof of Delivery`, `Sales Invoice` | Automated tests + live HTTP `200 OK` |
| **Subcontracting & Brokerage** | External `Supplier`, external `Vehicle`/`Driver`, `Purchase Order`, `Purchase Invoice`, `Transporter Profitability` | Automated tests + live HTTP `200 OK` |
| **Scheduled Passenger** | `Passenger Schedule`, `Passenger Fare Rule`, `Logistics Trip`, `Passenger Booking`, transactional seat capacity & segment mode | Automated tests + live HTTP `200 OK` |
| **Commuter & Conductor Settlements** | `Trip Ticketing Shift`, `Conductor Daily Settlement`, `Commuter Daily Shift`, `Conductor Daily Collections`, `Conductor Cash Variance Analysis` | Automated tests + live HTTP `200 OK` |
| **VerityPOS Integration** | `pos_next` integration service (`passenger_pos_service.py`), POS Profile & capacity enforcement, optional graceful fallback when `pos_next` is not installed | Automated tests (live `pos_next` test pending where `pos_next` is installed) |
| **Charter Transportation** | `enable_charter_transport`, `Transport Contract`, `Logistics Trip` without individual ticketing | Automated tests + live HTTP `200 OK` |
| **Internal Fleet Management** | `enable_internal_transport`, departmental `Cost Center` allocation, no customer `Sales Invoice`, `Internal Vehicle Utilisation` | Automated tests + live HTTP `200 OK` |
| **Shared Fleet, Fuel, Tyres, Maintenance, Compliance** | `Vehicle`, `Trailer`, `Driver`, `Fuel Log`, `Fleet Maintenance Job`, `Tyre`, `Tyre Movement Log`, `Compliance Document`, `Vehicle Inspection`, `Logistics Incident` | Automated tests + live HTTP `200 OK` |
| **Accounting Reconciliation** | `Accounting Reconciliation` report (`Sales Invoice`, `Purchase Invoice`, `Journal Entry`, `Stock Entry` vs `GL Entry`) | Automated tests + live HTTP `200 OK` |
| **Interactive Browser UAT** | Headless Chrome login screenshot (`docs/screenshots/login.png`) + 14 live Desk routes `200 OK` + 16 live reports `OK` | **Blocked on host**: Windows Chrome CDP port binding failed in non-interactive session; WSL1 Chromium hangs on CDP IPC |
