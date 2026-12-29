import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime, nowdate

from veritylogistics.services.finance_service import _get_company_accounts, _get_or_create_service_item
from veritylogistics.services.settings_service import get_logistics_settings, validate_feature_enabled


def is_pos_next_installed():
    return "pos_next" in frappe.get_installed_apps()


def extend_pos_next_bootstrap(settings, pos_profile=None):
    """Hook for pos_next_bootstrap_settings to expose Passenger Ticketing POS mode."""
    if not pos_profile or not frappe.db.exists("POS Profile", pos_profile):
        return
    prof = frappe.db.get_value(
        "POS Profile",
        pos_profile,
        [
            "pos_operational_mode",
            "default_conductor",
            "default_vehicle",
            "default_route",
            "capacity_management_policy",
        ],
        as_dict=True,
    )
    if prof:
        settings["pos_operational_mode"] = prof.pos_operational_mode or "Retail POS"
        settings["is_passenger_mode"] = prof.pos_operational_mode == "Passenger Ticketing POS"
        settings["vl_default_conductor"] = prof.default_conductor
        settings["vl_default_vehicle"] = prof.default_vehicle
        settings["vl_default_route"] = prof.default_route
        settings["vl_capacity_policy"] = prof.capacity_management_policy or "Direct Route Auto-Close"


def _get_conductor_for_user(user):
    if not user or user == "Administrator":
        return None
    cond = frappe.db.get_value("Driver", {"conductor_user": user}, "name")
    if cond:
        return cond
    emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
    if emp:
        return frappe.db.get_value("Driver", {"employee": emp}, "name")
    return None


def _get_authorized_passenger_profiles(user):
    roles = set(frappe.get_roles(user))
    broad = {"System Manager", "Logistics Manager", "Passenger Transport Manager"}
    if user == "Administrator" or (roles & broad):
        profiles = frappe.get_all(
            "POS Profile",
            filters={"disabled": 0, "pos_operational_mode": "Passenger Ticketing POS"},
            fields=[
                "name", "company", "currency", "pos_operational_mode",
                "default_conductor", "default_vehicle", "default_route",
                "capacity_management_policy", "default_passenger_item",
                "walk_in_passenger_customer", "ticket_print_format",
            ],
        )
    else:
        profiles = frappe.db.sql(
            """
            SELECT p.name, p.company, p.currency, p.pos_operational_mode,
                   p.default_conductor, p.default_vehicle, p.default_route,
                   p.capacity_management_policy, p.default_passenger_item,
                   p.walk_in_passenger_customer, p.ticket_print_format
            FROM `tabPOS Profile` p
            INNER JOIN `tabPOS Profile User` u ON u.parent = p.name
            WHERE p.disabled = 0
              AND p.pos_operational_mode = 'Passenger Ticketing POS'
              AND u.user = %s
            ORDER BY p.name
            """,
            user,
            as_dict=True,
        )

    for p in profiles:
        p["payment_methods"] = frappe.get_all(
            "POS Payment Method",
            filters={"parent": p.name},
            fields=["mode_of_payment", "default"],
            order_by="idx asc",
        )
        p["permitted_vehicles"] = frappe.get_all(
            "POS Profile Permitted Vehicle",
            filters={"parent": p.name},
            pluck="vehicle",
        )
        p["permitted_routes"] = frappe.get_all(
            "POS Profile Permitted Route",
            filters={"parent": p.name},
            pluck="route",
        )
    return profiles


def _get_route_stops(route_name):
    if not route_name or not frappe.db.exists("Logistics Route", route_name):
        return []
    route = frappe.get_cached_doc("Logistics Route", route_name)
    stops = [{"location": route.origin, "seq": 0}]
    seen = {route.origin}
    for s in sorted(route.stops or [], key=lambda x: x.stop_sequence):
        if s.location and s.location not in seen:
            stops.append({"location": s.location, "seq": int(s.stop_sequence)})
            seen.add(s.location)
    if route.destination and route.destination not in seen:
        stops.append({"location": route.destination, "seq": max([x["seq"] for x in stops], default=0) + 1})
    return stops


