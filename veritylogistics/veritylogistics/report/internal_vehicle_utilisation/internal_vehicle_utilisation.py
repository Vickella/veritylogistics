import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Trip"), "fieldname": "name", "fieldtype": "Link", "options": "Logistics Trip", "width": 140},
        {"label": _("Vehicle"), "fieldname": "vehicle", "fieldtype": "Link", "options": "Vehicle", "width": 120},
        {"label": _("Project"), "fieldname": "project", "fieldtype": "Link", "options": "Project", "width": 140},
        {"label": _("Route"), "fieldname": "route", "fieldtype": "Link", "options": "Logistics Route", "width": 140},
        {"label": _("Distance (km)"), "fieldname": "actual_distance_km", "fieldtype": "Float", "width": 110},
        {"label": _("Fuel Cost"), "fieldname": "total_fuel_cost", "fieldtype": "Currency", "width": 110},
        {"label": _("Direct Expenses"), "fieldname": "total_expense_cost", "fieldtype": "Currency", "width": 120},
        {"label": _("Total Operating Cost"), "fieldname": "total_direct_cost", "fieldtype": "Currency", "width": 140},
    ]
    comp_clause, params = get_report_company_clause(filters)
    data = frappe.db.sql(
        f"""
        SELECT name, vehicle, project, route, actual_distance_km,
               total_fuel_cost, total_expense_cost, total_direct_cost
        FROM `tabLogistics Trip`
        WHERE trip_type = 'Internal Fleet' AND status != 'Cancelled' {comp_clause}
        ORDER BY modified DESC
        """,
        params,
        as_dict=True,
    )
    return columns, data
