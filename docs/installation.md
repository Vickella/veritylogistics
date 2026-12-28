# Installation Guide

## Prerequisites
- Frappe Framework v15 (`>=15.0.0,<16.0.0`)
- ERPNext v15 (`>=15.0.0,<16.0.0`)
- Python >= 3.10

## Standard Bench Installation
```bash
bench get-app https://github.com/Vickella/veritylogistics.git
bench --site <site-name> install-app veritylogistics
bench --site <site-name> migrate
bench build --app veritylogistics
```

## Post-Installation Verification
Upon installation, `veritylogistics.install.after_install` automatically creates:
- All 15 VerityLogistics roles (`Logistics Manager`, `Fleet Manager`, `Transport Dispatcher`, `Driver`, `Conductor`, `Ticketing Officer`, `Fuel Attendant`, `Workshop Manager`, `Maintenance Technician`, `Compliance Officer`, `Transport Accountant`, `Transport Approver`, `Logistics Auditor`, `Logistics Viewer`, `Transport Operations User`)
- Custom Fields on `Vehicle`, `Driver`, `Customer`, `Supplier`, `Sales Invoice`, `Purchase Order`, `Purchase Invoice`, `Payment Entry`, `Journal Entry`, and `Stock Entry`
- Default `Vehicle Type` master records and standard UOMs (`Kilometre`, `Tonne`, `Litre`, `Cubic Meter`, `Trip`, `Hour`, `Day`)
- `VerityLogistics` Workspace, Number Cards, and Script Reports
