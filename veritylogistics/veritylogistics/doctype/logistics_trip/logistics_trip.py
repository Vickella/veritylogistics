import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, now_datetime, nowdate

from veritylogistics.services.driver_service import check_driver_availability, update_driver_availability
from veritylogistics.services.finance_service import (
    allocate_trip_costs_to_loads,
    create_charter_sales_invoice,
    create_subcontractor_purchase_invoice,
    create_subcontractor_purchase_order,
)
from veritylogistics.services.fleet_service import check_vehicle_availability, update_vehicle_operational_status
from veritylogistics.services.rate_engine import convert_uom_value
from veritylogistics.services.settings_service import get_logistics_settings


class LogisticsTrip(Document):
    def validate(self):
        if self.route and not flt(self.planned_distance_km):
            self.planned_distance_km = flt(
                frappe.db.get_value("Logistics Route", self.route, "planned_distance_km")
            )

        if self.trip_type in ("Passenger Scheduled", "Passenger Charter", "Commuter"):
            veh_cap = int(frappe.db.get_value("Vehicle", self.vehicle, "seating_capacity") or 0) if self.vehicle else 0
            if not int(self.seating_capacity or 0) and self.passenger_schedule:
                self.seating_capacity = int(frappe.db.get_value("Passenger Schedule", self.passenger_schedule, "seating_capacity") or 0)
            if not int(self.seating_capacity or 0) and veh_cap:
                self.seating_capacity = veh_cap
            if self.trip_type in ("Passenger Scheduled", "Commuter"):
                if int(self.seating_capacity or 0) <= 0:
                    frappe.throw(_("Seating Capacity must be greater than zero for ticketed passenger trips."))
                if veh_cap > 0 and int(self.seating_capacity) > veh_cap:
                    frappe.throw(
                        _("Trip Seating Capacity ({0}) cannot exceed Vehicle {1} capacity ({2}).").format(
                            self.seating_capacity, self.vehicle, veh_cap
                        )
                    )
            if not flt(self.default_fare) and self.passenger_schedule:
                sched = frappe.get_cached_doc("Passenger Schedule", self.passenger_schedule)
                if sched.fare_rules:
                    self.default_fare = flt(sched.fare_rules[0].adult_fare)
            self.available_capacity = max(0, int(self.seating_capacity or 0) - int(self.tickets_sold or 0))
            self.expected_ticket_revenue = flt(int(self.seating_capacity or 0) * flt(self.default_fare), 2)

        if flt(self.end_odometer) > 0 and flt(self.start_odometer) > 0:
            if flt(self.end_odometer) < flt(self.start_odometer):
                frappe.throw(_("End Odometer cannot be less than Start Odometer."))
            self.actual_distance_km = flt(self.end_odometer - self.start_odometer, 2)

        self._validate_trailer_conflict()
        self._compute_totals()

    def _validate_trailer_conflict(self):
        if not self.trailer:
            return
        t = frappe.db.get_value(
            "Trailer", self.trailer, ["operational_status", "is_active"], as_dict=True
        )
        if not t or not t.is_active:
            frappe.throw(_("Trailer {0} is inactive.").format(self.trailer))
        if t.operational_status in ("Under Maintenance", "Out of Service", "Decommissioned"):
            frappe.throw(_("Trailer {0} is {1}.").format(self.trailer, t.operational_status))

        if self.status not in ("Completed", "Closed", "Cancelled"):
            conflict = frappe.db.get_value(
                "Logistics Trip",
                {
                    "trailer": self.trailer,
                    "name": ["!=", self.name],
                    "status": ["not in", ["Draft", "Completed", "Closed", "Cancelled"]],
                },
                "name",
            )
            if conflict:
                frappe.throw(_("Trailer {0} is already assigned to active Trip {1}.").format(self.trailer, conflict))

    def _validate_capacity(self):
        if not self.vehicle or not self.loads:
            return
        v_cap = flt(frappe.db.get_value("Vehicle", self.vehicle, "load_capacity_weight"))
        v_uom = frappe.db.get_value("Vehicle", self.vehicle, "load_capacity_uom") or "Tonne"
        t_cap = 0.0
        if self.trailer:
            t_raw = flt(frappe.db.get_value("Trailer", self.trailer, "load_capacity_weight"))
            t_uom = frappe.db.get_value("Trailer", self.trailer, "load_capacity_uom") or "Tonne"
            t_cap = convert_uom_value(t_raw, t_uom, "Tonne") if t_raw else 0.0

        total_cap_tonnes = (convert_uom_value(v_cap, v_uom, "Tonne") if v_cap else 0.0) + t_cap
        if total_cap_tonnes > 0 and flt(self.total_load_weight) > total_cap_tonnes:
            frappe.throw(
                _("Total Load Weight ({0} t) exceeds Vehicle/Trailer capacity ({1} t).").format(
                    flt(self.total_load_weight, 2), flt(total_cap_tonnes, 2)
                )
            )

    def _validate_mandatory_compliance(self):
        if not frappe.db.exists("DocType", "Compliance Document"):
            return
        today = getdate(nowdate())
        targets = []
        if self.vehicle:
            targets.append(("Vehicle", self.vehicle))
        if self.trailer:
            targets.append(("Trailer", self.trailer))
        if self.primary_driver:
            targets.append(("Driver", self.primary_driver))

        for field, val in targets:
            col = field.lower()
            expired = frappe.get_all(
                "Compliance Document",
                filters={
                    col: val,
                    "is_mandatory": 1,
                    "expiry_date": ["<", today],
                    "status": ["!=", "Cancelled"],
                },
                fields=["name", "document_title", "expiry_date"],
            )
            if expired:
                doc = expired[0]
                frappe.throw(
                    _("Cannot dispatch: Mandatory {0} compliance document '{1}' expired on {2}.").format(
                        field, doc.document_title or doc.name, doc.expiry_date
                    )
                )

    def _compute_totals(self):
        total_weight = 0.0
        total_rev = 0.0
        for row in self.loads or []:
            if row.transport_load:
                ld = frappe.db.get_value(
                    "Transport Load",
                    row.transport_load,
                    ["net_weight", "total_amount", "customer", "cargo_description", "status"],
                    as_dict=True,
                )
                if ld:
                    row.net_weight = flt(ld.net_weight)
                    row.revenue_amount = flt(ld.total_amount)
                    row.customer = ld.customer
                    row.cargo_description = ld.cargo_description
                    row.load_status = ld.status
                    total_weight += flt(ld.net_weight)
                    total_rev += flt(ld.total_amount)

        if self.trip_type in ("Passenger Scheduled", "Passenger Charter", "Commuter") and frappe.db.exists("DocType", "Passenger Booking"):
            pax_rows = frappe.db.sql(
                """
                SELECT COALESCE(SUM(net_amount), 0),
                       COALESCE(SUM(COALESCE(passenger_count, 1)), 0),
                       COALESCE(SUM(CASE WHEN is_advance_booking = 1 THEN COALESCE(passenger_count, 1) ELSE 0 END), 0),
                       COALESCE(SUM(CASE WHEN boarded = 1 THEN COALESCE(passenger_count, 1) ELSE 0 END), 0),
                       COALESCE(SUM(COALESCE(alighted_count, 0)), 0)
                FROM `tabPassenger Booking`
                WHERE trip = %s AND status IN ('Confirmed', 'Boarded')
                """,
                self.name,
            )[0]
            pax_rev = flt(pax_rows[0])
            self.tickets_sold = int(pax_rows[1] or 0)
            self.seats_reserved = int(pax_rows[2] or 0)
            self.passengers_boarded = int(pax_rows[3] or 0)
            self.passengers_alighted = int(pax_rows[4] or 0)
            self.total_passengers_transported = max(self.tickets_sold, self.passengers_boarded)
            self.current_onboard_passengers = max(0, self.tickets_sold - self.passengers_alighted)
            if self.capacity_management_policy == "Multi-Stop Segment Capacity":
                self.available_capacity = max(0, int(self.seating_capacity or 0) - self.current_onboard_passengers)
            else:
                self.available_capacity = max(0, int(self.seating_capacity or 0) - self.tickets_sold)
            self.actual_ticket_sales = pax_rev
            total_rev += pax_rev

        self.total_load_weight = flt(total_weight, 3)
        self.total_revenue = flt(total_rev, 2)

        fuel_cost = 0.0
        if not self.is_new() and frappe.db.exists("DocType", "Fuel Log"):
            fuel_cost = flt(
                frappe.db.sql(
                    "SELECT COALESCE(SUM(total_cost), 0) FROM `tabFuel Log` WHERE trip = %s AND docstatus < 2",
                    self.name,
                )[0][0]
            )
        expense_cost = 0.0
        if not self.is_new() and frappe.db.exists("DocType", "Transport Expense"):
            expense_cost = flt(
                frappe.db.sql(
                    "SELECT COALESCE(SUM(amount), 0) FROM `tabTransport Expense` WHERE trip = %s AND status != 'Rejected' AND docstatus < 2",
                    self.name,
                )[0][0]
            )

        self.total_fuel_cost = fuel_cost
        self.total_expense_cost = expense_cost
        self.total_direct_cost = flt(
            fuel_cost + expense_cost + flt(self.subcontractor_agreed_cost), 2
        )
        self.contribution_margin = flt(self.total_revenue - self.total_direct_cost, 2)
        self.operating_profit = flt(self.contribution_margin - flt(self.allocated_overhead), 2)

    @frappe.whitelist()
    def assign_resources(self):
        """Validate and assign Vehicle, Trailer, and Drivers to this trip."""
        if self.vehicle:
            check_vehicle_availability(self.vehicle, self.planned_departure, self.planned_arrival, exclude_trip=self.name)
            update_vehicle_operational_status(self.vehicle, "Assigned", "Logistics Trip", self.name, "Assigned to trip")
        if self.primary_driver:
            check_driver_availability(self.primary_driver, self.planned_departure, self.planned_arrival, exclude_trip=self.name)
            update_driver_availability(self.primary_driver, "Assigned")
        if self.secondary_driver:
            check_driver_availability(self.secondary_driver, self.planned_departure, self.planned_arrival, exclude_trip=self.name)
            update_driver_availability(self.secondary_driver, "Assigned")
        if self.trailer:
            frappe.db.set_value("Trailer", self.trailer, {"operational_status": "Assigned", "assigned_truck": self.vehicle})
            if frappe.db.exists("DocType", "Trailer Assignment Log"):
                frappe.get_doc({
                    "doctype": "Trailer Assignment Log",
                    "trailer": self.trailer,
                    "truck": self.vehicle,
                    "trip": self.name,
                    "event_type": "Attached",
                    "event_timestamp": now_datetime(),
                }).insert(ignore_permissions=True)

        for row in self.loads or []:
            frappe.db.set_value("Transport Load", row.transport_load, {
                "current_trip": self.name,
                "assigned_vehicle": self.vehicle,
                "status": "Assigned",
            })

        self.db_set("status", "Assigned")
        return "Assigned"

    @frappe.whitelist()
    def dispatch_trip(self):
        """Run all pre-dispatch safety, compliance, capacity, and availability checks, then dispatch."""
        if self.status in ("Dispatched", "In Transit", "Completed", "Closed", "Cancelled"):
            frappe.throw(_("Trip {0} cannot be dispatched from status {1}.").format(self.name, self.status))

        if not self.is_subcontracted and not self.vehicle:
            frappe.throw(_("Vehicle is required to dispatch an owned/fleet trip."))
        if not self.is_subcontracted and not self.primary_driver and self.trip_type != "Empty Positioning":
            frappe.throw(_("Primary Driver is required to dispatch this trip."))

        if self.vehicle:
            check_vehicle_availability(self.vehicle, self.planned_departure, self.planned_arrival, exclude_trip=self.name)
        if self.primary_driver:
            check_driver_availability(self.primary_driver, self.planned_departure, self.planned_arrival, exclude_trip=self.name)
        if self.secondary_driver:
            check_driver_availability(self.secondary_driver, self.planned_departure, self.planned_arrival, exclude_trip=self.name)

        self._validate_trailer_conflict()
        self._validate_capacity()
        self._validate_mandatory_compliance()

        settings = get_logistics_settings(self.company)
        if settings.get("require_pre_trip_inspection") and self.vehicle and frappe.db.exists("DocType", "Vehicle Inspection"):
            passed = frappe.db.exists(
                "Vehicle Inspection",
                {"vehicle": self.vehicle, "trip": self.name, "overall_result": "Passed"},
            )
            if not passed:
                frappe.throw(_("A passed Pre-Trip Vehicle Inspection is required before dispatching."))

        if self.vehicle:
            update_vehicle_operational_status(self.vehicle, "In Transit", "Logistics Trip", self.name, "Trip dispatched")
        if self.primary_driver:
            update_driver_availability(self.primary_driver, "On Trip")
        if self.secondary_driver:
            update_driver_availability(self.secondary_driver, "On Trip")
        if self.trailer:
            frappe.db.set_value("Trailer", self.trailer, "operational_status", "In Transit")

        for row in self.loads or []:
            frappe.db.set_value("Transport Load", row.transport_load, {
                "current_trip": self.name,
                "assigned_vehicle": self.vehicle,
                "status": "In Transit",
            })

        self.db_set("actual_departure", self.actual_departure or now_datetime())
        self.db_set("status", "In Transit")
        return "In Transit"

    @frappe.whitelist()
    def complete_trip(self):
        """Complete trip, release vehicle/trailer/driver, recalculate costs, and allocate shared costs."""
        self._compute_totals()
        self.db_set("total_direct_cost", self.total_direct_cost)
        allocate_trip_costs_to_loads(self.name)

        if self.vehicle:
            update_vehicle_operational_status(self.vehicle, "Available", "Logistics Trip", self.name, "Trip completed")
            if flt(self.end_odometer) > 0:
                frappe.db.set_value("Vehicle", self.vehicle, "last_odometer", flt(self.end_odometer))
        if self.primary_driver:
            update_driver_availability(self.primary_driver, "Available")
        if self.secondary_driver:
            update_driver_availability(self.secondary_driver, "Available")
        if self.trailer:
            frappe.db.set_value("Trailer", self.trailer, {"operational_status": "Available", "assigned_truck": None})
            if frappe.db.exists("DocType", "Trailer Assignment Log"):
                frappe.get_doc({
                    "doctype": "Trailer Assignment Log",
                    "trailer": self.trailer,
                    "truck": self.vehicle,
                    "trip": self.name,
                    "event_type": "Detached",
                    "event_timestamp": now_datetime(),
                }).insert(ignore_permissions=True)

        self.actual_arrival = self.actual_arrival or now_datetime()
        self.status = "Completed"
        if self.trip_type in ("Passenger Scheduled", "Passenger Charter", "Commuter"):
            self.passenger_trip_status = "Completed"
        self.save(ignore_permissions=True)
        return "Completed"

    @frappe.whitelist()
    def open_ticketing_shift(self, conductor=None, pos_opening_shift=None):
        """Open a Trip Ticketing Shift for this passenger trip."""
        if self.trip_type not in ("Passenger Scheduled", "Passenger Charter", "Commuter"):
            frappe.throw(_("Ticketing shifts are only applicable to passenger trips."))
        if self.active_ticketing_shift and frappe.db.get_value("Trip Ticketing Shift", self.active_ticketing_shift, "status") == "Open":
            return self.active_ticketing_shift
        cond = conductor or self.conductor
        if not cond:
            frappe.throw(_("Conductor is required to open a Trip Ticketing Shift."))
        shift = frappe.get_doc({
            "doctype": "Trip Ticketing Shift",
            "company": self.company,
            "branch": self.branch,
            "trip": self.name,
            "vehicle": self.vehicle,
            "route": self.route,
            "conductor": cond,
            "pos_opening_shift": pos_opening_shift,
            "currency": self.currency or "USD",
            "seating_capacity": self.seating_capacity,
            "status": "Open",
        })
        shift.insert(ignore_permissions=True)
        self.db_set("active_ticketing_shift", shift.name)
        self.db_set("ticketing_status", "Open for Ticket Sales")
        return shift.name

    @frappe.whitelist()
    def generate_subcontractor_invoice(self, submit=False):
        return create_subcontractor_purchase_invoice(self.name, submit=bool(submit))

    @frappe.whitelist()
    def generate_subcontractor_po(self, submit=False):
        return create_subcontractor_purchase_order(self.name, submit=bool(submit))

    @frappe.whitelist()
    def generate_charter_invoice(self, customer, amount, submit=False):
        return create_charter_sales_invoice(self.name, customer=customer, amount=amount, submit=bool(submit))

    @frappe.whitelist()
    def start_next_trip(self, route=None, reverse_route=False):
        """Create the next sequential commuter/passenger trip with fresh capacity and Not Opened ticketing."""
        next_route = route or self.route
        next_trip = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.company,
            "branch": self.branch,
            "trip_type": self.trip_type,
            "vehicle": self.vehicle,
            "primary_driver": self.primary_driver,
            "secondary_driver": self.secondary_driver,
            "conductor": self.conductor,
            "route": next_route,
            "passenger_schedule": self.passenger_schedule,
            "capacity_management_policy": self.capacity_management_policy or "Direct Route Auto-Close",
            "pos_profile": self.pos_profile,
            "pos_opening_shift": self.pos_opening_shift,
            "seating_capacity": self.seating_capacity,
            "default_fare": self.default_fare,
            "currency": self.currency,
            "status": "Planned",
            "passenger_trip_status": "Planned",
            "ticketing_status": "Not Opened",
        })
        next_trip.insert(ignore_permissions=True)
        return next_trip.name
