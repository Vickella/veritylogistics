import frappe

DEFAULT_VEHICLE_TYPES = [
    {"vehicle_type": "Truck", "category": "Freight", "is_freight_vehicle": 1, "is_passenger_vehicle": 0, "is_trailer": 0, "requires_trailer": 0, "has_seat_map": 0},
    {"vehicle_type": "Truck Tractor", "category": "Freight", "is_freight_vehicle": 1, "is_passenger_vehicle": 0, "is_trailer": 0, "requires_trailer": 1, "has_seat_map": 0},
    {"vehicle_type": "Rigid Truck", "category": "Freight", "is_freight_vehicle": 1, "is_passenger_vehicle": 0, "is_trailer": 0, "requires_trailer": 0, "has_seat_map": 0},
    {"vehicle_type": "Tanker", "category": "Freight", "is_freight_vehicle": 1, "is_passenger_vehicle": 0, "is_trailer": 0, "requires_trailer": 0, "has_seat_map": 0},
    {"vehicle_type": "Refrigerated Vehicle", "category": "Freight", "is_freight_vehicle": 1, "is_passenger_vehicle": 0, "is_trailer": 0, "requires_trailer": 0, "has_seat_map": 0},
    {"vehicle_type": "Bus", "category": "Passenger", "is_freight_vehicle": 0, "is_passenger_vehicle": 1, "is_trailer": 0, "requires_trailer": 0, "has_seat_map": 1},
    {"vehicle_type": "Minibus", "category": "Passenger", "is_freight_vehicle": 0, "is_passenger_vehicle": 1, "is_trailer": 0, "requires_trailer": 0, "has_seat_map": 1},
    {"vehicle_type": "Commuter Omnibus", "category": "Passenger", "is_freight_vehicle": 0, "is_passenger_vehicle": 1, "is_trailer": 0, "requires_trailer": 0, "has_seat_map": 0},
    {"vehicle_type": "Van", "category": "Mixed", "is_freight_vehicle": 1, "is_passenger_vehicle": 1, "is_trailer": 0, "requires_trailer": 0, "has_seat_map": 0},
    {"vehicle_type": "Pickup", "category": "Utility", "is_freight_vehicle": 1, "is_passenger_vehicle": 0, "is_trailer": 0, "requires_trailer": 0, "has_seat_map": 0},
    {"vehicle_type": "Motorcycle", "category": "Courier", "is_freight_vehicle": 1, "is_passenger_vehicle": 0, "is_trailer": 0, "requires_trailer": 0, "has_seat_map": 0},
    {"vehicle_type": "Specialised Vehicle", "category": "Specialised", "is_freight_vehicle": 1, "is_passenger_vehicle": 0, "is_trailer": 0, "requires_trailer": 0, "has_seat_map": 0},
    {"vehicle_type": "Trailer", "category": "Trailer", "is_freight_vehicle": 1, "is_passenger_vehicle": 0, "is_trailer": 1, "requires_trailer": 0, "has_seat_map": 0},
]


def seed_master_data():
    """Seed default Vehicle Types and Logistics Settings idempotently."""
    for uom_name in ("Nos", "Kilometre", "Tonne", "Litre", "Cubic Meter", "Trip", "Hour", "Day"):
        if not frappe.db.exists("UOM", uom_name):
            frappe.get_doc({"doctype": "UOM", "uom_name": uom_name}).insert(ignore_permissions=True)

    if frappe.db.exists("DocType", "Vehicle Type"):
        for vt in DEFAULT_VEHICLE_TYPES:
            if not frappe.db.exists("Vehicle Type", vt["vehicle_type"]):
                doc = frappe.get_doc({"doctype": "Vehicle Type", **vt})
                doc.insert(ignore_permissions=True)

    if frappe.db.exists("DocType", "Logistics Settings"):
        settings = frappe.get_single("Logistics Settings")
        changed = False
        if not settings.default_company:
            default_company = frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name")
            if default_company:
                settings.default_company = default_company
                changed = True
        for fld, val in (
            ("distance_uom", "Kilometre"),
            ("weight_uom", "Tonne"),
            ("volume_uom", "Cubic Meter"),
            ("fuel_uom", "Litre"),
        ):
            if not settings.get(fld) and frappe.db.exists("UOM", val):
                settings.set(fld, val)
                changed = True
        if changed:
            settings.save(ignore_permissions=True)