@frappe.whitelist()
def get_veritypos_passenger_context(pos_profile=None, company=None):
    """Return full VerityPOS Passenger Ticketing context for the current user."""
    user = frappe.session.user
    roles = set(frappe.get_roles(user))
    broad = {"System Manager", "Logistics Manager", "Passenger Transport Manager", "Ticketing Officer"}
    cond = _get_conductor_for_user(user)
    pos_installed = is_pos_next_installed()

    open_shift = None
    if pos_installed and frappe.db.exists("DocType", "POS Opening Shift"):
        open_shift = frappe.db.get_value(
            "POS Opening Shift",
            {"user": user, "pos_closing_shift": ["is", "not set"], "docstatus": 1, "status": "Open"},
            ["name", "pos_profile", "company", "period_start_date", "status"],
            as_dict=True,
            order_by="period_start_date desc",
        )

    active_profile_name = pos_profile or (open_shift.pos_profile if open_shift else None)
    active_mode = None
    if active_profile_name and frappe.db.exists("POS Profile", active_profile_name):
        active_mode = frappe.db.get_value("POS Profile", active_profile_name, "pos_operational_mode")

    passenger_profiles = _get_authorized_passenger_profiles(user)
    is_passenger_mode = False
    if active_mode == "Passenger Ticketing POS":
        is_passenger_mode = True
    elif not open_shift and passenger_profiles and not (roles & {"System Manager"}):
        # Conductor / passenger-only user without an open retail shift defaults to Passenger POS
        is_passenger_mode = True
        active_profile_name = active_profile_name or passenger_profiles[0]["name"]

    filters = {
        "trip_type": ["in", ["Passenger Scheduled", "Passenger Charter", "Commuter"]],
        "status": ["not in", ["Completed", "Closed", "Cancelled"]],
    }
    if company:
        filters["company"] = company
    elif open_shift and open_shift.company:
        filters["company"] = open_shift.company
    if not (roles & broad) and "Conductor" in roles and cond:
        filters["conductor"] = cond

    trips = frappe.get_all(
        "Logistics Trip",
        filters=filters,
        fields=[
            "name", "company", "vehicle", "route", "conductor", "primary_driver",
            "trip_type", "status", "passenger_trip_status", "ticketing_status",
            "capacity_management_policy", "seating_capacity", "seats_reserved",
            "tickets_sold", "passengers_boarded", "passengers_alighted",
            "current_onboard_passengers", "total_passengers_transported",
            "available_capacity", "default_fare", "actual_ticket_sales",
            "active_ticketing_shift", "pos_profile", "pos_opening_shift", "currency",
        ],
        order_by="modified desc",
        limit_page_length=50,
    )
    for t in trips:
        t["route_stops"] = _get_route_stops(t.get("route"))
        t["recent_tickets"] = frappe.get_all(
            "Passenger Booking",
            filters={"trip": t["name"]},
            fields=[
                "name", "passenger_name", "passenger_count", "boarding_stop", "alighting_stop",
                "net_amount", "payment_method", "payment_status", "status", "boarded",
                "alighted", "alighted_count", "sales_invoice", "refund_invoice", "creation",
            ],
            order_by="creation desc",
            limit_page_length=25,
        )

    return {
        "pos_next_installed": pos_installed,
        "is_passenger_mode": is_passenger_mode,
        "active_pos_mode": active_mode or ("Passenger Ticketing POS" if is_passenger_mode else "Retail POS"),
        "active_pos_profile": active_profile_name,
        "open_pos_shift": open_shift,
        "passenger_profiles": passenger_profiles,
        "conductor": cond,
        "conductor_name": frappe.db.get_value("Driver", cond, "full_name") if cond else frappe.utils.get_fullname(user),
        "trips": trips,
    }


@frappe.whitelist()
def get_conductor_ticketing_context(company=None):
    """Backward-compatible wrapper for Desk fallback page and existing callers."""
    return get_veritypos_passenger_context(company=company)


@frappe.whitelist()
def open_conductor_pos_shift(pos_profile, opening_balances=None):
    """Open a real POS Opening Shift for the selected Passenger Ticketing POS Profile."""
    if not is_pos_next_installed():
        frappe.throw(_("VerityPOS (pos_next) is not installed on this site."))
    prof = frappe.get_doc("POS Profile", pos_profile)
    existing = frappe.db.get_value(
        "POS Opening Shift",
        {"user": frappe.session.user, "pos_profile": pos_profile, "status": "Open", "docstatus": 1},
        "name",
    )
    if existing:
        return {"pos_opening_shift": existing, "pos_profile": pos_profile}

    balances = frappe.parse_json(opening_balances) if isinstance(opening_balances, str) else (opening_balances or [])
    if not balances:
        balances = [{"mode_of_payment": m.mode_of_payment, "opening_amount": 0} for m in (prof.payments or [])[:1]]
    if not balances:
        balances = [{"mode_of_payment": "Cash", "opening_amount": 0}]

    os_doc = frappe.get_doc({
        "doctype": "POS Opening Shift",
        "company": prof.company,
        "pos_profile": pos_profile,
        "user": frappe.session.user,
        "period_start_date": nowdate(),
        "balance_details": balances,
    }).insert(ignore_permissions=True)
    os_doc.submit()
    return {"pos_opening_shift": os_doc.name, "pos_profile": pos_profile}


