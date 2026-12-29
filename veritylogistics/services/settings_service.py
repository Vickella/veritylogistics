import frappe
from frappe import _

FEATURE_FIELDS = [
    "enable_freight_transport",
    "enable_passenger_transport",
    "enable_scheduled_passenger",
    "enable_commuter_transport",
    "enable_charter_transport",
    "enable_fleet_management",
    "enable_subcontracted_transport",
    "enable_internal_transport",
    "enable_load_management",
    "enable_weighbridge_recording",
    "enable_partial_loading",
    "enable_passenger_ticketing",
    "enable_veritypos_ticketing",
    "enable_seat_reservations",
    "enable_recurring_schedules",
    "enable_conductor_assignments",
    "auto_close_ticketing_at_capacity",
    "enable_daily_conductor_settlements",
    "enable_passenger_manifests",
    "enable_segment_capacity_mode",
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
            cs_dict = cs_doc.as_dict()
            # Explicitly apply company-level checkboxes (including 0) and non-empty values
            for k, v in cs_dict.items():
                if k in FEATURE_FIELDS or k.startswith("enable_") or k.startswith("auto_") or k.startswith("require_"):
                    merged[k] = v
                elif v not in (None, ""):
                    merged[k] = v
            merged["company"] = target_company
            merged["enable_passenger_transport"] = int(
                bool(
                    merged.get("enable_passenger_transport")
                    or merged.get("enable_scheduled_passenger")
                    or merged.get("enable_commuter_transport")
                    or merged.get("enable_charter_transport")
                )
            )
            return frappe._dict(merged)

    global_settings["company"] = target_company
    return frappe._dict(global_settings)


def is_feature_enabled(feature_fieldname, company=None):
    """Check whether a feature flag is enabled for the given company."""
    settings = get_logistics_settings(company)
    if feature_fieldname == "enable_passenger_transport":
        return bool(
            settings.get("enable_passenger_transport")
            or settings.get("enable_scheduled_passenger")
            or settings.get("enable_commuter_transport")
            or settings.get("enable_charter_transport")
        )
    return bool(settings.get(feature_fieldname, 0))


def validate_feature_enabled(feature_fieldname, company=None, feature_label=None):
    """Raise PermissionError if a disabled feature is accessed server-side."""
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
    res = {f: bool(settings.get(f, 0)) for f in FEATURE_FIELDS}
    res["enable_passenger_transport"] = is_feature_enabled("enable_passenger_transport", company)
    return res


def _validate_company_access(company):
    """Ensure the current user is permitted to access the target company (enforces User Permissions)."""
    if not company:
        return
    if not frappe.db.exists("Company", company):
        frappe.throw(_("Company {0} does not exist.").format(company))
    if frappe.session.user == "Administrator":
        return
    allowed_companies = [
        d.get("doc")
        for d in (frappe.permissions.get_user_permissions(frappe.session.user).get("Company") or [])
        if d.get("doc")
    ]
    if allowed_companies and company not in allowed_companies:
        frappe.throw(
            _("You are not permitted to view or modify Logistics Settings for company {0}.").format(company),
            frappe.PermissionError,
        )


@frappe.whitelist()
def get_company_settings_for_ui(company=None):
    """Return merged settings values and override status for the unified Logistics Settings UI."""
    frappe.has_permission("Logistics Settings", "read", throw=True)
    target_company = (
        company
        or frappe.defaults.get_user_default("Company")
        or frappe.db.get_single_value("Logistics Settings", "default_company")
    )
    if target_company:
        _validate_company_access(target_company)
    merged = get_logistics_settings(target_company)
    has_override = bool(target_company and frappe.db.exists("Logistics Company Settings", target_company))
    return {
        "company": target_company,
        "has_company_override": has_override,
        "values": merged,
    }


@frappe.whitelist()
def save_company_settings(company, values=None):
    """Persist company-specific settings directly to Logistics Company Settings without mutating global Singles."""
    import json

    if not company:
        frappe.throw(_("Company is required to save company-specific Logistics Settings."))
    frappe.has_permission("Logistics Settings", "write", throw=True)
    _validate_company_access(company)

    if isinstance(values, str):
        values = json.loads(values)
    values = values or {}

    is_new = not frappe.db.exists("Logistics Company Settings", company)
    frappe.has_permission("Logistics Company Settings", "create" if is_new else "write", throw=True)

    if is_new:
        cs = frappe.new_doc("Logistics Company Settings")
        cs.company = company
    else:
        cs = frappe.get_doc("Logistics Company Settings", company)

    meta = frappe.get_meta("Logistics Company Settings")
    for fieldname, val in values.items():
        if fieldname in ("name", "doctype", "company", "owner", "creation", "modified", "modified_by"):
            continue
        if meta.has_field(fieldname):
            cs.set(fieldname, val)

    cs.save()
    frappe.clear_cache(doctype="Logistics Company Settings")
    return {
        "company": company,
        "has_company_override": True,
        "values": get_logistics_settings(company),
    }


@frappe.whitelist()
def get_pos_redirect_url():
    """Return /pos when pos_next is installed so legacy passenger-ticketing links open VerityPOS."""
    return "/pos" if "pos_next" in frappe.get_installed_apps() else None
