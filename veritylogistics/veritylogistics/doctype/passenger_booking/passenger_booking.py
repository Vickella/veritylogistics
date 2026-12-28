import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from veritylogistics.services.settings_service import get_logistics_settings, is_feature_enabled, validate_feature_enabled


class PassengerBooking(Document):
    def validate(self):
        validate_feature_enabled("enable_passenger_transport", self.company, "Passenger Transportation")
        if not self.passenger_name:
            self.passenger_name = "Walk-In Passenger"
        if int(self.passenger_count or 1) <= 0:
            frappe.throw(_("Number of Passengers must be at least 1."))
        if flt(self.fare_amount) < 0 or flt(self.discount_amount) < 0:
            frappe.throw(_("Fare and Discount amounts cannot be negative."))
        self.net_amount = max(0.0, flt(flt(self.fare_amount) - flt(self.discount_amount), 2))
        if self.status == "Boarded":
            self.boarded = 1

        if self.status in ("Confirmed", "Boarded"):
            self._validate_seat_and_capacity()

    def _validate_seat_and_capacity(self):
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

        # Lock the Logistics Trip row to serialize concurrent capacity reservations
        trip_row = frappe.db.sql(
            """
            SELECT seating_capacity, ticketing_status, passenger_schedule, vehicle, route
            FROM `tabLogistics Trip`
            WHERE name = %s
            FOR UPDATE
            """,
            self.trip,
            as_dict=True,
        )
        if not trip_row:
            frappe.throw(_("Logistics Trip {0} not found.").format(self.trip))
        trip_data = trip_row[0]

        if trip_data.ticketing_status in ("Sold Out / Automatically Closed", "Manually Closed", "Cancelled"):
            if self.is_new():
                frappe.throw(
                    _("Ticketing for Trip {0} is closed ({1}).").format(self.trip, trip_data.ticketing_status)
                )

        capacity = int(trip_data.seating_capacity or 0)
        if not capacity and (self.schedule or trip_data.passenger_schedule):
            capacity = int(
                frappe.db.get_value("Passenger Schedule", self.schedule or trip_data.passenger_schedule, "seating_capacity") or 0
            )
        if not capacity and trip_data.vehicle:
            capacity = int(frappe.db.get_value("Vehicle", trip_data.vehicle, "seating_capacity") or 0)

        if capacity > 0:
            qty = int(self.passenger_count or 1)
            settings = get_logistics_settings(self.company)
            multi_stop = (
                trip_data.capacity_management_policy == "Multi-Stop Segment Capacity"
                or settings.get("enable_segment_capacity_mode")
            )
            if multi_stop and self.boarding_stop and self.alighting_stop and trip_data.route:
                self._validate_segment_capacity(trip_data.route, capacity, qty)
            else:
                row = frappe.db.sql(
                    """
                    SELECT COALESCE(SUM(COALESCE(passenger_count, 1)), 0),
                           COALESCE(SUM(COALESCE(alighted_count, 0)), 0)
                    FROM `tabPassenger Booking`
                    WHERE trip = %s AND status IN ('Confirmed', 'Boarded') AND name != %s
                    """,
                    (self.trip, self.name or ""),
                )[0]
                booked_places = int(row[0] or 0)
                alighted_places = int(row[1] or 0)
                active_places = max(0, booked_places - alighted_places) if multi_stop else booked_places
                if active_places + qty > capacity:
                    remaining = max(0, capacity - active_places)
                    frappe.throw(
                        _("Insufficient capacity on Trip {0}: requested {1}, remaining {2} of {3}.").format(
                            self.trip, qty, remaining, capacity
                        )
                    )

    def _validate_segment_capacity(self, route_name, capacity, qty):
        """Check segment-by-segment occupancy along intermediate route stops and reject reversed stops."""
        route = frappe.get_cached_doc("Logistics Route", route_name)
        stop_order = {route.origin: 0}
        for s in sorted(route.stops or [], key=lambda x: x.stop_sequence):
            if s.location not in stop_order:
                stop_order[s.location] = int(s.stop_sequence)
        if route.destination not in stop_order:
            stop_order[route.destination] = max(stop_order.values(), default=0) + 1

        b_idx = stop_order.get(self.boarding_stop)
        a_idx = stop_order.get(self.alighting_stop)
        if b_idx is None or a_idx is None:
            frappe.throw(
                _("Boarding stop ({0}) and destination ({1}) must belong to Route {2}.").format(
                    self.boarding_stop, self.alighting_stop, route_name
                )
            )
        if b_idx >= a_idx:
            frappe.throw(
                _("Invalid stop selection: boarding stop {0} must precede destination {1} on Route {2}.").format(
                    self.boarding_stop, self.alighting_stop, route_name
                )
            )

        existing = frappe.get_all(
            "Passenger Booking",
            filters={"trip": self.trip, "status": ["in", ["Confirmed", "Boarded"]], "name": ["!=", self.name or ""]},
            fields=["boarding_stop", "alighting_stop", "passenger_count", "alighted_count"],
        )
        for seg in range(b_idx, a_idx):
            occ = qty
            for row in existing:
                active_row_qty = max(0, int(row.passenger_count or 1) - int(row.alighted_count or 0))
                if active_row_qty <= 0:
                    continue
                rb = stop_order.get(row.boarding_stop, 0)
                ra = stop_order.get(row.alighting_stop, stop_order[route.destination])
                if rb <= seg < ra:
                    occ += active_row_qty
            if occ > capacity:
                frappe.throw(
                    _("Segment capacity exceeded on Trip {0} (occupancy {1} > capacity {2}).").format(
                        self.trip, occ, capacity
                    )
                )

    def on_update(self):
        self._sync_trip_and_shift()

    def _sync_trip_and_shift(self):
        if not self.trip:
            return
        row = frappe.db.sql(
            """
            SELECT COALESCE(SUM(COALESCE(passenger_count, 1)), 0),
                   COALESCE(SUM(COALESCE(alighted_count, 0)), 0),
                   COALESCE(SUM(CASE WHEN boarded = 1 THEN COALESCE(passenger_count, 1) ELSE 0 END), 0),
                   COALESCE(SUM(net_amount), 0)
            FROM `tabPassenger Booking`
            WHERE trip = %s AND status IN ('Confirmed', 'Boarded')
            """,
            self.trip,
        )[0]
        sold = int(row[0] or 0)
        alighted = int(row[1] or 0)
        boarded = int(row[2] or 0)
        rev = flt(row[3])
        trip_info = frappe.db.get_value(
            "Logistics Trip",
            self.trip,
            ["seating_capacity", "capacity_management_policy", "ticketing_status"],
            as_dict=True,
        ) or {}
        cap = int(trip_info.get("seating_capacity") or 0)
        policy = trip_info.get("capacity_management_policy") or "Direct Route Auto-Close"
        onboard = max(0, sold - alighted)
        if policy == "Multi-Stop Segment Capacity":
            avail = max(0, cap - onboard) if cap > 0 else 0
        else:
            avail = max(0, cap - sold) if cap > 0 else 0

        updates = {
            "tickets_sold": sold,
            "passengers_boarded": boarded,
            "passengers_alighted": alighted,
            "current_onboard_passengers": onboard,
            "total_passengers_transported": max(sold, boarded),
            "available_capacity": avail,
            "actual_ticket_sales": rev,
            "total_revenue": rev,
        }
        if policy == "Multi-Stop Segment Capacity" and cap > 0 and trip_info.get("ticketing_status") not in ("Manually Closed", "Cancelled", "Sold Out / Automatically Closed"):
            updates["ticketing_status"] = "Full Capacity" if onboard >= cap else "Open for Ticket Sales"
        frappe.db.set_value("Logistics Trip", self.trip, updates)

        if self.trip_ticketing_shift and frappe.db.exists("Trip Ticketing Shift", self.trip_ticketing_shift):
            shift_doc = frappe.get_doc("Trip Ticketing Shift", self.trip_ticketing_shift)
            shift_doc.recompute_totals()

            settings = get_logistics_settings(self.company)
            if (
                policy != "Multi-Stop Segment Capacity"
                and cap > 0
                and sold >= cap
                and settings.get("auto_close_ticketing_at_capacity", 1)
                and shift_doc.status == "Open"
            ):
                shift_doc.close_ticketing_shift(reason="Automatic closure at full capacity", auto_sold_out=True)

    @frappe.whitelist()
    def cancel_and_refund(self, refund_amount=None):
        """Cancel ticket and create a real ERPNext Credit Note without reopening a closed/settled shift."""
        if self.status in ("Cancelled", "Refunded"):
            frappe.throw(_("Ticket is already {0}.").format(self.status))
        if self.trip_ticketing_shift:
            shift_settled = frappe.db.get_value("Trip Ticketing Shift", self.trip_ticketing_shift, "conductor_settlement")
            if shift_settled:
                frappe.throw(_("Cannot refund or modify a ticket on an already settled shift ({0}).").format(shift_settled))

        amt = flt(refund_amount if refund_amount is not None else self.net_amount, 2)
        if self.sales_invoice and frappe.db.get_value("Sales Invoice", self.sales_invoice, "docstatus") == 1 and amt > 0:
            from erpnext.controllers.sales_and_purchase_return import make_return_doc
            cn = make_return_doc("Sales Invoice", self.sales_invoice)
            cn.update_stock = 0
            if cn.items:
                ratio = min(1.0, amt / flt(self.net_amount or amt))
                for it in cn.items:
                    it.qty = -abs(flt(it.qty)) * ratio
            if cn.payments:
                for p in cn.payments:
                    p.amount = -abs(amt)
                cn.payments = cn.payments[:1]
            cn.insert(ignore_permissions=True)
            cn.submit()
            self.refund_invoice = cn.name

        self.refund_amount = amt
        self.status = "Refunded" if self.payment_status == "Paid" and self.refund_amount > 0 else "Cancelled"
        if self.refund_amount > 0 and self.payment_status == "Paid":
            self.payment_status = "Refunded"
        self.save(ignore_permissions=True)
        return {"status": self.status, "refund_invoice": self.refund_invoice}
