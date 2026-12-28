import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Document Type"), "fieldname": "voucher_type", "fieldtype": "Data", "width": 140},
        {"label": _("Voucher No"), "fieldname": "voucher_no", "fieldtype": "Dynamic Link", "options": "voucher_type", "width": 170},
        {"label": _("Company"), "fieldname": "company", "fieldtype": "Link", "options": "Company", "width": 140},
        {"label": _("Posting Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
        {"label": _("Logistics Trip"), "fieldname": "logistics_trip", "fieldtype": "Link", "options": "Logistics Trip", "width": 140},
        {"label": _("Vehicle"), "fieldname": "logistics_vehicle", "fieldtype": "Link", "options": "Vehicle", "width": 120},
        {"label": _("Document Total"), "fieldname": "grand_total", "fieldtype": "Currency", "width": 120},
        {"label": _("Outstanding"), "fieldname": "outstanding_amount", "fieldtype": "Currency", "width": 110},
        {"label": _("GL Debit"), "fieldname": "gl_debit", "fieldtype": "Currency", "width": 110},
        {"label": _("GL Credit"), "fieldname": "gl_credit", "fieldtype": "Currency", "width": 110},
        {"label": _("GL Balanced"), "fieldname": "gl_balanced", "fieldtype": "Data", "width": 100},
    ]

    si_clause, params = get_report_company_clause(filters, table_alias="si")
    pi_clause, _p1 = get_report_company_clause(filters, table_alias="pi")
    je_clause, _p2 = get_report_company_clause(filters, table_alias="je")
    se_clause, _p3 = get_report_company_clause(filters, table_alias="se")

    si_rows = frappe.db.sql(
        f"""
        SELECT 'Sales Invoice' AS voucher_type, si.name AS voucher_no, si.company,
               si.posting_date, si.logistics_trip, si.logistics_vehicle,
               si.grand_total, si.outstanding_amount,
               COALESCE((SELECT SUM(gl.debit) FROM `tabGL Entry` gl WHERE gl.voucher_no = si.name AND gl.is_cancelled = 0), 0) AS gl_debit,
               COALESCE((SELECT SUM(gl.credit) FROM `tabGL Entry` gl WHERE gl.voucher_no = si.name AND gl.is_cancelled = 0), 0) AS gl_credit
        FROM `tabSales Invoice` si
        WHERE si.docstatus = 1
          AND (si.logistics_trip IS NOT NULL OR si.logistics_load IS NOT NULL OR si.logistics_vehicle IS NOT NULL)
          {si_clause}
        """,
        params,
        as_dict=True,
    )

    pi_rows = frappe.db.sql(
        f"""
        SELECT 'Purchase Invoice' AS voucher_type, pi.name AS voucher_no, pi.company,
               pi.posting_date, pi.logistics_trip, pi.logistics_vehicle,
               pi.grand_total, pi.outstanding_amount,
               COALESCE((SELECT SUM(gl.debit) FROM `tabGL Entry` gl WHERE gl.voucher_no = pi.name AND gl.is_cancelled = 0), 0) AS gl_debit,
               COALESCE((SELECT SUM(gl.credit) FROM `tabGL Entry` gl WHERE gl.voucher_no = pi.name AND gl.is_cancelled = 0), 0) AS gl_credit
        FROM `tabPurchase Invoice` pi
        WHERE pi.docstatus = 1
          AND (pi.logistics_trip IS NOT NULL OR pi.logistics_vehicle IS NOT NULL)
          {pi_clause}
        """,
        params,
        as_dict=True,
    )

    je_rows = frappe.db.sql(
        f"""
        SELECT 'Journal Entry' AS voucher_type, je.name AS voucher_no, je.company,
               je.posting_date, je.logistics_trip, je.logistics_vehicle,
               je.total_debit AS grand_total, 0 AS outstanding_amount,
               COALESCE((SELECT SUM(gl.debit) FROM `tabGL Entry` gl WHERE gl.voucher_no = je.name AND gl.is_cancelled = 0), 0) AS gl_debit,
               COALESCE((SELECT SUM(gl.credit) FROM `tabGL Entry` gl WHERE gl.voucher_no = je.name AND gl.is_cancelled = 0), 0) AS gl_credit
        FROM `tabJournal Entry` je
        WHERE je.docstatus = 1
          AND (je.logistics_trip IS NOT NULL OR je.user_remark LIKE 'Driver Advance%%' OR je.user_remark LIKE 'Conductor Daily Settlement%%')
          {je_clause}
        """,
        params,
        as_dict=True,
    )

    se_rows = frappe.db.sql(
        f"""
        SELECT 'Stock Entry' AS voucher_type, se.name AS voucher_no, se.company,
               se.posting_date, se.logistics_trip, se.logistics_vehicle,
               se.total_outgoing_value AS grand_total, 0 AS outstanding_amount,
               COALESCE((SELECT SUM(gl.debit) FROM `tabGL Entry` gl WHERE gl.voucher_no = se.name AND gl.is_cancelled = 0), 0) AS gl_debit,
               COALESCE((SELECT SUM(gl.credit) FROM `tabGL Entry` gl WHERE gl.voucher_no = se.name AND gl.is_cancelled = 0), 0) AS gl_credit
        FROM `tabStock Entry` se
        WHERE se.docstatus = 1
          AND (se.logistics_trip IS NOT NULL OR se.logistics_vehicle IS NOT NULL)
          {se_clause}
        """,
        params,
        as_dict=True,
    )

    all_rows = si_rows + pi_rows + je_rows + se_rows
    for row in all_rows:
        row["gl_balanced"] = "Yes" if abs((row["gl_debit"] or 0) - (row["gl_credit"] or 0)) < 0.01 else "NO"
    all_rows.sort(key=lambda r: str(r.get("posting_date") or ""), reverse=True)
    return columns, all_rows
