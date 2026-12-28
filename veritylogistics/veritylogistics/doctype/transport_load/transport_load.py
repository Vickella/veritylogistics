import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from veritylogistics.services.finance_service import create_sales_invoice_from_load
from veritylogistics.services.settings_service import get_logistics_settings


class TransportLoad(Document):
    def validate(self):
        if flt(self.gross_weight) > 0 and flt(self.tare_weight) > 0 and not flt(self.net_weight):
            if flt(self.gross_weight) < flt(self.tare_weight):
                frappe.throw(_("Gross Weight cannot be less than Tare Weight."))
            self.net_weight = flt(self.gross_weight - self.tare_weight, 3)

        if flt(self.loaded_weight) > 0 and flt(self.delivered_weight) > 0:
            self.weight_variance = flt(self.loaded_weight - self.delivered_weight, 3)
            self.shortage_qty = max(0.0, self.weight_variance)

        if self.pricing_basis == "Delivered Weight" and flt(self.delivered_weight) > 0 and flt(self.agreed_rate) > 0:
            self.total_amount = flt(flt(self.delivered_weight) * flt(self.agreed_rate) + flt(self.additional_charges), 2)

    @frappe.whitelist()
    def generate_sales_invoice(self, submit=False):
        if self.is_internal_operation:
            frappe.throw(_("Internal Transport Operations do not generate customer Sales Invoices."))
        settings = get_logistics_settings(self.company)
        if settings.get("require_pod_for_invoicing") and self.status not in ("Delivered", "Delivery Confirmed"):
            frappe.throw(_("Proof of Delivery / Delivered status is required before invoicing this load."))
        return create_sales_invoice_from_load(self.name, submit=bool(submit))
