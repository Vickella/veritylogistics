import frappe


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": "Ticket", "fieldname": "name", "fieldtype": "Link", "options": "Passenger Booking", "width": 140},
        {"label": "Date", "fieldname": "travel_date", "fieldtype": "Date", "width": 100},
        {"label": "Trip", "fieldname": "trip", "fieldtype": "Link", "options": "Logistics Trip", "width": 140},
        {"label": "Conductor", "fieldname": "conductor", "fieldtype": "Link", "options": "Driver", "width": 130},
        {"label": "Boarding", "fieldname": "boarding_stop", "fieldtype": "Data", "width": 120},
        {"label": "Destination", "fieldname": "alighting_stop", "fieldtype": "Data", "width": 120},
        {"label": "Passengers", "fieldname": "passenger_count", "fieldtype": "Int", "width": 90},
        {"label": "Net Amount", "fieldname": "net_amount", "fieldtype": "Currency", "width": 110},
        {"label": "Payment Method", "fieldname": "payment_method", "fieldtype": "Data", "width": 110},
        {"label": "Payment Status", "fieldname": "payment_status", "fieldtype": "Data", "width": 100},
        {"label": "Status", "fieldname": "status", "fieldtype": "Data", "width": 95},
        {"label": "POS Invoice", "fieldname": "sales_invoice", "fieldtype": "Link", "options": "Sales Invoice", "width": 140},
    ]
    cond = {}
    if filters.get("company"):
        cond["company"] = filters["company"]
    data = frappe.get_all(
        "Passenger Booking",
        filters=cond,
        fields=[c["fieldname"] for c in columns],
        order_by="creation desc",
        limit_page_length=500,
    )
    return columns, data
