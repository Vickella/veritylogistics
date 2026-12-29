from frappe import _


def extend_vehicle_dashboard(data):
    """Attach VerityLogistics operational, fuel, maintenance, tyre, and compliance links to ERPNext Vehicle."""
    transactions = list(data.get("transactions") or [])
    transactions.extend(
        [
            {
                "label": _("Operations & Fuel"),
                "items": ["Logistics Trip", "Fuel Log", "Transport Expense"],
            },
            {
                "label": _("Maintenance & Tyres"),
                "items": ["Fleet Maintenance Job", "Tyre", "Vehicle Inspection"],
            },
            {
                "label": _("Compliance & Incidents"),
                "items": ["Compliance Document", "Logistics Incident"],
            },
        ]
    )
    data["transactions"] = transactions
    non_standard = dict(data.get("non_standard_fieldnames") or {})
    non_standard.setdefault("Tyre", "current_vehicle")
    data["non_standard_fieldnames"] = non_standard
    return data


def extend_supplier_dashboard(data):
    """Attach VerityLogistics subcontracting links to ERPNext Supplier."""
    transactions = list(data.get("transactions") or [])
    transactions.append(
        {
            "label": _("Subcontracted Logistics"),
            "items": ["Logistics Trip", "Transport Load", "Vehicle"],
        }
    )
    data["transactions"] = transactions
    non_standard = dict(data.get("non_standard_fieldnames") or {})
    non_standard.setdefault("Logistics Trip", "external_transporter")
    non_standard.setdefault("Transport Load", "external_transporter")
    non_standard.setdefault("Vehicle", "external_transporter")
    data["non_standard_fieldnames"] = non_standard
    return data
