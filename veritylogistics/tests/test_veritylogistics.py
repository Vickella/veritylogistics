import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, nowdate, now_datetime

from veritylogistics.services.rate_engine import calculate_transport_rate, convert_uom_value
from veritylogistics.services.settings_service import validate_feature_enabled


def _ensure_erpnext_basics():
    frappe.db.set_default("currency", "USD")
    if not frappe.db.exists("UOM", "Nos"):
        frappe.get_doc({"doctype": "UOM", "uom_name": "Nos"}).insert(ignore_permissions=True)
    if not frappe.db.exists("Warehouse Type", "Transit"):
        frappe.get_doc({"doctype": "Warehouse Type", "name": "Transit"}).insert(ignore_permissions=True)
    if not frappe.db.exists("Customer Group", "Commercial"):
        frappe.get_doc({"doctype": "Customer Group", "customer_group_name": "Commercial", "is_group": 0}).insert(ignore_permissions=True)
    if not frappe.db.exists("Supplier Group", "Services"):
        frappe.get_doc({"doctype": "Supplier Group", "supplier_group_name": "Services", "is_group": 0}).insert(ignore_permissions=True)
    if not frappe.db.exists("Territory", "All Territories"):
        frappe.get_doc({"doctype": "Territory", "territory_name": "All Territories", "is_group": 0}).insert(ignore_permissions=True)
    if not frappe.db.exists("Item Group", "Services"):
        frappe.get_doc({"doctype": "Item Group", "item_group_name": "Services", "is_group": 0}).insert(ignore_permissions=True)
    if not frappe.db.exists("Fiscal Year", "2026"):
        frappe.get_doc({
            "doctype": "Fiscal Year",
            "year": "2026",
            "year_start_date": "2026-01-01",
            "year_end_date": "2026-12-31",
        }).insert(ignore_permissions=True)
    if not frappe.db.exists("Price List", "Standard Selling"):
        frappe.get_doc({
            "doctype": "Price List",
            "price_list_name": "Standard Selling",
            "currency": "USD",
            "selling": 1,
            "enabled": 1,
        }).insert(ignore_permissions=True)
    if not frappe.db.exists("Price List", "Standard Buying"):
        frappe.get_doc({
            "doctype": "Price List",
            "price_list_name": "Standard Buying",
            "currency": "USD",
            "buying": 1,
            "enabled": 1,
        }).insert(ignore_permissions=True)
    frappe.db.set_single_value("Selling Settings", "selling_price_list", "Standard Selling")
    frappe.db.set_single_value("Buying Settings", "buying_price_list", "Standard Buying")


def _ensure_company(company_name, abbr, currency="USD"):
    if frappe.db.exists("Company", company_name):
        return company_name
    doc = frappe.get_doc({
        "doctype": "Company",
        "company_name": company_name,
        "abbr": abbr,
        "default_currency": currency,
        "country": "Zimbabwe",
        "create_chart_of_accounts_based_on": "Standard Template",
        "chart_of_accounts": "Standard",
    })
    doc.insert(ignore_permissions=True)
    return doc.name


def _get_account(company, account_type=None, root_type=None, is_group=0):
    filters = {"company": company, "is_group": is_group}
    if account_type:
        filters["account_type"] = account_type
    if root_type:
        filters["root_type"] = root_type
    return frappe.db.get_value("Account", filters, "name")


