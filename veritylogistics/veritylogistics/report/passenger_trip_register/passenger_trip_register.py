import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Trip"), "fieldname": "name", "fieldtype": "Link", "options": "Logistics Trip", "width": 150},
        {"label": _("Type"), "fieldname": "trip_type", "fieldtype": "Data", "width": 130},
        {"label": _("Vehicle"), "fieldname": "vehicle", "fieldtype": "Link", "options": "Vehicle", "width": 110},
        {"label": _("Route"), "fieldname": "route", "fieldtype": "Link", "options": "Logistics Route", "width": 140},
        {"label": _("Conductor"), "fieldname": "conductor", "fieldtype": "Link", "options": "Driver", "width": 120},
        {"label": _("Trip Status"), "fieldname": "passenger_trip_status", "fieldtype": "Data", "width": 120},
        {"label": _("Ticketing Status"), "fieldname": "ticketing_status", "fieldtype": "Data", "width": 150},
        {"label": _("Capacity"), "fieldname": "seating_capacity", "fieldtype": "Int", "width": 80},
        {"label": _("Sold"), "fieldname": "tickets_sold", "fieldtype": "Int", "width": 70},
        {"label": _("Available"), "fieldname": "available_capacity", "fieldtype": "Int", "width": 80},
        {"label": _("Occupancy %"), "fieldname": "occupancy_pct", "fieldtype": "Percent", "width": 100},
        {"label": _("Actual Sales"), "fieldname": "actual_ticket_sales", "fieldtype": "Currency", "width": 120},
    ]

    comp_clause, params = get_report_company_clause(filters)
    data = frappe.db.sql(
        f"""
        SELECT name, trip_type, vehicle, route, conductor,
               passenger_trip_status, ticketing_status,
               seating_capacity, tickets_sold, available_capacity,
               CASE WHEN seating_capacity > 0 THEN ROUND((tickets_sold / seating_capacity) * 100, 1) ELSE 0 END AS occupancy_pct,
               actual_ticket_sales
        FROM `tabLogistics Trip`
        WHERE trip_type IN ('Passenger Scheduled', 'Passenger Charter', 'Commuter')
          AND status != 'Cancelled' {comp_clause}
        ORDER BY modified DESC
        """,
        params,
        as_dict=True,
    )
    return columns, data
