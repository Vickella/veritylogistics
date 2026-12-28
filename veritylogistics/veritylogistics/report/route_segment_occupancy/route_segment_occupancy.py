import frappe


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": "Trip", "fieldname": "trip", "fieldtype": "Link", "options": "Logistics Trip", "width": 140},
        {"label": "Route", "fieldname": "route", "fieldtype": "Link", "options": "Logistics Route", "width": 150},
        {"label": "Segment", "fieldname": "segment", "fieldtype": "Data", "width": 200},
        {"label": "Capacity", "fieldname": "capacity", "fieldtype": "Int", "width": 90},
        {"label": "Occupied", "fieldname": "occupied", "fieldtype": "Int", "width": 90},
        {"label": "Remaining", "fieldname": "remaining", "fieldtype": "Int", "width": 90},
    ]
    cond = {"trip_type": ["in", ["Passenger Scheduled", "Passenger Charter", "Commuter"]]}
    if filters.get("company"):
        cond["company"] = filters["company"]
    trips = frappe.get_all("Logistics Trip", filters=cond, fields=["name", "route", "seating_capacity"], limit_page_length=50)
    data = []
    for t in trips:
        if not t.route:
            continue
        route = frappe.get_cached_doc("Logistics Route", t.route)
        stops = [route.origin] + [s.location for s in sorted(route.stops or [], key=lambda x: x.stop_sequence) if s.location not in (route.origin, route.destination)] + [route.destination]
        stop_order = {loc: idx for idx, loc in enumerate(stops)}
        bookings = frappe.get_all(
            "Passenger Booking",
            filters={"trip": t.name, "status": ["in", ["Confirmed", "Boarded"]]},
            fields=["boarding_stop", "alighting_stop", "passenger_count", "alighted_count"],
        )
        cap = int(t.seating_capacity or 0)
        for seg in range(len(stops) - 1):
            occ = 0
            for b in bookings:
                active = max(0, int(b.passenger_count or 1) - int(b.alighted_count or 0))
                rb = stop_order.get(b.boarding_stop, 0)
                ra = stop_order.get(b.alighting_stop, len(stops) - 1)
                if rb <= seg < ra:
                    occ += active
            data.append({
                "trip": t.name,
                "route": t.route,
                "segment": f"{stops[seg]} -> {stops[seg+1]}",
                "capacity": cap,
                "occupied": occ,
                "remaining": max(0, cap - occ),
            })
    return columns, data
