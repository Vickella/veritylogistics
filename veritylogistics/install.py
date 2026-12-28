import frappe
from veritylogistics.setup.custom_fields import setup_custom_fields
from veritylogistics.setup.master_data import seed_master_data
from veritylogistics.setup.roles import create_roles


def after_install():
    """Run idempotent setup on app installation."""
    create_roles()
    setup_custom_fields()
    seed_master_data()
    frappe.db.commit()


def _cleanup_legacy_workspaces():
    """Remove superseded prefixed child workspace records after renaming to concise sidebar labels."""
    legacy_names = (
        "VerityLogistics Freight",
        "VerityLogistics Passenger",
        "VerityLogistics Fleet",
    )
    removed = False
    for name in legacy_names:
        if frappe.db.exists("Workspace", name):
            frappe.delete_doc("Workspace", name, force=1, ignore_permissions=True)
            removed = True
    if removed:
        frappe.clear_cache(doctype="Workspace")


def _backfill_human_readable_titles():
    """Populate `title` on existing VerityLogistics transactions that predate title_field."""
    from veritylogistics.services.title_service import set_human_readable_title

    for dt in (
        "Logistics Trip", "Freight Booking", "Fuel Log", "Fleet Maintenance Job",
        "Transport Load", "Proof of Delivery", "Driver Advance", "Transport Expense",
        "Vehicle Inspection", "Logistics Incident", "Compliance Document",
        "Tyre Movement Log", "Passenger Booking", "Commuter Daily Shift",
        "Trip Ticketing Shift", "Conductor Daily Settlement", "Transport Contract",
    ):
        if not frappe.db.exists("DocType", dt) or not frappe.db.has_column(dt, "title"):
            continue
        names = frappe.get_all(dt, filters={"title": ["in", ["", None]]}, pluck="name", limit=500)
        for name in names:
            doc = frappe.get_doc(dt, name)
            set_human_readable_title(doc)
            if doc.title:
                frappe.db.set_value(dt, name, "title", doc.title, update_modified=False)


def after_migrate():
    """Ensure roles, custom fields, and baseline master data stay synced across migrations."""
    create_roles()
    setup_custom_fields()
    seed_master_data()
    _cleanup_legacy_workspaces()
    _backfill_human_readable_titles()
