from frappe.model.document import Document
from frappe.utils import add_days, getdate, nowdate


class ComplianceDocument(Document):
    def validate(self):
        if self.status != "Cancelled" and self.expiry_date:
            exp = getdate(self.expiry_date)
            today = getdate(nowdate())
            if exp < today:
                self.status = "Expired"
            elif exp <= add_days(today, 30):
                self.status = "Expiring Soon"
            else:
                self.status = "Active"
