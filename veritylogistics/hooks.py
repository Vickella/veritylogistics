app_name = "veritylogistics"
app_title = "VerityLogistics"
app_publisher = "VerityCore Consultancy (Private) Limited"
app_description = "Enterprise Transport, Fleet and Logistics Management System"
app_email = "devs@veritycore.co.zw"
app_license = "mit"
required_apps = ["frappe", "erpnext"]

app_include_js = "/assets/veritylogistics/js/veritylogistics.js"
app_include_css = "/assets/veritylogistics/css/veritylogistics.css"

doctype_js = {
    "POS Profile": "public/js/pos_profile.js",
    "Vehicle": "public/js/vehicle.js",
    "Supplier": "public/js/supplier.js",
}

override_doctype_dashboards = {
    "Vehicle": "veritylogistics.services.dashboard_service.extend_vehicle_dashboard",
    "Supplier": "veritylogistics.services.dashboard_service.extend_supplier_dashboard",
}

add_to_apps_screen = [
    {
        "name": "veritylogistics",
        "logo": "/assets/veritylogistics/images/veritylogistics.svg",
        "title": "VerityLogistics",
        "route": "/app/veritylogistics",
    }
]

after_install = "veritylogistics.install.after_install"
after_migrate = "veritylogistics.install.after_migrate"

doc_events = {
    "Vehicle": {
        "validate": "veritylogistics.services.fleet_service.validate_vehicle_doc",
        "on_update": "veritylogistics.services.fleet_service.on_vehicle_update",
    },
    "Driver": {
        "validate": "veritylogistics.services.driver_service.validate_driver_doc",
    },
    "Logistics Trip": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Freight Booking": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Fuel Log": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Fleet Maintenance Job": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Transport Load": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Proof of Delivery": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Driver Advance": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Transport Expense": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Vehicle Inspection": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Logistics Incident": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Compliance Document": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Tyre Movement Log": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Passenger Booking": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Commuter Daily Shift": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Trip Ticketing Shift": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Conductor Daily Settlement": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Transport Contract": {"before_save": "veritylogistics.services.title_service.set_human_readable_title"},
    "Sales Invoice": {
        "before_submit": "veritylogistics.services.passenger_pos_service.apply_conductor_clearing_on_pos_invoice",
        "on_submit": "veritylogistics.services.finance_service.on_sales_invoice_submit",
        "on_cancel": "veritylogistics.services.finance_service.on_sales_invoice_cancel",
    },
    "Purchase Invoice": {
        "on_submit": "veritylogistics.services.finance_service.on_purchase_invoice_submit",
        "on_cancel": "veritylogistics.services.finance_service.on_purchase_invoice_cancel",
    },
    "Payment Entry": {
        "on_submit": "veritylogistics.services.finance_service.on_payment_entry_submit",
        "on_cancel": "veritylogistics.services.finance_service.on_payment_entry_cancel",
    },
    "Stock Entry": {
        "on_submit": "veritylogistics.services.finance_service.on_stock_entry_submit",
        "on_cancel": "veritylogistics.services.finance_service.on_stock_entry_cancel",
    },
    "POS Profile": {
        "before_validate": "veritylogistics.services.passenger_pos_service.validate_pos_profile_doc",
    },
}

scheduler_events = {
    "daily": [
        "veritylogistics.services.notification_service.run_daily_compliance_and_maintenance_checks",
    ],
    "hourly": [
        "veritylogistics.services.notification_service.run_hourly_operations_checks",
    ],
}

permission_query_conditions = {
    "Logistics Trip": "veritylogistics.services.permission_service.get_trip_permission_query",
    "Transport Load": "veritylogistics.services.permission_service.get_load_permission_query",
    "Freight Booking": "veritylogistics.services.permission_service.get_booking_permission_query",
    "Fuel Log": "veritylogistics.services.permission_service.get_fuel_permission_query",
    "Transport Expense": "veritylogistics.services.permission_service.get_expense_permission_query",
    "Driver Advance": "veritylogistics.services.permission_service.get_advance_permission_query",
    "Fleet Maintenance Job": "veritylogistics.services.permission_service.get_maintenance_permission_query",
    "Passenger Booking": "veritylogistics.services.permission_service.get_passenger_booking_permission_query",
    "Commuter Daily Shift": "veritylogistics.services.permission_service.get_commuter_shift_permission_query",
    "Trip Ticketing Shift": "veritylogistics.services.permission_service.get_ticketing_shift_permission_query",
    "Conductor Daily Settlement": "veritylogistics.services.permission_service.get_conductor_settlement_permission_query",
}

has_permission = {
    "Logistics Trip": "veritylogistics.services.permission_service.has_trip_permission",
}

pos_next_bootstrap_settings = [
    "veritylogistics.services.passenger_pos_service.extend_pos_next_bootstrap",
]
