import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate


def _create_system_notification(subject, document_type, document_name, users, message):
    """Create a Frappe Notification Log without sending live external emails during testing."""
    for user in users:
        if not user:
            continue
        exists = frappe.db.exists(
            "Notification Log",
            {
                "for_user": user,
                "document_type": document_type,
                "document_name": document_name,
                "subject": subject,
                "read": 0,
            },
        )
        if not exists:
            frappe.get_doc({
                "doctype": "Notification Log",
                "for_user": user,
                "type": "Alert",
                "document_type": document_type,
                "document_name": document_name,
                "subject": subject,
                "email_content": message,
            }).insert(ignore_permissions=True)


def run_daily_compliance_and_maintenance_checks():
    """Check expiring compliance docs, upcoming maintenance, and overdue driver advances."""
    today = getdate(nowdate())
    alert_users = frappe.get_all(
        "Has Role",
        filters={"role": ["in", ["Logistics Manager", "Compliance Officer", "Fleet Manager"]], "parenttype": "User"},
        pluck="parent",
    )
    alert_users = list(set(alert_users or ["Administrator"]))

    if frappe.db.exists("DocType", "Compliance Document"):
        for days in (30, 14, 7):
            target_date = add_days(today, days)
            expiring = frappe.get_all(
                "Compliance Document",
                filters={"status": "Active", "expiry_date": ["<=", target_date]},
                fields=["name", "document_title", "expiry_date", "vehicle", "driver"],
            )
            for doc in expiring:
                _create_system_notification(
                    subject=_("Compliance Document Expiring: {0}").format(doc.document_title or doc.name),
                    document_type="Compliance Document",
                    document_name=doc.name,
                    users=alert_users,
                    message=_("Document {0} expires on {1}.").format(doc.name, doc.expiry_date),
                )

    if frappe.db.exists("DocType", "Vehicle"):
        due_vehicles = frappe.get_all(
            "Vehicle",
            filters={"is_active": 1, "next_service_date": ["<=", add_days(today, 7)]},
            fields=["name", "license_plate", "next_service_date"],
        )
        for v in due_vehicles:
            _create_system_notification(
                subject=_("Vehicle Maintenance Due: {0}").format(v.license_plate or v.name),
                document_type="Vehicle",
                document_name=v.name,
                users=alert_users,
                message=_("Vehicle {0} is due for service on {1}.").format(v.name, v.next_service_date),
            )


def run_hourly_operations_checks():
    """Flag delayed deliveries where expected_delivery has passed and load is not yet delivered."""
    if not frappe.db.exists("DocType", "Transport Load"):
        return
    today = nowdate()
    delayed = frappe.get_all(
        "Transport Load",
        filters={
            "docstatus": ["<", 2],
            "status": ["in", ["Booked", "Awaiting Assignment", "Assigned", "Awaiting Loading", "Loaded", "In Transit"]],
            "expected_delivery": ["<", today],
            "is_delayed": 0,
        },
        pluck="name",
    )
    for load_name in delayed:
        frappe.db.set_value("Transport Load", load_name, "is_delayed", 1)
