import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Advance"), "fieldname": "name", "fieldtype": "Link", "options": "Driver Advance", "width": 140},
        {"label": _("Date"), "fieldname": "advance_date", "fieldtype": "Date", "width": 100},
        {"label": _("Driver"), "fieldname": "driver", "fieldtype": "Link", "options": "Driver", "width": 130},
        {"label": _("Driver Name"), "fieldname": "driver_name", "fieldtype": "Data", "width": 150},
        {"label": _("Trip"), "fieldname": "trip", "fieldtype": "Link", "options": "Logistics Trip", "width": 130},
        {"label": _("Paid"), "fieldname": "paid_amount", "fieldtype": "Currency", "width": 110},
        {"label": _("Expenses"), "fieldname": "total_expenses", "fieldtype": "Currency", "width": 110},
        {"label": _("Outstanding"), "fieldname": "outstanding_amount", "fieldtype": "Currency", "width": 120},
        {"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 110},
    ]

    company_cond, params = get_report_company_clause(filters)
    data = frappe.db.sql(
        f"""
        SELECT name, advance_date, driver, driver_name, trip, paid_amount, total_expenses, outstanding_amount, status
        FROM `tabDriver Advance`
        WHERE status NOT IN ('Settled', 'Closed', 'Cancelled')
          {company_cond}
        ORDER BY advance_date ASC
        """,
        params,
        as_dict=True,
    )
    return columns, data
