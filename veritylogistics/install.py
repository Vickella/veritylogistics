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


def after_migrate():
    """Ensure roles, custom fields, and baseline master data stay synced across migrations."""
    create_roles()
    setup_custom_fields()
    seed_master_data()
