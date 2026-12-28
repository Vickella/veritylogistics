import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, now_datetime

from veritylogistics.services.settings_service import validate_feature_enabled


class TripTicketingShift(Document):
    def validate(self):
        validate_feature_enabled("enable_passenger_transport", self.company, "Passenger Transportation")
        if self.trip:
            t = frappe.db.get_value(
                "Logistics Trip",
                self.trip,
                ["vehicle", "route", "seating_capacity", "conductor"],
                as_dict=True,
            ) or {}
            self.vehicle = self.vehicle or t.get("vehicle")
            self.route = self.route or t.get("route")
            self.seating_capacity = int(t.get("seating_capacity") or 0)
            if not self.conductor_user and self.conductor:
                self.conductor_user = frappe.db.get_value("Driver", self.conductor, "conductor_user")

        self.remaining_capacity = max(0, int(self.seating_capacity or 0) - int(self.tickets_sold or 0))

    def after_insert(self):
        if self.trip:
            frappe.db.set_value("Logistics Trip", self.trip, {
                "active_ticketing_shift": self.name,
                "ticketing_status": "Open for Ticket Sales",
            })

    @frappe.whitelist()
    def recompute_totals(self):
        """Recompute sold places, gross/net revenue, and payment-mode breakdown from Passenger Bookings."""
        rows = frappe.get_all(
            "Passenger Booking",
            filters={"trip_ticketing_shift": self.name},
            fields=["passenger_count", "fare_amount", "discount_amount", "net_amount", "refund_amount", "payment_method", "status"],
        )
        sold = 0
        gross = 0.0
        disc = 0.0
        refunds = 0.0
        cash = 0.0
        momo = 0.0
        card = 0.0
        bank = 0.0
        prepaid = 0.0
        credit = 0.0

        for r in rows:
            qty = int(r.passenger_count or 1)
            if r.status in ("Confirmed", "Boarded"):
                sold += qty
                gross += flt(r.fare_amount)
                disc += flt(r.discount_amount)
                net = flt(r.net_amount)
                pm = r.payment_method or "Cash"
                if pm == "Cash":
                    cash += net
                elif pm == "Mobile Money":
                    momo += net
                elif pm == "Card":
                    card += net
                elif pm == "Bank Transfer":
                    bank += net
                elif pm == "Prepaid":
                    prepaid += net
                elif pm == "Credit Account":
                    credit += net
                else:
                    cash += net
            elif r.status in ("Refunded", "Cancelled"):
                refunds += flt(r.refund_amount)

        self.tickets_sold = sold
        self.remaining_capacity = max(0, int(self.seating_capacity or 0) - sold)
        self.gross_ticket_revenue = flt(gross, 2)
        self.discounts_total = flt(disc, 2)
        self.refunds_total = flt(refunds, 2)
        self.net_ticket_revenue = flt(gross - disc, 2)
        self.cash_sales = flt(cash, 2)
        self.mobile_money_sales = flt(momo, 2)
        self.card_sales = flt(card, 2)
        self.bank_transfer_sales = flt(bank, 2)
        self.prepaid_sales = flt(prepaid, 2)
        self.credit_sales = flt(credit, 2)
        self.electronic_sales = flt(momo + card + bank + prepaid, 2)
        self.save(ignore_permissions=True)
        return self.as_dict()

    @frappe.whitelist()
    def close_ticketing_shift(self, reason=None, auto_sold_out=False):
        """Close ticketing shift (either automatically at capacity or manually for early departure)."""
        if self.status in ("Sold Out / Auto Closed", "Manually Closed", "Settled"):
            return self.status
        new_status = "Sold Out / Auto Closed" if auto_sold_out else "Manually Closed"
        trip_ticketing_status = "Sold Out / Automatically Closed" if auto_sold_out else "Manually Closed"
        self.status = new_status
        self.closed_at = now_datetime()
        self.closed_by = frappe.session.user
        if reason:
            self.closure_reason = reason
        self.save(ignore_permissions=True)
        if self.trip:
            frappe.db.set_value("Logistics Trip", self.trip, "ticketing_status", trip_ticketing_status)
        return new_status

    @frappe.whitelist()
    def reopen_ticketing_shift(self):
        """Reopen a closed ticketing shift (manager-only; never reopens silently)."""
        allowed = {"System Manager", "Logistics Manager", "Passenger Transport Manager"}
        if not (set(frappe.get_roles(frappe.session.user)) & allowed):
            frappe.throw(_("Only a Manager may reopen a closed ticketing shift."), frappe.PermissionError)
        self.status = "Open"
        self.closed_at = None
        self.save(ignore_permissions=True)
        if self.trip:
            frappe.db.set_value("Logistics Trip", self.trip, "ticketing_status", "Open for Ticket Sales")
        return "Open"
