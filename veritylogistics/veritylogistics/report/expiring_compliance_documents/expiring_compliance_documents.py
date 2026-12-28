import frappe
from frappe import _
from frappe.utils import date_diff, nowdate
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Document"), "fieldname": "name", "fieldtype": "Link", "options": "Compliance Document", "width": 140},
        {"label": _("Title"), "fieldname": "document_title", "fieldtype": "Data", "width": 170},
        {"label": _("Type"), "fieldname": "document_type", "fieldtype": "Data", "width": 140},
        {"label": _("Vehicle"), "fieldname": "vehicle", "fieldtype": "Link", "options": "Vehicle", "width": 120},
        {"label": _("Driver"), "fieldname": "driver", "fieldtype": "Link", "options": "Driver", "width": 120},
        {"label": _("Expiry Date"), "fieldname": "expiry_date", "fieldtype": "Date", "width": 110},
        {"label": _("Days Left"), "fieldname": "days_left", "fieldtype": "Int", "width": 90},
        {"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 110},
    ]

    company_cond, params = get_report_company_clause(filters)
    data = frappe.db.sql(
        f"""
        SELECT name, document_title, document_type, vehicle, driver, expiry_date, status
        FROM `tabCompliance Document`
        WHERE status != 'Cancelled' {company_cond}
        ORDER BY expiry_date ASC
        """,
        params,
        as_dict=True,
    )
    today = nowdate()
    for row in data:
        row["days_left"] = date_diff(row["expiry_date"], today) if row.get("expiry_date") else None
    return columns, data