@frappe.whitelist()
def start_passenger_trip(
    pos_profile=None,
    company=None,
    vehicle=None,
    route=None,
    conductor=None,
    driver=None,
    trip_type="Commuter",
    capacity_management_policy=None,
    default_fare=None,
):
    """Start a new passenger trip and open its Trip Ticketing Shift."""
    prof = frappe.get_doc("POS Profile", pos_profile) if pos_profile else None
    comp = company or (prof.company if prof else None)
    if not comp:
        frappe.throw(_("Company is required to start a passenger trip."))
    validate_feature_enabled("enable_passenger_transport", comp, "Passenger Transportation")

    veh = vehicle or (prof.default_vehicle if prof else None)
    rte = route or (prof.default_route if prof else None)
    cond = conductor or _get_conductor_for_user(frappe.session.user) or (prof.default_conductor if prof else None)
    policy = capacity_management_policy or (prof.capacity_management_policy if prof else None) or "Direct Route Auto-Close"

    if not veh:
        frappe.throw(_("Vehicle is required to start a passenger trip."))
    cap = int(frappe.db.get_value("Vehicle", veh, "seating_capacity") or 0)
    if cap <= 0:
        frappe.throw(_("Vehicle {0} must have a positive Seating Capacity configured.").format(veh))

    drv = driver or frappe.db.get_value("Vehicle", veh, "assigned_driver") or cond
    fare = flt(default_fare)
    if fare <= 0 and rte:
        fare = flt(
            frappe.db.get_value("Passenger Schedule", {"route": rte, "is_active": 1}, "default_fare") or 0
        )

    open_shift = None
    if is_pos_next_installed() and pos_profile:
        open_shift = frappe.db.get_value(
            "POS Opening Shift",
            {"user": frappe.session.user, "pos_profile": pos_profile, "status": "Open", "docstatus": 1},
            "name",
        )

    trip_doc = frappe.get_doc({
        "doctype": "Logistics Trip",
        "company": comp,
        "trip_type": trip_type,
        "vehicle": veh,
        "primary_driver": drv,
        "conductor": cond,
        "route": rte,
        "capacity_management_policy": policy,
        "pos_profile": pos_profile,
        "pos_opening_shift": open_shift,
        "seating_capacity": cap,
        "default_fare": fare,
        "status": "Planned",
        "passenger_trip_status": "Boarding",
        "ticketing_status": "Not Opened",
    }).insert(ignore_permissions=True)
    if cond:
        trip_doc.open_ticketing_shift(conductor=cond, pos_opening_shift=open_shift)
    trip_doc.reload()
    return trip_doc.name


@frappe.whitelist()
def resolve_passenger_fare(trip, boarding_stop=None, alighting_stop=None, passenger_category="Adult", fare_class="Standard"):
    """Automatically determine fare from route/schedule stop-to-stop rules or trip default."""
    trip_doc = frappe.get_doc("Logistics Trip", trip)
    if boarding_stop and alighting_stop and trip_doc.route:
        stops = _get_route_stops(trip_doc.route)
        seq_map = {s["location"]: s["seq"] for s in stops}
        if boarding_stop in seq_map and alighting_stop in seq_map and seq_map[boarding_stop] >= seq_map[alighting_stop]:
            frappe.throw(
                _("Invalid stop selection: boarding stop {0} must precede destination {1}.").format(
                    boarding_stop, alighting_stop
                )
            )
        # Look for exact stop-to-stop rule on linked schedule or any active schedule for this route
        rule_filters = {"boarding_stop": boarding_stop, "alighting_stop": alighting_stop}
        if trip_doc.passenger_schedule:
            rule_filters["parent"] = trip_doc.passenger_schedule
        fare = frappe.db.get_value("Passenger Fare Rule", rule_filters, "adult_fare")
        if not fare:
            schedules = frappe.get_all("Passenger Schedule", filters={"route": trip_doc.route}, pluck="name")
            if schedules:
                fare = frappe.db.get_value(
                    "Passenger Fare Rule",
                    {"parent": ["in", schedules], "boarding_stop": boarding_stop, "alighting_stop": alighting_stop},
                    "adult_fare",
                )
        if fare:
            return {"fare": flt(fare), "source": "Passenger Fare Rule"}
    return {"fare": flt(trip_doc.default_fare), "source": "Trip Default Fare"}


