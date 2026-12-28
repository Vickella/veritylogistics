import frappe
from frappe import _
from frappe.utils import get_datetime, getdate, nowdate

UNAVAILABLE_DRIVER_STATUSES = ("On Leave", "Suspended", "Unavailable")


def validate_driver_doc(doc, method=None):
    """Validate driver profile extensions."""
    if doc.get("driver_type") == "External Transporter Driver" and not doc.get("transporter"):
        frappe.throw(_("Transporter (Supplier) is required for an External Transporter Driver."))


def check_driver_availability(driver, start_dt=None, end_dt=None, exclude_trip=None, allow_expiry_override=False):
    """Ensure driver is active, available, licensed, and has no overlapping trip."""
    if not driver:
        return
    d = frappe.db.get_value(
        "Driver",
        driver,
        [
            "name",
            "full_name",
            "status",
            "availability_status",
            "expiry_date",
            "medical_expiry_date",
            "defensive_driving_expiry",
        ],
        as_dict=True,
    )
    if not d:
        frappe.throw(_("Driver {0} does not exist.").format(driver))

    if d.status and d.status != "Active":
        frappe.throw(_("Driver {0} ({1}) is not Active.").format(d.full_name or driver, d.status))

    if d.availability_status in UNAVAILABLE_DRIVER_STATUSES:
        frappe.throw(
            _("Driver {0} is currently {1}.").format(d.full_name or driver, d.availability_status)
        )

    today = getdate(nowdate())
    if d.expiry_date and getdate(d.expiry_date) < today and not allow_expiry_override:
        frappe.throw(
            _("Driver {0} driving licence expired on {1}.").format(d.full_name or driver, d.expiry_date)
        )

    if d.medical_expiry_date and getdate(d.medical_expiry_date) < today and not allow_expiry_override:
        frappe.throw(
            _("Driver {0} medical certificate expired on {1}.").format(
                d.full_name or driver, d.medical_expiry_date
            )
        )

    if start_dt and end_dt and frappe.db.exists("DocType", "Logistics Trip"):
        s_dt = get_datetime(start_dt)
        e_dt = get_datetime(end_dt)
        trips = frappe.db.sql(
            """
            SELECT name, planned_departure, planned_arrival, status
            FROM `tabLogistics Trip`
            WHERE docstatus < 2
              AND status NOT IN ('Draft', 'Completed', 'Closed', 'Cancelled')
              AND (primary_driver = %(driver)s OR secondary_driver = %(driver)s OR conductor = %(driver)s)
              AND (%(exclude_trip)s IS NULL OR name != %(exclude_trip)s)
            """,
            {"driver": driver, "exclude_trip": exclude_trip},
            as_dict=True,
        )
        for trip in trips:
            ts = get_datetime(trip.planned_departure) if trip.planned_departure else None
            te = get_datetime(trip.planned_arrival) if trip.planned_arrival else ts
            if ts and te and ts <= e_dt and te >= s_dt:
                frappe.throw(
                    _("Driver {0} has a conflicting trip {1} ({2}) during this period.").format(
                        d.full_name or driver, trip.name, trip.status
                    )
                )


def update_driver_availability(driver, availability_status):
    """Update Driver availability_status."""
    if driver and frappe.db.exists("Driver", driver):
        frappe.db.set_value("Driver", driver, "availability_status", availability_status)
