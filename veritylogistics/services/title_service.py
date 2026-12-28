"""Generate human-readable descriptive titles for VerityLogistics transactional DocTypes."""


def _fmt_date(val):
    return str(val)[:10] if val else ""


def set_human_readable_title(doc, method=None):
    """Populate `title` field on VerityLogistics transactions for Link & List readability."""
    if not doc.meta.has_field("title"):
        return

    dt = doc.doctype
    title = None
    if dt == "Logistics Trip":
        route = f"{doc.get('origin') or ''} -> {doc.get('destination') or ''}".strip(" ->")
        veh = doc.get("vehicle") or doc.get("external_transporter") or "Trip"
        title = f"{veh}: {route} ({_fmt_date(doc.get('trip_date'))})".strip()
    elif dt == "Freight Booking":
        party = doc.get("customer") or ("Internal" if doc.get("is_internal_operation") else "Booking")
        dest = doc.get("delivery_location") or ""
        cargo = (doc.get("cargo_description") or "")[:40]
        title = f"{party} — {cargo or dest} ({_fmt_date(doc.get('booking_date'))})".strip()
    elif dt == "Fuel Log":
        title = f"{doc.get('vehicle') or 'Vehicle'} — {doc.get('quantity_litres') or 0}L {doc.get('fuel_type') or 'Fuel'} ({_fmt_date(doc.get('fuel_date'))})"
    elif dt == "Fleet Maintenance Job":
        title = f"{doc.get('vehicle') or 'Vehicle'} — {doc.get('maintenance_type') or 'Maintenance'} ({_fmt_date(doc.get('scheduled_date'))})"
    elif dt == "Transport Load":
        title = f"{doc.get('vehicle') or 'Load'}: {doc.get('origin') or ''} -> {doc.get('destination') or ''}".strip()
    elif dt == "Proof of Delivery":
        title = f"POD: {doc.get('trip') or doc.get('load') or ''} — {doc.get('receiver_name') or 'Delivered'}".strip()
    elif dt == "Driver Advance":
        title = f"{doc.get('driver_name') or doc.get('driver') or 'Driver'} — {doc.get('amount') or 0} ({_fmt_date(doc.get('advance_date'))})"
    elif dt == "Transport Expense":
        title = f"{doc.get('vehicle') or doc.get('trip') or 'Expense'} — {doc.get('expense_type') or ''} ({_fmt_date(doc.get('expense_date'))})"
    elif dt == "Vehicle Inspection":
        title = f"{doc.get('vehicle') or 'Vehicle'} Inspection ({_fmt_date(doc.get('inspection_date'))})"
    elif dt == "Logistics Incident":
        title = f"{doc.get('vehicle') or 'Incident'} — {doc.get('incident_type') or ''} ({_fmt_date(doc.get('incident_date'))})"
    elif dt == "Compliance Document":
        title = f"{doc.get('document_type') or 'Document'} — {doc.get('vehicle') or doc.get('driver') or ''}".strip(" —")
    elif dt == "Tyre Movement Log":
        title = f"{doc.get('tyre') or 'Tyre'} — {doc.get('movement_type') or ''} ({doc.get('vehicle') or ''})"
    elif dt == "Passenger Booking":
        title = f"{doc.get('passenger_name') or 'Passenger'} — {doc.get('trip') or doc.get('route') or ''}"
    elif dt == "Commuter Daily Shift":
        title = f"{doc.get('vehicle') or 'Shift'} ({_fmt_date(doc.get('shift_date'))})"
    elif dt == "Trip Ticketing Shift":
        title = f"{doc.get('vehicle') or doc.get('trip') or 'Ticketing'} ({_fmt_date(doc.get('shift_date'))})"
    elif dt == "Conductor Daily Settlement":
        title = f"{doc.get('conductor') or 'Conductor'} — {doc.get('vehicle') or ''} ({_fmt_date(doc.get('settlement_date'))})"
    elif dt == "Transport Contract":
        title = f"{doc.get('customer') or 'Contract'} — {doc.get('contract_type') or ''}".strip(" —")

    if title:
        doc.title = title[:140]