@frappe.whitelist()
def sell_passenger_tickets(
    trip,
    passenger_count=1,
    payment_method="Cash",
    fare_override=None,
    boarding_stop=None,
    alighting_stop=None,
    passenger_name=None,
    seat_number=None,
    discount_amount=0,
    idempotency_key=None,
    pos_profile=None,
    pos_opening_shift=None,
    passenger_category="Adult",
    fare_class="Standard",
):
    """Transaction-safe passenger ticket sale supporting VerityPOS (pos_next) and native mode."""
    passenger_count = int(passenger_count or 1)
    if passenger_count <= 0:
        frappe.throw(_("Number of passengers must be at least 1."))

    trip_doc = frappe.get_doc("Logistics Trip", trip)
    validate_feature_enabled("enable_passenger_transport", trip_doc.company, "Passenger Transportation")
    validate_feature_enabled("enable_passenger_ticketing", trip_doc.company, "Passenger Ticketing")

    settings = get_logistics_settings(trip_doc.company)
    user = frappe.session.user
    roles = set(frappe.get_roles(user))
    broad = {"System Manager", "Logistics Manager", "Passenger Transport Manager", "Ticketing Officer"}

    user_conductor = _get_conductor_for_user(user)
    if not (roles & broad) and "Conductor" in roles:
        if not user_conductor or (trip_doc.conductor and trip_doc.conductor != user_conductor):
            frappe.throw(_("You are not authorized to sell tickets for Trip {0}.").format(trip), frappe.PermissionError)

    resolved = resolve_passenger_fare(trip, boarding_stop=boarding_stop, alighting_stop=alighting_stop, passenger_category=passenger_category, fare_class=fare_class)
    approved_fare = flt(resolved["fare"])
    if fare_override is not None and flt(fare_override) != approved_fare:
        if not (roles & broad):
            frappe.throw(_("Conductors are not authorized to override approved fares."), frappe.PermissionError)
    unit_fare = flt(fare_override if fare_override is not None else approved_fare)
    if unit_fare <= 0:
        frappe.throw(_("Fare must be greater than zero."))

    if idempotency_key:
        existing_si = frappe.db.get_value(
            "Sales Invoice",
            {"po_no": idempotency_key, "logistics_trip": trip_doc.name, "docstatus": ["!=", 2]},
            "name",
        )
        if existing_si:
            existing_pb = frappe.db.get_value("Passenger Booking", {"sales_invoice": existing_si}, "name")
            return {"sales_invoice": existing_si, "passenger_booking": existing_pb, "idempotent": True}

    shift_name = trip_doc.active_ticketing_shift
    if not shift_name:
        shift_name = trip_doc.open_ticketing_shift(
            conductor=user_conductor or trip_doc.conductor,
            pos_opening_shift=pos_opening_shift or trip_doc.pos_opening_shift,
        )

    shift_status = frappe.db.get_value("Trip Ticketing Shift", shift_name, "status")
    if shift_status != "Open":
        frappe.throw(_("Ticketing Shift {0} is {1}. No further ticket sales permitted.").format(shift_name, shift_status))

    locked = frappe.db.sql(
        """
        SELECT seating_capacity, ticketing_status, capacity_management_policy
        FROM `tabLogistics Trip`
        WHERE name = %s
        FOR UPDATE
        """,
        trip_doc.name,
        as_dict=True,
    )[0]
    if locked.ticketing_status in ("Sold Out / Automatically Closed", "Manually Closed", "Cancelled"):
        frappe.throw(_("Ticketing for Trip {0} is closed ({1}).").format(trip_doc.name, locked.ticketing_status))

    cap = int(locked.seating_capacity or 0)
    policy = locked.capacity_management_policy or "Direct Route Auto-Close"
    if cap > 0 and policy != "Multi-Stop Segment Capacity":
        sold_now = int(
            frappe.db.sql(
                """
                SELECT COALESCE(SUM(COALESCE(passenger_count, 1)), 0)
                FROM `tabPassenger Booking`
                WHERE trip = %s AND status IN ('Confirmed', 'Boarded')
                """,
                trip_doc.name,
            )[0][0]
            or 0
        )
        if sold_now + passenger_count > cap:
            remaining = max(0, cap - sold_now)
            frappe.throw(
                _("Cannot sell {0} ticket(s): only {1} of {2} seats remain on Trip {3}.").format(
                    passenger_count, remaining, cap, trip_doc.name
                )
            )

    total_fare = flt(unit_fare * passenger_count, 2)
    net_amount = max(0.0, flt(total_fare - flt(discount_amount), 2))
    effective_profile = pos_profile or trip_doc.pos_profile or settings.get("default_pos_profile")

    si_name = None
    use_pos = bool(settings.get("enable_veritypos_ticketing")) or bool(effective_profile)
    if use_pos or payment_method != "Credit Account":
        si_name = _create_ticket_sales_invoice(
            trip_doc=trip_doc,
            shift_name=shift_name,
            conductor=user_conductor or trip_doc.conductor,
            passenger_count=passenger_count,
            unit_fare=unit_fare,
            discount_amount=flt(discount_amount),
            payment_method=payment_method,
            use_pos=use_pos,
            settings=settings,
            idempotency_key=idempotency_key,
            pos_profile=effective_profile,
            pos_opening_shift=pos_opening_shift,
        )

    pb = frappe.get_doc({
        "doctype": "Passenger Booking",
        "company": trip_doc.company,
        "schedule": trip_doc.passenger_schedule,
        "trip": trip_doc.name,
        "trip_ticketing_shift": shift_name,
        "conductor": user_conductor or trip_doc.conductor,
        "travel_date": nowdate(),
        "booking_type": "Commuter" if trip_doc.trip_type == "Commuter" else "Walk-In",
        "passenger_name": passenger_name or "Walk-In Passenger",
        "passenger_count": passenger_count,
        "passenger_category": passenger_category,
        "fare_class": fare_class,
        "seat_number": seat_number,
        "boarding_stop": boarding_stop,
        "alighting_stop": alighting_stop,
        "currency": trip_doc.currency or "USD",
        "fare_amount": total_fare,
        "discount_amount": flt(discount_amount),
        "payment_method": payment_method,
        "payment_status": "Paid" if si_name else "Unpaid",
        "status": "Boarded" if trip_doc.trip_type == "Commuter" else "Confirmed",
        "boarded": 1 if trip_doc.trip_type == "Commuter" else 0,
        "sales_invoice": si_name,
        "pos_profile": effective_profile,
        "pos_opening_shift": pos_opening_shift or trip_doc.pos_opening_shift,
        "issued_at": now_datetime(),
    })
    pb.insert(ignore_permissions=True)

    trip_doc.reload()
    if trip_doc.trip_type == "Commuter":
        frappe.get_doc({
            "doctype": "Passenger Boarding Event",
            "company": trip_doc.company,
            "trip": trip_doc.name,
            "passenger_booking": pb.name,
            "event_type": "Pickup",
            "event_datetime": now_datetime(),
            "stop_location": boarding_stop,
            "intended_destination": alighting_stop,
            "passenger_count": passenger_count,
            "onboard_after_event": trip_doc.current_onboard_passengers,
            "available_capacity_after_event": trip_doc.available_capacity,
            "conductor": user_conductor or trip_doc.conductor,
        }).insert(ignore_permissions=True)

    return {
        "passenger_booking": pb.name,
        "sales_invoice": si_name,
        "trip_ticketing_shift": shift_name,
        "tickets_sold": trip_doc.tickets_sold,
        "current_onboard_passengers": trip_doc.current_onboard_passengers,
        "total_passengers_transported": trip_doc.total_passengers_transported,
        "available_capacity": trip_doc.available_capacity,
        "ticketing_status": trip_doc.ticketing_status,
        "unit_fare": unit_fare,
        "net_amount": net_amount,
    }


