import frappe


def _get_allowed_companies(user):
    """Return list of companies permitted for the user via User Permission, or None if unrestricted."""
    if not user or user == "Administrator":
        return None
    roles = frappe.get_roles(user)
    if "System Manager" in roles and not frappe.db.exists("User Permission", {"user": user, "allow": "Company"}):
        return None
    permitted = frappe.get_all(
        "User Permission",
        filters={"user": user, "allow": "Company"},
        pluck="for_value",
    )
    return permitted or None


def _company_query_for(doctype, user=None):
    user = user or frappe.session.user
    allowed_companies = _get_allowed_companies(user)
    if allowed_companies:
        escaped = ", ".join(frappe.db.escape(c) for c in allowed_companies)
        return f"`tab{doctype}`.`company` in ({escaped})"
    return ""


def get_load_permission_query(user=None):
    return _company_query_for("Transport Load", user)


def get_booking_permission_query(user=None):
    return _company_query_for("Freight Booking", user)


def get_fuel_permission_query(user=None):
    return _company_query_for("Fuel Log", user)


def get_expense_permission_query(user=None):
    return _company_query_for("Transport Expense", user)


def get_advance_permission_query(user=None):
    return _company_query_for("Driver Advance", user)


def get_maintenance_permission_query(user=None):
    return _company_query_for("Fleet Maintenance Job", user)


def get_passenger_booking_permission_query(user=None):
    return _company_query_for("Passenger Booking", user)


def get_commuter_shift_permission_query(user=None):
    return _company_query_for("Commuter Daily Shift", user)


def get_ticketing_shift_permission_query(user=None):
    return _company_query_for("Trip Ticketing Shift", user)


def get_conductor_settlement_permission_query(user=None):
    return _company_query_for("Conductor Daily Settlement", user)


def get_trip_permission_query(user=None):
    """Enforce company isolation and scope Drivers/Conductors to their assigned trips unless they hold broader roles."""
    user = user or frappe.session.user
    if user == "Administrator":
        return ""

    conditions = []
    allowed_companies = _get_allowed_companies(user)
    if allowed_companies:
        escaped = ", ".join(frappe.db.escape(c) for c in allowed_companies)
        conditions.append(f"`tabLogistics Trip`.`company` in ({escaped})")

    roles = set(frappe.get_roles(user))
    broad_roles = {
        "System Manager", "Logistics Manager", "Fleet Manager", "Transport Dispatcher",
        "Transport Operations User", "Transport Accountant", "Transport Approver",
        "Logistics Auditor", "Logistics Viewer", "Compliance Officer",
    }
    if not (roles & broad_roles) and (roles & {"Driver", "Conductor"}):
        employee = frappe.db.get_value("Employee", {"user_id": user}, "name")
        driver_names = []
        if employee:
            driver_names = frappe.get_all("Driver", filters={"employee": employee}, pluck="name")
        if driver_names:
            d_escaped = ", ".join(frappe.db.escape(d) for d in driver_names)
            conditions.append(
                f"(`tabLogistics Trip`.`primary_driver` in ({d_escaped}) "
                f"or `tabLogistics Trip`.`secondary_driver` in ({d_escaped}) "
                f"or `tabLogistics Trip`.`conductor` in ({d_escaped}))"
            )
        else:
            conditions.append("1=0")

    return " and ".join(conditions)


def has_trip_permission(doc, ptype="read", user=None):
    """Server-side document permission check for Logistics Trip."""
    user = user or frappe.session.user
    if user == "Administrator":
        return True


def get_report_company_clause(filters, table_alias=""):
    """Enforce User Permission company isolation in SQL-based Script Reports."""
    user = frappe.session.user
    allowed = _get_allowed_companies(user)
    requested = (filters or {}).get("company")
    prefix = f"{table_alias}." if table_alias else ""

    if allowed:
        if requested and requested not in allowed:
            frappe.throw(
                frappe._("You do not have permission to view reports for company {0}.").format(requested),
                frappe.PermissionError,
            )
        if requested:
            return f"AND {prefix}company = %(company)s", {"company": requested}
        escaped = ", ".join(frappe.db.escape(c) for c in allowed)
        return f"AND {prefix}company IN ({escaped})", {}

    if requested:
        return f"AND {prefix}company = %(company)s", {"company": requested}
    return "", {}

    allowed_companies = _get_allowed_companies(user)
    if allowed_companies and doc.company and doc.company not in allowed_companies:
        return False

    roles = set(frappe.get_roles(user))
    broad_roles = {
        "System Manager", "Logistics Manager", "Fleet Manager", "Transport Dispatcher",
        "Transport Operations User", "Transport Accountant", "Transport Approver",
        "Logistics Auditor", "Logistics Viewer", "Compliance Officer",
    }
    if roles & broad_roles:
        return True


def get_report_company_clause(filters, table_alias=""):
    """Enforce User Permission company isolation in SQL-based Script Reports."""
    user = frappe.session.user
    allowed = _get_allowed_companies(user)
    requested = (filters or {}).get("company")
    prefix = f"{table_alias}." if table_alias else ""

    if allowed:
        if requested and requested not in allowed:
            frappe.throw(
                frappe._("You do not have permission to view reports for company {0}.").format(requested),
                frappe.PermissionError,
            )
        if requested:
            return f"AND {prefix}company = %(company)s", {"company": requested}
        escaped = ", ".join(frappe.db.escape(c) for c in allowed)
        return f"AND {prefix}company IN ({escaped})", {}

    if requested:
        return f"AND {prefix}company = %(company)s", {"company": requested}
    return "", {}

    if roles & {"Driver", "Conductor"}:
        employee = frappe.db.get_value("Employee", {"user_id": user}, "name")
        if not employee:
            return False
        driver_names = set(frappe.get_all("Driver", filters={"employee": employee}, pluck="name"))
        return bool({doc.primary_driver, doc.secondary_driver, doc.conductor} & driver_names)

    return True


def get_report_company_clause(filters, table_alias=""):
    """Enforce User Permission company isolation in SQL-based Script Reports."""
    user = frappe.session.user
    allowed = _get_allowed_companies(user)
    requested = (filters or {}).get("company")
    prefix = f"{table_alias}." if table_alias else ""

    if allowed:
        if requested and requested not in allowed:
            frappe.throw(
                frappe._("You do not have permission to view reports for company {0}.").format(requested),
                frappe.PermissionError,
            )
        if requested:
            return f"AND {prefix}company = %(company)s", {"company": requested}
        escaped = ", ".join(frappe.db.escape(c) for c in allowed)
        return f"AND {prefix}company IN ({escaped})", {}

    if requested:
        return f"AND {prefix}company = %(company)s", {"company": requested}
    return "", {}
