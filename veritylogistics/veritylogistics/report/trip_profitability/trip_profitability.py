import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Trip"), "fieldname": "name", "fieldtype": "Link", "options": "Logistics Trip", "width": 150},
        {"label": _("Company"), "fieldname": "company", "fieldtype": "Link", "options": "Company", "width": 140},
        {"label": _("Type"), "fieldname": "trip_type", "fieldtype": "Data", "width": 120},
        {"label": _("Vehicle"), "fieldname": "vehicle", "fieldtype": "Link", "options": "Vehicle", "width": 120},
        {"label": _("Route"), "fieldname": "route", "fieldtype": "Link", "options": "Logistics Route", "width": 140},
        {"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 100},
        {"label": _("Revenue"), "fieldname": "total_revenue", "fieldtype": "Currency", "width": 120},
        {"label": _("Fuel Cost"), "fieldname": "total_fuel_cost", "fieldtype": "Currency", "width": 110},
        {"label": _("Direct Expenses"), "fieldname": "total_expense_cost", "fieldtype": "Currency", "width": 120},
        {"label": _("Subcontract Cost"), "fieldname": "subcontractor_agreed_cost", "fieldtype": "Currency", "width": 130},
        {"label": _("Total Direct Cost"), "fieldname": "total_direct_cost", "fieldtype": "Currency", "width": 130},
        {"label": _("Contribution"), "fieldname": "contribution_margin", "fieldtype": "Currency", "width": 120},
        {"label": _("Allocated Overhead"), "fieldname": "allocated_overhead", "fieldtype": "Currency", "width": 130},
        {"label": _("Operating Profit"), "fieldname": "operating_profit", "fieldtype": "Currency", "width": 130},
    ]

    conditions = ["docstatus < 2"]
    values = {}
    comp_clause, comp_vals = get_report_company_clause(filters)
    values.update(comp_vals)
    if filters.get("vehicle"):
        conditions.append("vehicle = %(vehicle)s")
        values["vehicle"] = filters["vehicle"]
    if filters.get("from_date"):
        conditions.append("DATE(planned_departure) >= %(from_date)s")
        values["from_date"] = filters["from_date"]
    if filters.get("to_date"):
        conditions.append("DATE(planned_departure) <= %(to_date)s")
        values["to_date"] = filters["to_date"]

    where_clause = " AND ".join(conditions) + " " + comp_clause
    data = frappe.db.sql(
        f"""
        SELECT name, company, trip_type, vehicle, route, status,
               total_revenue, total_fuel_cost, total_expense_cost,
               subcontractor_agreed_cost, total_direct_cost,
               contribution_margin, allocated_overhead, operating_profit
        FROM `tabLogistics Trip`
        WHERE {where_clause}
        ORDER BY modified DESC
        """,
        values,
        as_dict=True,
    )
    return columns, data
