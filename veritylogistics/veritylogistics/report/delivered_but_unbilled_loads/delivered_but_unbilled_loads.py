import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Load"), "fieldname": "name", "fieldtype": "Link", "options": "Transport Load", "width": 140},
        {"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link", "options": "Customer", "width": 160},
        {"label": _("Cargo"), "fieldname": "cargo_description", "fieldtype": "Data", "width": 160},
        {"label": _("Delivery Date"), "fieldname": "actual_delivery_date", "fieldtype": "Datetime", "width": 140},
        {"label": _("Load Status"), "fieldname": "status", "fieldtype": "Data", "width": 130},
        {"label": _("Billing Status"), "fieldname": "billing_status", "fieldtype": "Data", "width": 110},
        {"label": _("Billable Amount"), "fieldname": "total_amount", "fieldtype": "Currency", "width": 130},
    ]

    company_cond, params = get_report_company_clause(filters)
    data = frappe.db.sql(
        f"""
        SELECT name, customer, cargo_description, actual_delivery_date, status, billing_status, total_amount
        FROM `tabTransport Load`
        WHERE is_internal_operation = 0
          AND status IN ('Delivered', 'Delivery Confirmed')
          AND billing_status = 'Not Billed'
          {company_cond}
        ORDER BY actual_delivery_date DESC
        """,
        params,
        as_dict=True,
    )
    return columns, data