@frappe.whitelist()
def record_passenger_dropoff(trip, passenger_count=1, alighting_stop=None, passenger_booking=None):
    """Record confirmed passenger drop-off / alighting and release capacity in multi-stop mode."""
    count = int(passenger_count or 1)
    if count <= 0:
        frappe.throw(_("Drop-off passenger count must be at least 1."))

    trip_doc = frappe.get_doc("Logistics Trip", trip)
    remaining_to_alight = count

    if passenger_booking:
        bookings = [frappe.get_doc("Passenger Booking", passenger_booking)]
    else:
        filters = {"trip": trip, "status": ["in", ["Confirmed", "Boarded"]]}
        if alighting_stop:
            filters["alighting_stop"] = alighting_stop
        bookings = [
            frappe.get_doc("Passenger Booking", n)
            for n in frappe.get_all("Passenger Booking", filters=filters, pluck="name", order_by="creation asc")
        ]
        if not bookings and alighting_stop:
            # Fallback to any active onboard bookings on this trip
            bookings = [
                frappe.get_doc("Passenger Booking", n)
                for n in frappe.get_all(
                    "Passenger Booking",
                    filters={"trip": trip, "status": ["in", ["Confirmed", "Boarded"]]},
                    pluck="name",
                    order_by="creation asc",
                )
            ]

    alighted_total = 0
    for pb in bookings:
        if remaining_to_alight <= 0:
            break
        not_yet = max(0, int(pb.passenger_count or 1) - int(pb.alighted_count or 0))
        if not_yet <= 0:
            continue
        take = min(not_yet, remaining_to_alight)
        pb.alighted_count = int(pb.alighted_count or 0) + take
        if pb.alighted_count >= int(pb.passenger_count or 1):
            pb.alighted = 1
        pb.save(ignore_permissions=True)
        remaining_to_alight -= take
        alighted_total += take

    if alighted_total <= 0:
        frappe.throw(_("No onboard passengers found to drop off on Trip {0}.").format(trip))

    trip_doc.reload()
    frappe.get_doc({
        "doctype": "Passenger Boarding Event",
        "company": trip_doc.company,
        "trip": trip_doc.name,
        "passenger_booking": passenger_booking or (bookings[0].name if bookings else None),
        "event_type": "Drop-off",
        "event_datetime": now_datetime(),
        "stop_location": alighting_stop,
        "passenger_count": alighted_total,
        "onboard_after_event": trip_doc.current_onboard_passengers,
        "available_capacity_after_event": trip_doc.available_capacity,
        "conductor": _get_conductor_for_user(frappe.session.user) or trip_doc.conductor,
    }).insert(ignore_permissions=True)

    return {
        "alighted": alighted_total,
        "current_onboard_passengers": trip_doc.current_onboard_passengers,
        "total_passengers_transported": trip_doc.total_passengers_transported,
        "available_capacity": trip_doc.available_capacity,
        "ticketing_status": trip_doc.ticketing_status,
    }


