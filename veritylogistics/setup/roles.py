import frappe

LOGISTICS_ROLES = [
    {"role_name": "Logistics Manager", "desk_access": 1},
    {"role_name": "Fleet Manager", "desk_access": 1},
    {"role_name": "Transport Dispatcher", "desk_access": 1},
    {"role_name": "Freight Dispatcher", "desk_access": 1},
    {"role_name": "Passenger Transport Manager", "desk_access": 1},
    {"role_name": "Transport Operations User", "desk_access": 1},
    {"role_name": "Driver", "desk_access": 1},
    {"role_name": "Conductor", "desk_access": 1},
    {"role_name": "Ticketing Officer", "desk_access": 1},
    {"role_name": "Fuel Attendant", "desk_access": 1},
    {"role_name": "Workshop Manager", "desk_access": 1},
    {"role_name": "Maintenance Technician", "desk_access": 1},
    {"role_name": "Compliance Officer", "desk_access": 1},
    {"role_name": "Transport Accountant", "desk_access": 1},
    {"role_name": "Transport Approver", "desk_access": 1},
    {"role_name": "Settlement Approver", "desk_access": 1},
    {"role_name": "Cashier", "desk_access": 1},
    {"role_name": "Logistics Auditor", "desk_access": 1},
    {"role_name": "Auditor", "desk_access": 1},
    {"role_name": "Logistics Viewer", "desk_access": 1},
    {"role_name": "Viewer", "desk_access": 1},
]


def create_roles():
    """Create all VerityLogistics roles idempotently."""
    for role_def in LOGISTICS_ROLES:
        role_name = role_def["role_name"]
        if not frappe.db.exists("Role", role_name):
            doc = frappe.get_doc({
                "doctype": "Role",
                "role_name": role_name,
                "desk_access": role_def.get("desk_access", 1),
            })
            doc.insert(ignore_permissions=True)