def _ensure_logistics_company_settings(company, **kwargs):
    if frappe.db.exists("Logistics Company Settings", company):
        doc = frappe.get_doc("Logistics Company Settings", company)
    else:
        doc = frappe.new_doc("Logistics Company Settings")
        doc.company = company

    doc.default_income_account = doc.default_income_account or _get_account(company, root_type="Income")
    doc.passenger_income_account = doc.passenger_income_account or doc.default_income_account
    doc.default_expense_account = doc.default_expense_account or _get_account(company, root_type="Expense")
    doc.fuel_expense_account = doc.fuel_expense_account or doc.default_expense_account
    doc.subcontractor_expense_account = doc.subcontractor_expense_account or doc.default_expense_account
    doc.default_cash_account = doc.default_cash_account or _get_account(company, account_type="Cash")
    doc.default_bank_account = doc.default_bank_account or _get_account(company, account_type="Bank")
    from veritylogistics.services.finance_service import _get_or_create_clearing_account
    doc.driver_advance_account = _get_or_create_clearing_account(company, "Driver Advances")
    doc.conductor_cash_clearing_account = _get_or_create_clearing_account(company, "Conductor Cash Clearing")
    pax_default = kwargs.get("enable_passenger_transport", 1)
    doc.enable_freight_transport = kwargs.get("enable_freight_transport", 1)
    doc.enable_scheduled_passenger = kwargs.get("enable_scheduled_passenger", pax_default)
    doc.enable_commuter_transport = kwargs.get("enable_commuter_transport", pax_default)
    doc.enable_charter_transport = kwargs.get("enable_charter_transport", pax_default)
    doc.enable_subcontracted_transport = kwargs.get("enable_subcontracted_transport", 1)
    cc = frappe.db.get_value("Cost Center", {"company": company, "is_group": 0}, "name")
    if not cc:
        comp_doc = frappe.get_doc("Company", company)
        comp_doc.create_default_cost_center()
        cc = frappe.db.get_value("Cost Center", {"company": company, "is_group": 0}, "name")
    if not frappe.db.get_value("Company", company, "stock_received_but_not_billed"):
        srnb = _get_account(company, account_type="Stock Received But Not Billed") or _get_account(company, root_type="Liability") or _get_account(company, root_type="Expense")
        if srnb:
            frappe.db.set_value("Company", company, "stock_received_but_not_billed", srnb)
    if not frappe.db.get_value("Company", company, "round_off_account"):
        exp_acc = _get_account(company, root_type="Expense")
        if exp_acc:
            frappe.db.set_value("Company", company, {
                "round_off_account": exp_acc,
                "round_off_cost_center": cc,
                "write_off_account": exp_acc,
            })
    doc.default_cost_center = cc

    for k, v in kwargs.items():
        setattr(doc, k, v)
    doc.save(ignore_permissions=True)
    return doc


def _ensure_customer(name):
    if frappe.db.exists("Customer", {"customer_name": name}):
        return frappe.db.get_value("Customer", {"customer_name": name}, "name")
    c = frappe.get_doc({
        "doctype": "Customer",
        "customer_name": name,
        "customer_type": "Company",
        "customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "Commercial",
        "territory": frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories",
    })
    c.insert(ignore_permissions=True)
    return c.name


def _ensure_supplier(name, is_transporter=1):
    if frappe.db.exists("Supplier", {"supplier_name": name}):
        return frappe.db.get_value("Supplier", {"supplier_name": name}, "name")
    s = frappe.get_doc({
        "doctype": "Supplier",
        "supplier_name": name,
        "supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}, "name") or "Services",
        "is_external_transporter": is_transporter,
    })
    s.insert(ignore_permissions=True)
    return s.name


def _ensure_location(name, loc_type="Loading Point"):
    if frappe.db.exists("Logistics Location", name):
        return name
    return frappe.get_doc({
        "doctype": "Logistics Location",
        "location_name": name,
        "location_type": loc_type,
        "city": name,
    }).insert(ignore_permissions=True).name


def _ensure_route(name, origin, destination, distance=300):
    if frappe.db.exists("Logistics Route", name):
        return name
    return frappe.get_doc({
        "doctype": "Logistics Route",
        "route_name": name,
        "origin": origin,
        "destination": destination,
        "planned_distance_km": distance,
    }).insert(ignore_permissions=True).name


def _ensure_vehicle(plate, company, vtype="Truck", ownership="Company Owned", capacity=35, seating=0, transporter=None):
    if frappe.db.exists("Vehicle", plate):
        frappe.db.set_value("Vehicle", plate, {
            "operational_status": "Available",
            "maintenance_status": "Operational",
            "is_active": 1,
        })
        return plate
    v = frappe.get_doc({
        "doctype": "Vehicle",
        "license_plate": plate,
        "make": "Scania",
        "model": "R500",
        "last_odometer": 10000,
        "uom": "Kilometre",
        "fuel_type": "Diesel",
        "vehicle_type": vtype,
        "ownership_type": ownership,
        "company": company,
        "external_transporter": transporter,
        "load_capacity_weight": capacity,
        "load_capacity_uom": "Tonne",
        "seating_capacity": seating,
        "fuel_tank_capacity": 600,
        "expected_fuel_consumption": 3.0,
        "operational_status": "Available",
        "maintenance_status": "Operational",
        "is_active": 1,
    })
    v.insert(ignore_permissions=True)
    return v.name


