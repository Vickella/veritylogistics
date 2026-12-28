import frappe
from frappe import _
from frappe.utils import flt, nowdate

from veritylogistics.services.settings_service import get_logistics_settings


def _get_or_create_service_item(item_code, item_name=None, is_stock_item=0):
    """Return an existing Item or create a standard transport service Item."""
    if item_code and frappe.db.exists("Item", item_code):
        return item_code
    name = item_code or "VL-TRANSPORT-SERVICE"
    if not frappe.db.exists("Item", name):
        item_group = frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "Services"
        doc = frappe.get_doc({
            "doctype": "Item",
            "item_code": name,
            "item_name": item_name or "Transport Service",
            "item_group": item_group,
            "stock_uom": "Nos",
            "is_stock_item": is_stock_item,
            "include_item_in_manufacturing": 0,
        })
        doc.insert(ignore_permissions=True)
    return name


def _get_or_create_clearing_account(company, account_name_prefix, root_type="Asset", account_type=""):
    """Find or create a non-Cash/non-Bank Current Asset clearing account for advances or conductor cash."""
    abbr = frappe.get_cached_value("Company", company, "abbr")
    target_name = f"{account_name_prefix} - {abbr}"
    if frappe.db.exists("Account", target_name):
        return target_name
    parent = (
        frappe.db.get_value("Account", {"company": company, "is_group": 1, "account_type": "Current Asset"}, "name")
        or frappe.db.get_value("Account", {"company": company, "is_group": 1, "root_type": root_type}, "name")
    )
    if not parent:
        return None
    acc = frappe.get_doc({
        "doctype": "Account",
        "account_name": account_name_prefix,
        "company": company,
        "parent_account": parent,
        "root_type": root_type,
        "account_type": account_type,
        "is_group": 0,
    })
    acc.insert(ignore_permissions=True)
    return acc.name


def _get_company_accounts(company):
    """Fetch default accounts from Logistics Company Settings or Company defaults."""
    settings = get_logistics_settings(company)
    comp_doc = frappe.get_cached_doc("Company", company)
    cost_center = (
        settings.get("default_cost_center")
        or comp_doc.cost_center
        or frappe.db.get_value("Cost Center", {"company": company, "is_group": 0}, "name")
    )
    advance_acc = settings.get("driver_advance_account") or _get_or_create_clearing_account(company, "Driver Advances")
    conductor_acc = settings.get("conductor_cash_clearing_account") or _get_or_create_clearing_account(company, "Conductor Cash Clearing")
    shortage_acc = settings.get("cash_shortage_account") or settings.get("default_expense_account") or comp_doc.default_expense_account

    return frappe._dict({
        "income_account": settings.get("default_income_account") or comp_doc.default_income_account,
        "passenger_income_account": settings.get("passenger_income_account") or settings.get("default_income_account") or comp_doc.default_income_account,
        "brokerage_income_account": settings.get("brokerage_income_account") or settings.get("default_income_account") or comp_doc.default_income_account,
        "expense_account": settings.get("default_expense_account") or comp_doc.default_expense_account,
        "fuel_expense_account": settings.get("fuel_expense_account") or settings.get("default_expense_account") or comp_doc.default_expense_account,
        "subcontractor_expense_account": settings.get("subcontractor_expense_account") or settings.get("default_expense_account") or comp_doc.default_expense_account,
        "advance_clearing_account": advance_acc,
        "conductor_cash_clearing_account": conductor_acc,
        "cash_shortage_account": shortage_acc,
        "cash_account": settings.get("default_cash_account") or comp_doc.default_cash_account,
        "bank_account": settings.get("default_bank_account") or comp_doc.default_bank_account,
        "cost_center": cost_center,
        "fuel_warehouse": settings.get("default_fuel_warehouse"),
        "service_item": settings.get("default_freight_item") or "VL-FREIGHT-SERVICE",
        "passenger_item": settings.get("default_passenger_item") or "VL-PASSENGER-FARE",
        "subcontract_item": settings.get("default_subcontract_item") or "VL-SUBCONTRACT-TRANSPORT",
    })


