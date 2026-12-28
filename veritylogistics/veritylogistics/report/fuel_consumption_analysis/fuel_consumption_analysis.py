import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Fuel Log"), "fieldname": "name", "fieldtype": "Link", "options": "Fuel Log", "width": 140},
        {"label": _("Date"), "fieldname": "fuel_date", "fieldtype": "Date", "width": 100},
        {"label": _("Vehicle"), "fieldname": "vehicle", "fieldtype": "Link", "options": "Vehicle", "width": 120},
        {"label": _("Trip"), "fieldname": "trip", "fieldtype": "Link", "options": "Logistics Trip", "width": 130},
        {"label": _("Source"), "fieldname": "fuel_source", "fieldtype": "Data", "width": 120},
        {"label": _("Litres"), "fieldname": "quantity_litres", "fieldtype": "Float", "width": 90},
        {"label": _("Total Cost"), "fieldname": "total_cost", "fieldtype": "Currency", "width": 110},
        {"label": _("Distance (km)"), "fieldname": "distance_covered", "fieldtype": "Float", "width": 110},
        {"label": _("km/L"), "fieldname": "km_per_litre", "fieldtype": "Float", "width": 80},
        {"label": _("Expected km/L"), "fieldname": "expected_km_per_litre", "fieldtype": "Float", "width": 110},
        {"label": _("Anomaly"), "fieldname": "anomaly_flag", "fieldtype": "Check", "width": 80},
    ]

    company_cond, params = get_report_company_clause(filters)
    data = frappe.db.sql(
        f"""
        SELECT name, fuel_date, vehicle, trip, fuel_source, quantity_litres,
               total_cost, distance_covered, km_per_litre, expected_km_per_litre, anomaly_flag
        FROM `tabFuel Log`
        WHERE docstatus < 2 {company_cond}
        ORDER BY fuel_date DESC, modified DESC
        """,
        params,
        as_dict=True,
    )
    return columns, data
