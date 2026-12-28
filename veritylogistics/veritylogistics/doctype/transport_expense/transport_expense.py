import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class TransportExpense(Document):
    def validate(self):
        if flt(self.amount) <= 0:
            frappe.throw(_("Expense amount must be greater than zero."))
        if self.receipt_no and self.trip:
            dup = frappe.db.exists(
                "Transport Expense",
                {
                    "trip": self.trip,
                    "receipt_no": self.receipt_no,
                    "expense_category": self.expense_category,
                    "name": ["!=", self.name or ""],
                },
            )
            if dup:
                frappe.throw(_("Duplicate expense receipt {0} already recorded on {1}.").format(self.receipt_no, dup))
