import frappe
from frappe import _
from frappe.utils import get_datetime, now_datetime

EXTERNAL_OWNERSHIP_TYPES = ("Subcontracted", "Third-Party Managed", "Hired")
UNAVAILABLE_VEHICLE_STATUSES = ("Under Maintenance", "Breakdown", "Out of Service", "Decommissioned")


def validate_vehicle_doc(doc, method=None):
    """Validate VerityLogistics extensions on native Vehicle DocType."""
    if doc.get("ownership_type") in EXTERNAL_OWNERSHIP_TYPES and doc.get("asset"):
        frappe.throw(
            _("External or hired vehicles ({0}) cannot be linked to a company fixed Asset.").format(
                doc.ownership_type
            )
        )

    if doc.get("ownership_type") in ("Subcontracted", "Third-Party Managed") and not doc.get("external_transporter"):
        frappe.throw(
            _("External Transporter is mandatory for {0} vehicles.").format(doc.ownership_type)
        )

    if doc.get("fuel_tank_capacity") and doc.fuel_tank_capacity < 0:
        frappe.throw(_("Fuel Tank Capacity cannot be negative."))

    if doc.get("expected_fuel_consumption") and doc.expected_fuel_consumption < 0:
        frappe.throw(_("Expected Fuel Consumption cannot be negative."))


def on_vehicle_update(doc, method=None):
    """Record Vehicle Status Log when operational_status or maintenance_status changes."""
    if not frappe.db.exists("DocType", "Vehicle Status Log"):
        return

    prev = doc.get_doc_before_save()
    prev_op = prev.get("operational_status") if prev else None
    curr_op = doc.get("operational_status") or "Available"
    prev_maint = prev.get("maintenance_status") if prev else None
    curr_maint = doc.get("maintenance_status") or "Operational"

    if not prev or prev_op != curr_op or prev_maint != curr_maint:
        log_vehicle_status(
            vehicle=doc.name,
            operational_status=curr_op,
            maintenance_status=curr_maint,
            odometer=doc.get("last_odometer"),
            location=doc.get("current_location"),
            remarks=_("Status updated on Vehicle"),
        )


def log_vehicle_status(
    vehicle,
    operational_status,
    maintenance_status=None,
    odometer=None,
    location=None,
    reference_doctype=None,
    reference_name=None,
    remarks=None,
):
    """Append a timestamped Vehicle Status Log entry."""
    if not frappe.db.exists("DocType", "Vehicle Status Log"):
        return
    log = frappe.get_doc({
        "doctype": "Vehicle Status Log",
        "vehicle": vehicle,
        "status_timestamp": now_datetime(),
        "operational_status": operational_status,
        "maintenance_status": maintenance_status or frappe.db.get_value("Vehicle", vehicle, "maintenance_status") or "Operational",
        "odometer": odometer if odometer is not None else frappe.db.get_value("Vehicle", vehicle, "last_odometer"),
        "location": location or frappe.db.get_value("Vehicle", vehicle, "current_location"),
        "reference_doctype": reference_doctype,
        "reference_name": reference_name,
        "remarks": remarks,
    })
    log.insert(ignore_permissions=True)


def update_vehicle_operational_status(vehicle, operational_status, reference_doctype=None, reference_name=None, remarks=None):
    """Update Vehicle operational_status and record status history."""
    if not vehicle or not frappe.db.exists("Vehicle", vehicle):
        return
    frappe.db.set_value("Vehicle", vehicle, "operational_status", operational_status)
    log_vehicle_status(
        vehicle=vehicle,
        operational_status=operational_status,
        reference_doctype=reference_doctype,
        reference_name=reference_name,
        remarks=remarks,
    )


def check_vehicle_availability(vehicle, start_dt=None, end_dt=None, exclude_trip=None):
    """Validate that a vehicle is active, not under maintenance, and has no overlapping trip."""
    if not vehicle:
        return
    v = frappe.db.get_value(
        "Vehicle",
        vehicle,
        ["name", "is_active", "operational_status", "maintenance_status"],
        as_dict=True,
    )
    if not v:
        frappe.throw(_("Vehicle {0} does not exist.").format(vehicle))

    if v.is_active == 0:
        frappe.throw(_("Vehicle {0} is inactive and cannot be assigned.").format(vehicle))

    if v.operational_status in UNAVAILABLE_VEHICLE_STATUSES:
        frappe.throw(
            _("Vehicle {0} is currently {1} and cannot be dispatched or reserved.").format(
                vehicle, v.operational_status
            )
        )

    if v.maintenance_status in ("Under Maintenance", "Breakdown"):
        frappe.throw(
            _("Vehicle {0} maintenance status is {1}.").format(vehicle, v.maintenance_status)
        )

    if start_dt and end_dt and frappe.db.exists("DocType", "Logistics Trip"):
        s_dt = get_datetime(start_dt)
        e_dt = get_datetime(end_dt)
        filters = {
            "vehicle": vehicle,
            "docstatus": ["<", 2],
            "status": ["not in", ["Draft", "Completed", "Closed", "Cancelled"]],
        }
        if exclude_trip:
            filters["name"] = ["!=", exclude_trip]
        overlapping = frappe.get_all(
            "Logistics Trip",
            filters=filters,
            fields=["name", "planned_departure", "planned_arrival", "status"],
        )
        for trip in overlapping:
            ts = get_datetime(trip.planned_departure) if trip.planned_departure else None
            te = get_datetime(trip.planned_arrival) if trip.planned_arrival else ts
            if ts and te and ts <= e_dt and te >= s_dt:
                frappe.throw(
                    _("Vehicle {0} has a conflicting trip {1} ({2}) during this period.").format(
                        vehicle, trip.name, trip.status
                    )
                )
