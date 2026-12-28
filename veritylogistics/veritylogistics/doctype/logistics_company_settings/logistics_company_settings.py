import frappe
from frappe import _
from frappe.model.document import Document


class LogisticsCompanySettings(Document):
    def validate(self):
        self.enable_passenger_transport = int(
            bool(
                self.enable_scheduled_passenger
                or self.enable_commuter_transport
                or self.enable_charter_transport
                or self.enable_passenger_transport
            )
        )
        if self.driver_advance_account:
            acc_type = frappe.db.get_value("Account", self.driver_advance_account, "account_type")
            if acc_type in ("Cash", "Bank"):
                frappe.throw(
                    _("Driver Advance Clearing Account ({0}) cannot be a Cash or Bank account. Select a Current Asset / Advance Clearing account.").format(
                        self.driver_advance_account
                    )
                )
