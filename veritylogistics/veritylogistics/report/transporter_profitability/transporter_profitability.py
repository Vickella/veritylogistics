import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("External Transporter"), "fieldname": "external_transporter", "fieldtype": "Link", "options": "Supplier", "width": 180},
        {"label": _("Trips"), "fieldname": "trip_count", "fieldtype": "Int", "width": 80},
        {"label": _("Customer Revenue"), "fieldname": "total_revenue", "fieldtype": "Currency", "width": 130},
        {"label": _("Transporter Cost"), "fieldname": "subcontractor_cost", "fieldtype": "Currency", "width": 130},
        {"label": _("Other Direct Costs"), "fieldname": "other_costs", "fieldtype": "Currency", "width": 130},
        {"label": _("Net Margin"), "fieldname": "margin", "fieldtype": "Currency", "width": 130},
    ]
    comp_clause, params = get_report_company_clause(filters)
    data = frappe.db.sql(
        f"""
        SELECT external_transporter,
               COUNT(name) AS trip_count,
               COALESCE(SUM(total_revenue), 0) AS total_revenue,
               COALESCE(SUM(subcontractor_agreed_cost), 0) AS subcontractor_cost,
               COALESCE(SUM(total_fuel_cost + total_expense_cost), 0) AS other_costs,
               COALESCE(SUM(contribution_margin), 0) AS margin
        FROM `tabLogistics Trip`
        WHERE is_subcontracted = 1 AND status != 'Cancelled' AND external_transporter IS NOT NULL {comp_clause}
        GROUP BY external_transporter
        ORDER BY total_revenue DESC
        """,
        params,
        as_dict=True,
    )
    return columns, data