def create_sales_invoice_from_load(load_name, submit=False, amount=None):
    """Idempotently generate a Sales Invoice (full or partial) for a Transport Load."""
    load = frappe.get_doc("Transport Load", load_name)
    if load.billing_status == "Fully Billed" and load.sales_invoice:
        if frappe.db.exists("Sales Invoice", load.sales_invoice) and frappe.db.get_value("Sales Invoice", load.sales_invoice, "docstatus") != 2:
            return load.sales_invoice

    if not load.customer:
        frappe.throw(_("Customer is required to generate a Sales Invoice for Load {0}.").format(load.name))

    total_billable = flt(load.total_amount) or flt(load.agreed_rate)
    already_billed = flt(load.get("billed_amount"))
    inv_amount = flt(amount) if amount is not None else flt(total_billable - already_billed, 2)
    if inv_amount <= 0:
        frappe.throw(_("Billable amount must be greater than zero for Load {0}.").format(load.name))

    if amount is None:
        existing = frappe.db.get_value(
            "Sales Invoice",
            {"logistics_load": load.name, "docstatus": ["!=", 2]},
            "name",
        )
        if existing:
            frappe.db.set_value("Transport Load", load.name, "sales_invoice", existing)
            return existing

    accounts = _get_company_accounts(load.company)
    item_code = _get_or_create_service_item(accounts.service_item, "Freight Transport Service")

    si = frappe.get_doc({
        "doctype": "Sales Invoice",
        "company": load.company,
        "customer": load.customer,
        "posting_date": nowdate(),
        "currency": load.currency or frappe.get_cached_value("Company", load.company, "default_currency"),
        "conversion_rate": flt(load.exchange_rate) or 1.0,
        "cost_center": accounts.cost_center,
        "logistics_load": load.name,
        "logistics_booking": load.freight_booking,
        "logistics_trip": load.current_trip,
        "logistics_vehicle": load.assigned_vehicle,
        "items": [
            {
                "item_code": item_code,
                "item_name": f"Freight Transport: {load.cargo_description or load.name}",
                "description": f"Load {load.name} | {load.loading_location or ''} -> {load.delivery_location or ''}",
                "qty": 1,
                "rate": inv_amount,
                "income_account": accounts.income_account,
                "cost_center": accounts.cost_center,
            }
        ],
    })
    si.insert(ignore_permissions=True)
    if submit:
        si.submit()

    new_billed = flt(already_billed + (inv_amount if si.docstatus == 1 else 0), 2)
    b_status = "Not Billed"
    if si.docstatus == 1:
        b_status = "Fully Billed" if new_billed >= total_billable - 0.01 else "Partially Billed"

    frappe.db.set_value("Transport Load", load.name, {
        "sales_invoice": si.name,
        "billed_amount": new_billed,
        "billing_status": b_status,
    })
    return si.name


def create_charter_sales_invoice(trip_name, customer, amount, submit=False):
    """Idempotently create a Sales Invoice for a Charter / Institutional Passenger Trip."""
    trip = frappe.get_doc("Logistics Trip", trip_name)
    existing = frappe.db.get_value(
        "Sales Invoice",
        {"logistics_trip": trip.name, "customer": customer, "docstatus": ["!=", 2]},
        "name",
    )
    if existing:
        return existing

    accounts = _get_company_accounts(trip.company)
    item_code = _get_or_create_service_item(accounts.passenger_item, "Charter Transport Service", is_stock_item=0)
    si = frappe.get_doc({
        "doctype": "Sales Invoice",
        "company": trip.company,
        "customer": customer,
        "posting_date": nowdate(),
        "currency": trip.currency or frappe.get_cached_value("Company", trip.company, "default_currency"),
        "cost_center": accounts.cost_center,
        "update_stock": 0,
        "logistics_trip": trip.name,
        "logistics_vehicle": trip.vehicle,
        "items": [
            {
                "item_code": item_code,
                "item_name": f"Charter Transport - {trip.route or trip.name}",
                "qty": 1,
                "rate": flt(amount, 2),
                "income_account": accounts.passenger_income_account,
                "cost_center": accounts.cost_center,
            }
        ],
    })
    si.insert(ignore_permissions=True)
    if submit:
        si.submit()
    trip.db_set("total_revenue", flt(amount, 2))
    return si.name


