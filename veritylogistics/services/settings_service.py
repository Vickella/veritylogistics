import frappe
from frappe import _

FEATURE_FIELDS = [
    "enable_freight_transport",
    "enable_passenger_transport",
    "enable_fleet_management",
    "enable_subcontracted_transport",
    "enable_internal_transport",
    "enable_passenger_ticketing",
    "enable_seat_reservations",
    "enable_trailer_management",
    "enable_fuel_management",
    "enable_fuel_inventory",
    "enable_maintenance_management",
    "enable_tyre_management",
    "enable_driver_advances",
    "enable_route_scheduling",
    "enable_proof_of_delivery",
    "enable_customer_portal",
    "enable_gps_integration",
    "enable_cross_border",
    "enable_cargo_insurance",
    "enable_expense_approvals",
    "enable_multi_currency",
]


def get_logistics_settings(company=None):
    """Return effective settings dict for a company, merging Logistics Company Settings over Logistics Settings."""
    global_settings = {}
    if frappe.db.exists("DocType", "Logistics Settings"):
        global_doc = frappe.get_cached_doc("Logistics Settings")
        global_settings = global_doc.as_dict()

    target_company = company or global_settings.get("default_company") or frappe.defaults.get_user_default("Company")
    if target_company and frappe.db.exists("DocType", "Logistics Company Settings"):
        cs_name = frappe.db.get_value("Logistics Company Settings", {"company": target_company}, "name")
        if cs_name:
            cs_doc = frappe.get_cached_doc("Logistics Company Settings", cs_name)
            merged = dict(global_settings)
            for k, v in cs_doc.as_dict().items():
                if v not in (None, ""):
                    merged[k] = v
            merged["company"] = target_company
            return frappe._dict(merged)

    global_settings["company"] = target_company
    return frappe._dict(global_settings)


def is_feature_enabled(feature_fieldname, company=None):
    """Check whether a feature flag is enabled for the given company."""
    settings = get_logistics_settings(company)
    return bool(settings.get(feature_fieldname, 1))


def validate_feature_enabled(feature_fieldname, company=None, feature_label=None):
    """Raise ValidationError if a disabled feature is accessed server-side."""
    if not is_feature_enabled(feature_fieldname, company):
        label = feature_label or feature_fieldname.replace("enable_", "").replace("_", " ").title()
        frappe.throw(
            _("{0} is disabled in Logistics Settings for company {1}.").format(
                label, company or _("default company")
            ),
            frappe.PermissionError,
        )


@frappe.whitelist()
def get_enabled_features(company=None):
    """Return dictionary of all feature flags for the specified company."""
    settings = get_logistics_settings(company)
    return {f: bool(settings.get(f, 1)) for f in FEATURE_FIELDS}
