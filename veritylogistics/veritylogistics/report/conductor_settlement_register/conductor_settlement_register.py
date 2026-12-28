import frappe


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": "Settlement", "fieldname": "name", "fieldtype": "Link", "options": "Conductor Daily Settlement", "width": 150},
        {"label": "Date", "fieldname": "settlement_date", "fieldtype": "Date", "width": 100},
        {"label": "Conductor", "fieldname": "conductor", "fieldtype": "Link", "options": "Driver", "width": 140},
        {"label": "Trips", "fieldname": "trips_completed", "fieldtype": "Int", "width": 70},
        {"label": "Tickets", "fieldname": "tickets_sold", "fieldtype": "Int", "width": 80},
        {"label": "Net Revenue", "fieldname": "net_ticket_revenue", "fieldtype": "Currency", "width": 120},
        {"label": "Expected Cash", "fieldname": "expected_cash_remittance", "fieldtype": "Currency", "width": 120},
        {"label": "Actual Cash", "fieldname": "actual_cash_remitted", "fieldtype": "Currency", "width": 120},
        {"label": "Shortage", "fieldname": "cash_shortage", "fieldtype": "Currency", "width": 100},
        {"label": "Overage", "fieldname": "cash_overage", "fieldtype": "Currency", "width": 100},
        {"label": "Status", "fieldname": "status", "fieldtype": "Data", "width": 110},
    ]
    cond = {}
    if filters.get("company"):
        cond["company"] = filters["company"]
    data = frappe.get_all("Conductor Daily Settlement", filters=cond, fields=[c["fieldname"] for c in columns], order_by="settlement_date desc")
    return columns, data