def create_subcontractor_purchase_invoice(trip_name, submit=False):
    """Idempotently create a Purchase Invoice for an external transporter on a Logistics Trip."""
    trip = frappe.get_doc("Logistics Trip", trip_name)
    if not trip.external_transporter:
        frappe.throw(_("External Transporter is required on Trip {0} to create a Purchase Invoice.").format(trip.name))

    if trip.subcontractor_purchase_invoice:
        if frappe.db.exists("Purchase Invoice", trip.subcontractor_purchase_invoice) and frappe.db.get_value("Purchase Invoice", trip.subcontractor_purchase_invoice, "docstatus") != 2:
            return trip.subcontractor_purchase_invoice

    existing = frappe.db.get_value(
        "Purchase Invoice",
        {"logistics_trip": trip.name, "supplier": trip.external_transporter, "docstatus": ["!=", 2]},
        "name",
    )
    if existing:
        frappe.db.set_value("Logistics Trip", trip.name, "subcontractor_purchase_invoice", existing)
        return existing

    amount = flt(trip.subcontractor_agreed_cost)
    if amount <= 0:
        frappe.throw(_("Subcontractor Agreed Cost must be greater than zero."))

    accounts = _get_company_accounts(trip.company)
    item_code = _get_or_create_service_item(accounts.subcontract_item, "Subcontracted Transport Service")

    pi = frappe.get_doc({
        "doctype": "Purchase Invoice",
        "company": trip.company,
        "supplier": trip.external_transporter,
        "posting_date": nowdate(),
        "currency": trip.currency or frappe.get_cached_value("Company", trip.company, "default_currency"),
        "cost_center": accounts.cost_center,
        "logistics_trip": trip.name,
        "logistics_vehicle": trip.vehicle,
        "items": [
            {
                "item_code": item_code,
                "item_name": f"Subcontracted Transport - {trip.name}",
                "description": f"Trip {trip.name} | Route {trip.route or ''}",
                "qty": 1,
                "rate": amount,
                "expense_account": accounts.subcontractor_expense_account,
                "cost_center": accounts.cost_center,
            }
        ],
    })
    pi.insert(ignore_permissions=True)
    if submit:
        pi.submit()

    frappe.db.set_value("Logistics Trip", trip.name, "subcontractor_purchase_invoice", pi.name)
    return pi.name


def create_fuel_stock_entry(fuel_log_name):
    """Issue fuel from company fuel warehouse using ERPNext Stock Entry (Material Issue)."""
    fl_doc = frappe.get_doc("Fuel Log", fuel_log_name)
    if fl_doc.stock_entry and frappe.db.exists("Stock Entry", fl_doc.stock_entry):
        if frappe.db.get_value("Stock Entry", fl_doc.stock_entry, "docstatus") != 2:
            return fl_doc.stock_entry

    if not fl_doc.fuel_warehouse or not fl_doc.fuel_item:
        frappe.throw(_("Fuel Warehouse and Fuel Item are required for company tank fuel issue."))

    accounts = _get_company_accounts(fl_doc.company)
    se = frappe.get_doc({
        "doctype": "Stock Entry",
        "stock_entry_type": "Material Issue",
        "company": fl_doc.company,
        "posting_date": fl_doc.fuel_date or nowdate(),
        "logistics_trip": fl_doc.trip,
        "logistics_vehicle": fl_doc.vehicle,
        "items": [
            {
                "item_code": fl_doc.fuel_item,
                "qty": flt(fl_doc.quantity_litres),
                "s_warehouse": fl_doc.fuel_warehouse,
                "expense_account": accounts.fuel_expense_account,
                "cost_center": accounts.cost_center,
            }
        ],
    })
    se.insert(ignore_permissions=True)
    se.submit()
    frappe.db.set_value("Fuel Log", fl_doc.name, "stock_entry", se.name)
    return se.name


