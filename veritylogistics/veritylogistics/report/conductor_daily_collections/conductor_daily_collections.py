import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Settlement"), "fieldname": "name", "fieldtype": "Link", "options": "Conductor Daily Settlement", "width": 150},
        {"label": _("Date"), "fieldname": "settlement_date", "fieldtype": "Date", "width": 100},
        {"label": _("Conductor"), "fieldname": "conductor_name", "fieldtype": "Data", "width": 150},
        {"label": _("Vehicles"), "fieldname": "vehicles_operated", "fieldtype": "Data", "width": 130},
        {"label": _("Trips"), "fieldname": "trips_completed", "fieldtype": "Int", "width": 70},
        {"label": _("Tickets"), "fieldname": "tickets_sold", "fieldtype": "Int", "width": 80},
        {"label": _("Net Revenue"), "fieldname": "net_ticket_revenue", "fieldtype": "Currency", "width": 120},
        {"label": _("Cash Sales"), "fieldname": "expected_cash_collections", "fieldtype": "Currency", "width": 110},
        {"label": _("Electronic"), "fieldname": "expected_electronic_collections", "fieldtype": "Currency", "width": 110},
        {"label": _("Cash Expenses"), "fieldname": "approved_cash_expenses", "fieldtype": "Currency", "width": 110},
        {"label": _("Expected Remit"), "fieldname": "expected_cash_remittance", "fieldtype": "Currency", "width": 120},
        {"label": _("Actual Remit"), "fieldname": "actual_cash_remitted", "fieldtype": "Currency", "width": 120},
        {"label": _("Shortage"), "fieldname": "cash_shortage", "fieldtype": "Currency", "width": 100},
        {"label": _("Overage"), "fieldname": "cash_overage", "fieldtype": "Currency", "width": 100},
        {"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 100},
    ]

    comp_clause, params = get_report_company_clause(filters)
    data = frappe.db.sql(
        f"""
        SELECT name, settlement_date, conductor_name, vehicles_operated,
               trips_completed, tickets_sold, net_ticket_revenue,
               expected_cash_collections, expected_electronic_collections,
               approved_cash_expenses, expected_cash_remittance,
               actual_cash_remitted, cash_shortage, cash_overage, status
        FROM `tabConductor Daily Settlement`
        WHERE status != 'Cancelled' {comp_clause}
        ORDER BY settlement_date DESC, modified DESC
        """,
        params,
        as_dict=True,
    )
    return columns, data
