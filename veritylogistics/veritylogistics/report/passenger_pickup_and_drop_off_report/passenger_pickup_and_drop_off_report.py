import frappe


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": "Event", "fieldname": "name", "fieldtype": "Link", "options": "Passenger Boarding Event", "width": 140},
        {"label": "Time", "fieldname": "event_datetime", "fieldtype": "Datetime", "width": 150},
        {"label": "Trip", "fieldname": "trip", "fieldtype": "Link", "options": "Logistics Trip", "width": 140},
        {"label": "Type", "fieldname": "event_type", "fieldtype": "Data", "width": 90},
        {"label": "Stop", "fieldname": "stop_location", "fieldtype": "Link", "options": "Logistics Location", "width": 140},
        {"label": "Destination", "fieldname": "intended_destination", "fieldtype": "Link", "options": "Logistics Location", "width": 140},
        {"label": "Count", "fieldname": "passenger_count", "fieldtype": "Int", "width": 80},
        {"label": "Onboard After", "fieldname": "onboard_after_event", "fieldtype": "Int", "width": 100},
        {"label": "Available After", "fieldname": "available_capacity_after_event", "fieldtype": "Int", "width": 110},
    ]
    cond = {}
    if filters.get("company"):
        cond["company"] = filters["company"]
    data = frappe.get_all(
        "Passenger Boarding Event",
        filters=cond,
        fields=[c["fieldname"] for c in columns],
        order_by="event_datetime desc",
        limit_page_length=500,
    )
    return columns, data
