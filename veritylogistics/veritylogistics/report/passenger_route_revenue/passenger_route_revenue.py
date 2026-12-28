import frappe
from frappe import _


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Route"), "fieldname": "route", "fieldtype": "Link", "options": "Logistics Route", "width": 180},
        {"label": _("Source"), "fieldname": "source", "fieldtype": "Data", "width": 130},
        {"label": _("Count / Shifts"), "fieldname": "record_count", "fieldtype": "Int", "width": 110},
        {"label": _("Gross Revenue"), "fieldname": "revenue", "fieldtype": "Currency", "width": 130},
    ]

    company_cond = "AND company = %(company)s" if filters.get("company") else ""
    ticket_rows = frappe.db.sql(
        f"""
        SELECT COALESCE(t.route, 'Unassigned') AS route,
               'Ticket Sales' AS source,
               COUNT(pb.name) AS record_count,
               COALESCE(SUM(pb.net_amount), 0) AS revenue
        FROM `tabPassenger Booking` pb
        LEFT JOIN `tabLogistics Trip` t ON t.name = pb.trip
        WHERE pb.status IN ('Confirmed', 'Boarded') {company_cond.replace('company', 'pb.company')}
        GROUP BY t.route
        """,
        filters,
        as_dict=True,
    )
    commuter_rows = frappe.db.sql(
        f"""
        SELECT route,
               'Commuter Shifts' AS source,
               COUNT(name) AS record_count,
               COALESCE(SUM(total_collections), 0) AS revenue
        FROM `tabCommuter Daily Shift`
        WHERE 1=1 {company_cond}
        GROUP BY route
        """,
        filters,
        as_dict=True,
    )
    return columns, ticket_rows + commuter_rows
