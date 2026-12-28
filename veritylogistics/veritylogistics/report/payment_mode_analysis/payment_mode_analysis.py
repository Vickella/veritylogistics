import frappe


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": "Payment Method", "fieldname": "payment_method", "fieldtype": "Data", "width": 160},
        {"label": "Tickets", "fieldname": "tickets", "fieldtype": "Int", "width": 90},
        {"label": "Passengers", "fieldname": "passengers", "fieldtype": "Int", "width": 100},
        {"label": "Gross Amount", "fieldname": "gross_amount", "fieldtype": "Currency", "width": 130},
        {"label": "Refunds", "fieldname": "refunds", "fieldtype": "Currency", "width": 110},
        {"label": "Net Collections", "fieldname": "net_collections", "fieldtype": "Currency", "width": 130},
    ]
    where = "WHERE status != 'Cancelled'"
    vals = []
    if filters.get("company"):
        where += " AND company = %s"
        vals.append(filters["company"])
    data = frappe.db.sql(
        f"""
        SELECT COALESCE(payment_method, 'Cash') AS payment_method,
               COUNT(*) AS tickets,
               COALESCE(SUM(COALESCE(passenger_count, 1)), 0) AS passengers,
               COALESCE(SUM(net_amount), 0) AS gross_amount,
               COALESCE(SUM(refund_amount), 0) AS refunds,
               COALESCE(SUM(net_amount - COALESCE(refund_amount, 0)), 0) AS net_collections
        FROM `tabPassenger Booking`
        {where}
        GROUP BY payment_method
        ORDER BY net_collections DESC
        """,
        tuple(vals),
        as_dict=True,
    )
    return columns, data
