import frappe


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": "Boarding Stop", "fieldname": "boarding_stop", "fieldtype": "Data", "width": 160},
        {"label": "Destination Stop", "fieldname": "alighting_stop", "fieldtype": "Data", "width": 160},
        {"label": "Tickets", "fieldname": "tickets", "fieldtype": "Int", "width": 90},
        {"label": "Passengers", "fieldname": "passengers", "fieldtype": "Int", "width": 100},
        {"label": "Total Revenue", "fieldname": "revenue", "fieldtype": "Currency", "width": 130},
    ]
    where = "WHERE status IN ('Confirmed', 'Boarded')"
    vals = []
    if filters.get("company"):
        where += " AND company = %s"
        vals.append(filters["company"])
    data = frappe.db.sql(
        f"""
        SELECT COALESCE(boarding_stop, 'Origin') AS boarding_stop,
               COALESCE(alighting_stop, 'Destination') AS alighting_stop,
               COUNT(*) AS tickets,
               COALESCE(SUM(COALESCE(passenger_count, 1)), 0) AS passengers,
               COALESCE(SUM(net_amount), 0) AS revenue
        FROM `tabPassenger Booking`
        {where}
        GROUP BY boarding_stop, alighting_stop
        ORDER BY revenue DESC
        """,
        tuple(vals),
        as_dict=True,
    )
    return columns, data
