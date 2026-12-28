import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Vehicle"), "fieldname": "vehicle", "fieldtype": "Link", "options": "Vehicle", "width": 130},
        {"label": _("Type"), "fieldname": "vehicle_type", "fieldtype": "Data", "width": 120},
        {"label": _("Ownership"), "fieldname": "ownership_type", "fieldtype": "Data", "width": 130},
        {"label": _("Trips"), "fieldname": "trip_count", "fieldtype": "Int", "width": 80},
        {"label": _("Distance (km)"), "fieldname": "total_distance", "fieldtype": "Float", "width": 110},
        {"label": _("Revenue"), "fieldname": "total_revenue", "fieldtype": "Currency", "width": 120},
        {"label": _("Fuel Cost"), "fieldname": "fuel_cost", "fieldtype": "Currency", "width": 110},
        {"label": _("Operating Expenses"), "fieldname": "expense_cost", "fieldtype": "Currency", "width": 130},
        {"label": _("Maintenance Cost"), "fieldname": "maintenance_cost", "fieldtype": "Currency", "width": 130},
        {"label": _("Net Contribution"), "fieldname": "net_contribution", "fieldtype": "Currency", "width": 130},
    ]

    company_cond, params = get_report_company_clause(filters, table_alias="v")
    data = frappe.db.sql(
        f"""
        SELECT
            v.name AS vehicle,
            v.vehicle_type,
            v.ownership_type,
            COUNT(DISTINCT t.name) AS trip_count,
            COALESCE(SUM(t.actual_distance_km), 0) AS total_distance,
            COALESCE(SUM(t.total_revenue), 0) AS total_revenue,
            COALESCE((SELECT SUM(fl.total_cost) FROM `tabFuel Log` fl WHERE fl.vehicle = v.name AND fl.docstatus < 2), 0) AS fuel_cost,
            COALESCE((SELECT SUM(te.amount) FROM `tabTransport Expense` te WHERE te.vehicle = v.name AND te.status != 'Rejected' AND te.docstatus < 2), 0) AS expense_cost,
            COALESCE((SELECT SUM(mj.total_cost) FROM `tabFleet Maintenance Job` mj WHERE mj.vehicle = v.name AND mj.status != 'Cancelled'), 0) AS maintenance_cost
        FROM `tabVehicle` v
        LEFT JOIN `tabLogistics Trip` t ON t.vehicle = v.name AND t.status != 'Cancelled'
        WHERE 1=1 {company_cond}
        GROUP BY v.name
        ORDER BY total_revenue DESC
        """,
        params,
        as_dict=True,
    )
    for row in data:
        row["net_contribution"] = (row["total_revenue"] or 0) - (row["fuel_cost"] or 0) - (row["expense_cost"] or 0) - (row["maintenance_cost"] or 0)
    return columns, data