def create_driver_advance_journal(advance_name):
    """Post Driver Advance disbursement (Dr Advance Clearing, Cr Cash/Bank) without recognizing expense yet."""
    adv = frappe.get_doc("Driver Advance", advance_name)
    if adv.payment_journal_entry and frappe.db.exists("Journal Entry", adv.payment_journal_entry):
        if frappe.db.get_value("Journal Entry", adv.payment_journal_entry, "docstatus") != 2:
            return adv.payment_journal_entry

    accounts = _get_company_accounts(adv.company)
    credit_account = adv.payment_account or accounts.cash_account or accounts.bank_account
    advance_account = adv.advance_account or accounts.advance_clearing_account

    if not credit_account or not advance_account:
        frappe.throw(_("Payment Account and Driver Advance Clearing Account are required for Driver Advance."))

    adv_acc_type = frappe.db.get_value("Account", advance_account, "account_type")
    if adv_acc_type in ("Cash", "Bank"):
        frappe.throw(_("Driver Advance Clearing Account ({0}) cannot be a Cash or Bank account.").format(advance_account))

    amount = flt(adv.approved_amount or adv.requested_amount)
    if amount <= 0:
        frappe.throw(_("Advance amount must be greater than zero."))

    je = frappe.get_doc({
        "doctype": "Journal Entry",
        "voucher_type": "Journal Entry",
        "company": adv.company,
        "posting_date": adv.advance_date or nowdate(),
        "user_remark": f"Driver Advance {adv.name} issued to {adv.driver_name or adv.driver}",
        "logistics_trip": adv.trip,
        "accounts": [
            {
                "account": advance_account,
                "debit_in_account_currency": amount,
                "cost_center": accounts.cost_center,
            },
            {
                "account": credit_account,
                "credit_in_account_currency": amount,
                "cost_center": accounts.cost_center,
            },
        ],
    })
    je.insert(ignore_permissions=True)
    je.submit()
    frappe.db.set_value("Driver Advance", adv.name, {
        "payment_journal_entry": je.name,
        "paid_amount": amount,
        "outstanding_amount": amount,
        "status": "Paid",
    })
    return je.name


def settle_driver_advance_journal(advance_name):
    """Post Driver Advance settlement: Dr Expense(s) + Dr Cash (if returned), Cr Advance Clearing (+ Cr Cash if reimbursed)."""
    adv = frappe.get_doc("Driver Advance", advance_name)
    if adv.settlement_journal_entry and frappe.db.exists("Journal Entry", adv.settlement_journal_entry):
        if frappe.db.get_value("Journal Entry", adv.settlement_journal_entry, "docstatus") != 2:
            return adv.settlement_journal_entry

    accounts = _get_company_accounts(adv.company)
    advance_account = adv.advance_account or accounts.advance_clearing_account
    cash_account = adv.payment_account or accounts.cash_account or accounts.bank_account

    paid = flt(adv.paid_amount)
    accounted_expenses = flt(adv.total_expenses)
    cash_returned = flt(adv.cash_returned)
    reimbursed = flt(adv.reimbursed_amount)

    # Balance equation: accounted_expenses + cash_returned == paid + reimbursed
    if abs((accounted_expenses + cash_returned) - (paid + reimbursed)) > 0.01:
        frappe.throw(
            _("Settlement is unbalanced: Expenses ({0}) + Cash Returned ({1}) must equal Paid ({2}) + Reimbursed ({3}).").format(
                accounted_expenses, cash_returned, paid, reimbursed
            )
        )

    entries = []
    if accounted_expenses > 0:
        entries.append({
            "account": accounts.expense_account,
            "debit_in_account_currency": accounted_expenses,
            "cost_center": accounts.cost_center,
        })
    if cash_returned > 0:
        entries.append({
            "account": cash_account,
            "debit_in_account_currency": cash_returned,
            "cost_center": accounts.cost_center,
        })
    if paid > 0:
        entries.append({
            "account": advance_account,
            "credit_in_account_currency": paid,
            "cost_center": accounts.cost_center,
        })
    if reimbursed > 0:
        entries.append({
            "account": cash_account,
            "credit_in_account_currency": reimbursed,
            "cost_center": accounts.cost_center,
        })

    if not entries:
        return None

    je = frappe.get_doc({
        "doctype": "Journal Entry",
        "voucher_type": "Journal Entry",
        "company": adv.company,
        "posting_date": nowdate(),
        "user_remark": f"Driver Advance Settlement {adv.name}",
        "logistics_trip": adv.trip,
        "accounts": entries,
    })
    je.insert(ignore_permissions=True)
    je.submit()
    frappe.db.set_value("Driver Advance", adv.name, {
        "settlement_journal_entry": je.name,
        "outstanding_amount": 0,
        "status": "Settled",
    })
    return je.name


