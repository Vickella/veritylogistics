from frappe import _


def get_data():
    return {
        "fieldname": "trip",
        "non_standard_fieldnames": {
            "Transport Load": "current_trip",
        },
        "transactions": [
            {
                "label": _("Cargo & Delivery"),
                "items": ["Transport Load", "Proof of Delivery"],
            },
            {
                "label": _("Fuel, Expenses & Advances"),
                "items": ["Fuel Log", "Transport Expense", "Driver Advance"],
            },
            {
                "label": _("Passenger & Compliance"),
                "items": ["Trip Ticketing Shift", "Passenger Booking", "Vehicle Inspection", "Logistics Incident"],
            },
        ],
    }
