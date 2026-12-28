import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate


class TransportContract(Document):
    def validate(self):
        if self.end_date and self.start_date and getdate(self.end_date) < getdate(self.start_date):
            frappe.throw(_("End Date cannot be before Start Date."))
        if self.party_type == "Customer" and self.party:
            self.party_name = frappe.db.get_value("Customer", self.party, "customer_name")
        elif self.party_type == "Supplier" and self.party:
            self.party_name = frappe.db.get_value("Supplier", self.party, "supplier_name")