def allocate_trip_costs_to_loads(trip_name):
    """Allocate shared trip costs across loads on a trip using configured method so sum == total direct cost."""
    trip = frappe.get_doc("Logistics Trip", trip_name)
    if not trip.loads:
        return {}

    total_cost = flt(trip.total_direct_cost)
    method = trip.cost_allocation_method or "Weight"

    weights = []
    for row in trip.loads:
        load_doc = frappe.db.get_value(
            "Transport Load",
            row.transport_load,
            ["net_weight", "volume", "total_amount", "quantity"],
            as_dict=True,
        ) or {}
        if method == "Weight":
            val = flt(load_doc.get("net_weight")) or 1.0
        elif method == "Volume":
            val = flt(load_doc.get("volume")) or 1.0
        elif method == "Revenue":
            val = flt(load_doc.get("total_amount")) or 1.0
        elif method == "Quantity":
            val = flt(load_doc.get("quantity")) or 1.0
        else:
            val = 1.0
        weights.append((row, val))

    total_weight = sum(w for _, w in weights) or len(weights)
    allocated = {}
    running_sum = 0.0
    for idx, (row, w) in enumerate(weights):
        if idx == len(weights) - 1:
            share = flt(total_cost - running_sum, 2)
        else:
            share = flt(total_cost * (w / total_weight), 2)
            running_sum += share
        row.allocated_cost = share
        allocated[row.transport_load] = share
        frappe.db.set_value("Transport Load", row.transport_load, "allocated_trip_cost", share)

    return allocated


def on_sales_invoice_submit(doc, method=None):
    """Sync Transport Load billing status on Sales Invoice submit."""
    if doc.get("logistics_load") and frappe.db.exists("Transport Load", doc.logistics_load):
        frappe.db.set_value("Transport Load", doc.logistics_load, {
            "sales_invoice": doc.name,
            "billing_status": "Fully Billed",
        })


def create_subcontractor_purchase_order(trip_name, submit=False):
    """Idempotently create a Purchase Order for an external transporter on a Logistics Trip."""
    trip = frappe.get_doc("Logistics Trip", trip_name)
    if not trip.external_transporter:
        frappe.throw(_("External Transporter is required on Trip {0}.").format(trip.name))
    existing = frappe.db.get_value(
        "Purchase Order",
        {"logistics_trip": trip.name, "supplier": trip.external_transporter, "docstatus": ["!=", 2]},
        "name",
    )
    if existing:
        return existing
    amount = flt(trip.subcontractor_agreed_cost)
    if amount <= 0:
        frappe.throw(_("Subcontractor Agreed Cost must be greater than zero."))
    accounts = _get_company_accounts(trip.company)
    item_code = _get_or_create_service_item(accounts.subcontract_item, "Subcontracted Transport Service")
    po = frappe.get_doc({
        "doctype": "Purchase Order",
        "company": trip.company,
        "supplier": trip.external_transporter,
        "transaction_date": nowdate(),
        "schedule_date": nowdate(),
        "currency": trip.currency or frappe.get_cached_value("Company", trip.company, "default_currency"),
        "cost_center": accounts.cost_center,
        "logistics_trip": trip.name,
        "logistics_vehicle": trip.vehicle,
        "items": [
            {
                "item_code": item_code,
                "item_name": f"Subcontracted Transport - {trip.name}",
                "qty": 1,
                "rate": amount,
                "schedule_date": nowdate(),
                "expense_account": accounts.subcontractor_expense_account,
                "cost_center": accounts.cost_center,
            }
        ],
    })
    po.insert(ignore_permissions=True)
    if submit:
        po.submit()
    return po.name


def issue_maintenance_parts_stock_entry(job_name):
    """Issue spare parts consumed in a Fleet Maintenance Job via ERPNext Stock Entry (Material Issue)."""
    job = frappe.get_doc("Fleet Maintenance Job", job_name)
    if job.stock_entry and frappe.db.exists("Stock Entry", job.stock_entry):
        if frappe.db.get_value("Stock Entry", job.stock_entry, "docstatus") != 2:
            return job.stock_entry

    stock_items = [r for r in (job.parts or []) if r.warehouse and flt(r.qty) > 0]
    if not stock_items:
        return None

    accounts = _get_company_accounts(job.company)
    se = frappe.get_doc({
        "doctype": "Stock Entry",
        "stock_entry_type": "Material Issue",
        "company": job.company,
        "posting_date": nowdate(),
        "logistics_vehicle": job.vehicle,
        "items": [
            {
                "item_code": r.item_code,
                "qty": flt(r.qty),
                "s_warehouse": r.warehouse,
                "expense_account": accounts.expense_account,
                "cost_center": accounts.cost_center,
            }
            for r in stock_items
        ],
    })
    se.insert(ignore_permissions=True)
    se.submit()
    frappe.db.set_value("Fleet Maintenance Job", job.name, "stock_entry", se.name)
    return se.name


