from frappe import _


def get_data():
    return {
        "fieldname": "freight_booking",
        "non_standard_fieldnames": {
            "Sales Invoice": "freight_booking",
        },
        "transactions": [
            {
                "label": _("Fulfilment & Dispatch"),
                "items": ["Transport Load", "Proof of Delivery"],
            },
            {
                "label": _("Billing"),
                "items": ["Sales Invoice"],
            },
        ],
    }
