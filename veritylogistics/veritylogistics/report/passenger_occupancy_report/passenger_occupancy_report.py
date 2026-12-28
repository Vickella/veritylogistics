import frappe


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": "Trip", "fieldname": "name", "fieldtype": "Link", "options": "Logistics Trip", "width": 140},
        {"label": "Vehicle", "fieldname": "vehicle", "fieldtype": "Link", "options": "Vehicle", "width": 120},
        {"label": "Route", "fieldname": "route", "fieldtype": "Link", "options": "Logistics Route", "width": 150},
        {"label": "Capacity", "fieldname": "seating_capacity", "fieldtype": "Int", "width": 85},
        {"label": "Tickets Sold", "fieldname": "tickets_sold", "fieldtype": "Int", "width": 95},
        {"label": "Transported", "fieldname": "total_passengers_transported", "fieldtype": "Int", "width": 100},
        {"label": "Onboard Now", "fieldname": "current_onboard_passengers", "fieldtype": "Int", "width": 100},
        {"label": "Alighted", "fieldname": "passengers_alighted", "fieldtype": "Int", "width": 90},
        {"label": "Available", "fieldname": "available_capacity", "fieldtype": "Int", "width": 90},
        {"label": "Ticketing Status", "fieldname": "ticketing_status", "fieldtype": "Data", "width": 150},
    ]
    cond = {"trip_type": ["in", ["Passenger Scheduled", "Passenger Charter", "Commuter"]]}
    if filters.get("company"):
        cond["company"] = filters["company"]
    data = frappe.get_all("Logistics Trip", filters=cond, fields=[c["fieldname"] for c in columns], order_by="modified desc")
    return columns, data
