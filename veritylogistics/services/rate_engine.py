import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

STANDARD_UOM_FACTORS = {
    ("Kilogram", "Tonne"): 0.001,
    ("Tonne", "Kilogram"): 1000.0,
    ("Kg", "Tonne"): 0.001,
    ("Tonne", "Kg"): 1000.0,
    ("Meter", "Kilometre"): 0.001,
    ("Kilometre", "Meter"): 1000.0,
    ("Litre", "Cubic Meter"): 0.001,
    ("Cubic Meter", "Litre"): 1000.0,
}


def convert_uom_value(value, from_uom, to_uom):
    """Convert value between compatible UOMs using ERPNext conversion factors or standard fallbacks."""
    val = flt(value)
    if not from_uom or not to_uom or from_uom == to_uom:
        return val

    if (from_uom, to_uom) in STANDARD_UOM_FACTORS:
        return val * STANDARD_UOM_FACTORS[(from_uom, to_uom)]

    factor = frappe.db.get_value(
        "UOM Conversion Factor",
        {"from_uom": from_uom, "to_uom": to_uom},
        "value",
    )
    if factor:
        return val * flt(factor)

    reverse_factor = frappe.db.get_value(
        "UOM Conversion Factor",
        {"from_uom": to_uom, "to_uom": from_uom},
        "value",
    )
    if reverse_factor:
        return val / flt(reverse_factor)

    frappe.throw(_("No UOM Conversion Factor found from {0} to {1}.").format(from_uom, to_uom))


def find_applicable_rate_policy(
    company=None,
    customer=None,
    route=None,
    vehicle_type=None,
    cargo_category=None,
    pricing_basis=None,
    posting_date=None,
):
    """Select the highest-priority active Transport Rate Policy matching the criteria."""
    if not frappe.db.exists("DocType", "Transport Rate Policy"):
        return None
    p_date = getdate(posting_date or nowdate())
    filters = {"is_active": 1}
    if company:
        filters["company"] = ["in", [company, "", None]]
    policies = frappe.get_all(
        "Transport Rate Policy",
        filters=filters,
        fields=[
            "name",
            "policy_name",
            "company",
            "customer",
            "route",
            "vehicle_type",
            "cargo_category",
            "pricing_basis",
            "rate",
            "rate_uom",
            "currency",
            "minimum_charge",
            "discount_percent",
            "effective_from",
            "effective_to",
            "priority",
        ],
        order_by="priority desc, modified desc",
    )

    best = None
    best_score = -1
    for p in policies:
        if p.effective_from and getdate(p.effective_from) > p_date:
            continue
        if p.effective_to and getdate(p.effective_to) < p_date:
            continue
        if p.customer and customer and p.customer != customer:
            continue
        if p.customer and not customer:
            continue
        if p.route and route and p.route != route:
            continue
        if p.route and not route:
            continue
        if p.vehicle_type and vehicle_type and p.vehicle_type != vehicle_type:
            continue
        if p.cargo_category and cargo_category and p.cargo_category != cargo_category:
            continue
        if pricing_basis and p.pricing_basis != pricing_basis:
            continue

        score = (
            (8 if p.customer and p.customer == customer else 0)
            + (4 if p.route and p.route == route else 0)
            + (2 if p.vehicle_type and p.vehicle_type == vehicle_type else 0)
            + (1 if p.cargo_category and p.cargo_category == cargo_category else 0)
        )
        if score > best_score:
            best_score = score
            best = p
    return best


@frappe.whitelist()
def calculate_transport_rate(
    pricing_basis,
    rate=0,
    rate_uom=None,
    weight=0,
    weight_uom="Tonne",
    quantity=0,
    volume=0,
    packages=0,
    containers=0,
    distance_km=0,
    hours=0,
    days=0,
    passengers=0,
    minimum_charge=0,
    discount_percent=0,
    additional_charges=0,
    currency="USD",
    rate_policy=None,
):
    """Calculate transport charges with UOM conversion, minimum charge, discount, and transparent breakdown."""
    if rate_policy and frappe.db.exists("Transport Rate Policy", rate_policy):
        p = frappe.get_doc("Transport Rate Policy", rate_policy)
        pricing_basis = pricing_basis or p.pricing_basis
        rate = flt(rate) or flt(p.rate)
        rate_uom = rate_uom or p.rate_uom
        minimum_charge = flt(minimum_charge) or flt(p.minimum_charge)
        discount_percent = flt(discount_percent) or flt(p.discount_percent)
        currency = currency or p.currency

    rate = flt(rate)
    basis_qty = 1.0

    if pricing_basis in ("Fixed per Trip", "Fixed per Load", "Vehicle Type"):
        basis_qty = 1.0
    elif pricing_basis in ("Weight", "Tonnage", "Loaded Weight", "Delivered Weight"):
        target_uom = rate_uom or ("Tonne" if pricing_basis == "Tonnage" else weight_uom or "Tonne")
        basis_qty = convert_uom_value(weight, weight_uom or "Tonne", target_uom)
    elif pricing_basis == "Quantity":
        basis_qty = flt(quantity)
    elif pricing_basis == "Volume":
        basis_qty = flt(volume)
    elif pricing_basis == "Packages":
        basis_qty = flt(packages)
    elif pricing_basis == "Containers":
        basis_qty = flt(containers)
    elif pricing_basis == "Distance":
        basis_qty = flt(distance_km)
    elif pricing_basis == "Weight x Distance":
        w_tonnes = convert_uom_value(weight, weight_uom or "Tonne", rate_uom or "Tonne")
        basis_qty = w_tonnes * flt(distance_km)
    elif pricing_basis == "Hourly":
        basis_qty = flt(hours)
    elif pricing_basis == "Daily":
        basis_qty = flt(days)
    elif pricing_basis == "Passenger Fare":
        basis_qty = flt(passengers) or 1.0

    gross_freight = flt(basis_qty * rate, 2)
    discount_amount = flt(gross_freight * (flt(discount_percent) / 100.0), 2) if flt(discount_percent) > 0 else 0.0
    net_freight = flt(gross_freight - discount_amount, 2)

    applied_minimum = False
    if flt(minimum_charge) > 0 and net_freight < flt(minimum_charge):
        net_freight = flt(minimum_charge, 2)
        applied_minimum = True

    surcharges = flt(additional_charges, 2)
    total_before_tax = flt(net_freight + surcharges, 2)

    breakdown = (
        f"Basis: {pricing_basis} | Qty: {flt(basis_qty, 3)} | Rate: {currency} {flt(rate, 2)} | "
        f"Freight: {currency} {net_freight}"
        + (" (Min Charge Applied)" if applied_minimum else "")
        + (f" | Additional Charges: {currency} {surcharges}" if surcharges else "")
        + f" | Total Before Tax: {currency} {total_before_tax}"
    )

    return {
        "pricing_basis": pricing_basis,
        "basis_quantity": flt(basis_qty, 4),
        "rate": rate,
        "gross_freight": gross_freight,
        "discount_amount": discount_amount,
        "base_freight_charge": net_freight,
        "additional_charges": surcharges,
        "total_before_tax": total_before_tax,
        "applied_minimum": applied_minimum,
        "breakdown": breakdown,
    }
