import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from veritylogistics.services.rate_engine import calculate_transport_rate, convert_uom_value
from veritylogistics.services.settings_service import validate_feature_enabled


class FreightBooking(Document):
    def validate(self):
        if self.is_internal_operation:
            validate_feature_enabled("enable_internal_transport", self.company, "Internal Transport")
        else:
            validate_feature_enabled("enable_freight_transport", self.company, "Freight Transportation")
            if not self.customer:
                frappe.throw(_("Customer is required for commercial Freight Bookings."))

        if self.is_subcontracted:
            validate_feature_enabled("enable_subcontracted_transport", self.company, "Subcontracted Transport")

        if self.route and not (self.loading_location and self.delivery_location):
            r = frappe.db.get_value("Logistics Route", self.route, ["origin", "destination"], as_dict=True)
            if r:
                self.loading_location = self.loading_location or r.origin
                self.delivery_location = self.delivery_location or r.destination

        total_weight_tonnes = 0.0
        total_volume = 0.0
        total_packages = 0
        total_qty = 0.0

        for item in self.items:
            if flt(item.net_weight) < 0 or flt(item.gross_weight) < 0 or flt(item.quantity) < 0:
                frappe.throw(_("Cargo weights and quantities cannot be negative."))
            w = flt(item.net_weight or item.gross_weight)
            if w > 0:
                total_weight_tonnes += convert_uom_value(w, item.weight_uom or "Tonne", "Tonne")
            total_volume += flt(item.volume)
            total_packages += int(item.packages or 0)
            total_qty += flt(item.quantity)

        self.total_net_weight = flt(total_weight_tonnes, 3)
        self.total_volume = flt(total_volume, 3)
        self.total_packages = total_packages

        if not self.is_internal_operation and (flt(self.agreed_rate) > 0 or self.rate_policy):
            distance_km = flt(frappe.db.get_value("Logistics Route", self.route, "planned_distance_km")) if self.route else 0.0
            calc = calculate_transport_rate(
                pricing_basis=self.pricing_basis,
                rate=self.agreed_rate,
                weight=self.total_net_weight,
                weight_uom="Tonne",
                quantity=total_qty,
                volume=self.total_volume,
                packages=self.total_packages,
                containers=self.total_packages,
                distance_km=distance_km,
                additional_charges=self.additional_charges,
                currency=self.currency or "USD",
                rate_policy=self.rate_policy,
            )
            self.base_freight_charge = calc["base_freight_charge"]
            self.estimated_revenue = calc["total_before_tax"]
            self.rate_breakdown = calc["breakdown"]

    @frappe.whitelist()
    def confirm_and_create_load(self, split_weight=None):
        """Confirm booking and create a Transport Load (supports partial/split loads when split_weight is given)."""
        if self.status == "Cancelled":
            frappe.throw(_("Cannot create load for a cancelled booking."))
        if not split_weight:
            existing = frappe.db.get_value("Transport Load", {"freight_booking": self.name, "status": ["!=", "Cancelled"]}, "name")
            if existing:
                return existing

        cargo_desc = ", ".join(i.cargo_description for i in self.items if i.cargo_description)[:140]
        first_cat = self.items[0].cargo_category if self.items else "General Cargo"

        load_weight = flt(split_weight) if split_weight else flt(self.total_net_weight)
        ratio = (load_weight / flt(self.total_net_weight)) if (split_weight and flt(self.total_net_weight) > 0) else 1.0
        load_amount = flt(flt(self.estimated_revenue) * ratio, 2)

        load = frappe.get_doc({
            "doctype": "Transport Load",
            "company": self.company,
            "branch": self.branch,
            "freight_booking": self.name,
            "customer": self.customer,
            "is_internal_operation": self.is_internal_operation,
            "cargo_description": cargo_desc or self.name,
            "cargo_category": first_cat,
            "quantity": sum(flt(i.quantity) for i in self.items) * ratio or 1,
            "uom": self.items[0].uom if self.items else "Tonne",
            "gross_weight": sum(flt(i.gross_weight) for i in self.items) * ratio,
            "net_weight": load_weight,
            "weight_uom": "Tonne",
            "volume": flt(self.total_volume) * ratio,
            "packages": int((self.total_packages or 0) * ratio),
            "route": self.route,
            "loading_location": self.loading_location,
            "delivery_location": self.delivery_location,
            "requested_loading": self.requested_loading_date,
            "expected_delivery": self.expected_delivery_date,
            "pricing_basis": self.pricing_basis,
            "currency": self.currency,
            "exchange_rate": self.exchange_rate,
            "agreed_rate": self.agreed_rate,
            "additional_charges": flt(self.additional_charges) * ratio,
            "total_amount": load_amount,
            "is_subcontracted": self.is_subcontracted,
            "assigned_vehicle": self.assigned_vehicle,
            "assigned_transporter": self.assigned_transporter,
            "status": "Booked",
        })
        load.insert(ignore_permissions=True)
        self.db_set("status", "Booked")
        return load.name