def create_maintenance_purchase_invoice(job_name, submit=False):
    """Create Purchase Invoice for external workshop maintenance cost."""
    job = frappe.get_doc("Fleet Maintenance Job", job_name)
    if job.purchase_invoice and frappe.db.exists("Purchase Invoice", job.purchase_invoice):
        if frappe.db.get_value("Purchase Invoice", job.purchase_invoice, "docstatus") != 2:
            return job.purchase_invoice
    if not job.external_workshop or flt(job.external_service_cost) <= 0:
        frappe.throw(_("External Workshop and External Service Cost are required."))
    accounts = _get_company_accounts(job.company)
    item_code = _get_or_create_service_item("VL-WORKSHOP-SERVICE", "Fleet Maintenance Service")
    pi = frappe.get_doc({
        "doctype": "Purchase Invoice",
        "company": job.company,
        "supplier": job.external_workshop,
        "posting_date": nowdate(),
        "currency": job.currency or frappe.get_cached_value("Company", job.company, "default_currency"),
        "cost_center": accounts.cost_center,
        "logistics_vehicle": job.vehicle,
        "items": [
            {
                "item_code": item_code,
                "item_name": f"Maintenance Job {job.name}",
                "qty": 1,
                "rate": flt(job.external_service_cost),
                "expense_account": accounts.expense_account,
                "cost_center": accounts.cost_center,
            }
        ],
    })
    pi.insert(ignore_permissions=True)
    if submit:
        pi.submit()
    frappe.db.set_value("Fleet Maintenance Job", job.name, "purchase_invoice", pi.name)
    return pi.name


def on_sales_invoice_cancel(doc, method=None):
    """Restore Transport Load billing status when Sales Invoice is cancelled."""
    if doc.get("logistics_load") and frappe.db.exists("Transport Load", doc.logistics_load):
        frappe.db.set_value("Transport Load", doc.logistics_load, {
            "sales_invoice": None,
            "billing_status": "Not Billed",
        })


def on_purchase_invoice_submit(doc, method=None):
    """Sync Trip subcontractor invoice link on Purchase Invoice submit."""
    if doc.get("logistics_trip") and frappe.db.exists("Logistics Trip", doc.logistics_trip):
        trip_transporter = frappe.db.get_value("Logistics Trip", doc.logistics_trip, "external_transporter")
        if trip_transporter and trip_transporter == doc.supplier:
            frappe.db.set_value("Logistics Trip", doc.logistics_trip, "subcontractor_purchase_invoice", doc.name)


def on_purchase_invoice_cancel(doc, method=None):
    """Clear Trip subcontractor invoice link on Purchase Invoice cancel."""
    if doc.get("logistics_trip") and frappe.db.exists("Logistics Trip", doc.logistics_trip):
        if frappe.db.get_value("Logistics Trip", doc.logistics_trip, "subcontractor_purchase_invoice") == doc.name:
            frappe.db.set_value("Logistics Trip", doc.logistics_trip, "subcontractor_purchase_invoice", None)


