import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Route"), "fieldname": "route", "fieldtype": "Link", "options": "Logistics Route", "width": 180},
        {"label": _("Source"), "fieldname": "source", "fieldtype": "Data", "width": 130},
        {"label": _("Count / Shifts"), "fieldname": "record_count", "fieldtype": "Int", "width": 110},
        {"label": _("Gross Revenue"), "fieldname": "revenue", "fieldtype": "Currency", "width": 130},
    ]

    company_cond_pb, params = get_report_company_clause(filters, table_alias="pb")
    company_cond, _p = get_report_company_clause(filters)
    ticket_rows = frappe.db.sql(
        f"""
        SELECT COALESCE(t.route, 'Unassigned') AS route,
               'Ticket Sales' AS source,
               COUNT(pb.name) AS record_count,
               COALESCE(SUM(pb.net_amount), 0) AS revenue
        FROM `tabPassenger Booking` pb
        LEFT JOIN `tabLogistics Trip` t ON t.name = pb.trip
        WHERE pb.status IN ('Confirmed', 'Boarded') {company_cond_pb}
        GROUP BY t.route
        """,
        params,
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
        params,
        as_dict=True,
    )
    return columns, ticket_rows + commuter_rows
