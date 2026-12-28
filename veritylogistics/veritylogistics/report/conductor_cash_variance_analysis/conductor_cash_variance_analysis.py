import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Settlement"), "fieldname": "name", "fieldtype": "Link", "options": "Conductor Daily Settlement", "width": 150},
        {"label": _("Date"), "fieldname": "settlement_date", "fieldtype": "Date", "width": 100},
        {"label": _("Conductor"), "fieldname": "conductor_name", "fieldtype": "Data", "width": 150},
        {"label": _("Expected Remit"), "fieldname": "expected_cash_remittance", "fieldtype": "Currency", "width": 120},
        {"label": _("Actual Remit"), "fieldname": "actual_cash_remitted", "fieldtype": "Currency", "width": 120},
        {"label": _("Shortage"), "fieldname": "cash_shortage", "fieldtype": "Currency", "width": 110},
        {"label": _("Overage"), "fieldname": "cash_overage", "fieldtype": "Currency", "width": 110},
        {"label": _("Discrepancy Status"), "fieldname": "discrepancy_status", "fieldtype": "Data", "width": 140},
        {"label": _("Notes"), "fieldname": "discrepancy_notes", "fieldtype": "Data", "width": 200},
    ]

    comp_clause, params = get_report_company_clause(filters)
    data = frappe.db.sql(
        f"""
        SELECT name, settlement_date, conductor_name, expected_cash_remittance,
               actual_cash_remitted, cash_shortage, cash_overage,
               discrepancy_status, discrepancy_notes
        FROM `tabConductor Daily Settlement`
        WHERE (cash_shortage > 0 OR cash_overage > 0) AND status != 'Cancelled' {comp_clause}
        ORDER BY settlement_date DESC
        """,
        params,
        as_dict=True,
    )
    return columns, data
