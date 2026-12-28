import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from veritylogistics.services.finance_service import (
    create_driver_advance_journal,
    settle_driver_advance_journal,
)
from veritylogistics.services.settings_service import get_logistics_settings, validate_feature_enabled


class DriverAdvance(Document):
    def validate(self):
        validate_feature_enabled("enable_driver_advances", self.company, "Driver Advances")
        if flt(self.requested_amount) <= 0:
            frappe.throw(_("Requested Amount must be greater than zero."))
        if not flt(self.approved_amount):
            self.approved_amount = flt(self.requested_amount)

    @frappe.whitelist()
    def approve_advance(self):
        self.db_set("status", "Approved")
        self.status = "Approved"
        return "Approved"

    @frappe.whitelist()
    def pay_advance(self):
        settings = get_logistics_settings(self.company)
        if settings.get("enable_expense_approvals", 1) and self.status != "Approved":
            frappe.throw(_("Driver Advance must be Approved before payment."))
        if self.status not in ("Approved", "Requested", "Draft"):
            frappe.throw(_("Advance cannot be paid from status {0}.").format(self.status))
        je = create_driver_advance_journal(self.name)
        self.reload()
        return je

    @frappe.whitelist()
    def settle_advance(self):
        if self.status not in ("Paid", "Settlement Submitted"):
            frappe.throw(_("Advance must be Paid before settlement."))
        # Auto-sum linked Transport Expenses if total_expenses not explicitly set
        if not flt(self.total_expenses):
            exp_sum = flt(
                frappe.db.sql(
                    "SELECT COALESCE(SUM(amount), 0) FROM `tabTransport Expense` WHERE driver_advance = %s AND status != 'Rejected'",
                    self.name,
                )[0][0]
            )
            self.db_set("total_expenses", exp_sum)
            self.total_expenses = exp_sum

        diff = flt(self.paid_amount) - flt(self.total_expenses)
        if diff > 0 and not flt(self.cash_returned):
            self.db_set("cash_returned", flt(diff, 2))
            self.cash_returned = flt(diff, 2)
        elif diff < 0 and not flt(self.reimbursed_amount):
            self.db_set("reimbursed_amount", flt(abs(diff), 2))
            self.reimbursed_amount = flt(abs(diff), 2)

        return settle_driver_advance_journal(self.name)