@frappe.whitelist()
def transition_passenger_trip(trip, action, route=None):
    """Execute passenger trip lifecycle transitions from VerityPOS."""
    trip_doc = frappe.get_doc("Logistics Trip", trip)
    if action == "depart":
        trip_doc.db_set("passenger_trip_status", "In Transit")
        trip_doc.db_set("status", "In Transit")
        trip_doc.db_set("actual_departure", now_datetime())
    elif action == "arrive":
        trip_doc.db_set("passenger_trip_status", "Arrived")
        trip_doc.db_set("status", "Arrived")
        trip_doc.db_set("actual_arrival", now_datetime())
    elif action == "complete":
        if trip_doc.active_ticketing_shift:
            s_status = frappe.db.get_value("Trip Ticketing Shift", trip_doc.active_ticketing_shift, "status")
            if s_status == "Open":
                frappe.get_doc("Trip Ticketing Shift", trip_doc.active_ticketing_shift).close_ticketing_shift(
                    reason="Trip completed", auto_sold_out=False
                )
        trip_doc.db_set("passenger_trip_status", "Completed")
        trip_doc.db_set("status", "Completed")
        if trip_doc.vehicle:
            frappe.db.set_value("Vehicle", trip_doc.vehicle, "operational_status", "Available")
        if trip_doc.primary_driver:
            frappe.db.set_value("Driver", trip_doc.primary_driver, "availability_status", "Available")
    elif action == "next_trip":
        new_name = trip_doc.start_next_trip(route=route)
        new_trip = frappe.get_doc("Logistics Trip", new_name)
        if new_trip.conductor:
            new_trip.open_ticketing_shift(conductor=new_trip.conductor, pos_opening_shift=trip_doc.pos_opening_shift)
        return {"next_trip": new_name}
    else:
        frappe.throw(_("Unknown trip action: {0}").format(action))
    trip_doc.reload()
    return {"status": trip_doc.status, "passenger_trip_status": trip_doc.passenger_trip_status, "ticketing_status": trip_doc.ticketing_status}


@frappe.whitelist()
def refund_passenger_ticket(passenger_booking, refund_amount=None):
    pb = frappe.get_doc("Passenger Booking", passenger_booking)
    return pb.cancel_and_refund(refund_amount=refund_amount)


@frappe.whitelist()
def create_conductor_day_end_settlement(
    company=None,
    conductor=None,
    actual_cash_counted=0,
    opening_cash_float=0,
    approved_cash_expenses=0,
    submit=0,
):
    """Consolidate all unsettled Trip Ticketing Shifts for the conductor into Conductor Daily Settlement."""
    cond = conductor or _get_conductor_for_user(frappe.session.user)
    if not cond:
        frappe.throw(_("No Conductor profile linked to user {0}.").format(frappe.session.user))
    comp = company or frappe.db.get_value("Driver", cond, "company")
    shifts = frappe.get_all(
        "Trip Ticketing Shift",
        filters={
            "company": comp,
            "conductor": cond,
            "conductor_settlement": ["is", "not set"],
        },
        pluck="name",
    )
    if not shifts:
        frappe.throw(_("No unsettled Trip Ticketing Shifts found for Conductor {0}.").format(cond))

    for sname in shifts:
        sdoc = frappe.get_doc("Trip Ticketing Shift", sname)
        if sdoc.status == "Open":
            sdoc.close_ticketing_shift(reason="Day-end conductor settlement", auto_sold_out=False)

    stl = frappe.get_doc({
        "doctype": "Conductor Daily Settlement",
        "company": comp,
        "settlement_date": nowdate(),
        "conductor": cond,
        "opening_cash_float": flt(opening_cash_float),
        "approved_cash_expenses": flt(approved_cash_expenses),
        "actual_cash_counted": flt(actual_cash_counted),
        "actual_cash_remitted": flt(actual_cash_counted),
        "shifts": [{"trip_ticketing_shift": s} for s in shifts],
    })
    stl.insert(ignore_permissions=True)
    if cint(submit):
        stl.submit()
    return {"settlement": stl.name, "status": stl.status, "expected_cash_remittance": stl.expected_cash_remittance}


