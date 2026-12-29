import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    group_by = filters.get("group_by") or "Trip"

    conditions = ["docstatus < 2"]
    values = {}
    comp_clause, comp_vals = get_report_company_clause(filters)
    values.update(comp_vals)
    if filters.get("vehicle"):
        conditions.append("vehicle = %(vehicle)s")
        values["vehicle"] = filters["vehicle"]
    if filters.get("trip_type"):
        conditions.append("trip_type = %(trip_type)s")
        values["trip_type"] = filters["trip_type"]
    if filters.get("external_transporter"):
        conditions.append("external_transporter = %(external_transporter)s")
        values["external_transporter"] = filters["external_transporter"]
    if filters.get("from_date"):
        conditions.append("DATE(planned_departure) >= %(from_date)s")
        values["from_date"] = filters["from_date"]
    if filters.get("to_date"):
        conditions.append("DATE(planned_departure) <= %(to_date)s")
        values["to_date"] = filters["to_date"]

    where_clause = " AND ".join(conditions) + " " + comp_clause

    if group_by in ("Vehicle", "External Transporter", "Company", "Trip Type"):
        group_map = {
            "Vehicle": ("vehicle", "Link", "Vehicle"),
            "External Transporter": ("external_transporter", "Link", "Supplier"),
            "Company": ("company", "Link", "Company"),
            "Trip Type": ("trip_type", "Data", None),
        }
        g_field, g_type, g_opt = group_map[group_by]
        columns = [
            {"label": _(group_by), "fieldname": "group_key", "fieldtype": g_type, "options": g_opt, "width": 180},
            {"label": _("Trips"), "fieldname": "trip_count", "fieldtype": "Int", "width": 90},
            {"label": _("Revenue"), "fieldname": "total_revenue", "fieldtype": "Currency", "width": 130},
            {"label": _("Fuel Cost"), "fieldname": "total_fuel_cost", "fieldtype": "Currency", "width": 120},
            {"label": _("Direct Expenses"), "fieldname": "total_expense_cost", "fieldtype": "Currency", "width": 130},
            {"label": _("Subcontract Cost"), "fieldname": "subcontractor_agreed_cost", "fieldtype": "Currency", "width": 130},
            {"label": _("Total Direct Cost"), "fieldname": "total_direct_cost", "fieldtype": "Currency", "width": 130},
            {"label": _("Contribution"), "fieldname": "contribution_margin", "fieldtype": "Currency", "width": 130},
            {"label": _("Allocated Overhead"), "fieldname": "allocated_overhead", "fieldtype": "Currency", "width": 130},
            {"label": _("Operating Profit"), "fieldname": "operating_profit", "fieldtype": "Currency", "width": 130},
        ]
        data = frappe.db.sql(
            f"""
            SELECT COALESCE(NULLIF({g_field}, ''), 'Unassigned') AS group_key,
                   COUNT(*) AS trip_count,
                   SUM(total_revenue) AS total_revenue,
                   SUM(total_fuel_cost) AS total_fuel_cost,
                   SUM(total_expense_cost) AS total_expense_cost,
                   SUM(subcontractor_agreed_cost) AS subcontractor_agreed_cost,
                   SUM(total_direct_cost) AS total_direct_cost,
                   SUM(contribution_margin) AS contribution_margin,
                   SUM(allocated_overhead) AS allocated_overhead,
                   SUM(operating_profit) AS operating_profit
            FROM `tabLogistics Trip`
            WHERE {where_clause}
            GROUP BY group_key
            ORDER BY operating_profit DESC
            """,
            values,
            as_dict=True,
        )
        return columns, data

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