def post_conductor_settlement_journal(settlement_name):
    """Post balanced Journal Entry for Conductor Daily Settlement cash remittance, expenses, and shortages."""
    stl = frappe.get_doc("Conductor Daily Settlement", settlement_name)
    if stl.remittance_journal_entry and frappe.db.exists("Journal Entry", stl.remittance_journal_entry):
        if frappe.db.get_value("Journal Entry", stl.remittance_journal_entry, "docstatus") != 2:
            return stl.remittance_journal_entry

    accounts = _get_company_accounts(stl.company)
    cash_acc = accounts.cash_account or accounts.bank_account
    clearing_acc = accounts.conductor_cash_clearing_account
    shortage_acc = accounts.cash_shortage_account or accounts.expense_account
    exp_acc = accounts.expense_account

    total_expected_cash = flt(flt(stl.opening_cash_float) + flt(stl.expected_cash_collections) - flt(stl.interim_cash_remittances), 2)
    actual_remitted = flt(stl.actual_cash_remitted, 2)
    approved_exp = flt(stl.approved_cash_expenses, 2)
    shortage = flt(stl.cash_shortage, 2)
    overage = flt(stl.cash_overage, 2)

    entries = []
    if actual_remitted > 0:
        entries.append({"account": cash_acc, "debit_in_account_currency": actual_remitted, "cost_center": accounts.cost_center})
    if approved_exp > 0:
        entries.append({"account": exp_acc, "debit_in_account_currency": approved_exp, "cost_center": accounts.cost_center})
    if shortage > 0:
        entries.append({"account": shortage_acc, "debit_in_account_currency": shortage, "cost_center": accounts.cost_center})
    if total_expected_cash > 0:
        entries.append({"account": clearing_acc, "credit_in_account_currency": total_expected_cash, "cost_center": accounts.cost_center})
    if overage > 0:
        entries.append({"account": accounts.passenger_income_account, "credit_in_account_currency": overage, "cost_center": accounts.cost_center})

    if not entries:
        return None

    je = frappe.get_doc({
        "doctype": "Journal Entry",
        "voucher_type": "Journal Entry",
        "company": stl.company,
        "posting_date": stl.settlement_date or nowdate(),
        "user_remark": f"Conductor Daily Settlement {stl.name} ({stl.conductor_name or stl.conductor})",
        "accounts": entries,
    })
    je.insert(ignore_permissions=True)
    je.submit()
    frappe.db.set_value("Conductor Daily Settlement", stl.name, {
        "remittance_journal_entry": je.name,
        "status": "Settled",
    })
    return je.name


def _sync_load_payment_status_from_invoice(si_name):
    if not si_name or not frappe.db.exists("Sales Invoice", si_name):
        return
    si = frappe.db.get_value("Sales Invoice", si_name, ["grand_total", "outstanding_amount", "logistics_load"], as_dict=True)
    if not si or not si.logistics_load or not frappe.db.exists("Transport Load", si.logistics_load):
        return
    out = flt(si.outstanding_amount)
    gt = flt(si.grand_total)
    if out <= 0.01 and gt > 0:
        p_status = "Paid"
    elif out < gt:
        p_status = "Partly Paid"
    else:
        p_status = "Unpaid"
    frappe.db.set_value("Transport Load", si.logistics_load, "payment_status", p_status)


def on_payment_entry_submit(doc, method=None):
    """Sync linked Passenger Booking and Transport Load payment status based on actual outstanding balance."""
    for ref in doc.get("references") or []:
        if ref.reference_doctype == "Sales Invoice" and ref.reference_name:
            _sync_load_payment_status_from_invoice(ref.reference_name)
            outstanding = flt(frappe.db.get_value("Sales Invoice", ref.reference_name, "outstanding_amount"))
            if outstanding <= 0.01:
                pb_list = frappe.get_all("Passenger Booking", filters={"sales_invoice": ref.reference_name, "payment_status": "Unpaid"}, pluck="name")
                for pb_name in pb_list:
                    frappe.db.set_value("Passenger Booking", pb_name, "payment_status", "Paid")


def on_payment_entry_cancel(doc, method=None):
    """Restore Passenger Booking and Transport Load payment status if Payment Entry is cancelled."""
    for ref in doc.get("references") or []:
        if ref.reference_doctype == "Sales Invoice" and ref.reference_name:
            _sync_load_payment_status_from_invoice(ref.reference_name)
            outstanding = flt(frappe.db.get_value("Sales Invoice", ref.reference_name, "outstanding_amount"))
            if outstanding > 0:
                pb_list = frappe.get_all("Passenger Booking", filters={"sales_invoice": ref.reference_name, "payment_status": "Paid"}, pluck="name")
                for pb_name in pb_list:
                    frappe.db.set_value("Passenger Booking", pb_name, "payment_status", "Unpaid")


def on_stock_entry_submit(doc, method=None):
    """Sync Fuel Log stock entry reference."""
    pass


def on_stock_entry_cancel(doc, method=None):
    """Clear Fuel Log stock entry reference on Stock Entry cancel."""
    if doc.get("logistics_vehicle"):
        fuel_logs = frappe.get_all("Fuel Log", filters={"stock_entry": doc.name}, pluck="name")
        for fl_name in fuel_logs:
            frappe.db.set_value("Fuel Log", fl_name, "stock_entry", None)
