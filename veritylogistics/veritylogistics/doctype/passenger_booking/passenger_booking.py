import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from veritylogistics.services.settings_service import is_feature_enabled, validate_feature_enabled


class PassengerBooking(Document):
    def validate(self):
        validate_feature_enabled("enable_passenger_transport", self.company, "Passenger Transportation")
        if flt(self.fare_amount) < 0 or flt(self.discount_amount) < 0:
            frappe.throw(_("Fare and Discount amounts cannot be negative."))
        self.net_amount = max(0.0, flt(flt(self.fare_amount) - flt(self.discount_amount), 2))

        if self.status in ("Confirmed", "Boarded"):
            self._validate_seat_and_capacity()

    def _validate_seat_and_capacity(self):
        # Lock existing trip bookings in this transaction to prevent concurrent double-booking
        if self.seat_number and is_feature_enabled("enable_seat_reservations", self.company):
            existing = frappe.db.sql(
                """
                SELECT name FROM `tabPassenger Booking`
                WHERE trip = %s AND seat_number = %s AND status IN ('Confirmed', 'Boarded') AND name != %s
                FOR UPDATE
                """,
                (self.trip, self.seat_number, self.name or ""),
            )
            if existing:
                frappe.throw(
                    _("Seat {0} on Trip {1} is already reserved (Ticket {2}).").format(
                        self.seat_number, self.trip, existing[0][0]
                    )
                )

        # Check overall vehicle/schedule seating capacity
        capacity = 0
        if self.schedule:
            capacity = int(frappe.db.get_value("Passenger Schedule", self.schedule, "seating_capacity") or 0)
        if not capacity and self.trip:
            veh = frappe.db.get_value("Logistics Trip", self.trip, "vehicle")
            if veh:
                capacity = int(frappe.db.get_value("Vehicle", veh, "seating_capacity") or 0)
        if capacity > 0:
            booked_count = frappe.db.count(
                "Passenger Booking",
                filters={
                    "trip": self.trip,
                    "status": ["in", ["Confirmed", "Boarded"]],
                    "name": ["!=", self.name or ""],
                },
            )
            if booked_count >= capacity:
                frappe.throw(
                    _("Trip {0} is at full seating capacity ({1} seats).").format(self.trip, capacity)
                )

    @frappe.whitelist()
    def cancel_and_refund(self, refund_amount=None):
        """Cancel ticket and record refund."""
        if self.status in ("Cancelled", "Refunded"):
            frappe.throw(_("Ticket is already {0}.").format(self.status))
        self.refund_amount = flt(refund_amount if refund_amount is not None else self.net_amount, 2)
        self.status = "Refunded" if self.payment_status == "Paid" and self.refund_amount > 0 else "Cancelled"
        if self.refund_amount > 0 and self.payment_status == "Paid":
            self.payment_status = "Refunded"
        self.save(ignore_permissions=True)
        return self.status