def _create_ticket_sales_invoice(
    trip_doc,
    shift_name,
    conductor,
    passenger_count,
    unit_fare,
    discount_amount,
    payment_method,
    use_pos,
    settings,
    idempotency_key=None,
    pos_profile=None,
    pos_opening_shift=None,
):
    accounts = _get_company_accounts(trip_doc.company)
    item_code = None
    if pos_profile:
        item_code = frappe.db.get_value("POS Profile", pos_profile, "default_passenger_item")
    item_code = _get_or_create_service_item(item_code or accounts.passenger_item, "Passenger Fare Ticket", is_stock_item=0)

    customer = None
    if pos_profile:
        customer = frappe.db.get_value("POS Profile", pos_profile, "walk_in_passenger_customer")
    customer = customer or settings.get("walk_in_passenger_customer") or frappe.db.get_value(
        "Customer", {"customer_name": "Walk-In Passenger"}, "name"
    )
    if not customer:
        customer = frappe.get_doc({
            "doctype": "Customer",
            "customer_name": "Walk-In Passenger",
            "customer_type": "Individual",
            "customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "Individual",
            "territory": frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories",
        }).insert(ignore_permissions=True).name

    si_dict = {
        "doctype": "Sales Invoice",
        "company": trip_doc.company,
        "customer": customer,
        "posting_date": nowdate(),
        "currency": trip_doc.currency or frappe.get_cached_value("Company", trip_doc.company, "default_currency"),
        "cost_center": accounts.cost_center,
        "update_stock": 0,
        "logistics_trip": trip_doc.name,
        "logistics_vehicle": trip_doc.vehicle,
        "trip_ticketing_shift": shift_name,
        "logistics_conductor": conductor,
        "po_no": idempotency_key,
        "items": [
            {
                "item_code": item_code,
                "item_name": f"Passenger Fare - {trip_doc.route or trip_doc.name}",
                "qty": passenger_count,
                "rate": unit_fare,
                "income_account": accounts.passenger_income_account,
                "cost_center": accounts.cost_center,
            }
        ],
    }

    if flt(discount_amount) > 0:
        si_dict["discount_amount"] = flt(discount_amount)
        si_dict["apply_discount_on"] = "Grand Total"

    if use_pos:
        effective_profile = pos_profile or settings.get("default_pos_profile") or frappe.db.get_value(
            "POS Profile", {"company": trip_doc.company, "disabled": 0}, "name"
        )
        if not effective_profile:
            frappe.throw(
                _("VerityPOS Passenger Ticketing is enabled for {0}, but no active POS Profile is configured.").format(
                    trip_doc.company
                )
            )
        si_dict["is_pos"] = 1
        si_dict["pos_profile"] = effective_profile
        if is_pos_next_installed():
            open_pos_shift = pos_opening_shift or frappe.db.get_value(
                "POS Opening Shift",
                {"pos_profile": effective_profile, "status": "Open", "docstatus": 1},
                "name",
            )
            if open_pos_shift:
                si_dict["posa_pos_opening_shift"] = open_pos_shift
                frappe.db.set_value("Trip Ticketing Shift", shift_name, "pos_opening_shift", open_pos_shift)

        mop = payment_method if frappe.db.exists("Mode of Payment", payment_method) else (
            frappe.db.get_value("POS Payment Method", {"parent": effective_profile}, "mode_of_payment") or "Cash"
        )
        net_total = max(0.0, flt(unit_fare * passenger_count - flt(discount_amount), 2))
        if frappe.db.exists("Mode of Payment", mop):
            si_dict["payments"] = [{"mode_of_payment": mop, "amount": net_total}]

    si = frappe.get_doc(si_dict)
    si.insert(ignore_permissions=True)
    si.submit()
    return si.name


@frappe.whitelist()
def close_trip_ticketing(trip, reason="Manual early closure"):
    """Close the active Trip Ticketing Shift for a passenger trip."""
    shift_name = frappe.db.get_value("Logistics Trip", trip, "active_ticketing_shift")
    if not shift_name:
        frappe.throw(_("No active Trip Ticketing Shift found for Trip {0}.").format(trip))
    shift_doc = frappe.get_doc("Trip Ticketing Shift", shift_name)
    return shift_doc.close_ticketing_shift(reason=reason, auto_sold_out=False)


def _ensure_walk_in_customer():
    cust = frappe.db.get_value("Customer", {"customer_name": "Walk-In Passenger"}, "name")
    if cust:
        return cust
    return frappe.get_doc({
        "doctype": "Customer",
        "customer_name": "Walk-In Passenger",
        "customer_type": "Individual",
        "customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "Individual",
        "territory": frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories",
    }).insert(ignore_permissions=True).name


def _ensure_conductor_clearing_account(company):
    acc = frappe.db.get_value(
        "Account",
        {"company": company, "root_type": "Asset", "is_group": 0, "account_type": ["not in", ["Cash", "Bank"]]},
        "name",
    )
    if acc:
        return acc
    parent_ca = frappe.db.get_value("Account", {"company": company, "root_type": "Asset", "is_group": 1}, "name")
    if parent_ca:
        return frappe.get_doc({
            "doctype": "Account",
            "account_name": "Conductor Cash Clearing",
            "parent_account": parent_ca,
            "company": company,
            "root_type": "Asset",
        }).insert(ignore_permissions=True).name
    return None


