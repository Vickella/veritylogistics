import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Document Type"), "fieldname": "voucher_type", "fieldtype": "Data", "width": 140},
        {"label": _("Voucher No"), "fieldname": "voucher_no", "fieldtype": "Dynamic Link", "options": "voucher_type", "width": 160},
        {"label": _("Company"), "fieldname": "company", "fieldtype": "Link", "options": "Company", "width": 140},
        {"label": _("Posting Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
        {"label": _("Logistics Trip"), "fieldname": "logistics_trip", "fieldtype": "Link", "options": "Logistics Trip", "width": 140},
        {"label": _("Vehicle"), "fieldname": "logistics_vehicle", "fieldtype": "Link", "options": "Vehicle", "width": 120},
        {"label": _("Grand Total"), "fieldname": "grand_total", "fieldtype": "Currency", "width": 120},
        {"label": _("GL Debit"), "fieldname": "gl_debit", "fieldtype": "Currency", "width": 120},
        {"label": _("GL Credit"), "fieldname": "gl_credit", "fieldtype": "Currency", "width": 120},
    ]

    comp_clause, params = get_report_company_clause(filters, table_alias="si")
    si_rows = frappe.db.sql(
        f"""
        SELECT 'Sales Invoice' AS voucher_type, si.name AS voucher_no, si.company,
               si.posting_date, si.logistics_trip, si.logistics_vehicle, si.grand_total,
               COALESCE((SELECT SUM(gl.debit) FROM `tabGL Entry` gl WHERE gl.voucher_no = si.name AND gl.is_cancelled = 0), 0) AS gl_debit,
               COALESCE((SELECT SUM(gl.credit) FROM `tabGL Entry` gl WHERE gl.voucher_no = si.name AND gl.is_cancelled = 0), 0) AS gl_credit
        FROM `tabSales Invoice` si
        WHERE si.docstatus = 1
          AND (si.logistics_trip IS NOT NULL OR si.logistics_load IS NOT NULL OR si.logistics_vehicle IS NOT NULL)
          {comp_clause}
        ORDER BY si.posting_date DESC
        """,
        params,
        as_dict=True,
    )
    return columns, si_rows
