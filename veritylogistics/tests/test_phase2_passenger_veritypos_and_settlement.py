import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, nowdate

from veritylogistics.services.passenger_pos_service import sell_passenger_tickets
from veritylogistics.tests.test_veritylogistics import (
    _ensure_company,
    _ensure_driver,
    _ensure_erpnext_basics,
    _ensure_location,
    _ensure_logistics_company_settings,
    _ensure_route,
    _ensure_vehicle,
)


class TestPhase2PassengerAndIntegrity(FrappeTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        _ensure_erpnext_basics()
        cls.company = _ensure_company("Verity Passenger Co", "VPC", "USD")
        _ensure_logistics_company_settings(
            cls.company,
            enable_freight_transport=0,
            enable_scheduled_passenger=1,
            enable_commuter_transport=1,
            enable_charter_transport=1,
            enable_veritypos_ticketing=1,
            auto_close_ticketing_at_capacity=1,
            enable_expense_approvals=1,
        )
        cls.loc_a = _ensure_location("Harare CBD", "Terminal")
        cls.loc_b = _ensure_location("Chitungwiza", "Bus Stop")
        cls.route_hc = _ensure_route("Harare - Chitungwiza", cls.loc_a, cls.loc_b, 25)
        cls.bus_18 = _ensure_vehicle("VPC-KOMBI-18", cls.company, "Commuter Omnibus", "Company Owned", capacity=0, seating=18)
        cls.bus_60 = _ensure_vehicle("VPC-COACH-60", cls.company, "Bus", "Company Owned", capacity=0, seating=60)
        cls.driver = _ensure_driver("Tatenda Chuma", cls.company, "DL-VPC-001")
        cls.conductor = _ensure_driver("Blessing Moyo", cls.company, "COND-VPC-001")
        frappe.db.set_value("Driver", cls.conductor, {"driver_type": "Conductor", "conductor_user": "Administrator"})

        cash_acc = frappe.db.get_value("Account", {"company": cls.company, "account_type": "Cash", "is_group": 0}, "name")
        bank_acc = frappe.db.get_value("Account", {"company": cls.company, "account_type": "Bank", "is_group": 0}, "name") or cash_acc
        for mop_name, mop_type, acc in (("Cash", "Cash", cash_acc), ("Mobile Money", "Bank", bank_acc)):
            if not frappe.db.exists("Mode of Payment", mop_name):
                mop = frappe.get_doc({"doctype": "Mode of Payment", "mode_of_payment": mop_name, "type": mop_type})
                mop.insert(ignore_permissions=True)
            else:
                mop = frappe.get_doc("Mode of Payment", mop_name)
            if not any(a.company == cls.company for a in (mop.accounts or [])):
                mop.append("accounts", {"company": cls.company, "default_account": acc})
                mop.save(ignore_permissions=True)

        if not frappe.db.exists("POS Profile", "VPC-POS-Profile"):
            wh = frappe.db.get_value("Warehouse", {"company": cls.company, "is_group": 0}, "name")
            if not wh:
                wh = frappe.get_doc({"doctype": "Warehouse", "warehouse_name": "VPC Main", "company": cls.company}).insert(ignore_permissions=True).name
            write_off_acc = frappe.db.get_value("Company", cls.company, "write_off_account") or frappe.db.get_value("Account", {"company": cls.company, "root_type": "Expense", "is_group": 0}, "name")
            cc = frappe.db.get_value("Company", cls.company, "cost_center") or frappe.db.get_value("Cost Center", {"company": cls.company, "is_group": 0}, "name")
            pos_prof = frappe.get_doc({
                "doctype": "POS Profile",
                "__newname": "VPC-POS-Profile",
                "company": cls.company,
                "warehouse": wh,
                "currency": "USD",
                "write_off_account": write_off_acc,
                "write_off_cost_center": cc,
                "payments": [
                    {"mode_of_payment": "Cash", "default": 1},
                    {"mode_of_payment": "Mobile Money", "default": 0},
                ],
            }).insert(ignore_permissions=True)
            frappe.db.set_value("Logistics Company Settings", cls.company, "default_pos_profile", pos_prof.name)

    def test_01_commuter_18_seat_auto_close_and_multiple_trips(self):
        trip1 = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.company,
            "trip_type": "Commuter",
            "vehicle": self.bus_18,
            "primary_driver": self.driver,
            "conductor": self.conductor,
            "route": self.route_hc,
            "seating_capacity": 18,
            "default_fare": 1.0,
        }).insert(ignore_permissions=True)
        shift1 = trip1.open_ticketing_shift(conductor=self.conductor)

        # Sell 17 tickets in one transaction
        r1 = sell_passenger_tickets(trip=trip1.name, passenger_count=17, payment_method="Cash")
        self.assertEqual(r1["tickets_sold"], 17)
        self.assertEqual(r1["available_capacity"], 1)
        self.assertEqual(r1["ticketing_status"], "Open for Ticket Sales")

        # Attempt to sell 3 when only 1 remains -> must fail
        with self.assertRaises(frappe.ValidationError):
            sell_passenger_tickets(trip=trip1.name, passenger_count=3, payment_method="Cash")

        # Sell final 1 ticket -> auto-closes ticketing shift, trip NOT completed
        r2 = sell_passenger_tickets(trip=trip1.name, passenger_count=1, payment_method="Cash")
        self.assertEqual(r2["tickets_sold"], 18)
        self.assertEqual(r2["available_capacity"], 0)
        self.assertEqual(r2["ticketing_status"], "Sold Out / Automatically Closed")
        self.assertEqual(frappe.db.get_value("Trip Ticketing Shift", shift1, "status"), "Sold Out / Auto Closed")
        self.assertNotEqual(frappe.db.get_value("Logistics Trip", trip1.name, "status"), "Completed")

        # 19th ticket blocked
        with self.assertRaises(frappe.ValidationError):
            sell_passenger_tickets(trip=trip1.name, passenger_count=1, payment_method="Cash")

        # Complete trip1 and open trip2
        trip1.complete_trip()
        self.assertEqual(frappe.db.get_value("Logistics Trip", trip1.name, "passenger_trip_status"), "Completed")

        # Verify no stock ledger entries created for non-stock passenger fare item
        sle_count = frappe.db.count("Stock Ledger Entry", filters={"voucher_no": r1["sales_invoice"]})
        self.assertEqual(sle_count, 0)

    def test_02_worked_conductor_settlement_cash_shortage_and_gl_reconciliation(self):
        # 5 trips totaling 85 tickets @ USD 1 = USD 85 (USD 65 Cash, USD 20 Electronic), USD 5 expense, USD 57 remitted -> USD 3 shortage
        stl_cond = _ensure_driver("Tendai Settlement", self.company, "COND-VPC-002")
        frappe.db.set_value("Driver", stl_cond, {"driver_type": "Conductor", "conductor_user": "Administrator"})
        t1 = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.company,
            "trip_type": "Commuter",
            "vehicle": self.bus_60,
            "primary_driver": self.driver,
            "conductor": stl_cond,
            "route": self.route_hc,
            "seating_capacity": 60,
            "default_fare": 1.0,
        }).insert(ignore_permissions=True)
        s1 = t1.open_ticketing_shift(conductor=stl_cond)
        sell_passenger_tickets(trip=t1.name, passenger_count=60, payment_method="Cash")

        t2 = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.company,
            "trip_type": "Commuter",
            "vehicle": self.bus_60,
            "primary_driver": self.driver,
            "conductor": stl_cond,
            "route": self.route_hc,
            "seating_capacity": 60,
            "default_fare": 1.0,
        }).insert(ignore_permissions=True)
        s2 = t2.open_ticketing_shift(conductor=stl_cond)
        sell_passenger_tickets(trip=t2.name, passenger_count=5, payment_method="Cash")
        sell_passenger_tickets(trip=t2.name, passenger_count=20, payment_method="Mobile Money")

        # Manual early closure on trip 2
        shift_doc = frappe.get_doc("Trip Ticketing Shift", s2)
        shift_doc.close_ticketing_shift(reason="Departing below capacity")
        self.assertEqual(shift_doc.status, "Manually Closed")

        # Approved cash expense of USD 5 from Conductor Collections
        frappe.get_doc({
            "doctype": "Transport Expense",
            "company": self.company,
            "trip": t2.name,
            "vehicle": self.bus_60,
            "driver": stl_cond,
            "expense_category": "Parking",
            "payment_source": "Conductor Collections",
            "amount": 5.0,
            "currency": "USD",
            "status": "Approved",
            "receipt_no": "PRK-VPC-001",
        }).insert(ignore_permissions=True)

        stl = frappe.get_doc({
            "doctype": "Conductor Daily Settlement",
            "company": self.company,
            "settlement_date": nowdate(),
            "conductor": stl_cond,
            "currency": "USD",
            "actual_cash_remitted": 57.0,
        }).insert(ignore_permissions=True)
        stl.consolidate_shifts()
        stl.reload()

        self.assertEqual(flt(stl.net_ticket_revenue), 85.0)
        self.assertEqual(flt(stl.expected_cash_collections), 65.0)
        self.assertEqual(flt(stl.expected_electronic_collections), 20.0)
        self.assertEqual(flt(stl.approved_cash_expenses), 5.0)
        self.assertEqual(flt(stl.expected_cash_remittance), 60.0)
        self.assertEqual(flt(stl.cash_shortage), 3.0)

        stl.submit_settlement()
        stl.approve_settlement()
        je_name = stl.settle_and_post()
        self.assertTrue(je_name)

        # Verify GL entries balance: total_debit == total_credit == 65.0
        gl = frappe.db.sql(
            "SELECT COALESCE(SUM(debit), 0), COALESCE(SUM(credit), 0) FROM `tabGL Entry` WHERE voucher_no = %s AND is_cancelled = 0",
            je_name,
        )[0]
        self.assertAlmostEqual(flt(gl[0]), 65.0, places=2)
        self.assertAlmostEqual(flt(gl[1]), 65.0, places=2)

    def test_03_scheduled_bus_shared_capacity_and_driver_advance_controls(self):
        # 60-seat bus: 10 advance bookings + 50 POS tickets = 60
        t = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.company,
            "trip_type": "Passenger Scheduled",
            "vehicle": self.bus_60,
            "primary_driver": self.driver,
            "conductor": self.conductor,
            "route": self.route_hc,
            "seating_capacity": 60,
            "default_fare": 10.0,
        }).insert(ignore_permissions=True)
        t.open_ticketing_shift(conductor=self.conductor)

        frappe.get_doc({
            "doctype": "Passenger Booking",
            "company": self.company,
            "trip": t.name,
            "trip_ticketing_shift": t.active_ticketing_shift,
            "booking_type": "Advance",
            "is_advance_booking": 1,
            "passenger_name": "Group Advance",
            "passenger_count": 10,
            "fare_amount": 100.0,
            "payment_method": "Prepaid",
            "payment_status": "Paid",
            "status": "Confirmed",
        }).insert(ignore_permissions=True)

        # Remaining capacity must be 50
        with self.assertRaises(frappe.ValidationError):
            sell_passenger_tickets(trip=t.name, passenger_count=51, payment_method="Cash")

        res = sell_passenger_tickets(trip=t.name, passenger_count=50, payment_method="Cash")
        self.assertEqual(res["tickets_sold"], 60)
        self.assertEqual(res["ticketing_status"], "Sold Out / Automatically Closed")

        # Driver advance must be Approved before payment, and cannot use Cash/Bank clearing account
        adv = frappe.get_doc({
            "doctype": "Driver Advance",
            "company": self.company,
            "driver": self.driver,
            "requested_amount": 100,
            "currency": "USD",
        }).insert(ignore_permissions=True)
        with self.assertRaises(frappe.ValidationError):
            adv.pay_advance()

        cash_acc = frappe.db.get_value("Account", {"company": self.company, "account_type": "Cash", "is_group": 0}, "name")
        with self.assertRaises(frappe.ValidationError):
            frappe.get_doc({
                "doctype": "Logistics Company Settings",
                "company": self.company,
                "driver_advance_account": cash_acc,
            }).validate()
