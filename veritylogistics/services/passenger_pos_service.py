import frappe
from frappe import _
from frappe.utils import flt, nowdate

from veritylogistics.services.finance_service import _get_company_accounts, _get_or_create_service_item
from veritylogistics.services.settings_service import get_logistics_settings, validate_feature_enabled


def is_pos_next_installed():
    return "pos_next" in frappe.get_installed_apps()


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


@frappe.whitelist()
def get_conductor_ticketing_context(company=None):
    """Return authorized active passenger trips and VerityPOS status for the current user."""
    user = frappe.session.user
    roles = set(frappe.get_roles(user))
    broad = {"System Manager", "Logistics Manager", "Passenger Transport Manager", "Ticketing Officer"}
    cond = _get_conductor_for_user(user)

    filters = {
        "trip_type": ["in", ["Passenger Scheduled", "Passenger Charter", "Commuter"]],
        "status": ["not in", ["Completed", "Closed", "Cancelled"]],
    }
    if company:
        filters["company"] = company
    if not (roles & broad) and "Conductor" in roles:
        if not cond:
            return {"trips": [], "conductor": None, "pos_next_installed": is_pos_next_installed()}
        filters["conductor"] = cond

    trips = frappe.get_all(
        "Logistics Trip",
        filters=filters,
        fields=[
            "name", "company", "vehicle", "route", "conductor", "primary_driver",
            "trip_type", "status", "passenger_trip_status", "ticketing_status",
            "seating_capacity", "tickets_sold", "available_capacity",
            "default_fare", "actual_ticket_sales", "active_ticketing_shift", "currency",
        ],
        order_by="modified desc",
        limit_page_length=50,
    )
    return {
        "trips": trips,
        "conductor": cond,
        "pos_next_installed": is_pos_next_installed(),
    }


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

    # Conductor authorization check
    user_conductor = _get_conductor_for_user(user)
    if not (roles & broad) and "Conductor" in roles:
        if not user_conductor or (trip_doc.conductor and trip_doc.conductor != user_conductor):
            frappe.throw(_("You are not authorized to sell tickets for Trip {0}.").format(trip), frappe.PermissionError)

    if fare_override is not None and flt(fare_override) != flt(trip_doc.default_fare):
        if not (roles & broad):
            frappe.throw(_("Conductors are not authorized to override approved fares."), frappe.PermissionError)

    # Idempotency check
    if idempotency_key:
        existing_si = frappe.db.get_value(
            "Sales Invoice",
            {"po_no": idempotency_key, "logistics_trip": trip_doc.name, "docstatus": ["!=", 2]},
            "name",
        )
        if existing_si:
            existing_pb = frappe.db.get_value("Passenger Booking", {"sales_invoice": existing_si}, "name")
            return {"sales_invoice": existing_si, "passenger_booking": existing_pb, "idempotent": True}

    # Ensure active ticketing shift exists & is open
    shift_name = trip_doc.active_ticketing_shift
    if not shift_name:
        shift_name = trip_doc.open_ticketing_shift(conductor=user_conductor or trip_doc.conductor)

    shift_status = frappe.db.get_value("Trip Ticketing Shift", shift_name, "status")
    if shift_status != "Open":
        frappe.throw(_("Ticketing Shift {0} is {1}. No further ticket sales permitted.").format(shift_name, shift_status))

    # Lock trip row to prevent concurrent overselling
    locked = frappe.db.sql(
        """
        SELECT seating_capacity, ticketing_status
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
    if cap > 0 and sold_now + passenger_count > cap:
        remaining = max(0, cap - sold_now)
        frappe.throw(
            _("Cannot sell {0} ticket(s): only {1} of {2} seats remain on Trip {3}.").format(
                passenger_count, remaining, cap, trip_doc.name
            )
        )

    unit_fare = flt(fare_override if fare_override is not None else trip_doc.default_fare)
    if unit_fare <= 0:
        frappe.throw(_("Fare must be greater than zero."))
    total_fare = flt(unit_fare * passenger_count, 2)
    net_amount = max(0.0, flt(total_fare - flt(discount_amount), 2))

    # Create Sales Invoice (VerityPOS mode if enabled, else standard non-stock Sales Invoice)
    si_name = None
    use_pos = bool(settings.get("enable_veritypos_ticketing"))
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
        "seat_number": seat_number,
        "boarding_stop": boarding_stop,
        "alighting_stop": alighting_stop,
        "currency": trip_doc.currency or "USD",
        "fare_amount": total_fare,
        "discount_amount": flt(discount_amount),
        "payment_method": payment_method,
        "payment_status": "Paid" if si_name else "Unpaid",
        "status": "Confirmed",
        "sales_invoice": si_name,
    })
    pb.insert(ignore_permissions=True)

    trip_doc.reload()
    return {
        "passenger_booking": pb.name,
        "sales_invoice": si_name,
        "trip_ticketing_shift": shift_name,
        "tickets_sold": trip_doc.tickets_sold,
        "available_capacity": trip_doc.available_capacity,
        "ticketing_status": trip_doc.ticketing_status,
        "net_amount": net_amount,
    }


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
):
    accounts = _get_company_accounts(trip_doc.company)
    item_code = _get_or_create_service_item(accounts.passenger_item, "Passenger Fare Ticket", is_stock_item=0)

    customer = settings.get("walk_in_passenger_customer") or frappe.db.get_value(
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
        pos_profile = settings.get("default_pos_profile") or frappe.db.get_value(
            "POS Profile", {"company": trip_doc.company, "disabled": 0}, "name"
        )
        if not pos_profile:
            frappe.throw(
                _("VerityPOS Passenger Ticketing is enabled for {0}, but no active POS Profile is configured.").format(
                    trip_doc.company
                )
            )
        si_dict["is_pos"] = 1
        si_dict["pos_profile"] = pos_profile
        if is_pos_next_installed():
            open_pos_shift = frappe.db.get_value(
                "POS Opening Shift",
                {"pos_profile": pos_profile, "status": "Open", "docstatus": 1},
                "name",
            )
            if open_pos_shift:
                si_dict["posa_pos_opening_shift"] = open_pos_shift
                frappe.db.set_value("Trip Ticketing Shift", shift_name, "pos_opening_shift", open_pos_shift)

        mop = payment_method if frappe.db.exists("Mode of Payment", payment_method) else (
            frappe.db.get_value("POS Payment Method", {"parent": pos_profile}, "mode_of_payment") or "Cash"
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
