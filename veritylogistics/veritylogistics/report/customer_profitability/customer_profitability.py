import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link", "options": "Customer", "width": 180},
        {"label": _("Loads"), "fieldname": "load_count", "fieldtype": "Int", "width": 80},
        {"label": _("Weight (t)"), "fieldname": "total_weight", "fieldtype": "Float", "width": 110},
        {"label": _("Revenue"), "fieldname": "total_revenue", "fieldtype": "Currency", "width": 130},
        {"label": _("Allocated Trip Cost"), "fieldname": "allocated_cost", "fieldtype": "Currency", "width": 140},
        {"label": _("Contribution Margin"), "fieldname": "contribution", "fieldtype": "Currency", "width": 140},
    ]

    company_cond, params = get_report_company_clause(filters)
    data = frappe.db.sql(
        f"""
        SELECT
            customer,
            COUNT(name) AS load_count,
            COALESCE(SUM(net_weight), 0) AS total_weight,
            COALESCE(SUM(total_amount), 0) AS total_revenue,
            COALESCE(SUM(allocated_trip_cost), 0) AS allocated_cost,
            COALESCE(SUM(total_amount), 0) - COALESCE(SUM(allocated_trip_cost), 0) AS contribution
        FROM `tabTransport Load`
        WHERE is_internal_operation = 0 AND status != 'Cancelled' AND customer IS NOT NULL {company_cond}
        GROUP BY customer
        ORDER BY total_revenue DESC
        """,
        params,
        as_dict=True,
    )
    return columns, data