def validate_pos_profile_doc(doc, method=None):
    """Enforce Passenger Ticketing POS rules and auto-fill non-stock company defaults."""
    if doc.get("pos_operational_mode") != "Passenger Ticketing POS":
        return

    if doc.get("default_passenger_item"):
        is_stock = frappe.db.get_value("Item", doc.default_passenger_item, "is_stock_item")
        if cint(is_stock):
            frappe.throw(
                _("Default Passenger Service Item ({0}) must be a non-stock service item.").format(
                    doc.default_passenger_item
                )
            )

    if doc.company:
        accounts = _get_company_accounts(doc.company)
        if not doc.get("default_passenger_item"):
            doc.default_passenger_item = _get_or_create_service_item(
                accounts.passenger_item, "Passenger Fare Ticket", is_stock_item=0
            )
        if not doc.get("walk_in_passenger_customer"):
            doc.walk_in_passenger_customer = (
                frappe.db.get_value("Logistics Company Settings", doc.company, "walk_in_passenger_customer")
                or _ensure_walk_in_customer()
            )
        if not doc.get("conductor_clearing_account"):
            doc.conductor_clearing_account = (
                accounts.conductor_clearing_account or _ensure_conductor_clearing_account(doc.company)
            )
        if not doc.get("income_account"):
            doc.income_account = accounts.passenger_income_account or frappe.db.get_value(
                "Account", {"company": doc.company, "root_type": "Income", "is_group": 0}, "name"
            )
        if not doc.get("cost_center"):
            doc.cost_center = accounts.cost_center or frappe.db.get_value(
                "Cost Center", {"company": doc.company, "is_group": 0}, "name"
            )
        if not doc.get("write_off_account"):
            doc.write_off_account = accounts.default_expense_account or frappe.db.get_value(
                "Account", {"company": doc.company, "root_type": "Expense", "is_group": 0}, "name"
            )
        if not doc.get("write_off_cost_center"):
            doc.write_off_cost_center = accounts.cost_center or frappe.db.get_value(
                "Cost Center", {"company": doc.company, "is_group": 0}, "name"
            )
        if not doc.get("currency"):
            doc.currency = frappe.get_cached_value("Company", doc.company, "default_currency")
        if not doc.get("payments") and frappe.db.exists("Mode of Payment", "Cash"):
            doc.append("payments", {"mode_of_payment": "Cash", "default": 1})

    # Ensure default vehicle/route are included in permitted tables when tables are populated
    perm_vehicles = [r.vehicle for r in (doc.get("permitted_vehicles") or []) if r.vehicle]
    if perm_vehicles and doc.get("default_vehicle") and doc.default_vehicle not in perm_vehicles:
        doc.append("permitted_vehicles", {"vehicle": doc.default_vehicle})

    perm_routes = [r.route for r in (doc.get("permitted_routes") or []) if r.route]
    if perm_routes and doc.get("default_route") and doc.default_route not in perm_routes:
        doc.append("permitted_routes", {"route": doc.default_route})


@frappe.whitelist()
def auto_configure_passenger_pos_defaults(company, pos_profile=None):
    """Safely populate missing Passenger POS defaults without overwriting valid configuration."""
    accounts = _get_company_accounts(company)
    item = _get_or_create_service_item(accounts.passenger_item, "Passenger Fare Ticket", is_stock_item=0)
    cust = _ensure_walk_in_customer()

    if frappe.db.exists("Logistics Company Settings", company):
        lcs = frappe.get_doc("Logistics Company Settings", company)
        if not lcs.default_passenger_item:
            lcs.default_passenger_item = item
        if not lcs.walk_in_passenger_customer:
            lcs.walk_in_passenger_customer = cust
        if not lcs.conductor_cash_clearing_account:
            lcs.conductor_cash_clearing_account = (
                accounts.conductor_clearing_account or _ensure_conductor_clearing_account(company)
            )
        lcs.save(ignore_permissions=True)

    if pos_profile and frappe.db.exists("POS Profile", pos_profile):
        prof = frappe.get_doc("POS Profile", pos_profile)
        prof.pos_operational_mode = "Passenger Ticketing POS"
        prof.save(ignore_permissions=True)
    return {"item": item, "customer": cust, "pos_profile": pos_profile}


@frappe.whitelist()
def check_passenger_pos_readiness(company, pos_profile=None):
    """Report any missing settings required for Passenger Ticketing POS."""
    missing = []
    if not frappe.db.exists("Logistics Company Settings", company):
        missing.append(_("Logistics Company Settings for {0}").format(company))
    else:
        lcs = frappe.get_doc("Logistics Company Settings", company)
        if not lcs.enable_passenger_transport:
            missing.append(_("Enable Passenger Transportation in Logistics Company Settings"))
        if not lcs.passenger_income_account and not lcs.default_income_account:
            missing.append(_("Passenger Income Account"))
        if not lcs.conductor_cash_clearing_account:
            missing.append(_("Conductor Cash Clearing Account"))

    if pos_profile and frappe.db.exists("POS Profile", pos_profile):
        prof = frappe.get_doc("POS Profile", pos_profile)
        if prof.get("pos_operational_mode") != "Passenger Ticketing POS":
            missing.append(_("POS Operational Mode must be Passenger Ticketing POS"))
        if not prof.get("default_passenger_item"):
            missing.append(_("Default Passenger Service Item"))
        if not prof.get("walk_in_passenger_customer"):
            missing.append(_("Walk-In Passenger Customer"))
        if not prof.get("payments"):
            missing.append(_("Accepted Modes of Payment"))
        if not prof.get("applicable_for_users"):
            missing.append(_("Authorised Users (POS Profile User)"))

    return {"ready": len(missing) == 0, "missing": missing}
