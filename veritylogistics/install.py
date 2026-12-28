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


def after_migrate():
    """Ensure roles, custom fields, and baseline master data stay synced across migrations."""
    create_roles()
    setup_custom_fields()
    seed_master_data()
    _cleanup_legacy_workspaces()
