import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from veritylogistics.services.settings_service import validate_feature_enabled


class ProofofDelivery(Document):
    def validate(self):
        validate_feature_enabled("enable_proof_of_delivery", self.company, "Proof of Delivery")
        if flt(self.delivered_quantity) < 0 or flt(self.shortage_quantity) < 0:
            frappe.throw(_("Delivered and Shortage quantities cannot be negative."))
        if flt(self.expected_quantity) > 0 and not flt(self.shortage_quantity):
            diff = flt(self.expected_quantity) - flt(self.delivered_quantity)
            if diff > 0:
                self.shortage_quantity = flt(diff, 3)

    def on_update(self):
        if self.status == "Confirmed" and self.transport_load and frappe.db.exists("Transport Load", self.transport_load):
            new_status = "Partially Delivered" if self.is_partial_delivery else "Delivery Confirmed"
            frappe.db.set_value("Transport Load", self.transport_load, {
                "status": new_status,
                "proof_of_delivery": self.name,
                "actual_delivery_date": self.delivery_datetime,
                "delivered_weight": self.delivered_quantity,
                "shortage_qty": self.shortage_quantity,
                "damaged_qty": self.damaged_quantity,
            })