def _ensure_driver(full_name, company, license_no="DL-1001"):
    existing = frappe.db.get_value("Driver", {"full_name": full_name}, "name")
    if existing:
        frappe.db.set_value("Driver", existing, {
            "status": "Active",
            "availability_status": "Available",
            "expiry_date": add_days(nowdate(), 365),
        })
        return existing
    d = frappe.get_doc({
        "doctype": "Driver",
        "full_name": full_name,
        "status": "Active",
        "company": company,
        "driver_type": "Employee Driver",
        "availability_status": "Available",
        "license_number": license_no,
        "expiry_date": add_days(nowdate(), 365),
    })
    d.insert(ignore_permissions=True)
    return d.name


class TestVerityLogistics(FrappeTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        frappe.db.sql("DELETE FROM `tabLogistics Trip` WHERE company IN ('Verity Freight Co', 'Verity Mine Fleet Co')")
        frappe.db.sql("DELETE FROM `tabCompliance Document` WHERE company IN ('Verity Freight Co', 'Verity Mine Fleet Co')")
        _ensure_erpnext_basics()
        cls.company = _ensure_company("Verity Freight Co", "VFC", "USD")
        cls.mine_company = _ensure_company("Verity Mine Fleet Co", "VMF", "USD")
        _ensure_logistics_company_settings(cls.company)
        _ensure_logistics_company_settings(
            cls.mine_company,
            enable_passenger_transport=0,
            enable_passenger_ticketing=0,
            enable_freight_transport=0,
            enable_internal_transport=1,
        )
        cls.loc_harare = _ensure_location("Harare Depot", "Depot")
        cls.loc_beira = _ensure_location("Beira Port", "Delivery Point")
        cls.loc_bulawayo = _ensure_location("Bulawayo Terminal", "Terminal")
        cls.route_hb = _ensure_route("Harare - Beira", cls.loc_harare, cls.loc_beira, 580)
        cls.route_hby = _ensure_route("Harare - Bulawayo", cls.loc_harare, cls.loc_bulawayo, 440)
        cls.cust_a = _ensure_customer("ZimChrome Mining Ltd")
        cls.cust_b = _ensure_customer("AgriBulk Traders")
        cls.transporter = _ensure_supplier("SwiftHaul Subcontractors", is_transporter=1)

    def test_01_rate_engine_and_uom_conversion(self):
        self.assertAlmostEqual(convert_uom_value(30000, "Kilogram", "Tonne"), 30.0)
        res = calculate_transport_rate(
            pricing_basis="Tonnage",
            rate=85,
            weight=30,
            weight_uom="Tonne",
            additional_charges=100,
            currency="USD",
        )
        self.assertEqual(res["base_freight_charge"], 2550.0)
        self.assertEqual(res["total_before_tax"], 2650.0)

    def test_02_scenario_a_owned_truck_e2e_and_reconciliation(self):
        veh = _ensure_vehicle("VFC-TRK-001", self.company, "Truck", "Company Owned", capacity=35)
        drv = _ensure_driver("Tinashe Moyo", self.company, "DL-VFC-001")

        # 1. Booking (30t @ $85 + $100 = $2,650)
        bkg = frappe.get_doc({
            "doctype": "Freight Booking",
            "company": self.company,
            "customer": self.cust_a,
            "booking_date": nowdate(),
            "route": self.route_hb,
            "loading_location": self.loc_harare,
            "delivery_location": self.loc_beira,
            "pricing_basis": "Tonnage",
            "currency": "USD",
            "agreed_rate": 85,
            "additional_charges": 100,
            "items": [{"cargo_description": "Chrome Concentrate", "cargo_category": "Mining Products", "quantity": 30, "net_weight": 30, "weight_uom": "Tonne"}],
        }).insert(ignore_permissions=True)
        self.assertEqual(flt(bkg.estimated_revenue), 2650.0)

        load_name = bkg.confirm_and_create_load()
        trip = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.company,
            "trip_type": "Freight",
            "vehicle": veh,
            "primary_driver": drv,
            "route": self.route_hb,
            "planned_departure": now_datetime(),
            "planned_arrival": add_days(nowdate(), 2),
            "start_odometer": 10000,
            "end_odometer": 10580,
            "loads": [{"transport_load": load_name}],
        }).insert(ignore_permissions=True)

        trip.assign_resources()
        self.assertEqual(frappe.db.get_value("Vehicle", veh, "operational_status"), "Assigned")
        trip.dispatch_trip()
        self.assertEqual(frappe.db.get_value("Vehicle", veh, "operational_status"), "In Transit")

        # 2. Driver Advance -> Pay -> Expense -> Settle
        adv = frappe.get_doc({
            "doctype": "Driver Advance",
            "company": self.company,
            "driver": drv,
            "trip": trip.name,
            "vehicle": veh,
            "requested_amount": 300,
            "currency": "USD",
        }).insert(ignore_permissions=True)
        adv.approve_advance()
        je_pay = adv.pay_advance()
        self.assertTrue(je_pay)

        frappe.get_doc({
            "doctype": "Transport Expense",
            "company": self.company,
            "trip": trip.name,
            "vehicle": veh,
            "driver": drv,
            "driver_advance": adv.name,
            "expense_category": "Tolls",
            "payment_source": "Driver Advance",
            "amount": 120,
            "currency": "USD",
            "receipt_no": "TOLL-001",
        }).insert(ignore_permissions=True)

        # Fuel Log
        frappe.get_doc({
            "doctype": "Fuel Log",
            "company": self.company,
            "trip": trip.name,
            "vehicle": veh,
            "driver": drv,
            "fuel_source": "External Station",
            "quantity_litres": 200,
            "unit_price": 1.5,
            "odometer_reading": 10580,
            "currency": "USD",
            "receipt_reference": "FUL-VFC-001",
        }).insert(ignore_permissions=True)

        je_settle = adv.settle_advance()
        self.assertTrue(je_settle)
        adv.reload()
        self.assertEqual(adv.status, "Settled")
        self.assertEqual(flt(adv.cash_returned), 180.0)

        # 3. POD & Sales Invoice (Idempotent)
        pod = frappe.get_doc({
            "doctype": "Proof of Delivery",
            "company": self.company,
            "transport_load": load_name,
            "trip": trip.name,
            "customer": self.cust_a,
            "delivery_location": self.loc_beira,
            "recipient_name": "Port Receiver",
            "expected_quantity": 30,
            "delivered_quantity": 30,
            "status": "Confirmed",
        }).insert(ignore_permissions=True)
        self.assertEqual(frappe.db.get_value("Transport Load", load_name, "status"), "Delivery Confirmed")

        load_doc = frappe.get_doc("Transport Load", load_name)
        si_1 = load_doc.generate_sales_invoice(submit=True)
        si_2 = load_doc.generate_sales_invoice(submit=True)
        self.assertEqual(si_1, si_2)  # Idempotency check
        self.assertEqual(frappe.db.get_value("Sales Invoice", si_1, "grand_total"), 2650.0)

        trip.complete_trip()
        trip.reload()
        self.assertEqual(trip.status, "Completed")
        self.assertEqual(flt(trip.total_revenue), 2650.0)
        self.assertEqual(flt(trip.total_fuel_cost), 300.0)
        self.assertEqual(flt(trip.total_expense_cost), 120.0)
        self.assertEqual(flt(trip.contribution_margin), 2230.0)

    def test_03_scenario_b_shared_truck_cost_allocation(self):
        veh = _ensure_vehicle("VFC-TRK-002", self.company, "Truck", "Company Owned", capacity=40)
        drv = _ensure_driver("Farai Ndlovu", self.company, "DL-VFC-002")

        b1 = frappe.get_doc({
            "doctype": "Freight Booking",
            "company": self.company,
            "customer": self.cust_a,
            "loading_location": self.loc_harare,
            "delivery_location": self.loc_beira,
            "pricing_basis": "Fixed per Load",
            "agreed_rate": 1000,
            "items": [{"cargo_description": "Load A", "quantity": 10, "net_weight": 10, "weight_uom": "Tonne"}],
        }).insert(ignore_permissions=True)
        b2 = frappe.get_doc({
            "doctype": "Freight Booking",
            "company": self.company,
            "customer": self.cust_b,
            "loading_location": self.loc_harare,
            "delivery_location": self.loc_beira,
            "pricing_basis": "Fixed per Load",
            "agreed_rate": 2000,
            "items": [{"cargo_description": "Load B", "quantity": 20, "net_weight": 20, "weight_uom": "Tonne"}],
        }).insert(ignore_permissions=True)

        l1 = b1.confirm_and_create_load()
        l2 = b2.confirm_and_create_load()

        trip = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.company,
            "vehicle": veh,
            "primary_driver": drv,
            "route": self.route_hb,
            "cost_allocation_method": "Weight",
            "loads": [{"transport_load": l1}, {"transport_load": l2}],
        }).insert(ignore_permissions=True)
        trip.dispatch_trip()

        frappe.get_doc({
            "doctype": "Transport Expense",
            "company": self.company,
            "trip": trip.name,
            "vehicle": veh,
            "expense_category": "Tolls",
            "payment_source": "Company Cash",
            "amount": 300,
            "receipt_no": "TOLL-SHR-1",
        }).insert(ignore_permissions=True)

        trip.complete_trip()
        c1 = flt(frappe.db.get_value("Transport Load", l1, "allocated_trip_cost"))
        c2 = flt(frappe.db.get_value("Transport Load", l2, "allocated_trip_cost"))
        self.assertAlmostEqual(c1, 100.0, places=2)
        self.assertAlmostEqual(c2, 200.0, places=2)
        self.assertAlmostEqual(c1 + c2, 300.0, places=2)

    def test_04_scenario_c_subcontracted_transport_and_no_asset(self):
        # External vehicle cannot link to Asset
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc({
                "doctype": "Vehicle",
                "license_plate": "EXT-BAD-01",
                "make": "Volvo",
                "model": "FH",
                "last_odometer": 1000,
                "uom": "Kilometre",
                "fuel_type": "Diesel",
                "ownership_type": "Subcontracted",
                "external_transporter": self.transporter,
                "asset": "FAKE-ASSET-001",
            }).insert(ignore_permissions=True)

        ext_veh = _ensure_vehicle("EXT-TRK-001", self.company, "Truck", "Subcontracted", capacity=35, transporter=self.transporter)
        bkg = frappe.get_doc({
            "doctype": "Freight Booking",
            "company": self.company,
            "customer": self.cust_a,
            "loading_location": self.loc_harare,
            "delivery_location": self.loc_beira,
            "pricing_basis": "Fixed per Load",
            "agreed_rate": 3000,
            "is_subcontracted": 1,
            "assigned_transporter": self.transporter,
            "items": [{"cargo_description": "Subcontract Cargo", "quantity": 25, "net_weight": 25, "weight_uom": "Tonne"}],
        }).insert(ignore_permissions=True)
        load_name = bkg.confirm_and_create_load()

        trip = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.company,
            "is_subcontracted": 1,
            "external_transporter": self.transporter,
            "vehicle": ext_veh,
            "subcontractor_agreed_cost": 2200,
            "loads": [{"transport_load": load_name}],
        }).insert(ignore_permissions=True)
        trip.dispatch_trip()
        pi_name = trip.generate_subcontractor_invoice(submit=True)
        self.assertTrue(pi_name)
        self.assertEqual(frappe.db.get_value("Purchase Invoice", pi_name, "grand_total"), 2200.0)
        trip.complete_trip()
        trip.reload()
        self.assertEqual(flt(trip.contribution_margin), 800.0)

    def test_05_scenario_d_and_e_passenger_seat_lock_and_commuter_shift(self):
        bus = _ensure_vehicle("VFC-BUS-001", self.company, "Bus", "Company Owned", capacity=0, seating=45)
        drv = _ensure_driver("Kudzai Banda", self.company, "DL-BUS-001")
        trip = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.company,
            "trip_type": "Passenger Scheduled",
            "vehicle": bus,
            "primary_driver": drv,
            "route": self.route_hby,
        }).insert(ignore_permissions=True)

        t1 = frappe.get_doc({
            "doctype": "Passenger Booking",
            "company": self.company,
            "trip": trip.name,
            "passenger_name": "John Doe",
            "seat_number": "A1",
            "fare_amount": 25,
            "payment_status": "Paid",
        }).insert(ignore_permissions=True)

        # Duplicate seat must fail
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc({
                "doctype": "Passenger Booking",
                "company": self.company,
                "trip": trip.name,
                "passenger_name": "Jane Doe",
                "seat_number": "A1",
                "fare_amount": 25,
            }).insert(ignore_permissions=True)

        t1.cancel_and_refund(25)
        self.assertEqual(t1.status, "Refunded")

        # Scenario E: Commuter Daily Shift
        shift = frappe.get_doc({
            "doctype": "Commuter Daily Shift",
            "company": self.company,
            "vehicle": bus,
            "driver": drv,
            "route": self.route_hby,
            "number_of_trips": 6,
            "passenger_count": 100,
            "standard_fare": 2,
            "cash_collected": 150,
            "electronic_collected": 45,
            "fuel_cost": 40,
            "daily_operating_expenses": 15,
        }).insert(ignore_permissions=True)
        self.assertEqual(flt(shift.cash_variance), -5.0)
        self.assertEqual(flt(shift.net_profit), 140.0)
        si = shift.post_consolidated_revenue(submit=True)
        self.assertEqual(frappe.db.get_value("Sales Invoice", si, "grand_total"), 195.0)

    def test_06_scenario_f_g_h_i_j_controls_and_reversals(self):
        # Scenario H: Disabled Passenger Transport on Mine Company must be blocked server-side
        with self.assertRaises(frappe.PermissionError):
            validate_feature_enabled("enable_passenger_transport", self.mine_company, "Passenger Transportation")

        # Scenario F: Internal fleet operation cannot generate Sales Invoice
        int_bkg = frappe.get_doc({
            "doctype": "Freight Booking",
            "company": self.mine_company,
            "is_internal_operation": 1,
            "loading_location": self.loc_harare,
            "delivery_location": self.loc_beira,
            "items": [{"cargo_description": "Internal Ore", "quantity": 20, "net_weight": 20, "weight_uom": "Tonne"}],
        }).insert(ignore_permissions=True)
        int_load = int_bkg.confirm_and_create_load()
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc("Transport Load", int_load).generate_sales_invoice()

        # Scenario G & J: Maintenance & Expired Compliance blocks dispatch
        veh = _ensure_vehicle("VFC-TRK-003", self.company, "Truck", "Company Owned", capacity=20)
        drv = _ensure_driver("Peter Ncube", self.company, "DL-VFC-003")

        maint = frappe.get_doc({
            "doctype": "Fleet Maintenance Job",
            "company": self.company,
            "asset_type": "Vehicle",
            "vehicle": veh,
            "maintenance_type": "Preventive Maintenance",
            "labour_cost": 150,
        }).insert(ignore_permissions=True)
        maint.start_maintenance()
        self.assertEqual(frappe.db.get_value("Vehicle", veh, "operational_status"), "Under Maintenance")

        blocked_trip = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.company,
            "vehicle": veh,
            "primary_driver": drv,
            "route": self.route_hb,
        }).insert(ignore_permissions=True)
        with self.assertRaises(frappe.ValidationError):
            blocked_trip.dispatch_trip()

        maint.complete_maintenance()
        self.assertEqual(frappe.db.get_value("Vehicle", veh, "operational_status"), "Available")

        # Expired mandatory compliance blocks dispatch
        frappe.get_doc({
            "doctype": "Compliance Document",
            "company": self.company,
            "document_title": "Expired Road Permit",
            "document_type": "Road Service Permit",
            "vehicle": veh,
            "expiry_date": add_days(nowdate(), -5),
            "is_mandatory": 1,
        }).insert(ignore_permissions=True)
        with self.assertRaises(frappe.ValidationError):
            blocked_trip.dispatch_trip()

        # Scenario I: Sales Invoice Cancellation restores Load billing_status
        bkg = frappe.get_doc({
            "doctype": "Freight Booking",
            "company": self.company,
            "customer": self.cust_a,
            "loading_location": self.loc_harare,
            "delivery_location": self.loc_beira,
            "pricing_basis": "Fixed per Load",
            "agreed_rate": 500,
            "items": [{"cargo_description": "Reversal Test", "quantity": 5, "net_weight": 5, "weight_uom": "Tonne"}],
        }).insert(ignore_permissions=True)
        l_rev = bkg.confirm_and_create_load()
        frappe.db.set_value("Transport Load", l_rev, "status", "Delivery Confirmed")
        si_name = frappe.get_doc("Transport Load", l_rev).generate_sales_invoice(submit=True)
        self.assertEqual(frappe.db.get_value("Transport Load", l_rev, "billing_status"), "Fully Billed")
        frappe.get_doc("Sales Invoice", si_name).cancel()
        self.assertEqual(frappe.db.get_value("Transport Load", l_rev, "billing_status"), "Not Billed")
