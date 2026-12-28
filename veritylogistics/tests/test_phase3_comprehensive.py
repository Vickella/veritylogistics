import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, nowdate

from veritylogistics.services.passenger_pos_service import sell_passenger_tickets
from veritylogistics.tests.test_veritylogistics import (
    _ensure_company,
    _ensure_customer,
    _ensure_driver,
    _ensure_erpnext_basics,
    _ensure_location,
    _ensure_logistics_company_settings,
    _ensure_route,
    _ensure_supplier,
    _ensure_vehicle,
)


class TestPhase3Comprehensive(FrappeTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        _ensure_erpnext_basics()
        cls.pax_co = _ensure_company("Verity Phase3 Pax Co", "VP3", "USD")
        cls.brk_co = _ensure_company("Verity Brokerage Co", "VBC", "USD")
        _ensure_logistics_company_settings(
            cls.pax_co,
            enable_freight_transport=1,
            enable_scheduled_passenger=1,
            enable_commuter_transport=1,
            enable_charter_transport=1,
            enable_subcontracted_transport=1,
            enable_veritypos_ticketing=0,
            auto_close_ticketing_at_capacity=1,
            enable_tyre_management=1,
            enable_maintenance_management=1,
            enable_fuel_management=1,
            enable_fuel_inventory=1,
        )
        _ensure_logistics_company_settings(
            cls.brk_co,
            enable_freight_transport=1,
            enable_subcontracted_transport=1,
            enable_passenger_transport=0,
        )
        cls.loc_a = _ensure_location("Harare Hub", "Depot")
        cls.loc_b = _ensure_location("Mutare Terminal", "Terminal")
        cls.route_hm = _ensure_route("Harare - Mutare", cls.loc_a, cls.loc_b, 260)
        cls.cust = _ensure_customer("Phase3 Mining Corp")
        cls.sup = _ensure_supplier("Phase3 External Hauliers", is_transporter=1)
        cls.kombi = _ensure_vehicle("VP3-KMB-18", cls.pax_co, "Commuter Omnibus", "Company Owned", capacity=0, seating=18)
        cls.coach = _ensure_vehicle("VP3-BUS-60", cls.pax_co, "Bus", "Company Owned", capacity=0, seating=60)
        cls.truck = _ensure_vehicle("VP3-TRK-35", cls.pax_co, "Truck", "Company Owned", capacity=35, seating=0)
        cls.drv = _ensure_driver("Tafadzwa Phase3", cls.pax_co, "DL-VP3-001")
        cls.cond = _ensure_driver("Rudo Phase3", cls.pax_co, "COND-VP3-001")
        frappe.db.set_value("Driver", cls.cond, {"driver_type": "Conductor", "conductor_user": "Administrator"})

    def test_01_passenger_capacity_defect_and_zero_capacity_blocked(self):
        # Cannot assign 100 seats to a 60-seat bus
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc({
                "doctype": "Logistics Trip",
                "company": self.pax_co,
                "trip_type": "Passenger Scheduled",
                "vehicle": self.coach,
                "primary_driver": self.drv,
                "seating_capacity": 100,
                "default_fare": 10.0,
            }).insert(ignore_permissions=True)

        # Cannot create ticketed passenger trip with 0 capacity
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc({
                "doctype": "Logistics Trip",
                "company": self.pax_co,
                "trip_type": "Commuter",
                "primary_driver": self.drv,
                "seating_capacity": 0,
                "default_fare": 1.0,
            }).insert(ignore_permissions=True)

    def test_02_mandatory_5_trip_18_seat_commuter_and_settlement(self):
        counts = [18, 15, 18, 16, 18]
        current_trip = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.pax_co,
            "trip_type": "Commuter",
            "vehicle": self.kombi,
            "primary_driver": self.drv,
            "conductor": self.cond,
            "route": self.route_hm,
            "seating_capacity": 18,
            "default_fare": 1.0,
        }).insert(ignore_permissions=True)

        for idx, qty in enumerate(counts):
            shift_name = current_trip.open_ticketing_shift(conductor=self.cond)
            res = sell_passenger_tickets(trip=current_trip.name, passenger_count=qty, payment_method="Cash")
            self.assertEqual(res["tickets_sold"], qty)
            if qty == 18:
                self.assertEqual(res["ticketing_status"], "Sold Out / Automatically Closed")
            else:
                frappe.get_doc("Trip Ticketing Shift", shift_name).close_ticketing_shift(reason="Early departure")
            current_trip.complete_trip()
            if idx < len(counts) - 1:
                next_name = current_trip.start_next_trip()
                current_trip = frappe.get_doc("Logistics Trip", next_name)

        stl = frappe.get_doc({
            "doctype": "Conductor Daily Settlement",
            "company": self.pax_co,
            "settlement_date": nowdate(),
            "conductor": self.cond,
            "currency": "USD",
            "actual_cash_remitted": 85.0,
        }).insert(ignore_permissions=True)
        stl.consolidate_shifts()
        stl.reload()
        self.assertEqual(stl.trips_completed, 5)
        self.assertEqual(stl.tickets_sold, 85)
        self.assertEqual(flt(stl.net_ticket_revenue), 85.0)
        self.assertEqual(flt(stl.cash_shortage), 0.0)

    def test_03_partial_freight_fulfilment_and_partial_payment_sync(self):
        bkg = frappe.get_doc({
            "doctype": "Freight Booking",
            "company": self.pax_co,
            "customer": self.cust,
            "loading_location": self.loc_a,
            "delivery_location": self.loc_b,
            "pricing_basis": "Tonnage",
            "agreed_rate": 50,
            "items": [{"cargo_description": "Bulk Maize", "quantity": 50, "net_weight": 50, "weight_uom": "Tonne"}],
        }).insert(ignore_permissions=True)
        self.assertEqual(flt(bkg.estimated_revenue), 2500.0)

        l1_name = bkg.confirm_and_create_load(split_weight=30)
        l2_name = bkg.confirm_and_create_load(split_weight=20)
        self.assertNotEqual(l1_name, l2_name)
        self.assertEqual(flt(frappe.db.get_value("Transport Load", l1_name, "total_amount")), 1500.0)
        self.assertEqual(flt(frappe.db.get_value("Transport Load", l2_name, "total_amount")), 1000.0)

        l1 = frappe.get_doc("Transport Load", l1_name)
        l1.confirm_loading(gross_weight=42, tare_weight=12, weighbridge_ticket_no="WB-301")
        self.assertEqual(l1.status, "Loaded")
        self.assertEqual(flt(l1.net_weight), 30.0)

        # Partial invoicing: 1000 out of 1500
        frappe.db.set_value("Transport Load", l1_name, "status", "Delivery Confirmed")
        l1.reload()
        si_name = l1.generate_sales_invoice(submit=True, amount=1000)
        l1.reload()
        self.assertEqual(l1.billing_status, "Partially Billed")

        # Partial Payment Entry: 600 out of 1000 -> must be Partly Paid, NOT Paid
        cash_acc = frappe.db.get_value("Account", {"company": self.pax_co, "account_type": "Cash", "is_group": 0}, "name")
        rec_acc = frappe.db.get_value("Sales Invoice", si_name, "debit_to")
        pe = frappe.get_doc({
            "doctype": "Payment Entry",
            "payment_type": "Receive",
            "company": self.pax_co,
            "posting_date": nowdate(),
            "party_type": "Customer",
            "party": self.cust,
            "paid_from": rec_acc,
            "paid_to": cash_acc,
            "paid_amount": 600,
            "received_amount": 600,
            "references": [{"reference_doctype": "Sales Invoice", "reference_name": si_name, "allocated_amount": 600}],
        }).insert(ignore_permissions=True)
        pe.submit()
        l1.reload()
        self.assertEqual(l1.payment_status, "Partly Paid")

    def test_04_brokerage_zero_owned_vehicles_and_charter_invoice(self):
        # Brokerage company owns zero vehicles
        self.assertEqual(frappe.db.count("Vehicle", {"company": self.brk_co}), 0)
        ext_v = _ensure_vehicle("VBC-EXT-01", self.brk_co, "Truck", "Subcontracted", capacity=30, transporter=self.sup)
        bkg = frappe.get_doc({
            "doctype": "Freight Booking",
            "company": self.brk_co,
            "customer": self.cust,
            "loading_location": self.loc_a,
            "delivery_location": self.loc_b,
            "pricing_basis": "Fixed per Load",
            "agreed_rate": 2400,
            "is_subcontracted": 1,
            "assigned_transporter": self.sup,
            "items": [{"cargo_description": "Brokered Steel", "quantity": 25, "net_weight": 25, "weight_uom": "Tonne"}],
        }).insert(ignore_permissions=True)
        ld = bkg.confirm_and_create_load()
        trp = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.brk_co,
            "is_subcontracted": 1,
            "external_transporter": self.sup,
            "vehicle": ext_v,
            "subcontractor_agreed_cost": 1900,
            "loads": [{"transport_load": ld}],
        }).insert(ignore_permissions=True)
        po = trp.generate_subcontractor_po(submit=True)
        pi = trp.generate_subcontractor_invoice(submit=True)
        self.assertTrue(po)
        self.assertTrue(pi)

        # Charter trip without individual tickets
        ch_trip = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.pax_co,
            "trip_type": "Passenger Charter",
            "vehicle": self.coach,
            "primary_driver": self.drv,
            "route": self.route_hm,
        }).insert(ignore_permissions=True)
        ch_si = ch_trip.generate_charter_invoice(customer=self.cust, amount=1200, submit=True)
        self.assertEqual(frappe.db.get_value("Sales Invoice", ch_si, "grand_total"), 1200.0)

    def test_05_tyre_lifecycle_and_veritypos_misconfig_error(self):
        tyre = frappe.get_doc({
            "doctype": "Tyre",
            "serial_number": "TYR-VP3-001",
            "company": self.pax_co,
            "brand": "Michelin",
            "tyre_size": "315/80R22.5",
            "purchase_cost": 600,
        }).insert(ignore_permissions=True)
        frappe.get_doc({
            "doctype": "Tyre Movement Log",
            "company": self.pax_co,
            "tyre": tyre.name,
            "event_type": "Install",
            "vehicle": self.truck,
            "wheel_position": "FL",
            "odometer": 10000,
        }).insert(ignore_permissions=True)
        frappe.get_doc({
            "doctype": "Tyre Movement Log",
            "company": self.pax_co,
            "tyre": tyre.name,
            "event_type": "Remove",
            "vehicle": self.truck,
            "odometer": 25000,
        }).insert(ignore_permissions=True)
        tyre.reload()
        self.assertEqual(flt(tyre.total_mileage_km), 15000.0)
        self.assertAlmostEqual(flt(tyre.cost_per_km), 0.04, places=3)

        # VerityPOS enabled without POS Profile must throw clear error
        frappe.db.set_value("Logistics Company Settings", self.pax_co, "enable_veritypos_ticketing", 1)
        frappe.clear_cache()
        t = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.pax_co,
            "trip_type": "Commuter",
            "vehicle": self.kombi,
            "primary_driver": self.drv,
            "conductor": self.cond,
            "route": self.route_hm,
            "seating_capacity": 18,
            "default_fare": 1.0,
        }).insert(ignore_permissions=True)
        t.open_ticketing_shift(conductor=self.cond)
        with self.assertRaises(frappe.ValidationError):
            sell_passenger_tickets(trip=t.name, passenger_count=1, payment_method="Cash")
