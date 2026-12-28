"""Contextual Link field queries for VerityLogistics."""
import frappe


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_fuel_suppliers(doctype, txt, searchfield, start, page_len, filters):
    """Return fuel suppliers/stations, excluding pure external transporters."""
    like_txt = f"%{txt}%"
    rows = frappe.db.sql(
        """
        SELECT name, supplier_name, supplier_group
        FROM `tabSupplier`
        WHERE disabled = 0
          AND (
            IFNULL(is_fuel_supplier, 0) = 1
            OR supplier_group LIKE '%%Fuel%%'
            OR supplier_group LIKE '%%Petrol%%'
            OR supplier_group LIKE '%%Energy%%'
          )
          AND (name LIKE %(txt)s OR supplier_name LIKE %(txt)s)
        ORDER BY supplier_name ASC
        LIMIT %(start)s, %(page_len)s
        """,
        {"txt": like_txt, "start": start, "page_len": page_len},
    )
    if rows:
        return rows
    # Fallback: show non-transporter suppliers so users aren't blocked before tagging fuel suppliers
    return frappe.db.sql(
        """
        SELECT name, supplier_name, supplier_group
        FROM `tabSupplier`
        WHERE disabled = 0
          AND IFNULL(is_external_transporter, 0) = 0
          AND (name LIKE %(txt)s OR supplier_name LIKE %(txt)s)
        ORDER BY supplier_name ASC
        LIMIT %(start)s, %(page_len)s
        """,
        {"txt": like_txt, "start": start, "page_len": page_len},
    )


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_external_transporters(doctype, txt, searchfield, start, page_len, filters):
    """Return suppliers flagged as external transporters."""
    like_txt = f"%{txt}%"
    return frappe.db.sql(
        """
        SELECT name, supplier_name, supplier_group
        FROM `tabSupplier`
        WHERE disabled = 0
          AND (IFNULL(is_external_transporter, 0) = 1 OR IFNULL(is_transporter, 0) = 1)
          AND (name LIKE %(txt)s OR supplier_name LIKE %(txt)s)
        ORDER BY supplier_name ASC
        LIMIT %(start)s, %(page_len)s
        """,
        {"txt": like_txt, "start": start, "page_len": page_len},
    )


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_eligible_drivers(doctype, txt, searchfield, start, page_len, filters):
    """Return active drivers/conductors filtered by company and role."""
    filters = filters or {}
    like_txt = f"%{txt}%"
    conds = ["status = 'Active'", "(name LIKE %(txt)s OR full_name LIKE %(txt)s)"]
    params = {"txt": like_txt, "start": start, "page_len": page_len}
    if filters.get("company"):
        conds.append("(IFNULL(company, '') = '' OR company = %(company)s)")
        params["company"] = filters["company"]
    if filters.get("role_mode") == "conductor":
        conds.append("driver_type IN ('Conductor', 'Driver Assistant')")
    elif filters.get("role_mode") == "driver":
        conds.append("IFNULL(driver_type, 'Employee Driver') NOT IN ('Conductor', 'Driver Assistant')")
    return frappe.db.sql(
        f"""
        SELECT name, full_name, driver_type
        FROM `tabDriver`
        WHERE {" AND ".join(conds)}
        ORDER BY full_name ASC
        LIMIT %(start)s, %(page_len)s
        """,
        params,
    )
