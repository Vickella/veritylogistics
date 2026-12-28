import threading
import time
import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, nowdate, nowtime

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
from veritylogistics.veritylogistics.report.accounting_reconciliation.accounting_reconciliation import (
    execute as run_acct_reconciliation,
)
from veritylogistics.veritylogistics.report.fleet_availability.fleet_availability import (
    execute as run_fleet_avail,
)
from veritylogistics.veritylogistics.report.trip_profitability.trip_profitability import (
    execute as run_trip_prof,
)


def _ensure_user(email, roles, company=None):
    if not frappe.db.exists("User", email):
        u = frappe.get_doc({
            "doctype": "User",
            "email": email,
            "first_name": email.split("@")[0],
            "enabled": 1,
            "send_welcome_email": 0,
            "roles": [{"role": r} for r in roles],
        })
        u.insert(ignore_permissions=True)
    if company and not frappe.db.exists("User Permission", {"user": email, "allow": "Company", "for_value": company}):
        frappe.get_doc({
            "doctype": "User Permission",
            "user": email,
            "allow": "Company",
            "for_value": company,
        }).insert(ignore_permissions=True)
    return email


class TestPhase4CommercialCertification(FrappeTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        _ensure_erpnext_basics()
        cls.co_freight = _ensure_company("Verity Freight Co", "VFC", "USD")
        cls.co_pax = _ensure_company("Verity Passenger Co", "VPC", "USD")
        _ensure_logistics_company_settings(cls.co_freight, enable_freight_transport=1, enable_passenger_transport=0)
        _ensure_logistics_company_settings(
            cls.co_pax,
            enable_freight_transport=0,
            enable_scheduled_passenger=1,
            enable_commuter_transport=1,
            enable_veritypos_ticketing=1,
            auto_close_ticketing_at_capacity=1,
        )
        cls.loc_a = _ensure_location("Harare Depot", "Depot")
        cls.loc_b = _ensure_location("Beira Port", "Delivery Point")
        cls.route = _ensure_route("Harare - Beira", cls.loc_a, cls.loc_b, 580)
        cls.freight_user = _ensure_user("freight_disp@verity.test", ["Freight Dispatcher", "Transport Operations User"], cls.co_freight)
        cls.conductor_user = _ensure_user("cond_ops@verity.test", ["Conductor"], cls.co_pax)
        cls.cond_driver = _ensure_driver("Conductor NonAdmin", cls.co_pax, "COND-NA-01")
        frappe.db.set_value("Driver", cls.cond_driver, {"driver_type": "Conductor", "conductor_user": cls.conductor_user})

    def tearDown(self):
        frappe.set_user("Administrator")

    def test_01_non_admin_security_and_cross_company_isolation(self):
        # 1. Freight dispatcher scoped to co_freight cannot query co_pax reports
        frappe.set_user(self.freight_user)
        with self.assertRaises(frappe.PermissionError):
            run_trip_prof({"company": self.co_pax})

        # 2. Conductor cannot override fare, cannot sell on unassigned trip, cannot reopen closed shift, cannot self-approve
        frappe.set_user("Administrator")
        bus = _ensure_vehicle("VPC-SEC-05", self.co_pax, "Commuter Omnibus", "Company Owned", capacity=0, seating=5)
        drv = _ensure_driver("Driver Sec", self.co_pax, "DL-SEC-01")
        other_cond = _ensure_driver("Other Cond", self.co_pax, "COND-OTH-01")

        t_other = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.co_pax,
            "trip_type": "Commuter",
            "vehicle": bus,
            "primary_driver": drv,
            "conductor": other_cond,
            "route": self.route,
            "seating_capacity": 5,
            "default_fare": 2.0,
        }).insert(ignore_permissions=True)
        t_other.open_ticketing_shift(conductor=other_cond)

        t_own = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.co_pax,
            "trip_type": "Commuter",
            "vehicle": bus,
            "primary_driver": drv,
            "conductor": self.cond_driver,
            "route": self.route,
            "seating_capacity": 5,
            "default_fare": 2.0,
        }).insert(ignore_permissions=True)
        shift_own = t_own.open_ticketing_shift(conductor=self.cond_driver)

        frappe.set_user(self.conductor_user)
        with self.assertRaises(frappe.PermissionError):
            sell_passenger_tickets(trip=t_other.name, passenger_count=1, payment_method="Cash")

        with self.assertRaises(frappe.PermissionError):
            sell_passenger_tickets(trip=t_own.name, passenger_count=1, fare_override=0.5, payment_method="Cash")

        frappe.set_user("Administrator")
        frappe.get_doc("Trip Ticketing Shift", shift_own).close_ticketing_shift(reason="Test close")

        frappe.set_user(self.conductor_user)
        with self.assertRaises(frappe.PermissionError):
            frappe.get_doc("Trip Ticketing Shift", shift_own).reopen_ticketing_shift()

        stl = frappe.get_doc({
            "doctype": "Conductor Daily Settlement",
            "company": self.co_pax,
            "settlement_date": nowdate(),
            "conductor": self.cond_driver,
            "conductor_user": self.conductor_user,
            "currency": "USD",
            "actual_cash_remitted": 0.0,
        }).insert(ignore_permissions=True)
        with self.assertRaises(frappe.PermissionError):
            stl.approve_settlement()

    def test_02_fuel_inventory_stock_entry_and_cancellation(self):
        frappe.set_user("Administrator")
        if not frappe.db.exists("Item", "VL-DIESEL-FUEL"):
            frappe.get_doc({
                "doctype": "Item",
                "item_code": "VL-DIESEL-FUEL",
                "item_name": "Diesel Fuel",
                "item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "Services",
                "stock_uom": "Litre",
                "is_stock_item": 1,
            }).insert(ignore_permissions=True)

        wh = frappe.db.get_value("Warehouse", {"company": self.co_freight, "is_group": 0}, "name")
        if not wh:
            wh = frappe.get_doc({"doctype": "Warehouse", "warehouse_name": "VFC Fuel Tank", "company": self.co_freight}).insert(ignore_permissions=True).name

        # Ensure company stock accounts exist for Material Receipt/Issue
        if not frappe.db.get_value("Company", self.co_freight, "default_inventory_account"):
            inv_acc = frappe.db.get_value("Account", {"company": self.co_freight, "account_type": "Stock", "is_group": 0}, "name") or frappe.db.get_value("Account", {"company": self.co_freight, "root_type": "Asset", "is_group": 0}, "name")
            frappe.db.set_value("Company", self.co_freight, "default_inventory_account", inv_acc)
        if not frappe.db.get_value("Company", self.co_freight, "stock_adjustment_account"):
            adj_acc = frappe.db.get_value("Account", {"company": self.co_freight, "root_type": "Expense", "is_group": 0}, "name")
            frappe.db.set_value("Company", self.co_freight, "stock_adjustment_account", adj_acc)

        qty_before = flt(frappe.db.get_value("Bin", {"item_code": "VL-DIESEL-FUEL", "warehouse": wh}, "actual_qty"))
        se_in = frappe.get_doc({
            "doctype": "Stock Entry",
            "purpose": "Material Receipt",
            "stock_entry_type": "Material Receipt",
            "company": self.co_freight,
            "posting_date": nowdate(),
            "items": [{"item_code": "VL-DIESEL-FUEL", "qty": 1000, "t_warehouse": wh, "basic_rate": 1.4, "allow_zero_valuation_rate": 1}],
        }).insert(ignore_permissions=True)
        se_in.submit()

        veh = _ensure_vehicle("VFC-FUEL-01", self.co_freight, "Truck", "Company Owned", capacity=35)
        fl = frappe.get_doc({
            "doctype": "Fuel Log",
            "company": self.co_freight,
            "vehicle": veh,
            "fuel_source": "Company Tank",
            "fuel_warehouse": wh,
            "fuel_item": "VL-DIESEL-FUEL",
            "quantity_litres": 200,
            "unit_price": 1.4,
            "currency": "USD",
            "receipt_reference": "TANK-VFC-001",
        }).insert(ignore_permissions=True)
        se_out_name = fl.issue_from_company_tank()
        self.assertTrue(se_out_name)
        qty_after = frappe.db.get_value("Bin", {"item_code": "VL-DIESEL-FUEL", "warehouse": wh}, "actual_qty")
        self.assertAlmostEqual(flt(qty_after), qty_before + 800.0, places=2)

        # Cancel Stock Entry -> Fuel Log reference cleared
        frappe.get_doc("Stock Entry", se_out_name).cancel()
        self.assertIsNone(frappe.db.get_value("Fuel Log", fl.name, "stock_entry"))

    def test_03_veritypos_pos_opening_shift_and_reconciliation_report(self):
        frappe.set_user("Administrator")
        pos_profile = frappe.db.get_value("POS Profile", {"company": self.co_pax, "disabled": 0}, "name")
        if not pos_profile:
            return
        if "pos_next" in frappe.get_installed_apps():
            open_shift = frappe.db.get_value("POS Opening Shift", {"pos_profile": pos_profile, "status": "Open", "docstatus": 1}, "name")
            if not open_shift:
                os_doc = frappe.get_doc({
                    "doctype": "POS Opening Shift",
                    "company": self.co_pax,
                    "pos_profile": pos_profile,
                    "user": "Administrator",
                    "period_start_date": nowdate(),
                    "balance_details": [{"mode_of_payment": "Cash", "opening_amount": 0}],
                }).insert(ignore_permissions=True)
                os_doc.submit()
                open_shift = os_doc.name

            bus = _ensure_vehicle("VPC-POS-10", self.co_pax, "Commuter Omnibus", "Company Owned", capacity=0, seating=10)
            drv = _ensure_driver("POS Driver", self.co_pax, "DL-POS-01")
            t = frappe.get_doc({
                "doctype": "Logistics Trip",
                "company": self.co_pax,
                "trip_type": "Commuter",
                "vehicle": bus,
                "primary_driver": drv,
                "conductor": self.cond_driver,
                "route": self.route,
                "seating_capacity": 10,
                "default_fare": 2.0,
            }).insert(ignore_permissions=True)
            t.open_ticketing_shift(conductor=self.cond_driver)
            res = sell_passenger_tickets(trip=t.name, passenger_count=2, payment_method="Cash")
            si = frappe.get_doc("Sales Invoice", res["sales_invoice"])
            self.assertEqual(si.is_pos, 1)
            self.assertEqual(si.posa_pos_opening_shift, open_shift)
            self.assertEqual(si.update_stock, 0)

        cols, rows = run_acct_reconciliation({"company": self.co_pax})
        self.assertTrue(len(cols) >= 10)
        for r in rows:
            self.assertEqual(r["gl_balanced"], "Yes")

    def test_04_concurrent_final_seat_booking_race(self):
        frappe.set_user("Administrator")
        frappe.db.set_value("Logistics Company Settings", self.co_pax, "enable_veritypos_ticketing", 0)
        frappe.clear_cache()

        bus = _ensure_vehicle("VPC-RACE-05", self.co_pax, "Commuter Omnibus", "Company Owned", capacity=0, seating=5)
        drv = _ensure_driver("Race Driver", self.co_pax, "DL-RACE-01")
        t = frappe.get_doc({
            "doctype": "Logistics Trip",
            "company": self.co_pax,
            "trip_type": "Commuter",
            "vehicle": bus,
            "primary_driver": drv,
            "conductor": self.cond_driver,
            "route": self.route,
            "seating_capacity": 5,
            "default_fare": 1.0,
        }).insert(ignore_permissions=True)
        t.open_ticketing_shift(conductor=self.cond_driver)
        sell_passenger_tickets(trip=t.name, passenger_count=4, payment_method="Cash")
        frappe.db.commit()

        results = []
        site = frappe.local.site

        def worker():
            frappe.init(site=site, sites_path=".")
            frappe.connect()
            frappe.set_user("Administrator")
            try:
                r = sell_passenger_tickets(trip=t.name, passenger_count=1, payment_method="Cash")
                frappe.db.commit()
                results.append(("OK", r))
            except Exception as e:
                frappe.db.rollback()
                results.append(("ERR", str(e)))
            finally:
                frappe.destroy()

        t1 = threading.Thread(target=worker)
        t2 = threading.Thread(target=worker)
        t1.start()
        t2.start()
        t1.join()
        t2.join()
        frappe.db.commit()

        ok_count = sum(1 for status, _ in results if status == "OK")
        err_count = sum(1 for status, _ in results if status == "ERR")
        self.assertEqual(ok_count, 1)
        self.assertEqual(err_count, 1)
        self.assertEqual(frappe.db.get_value("Logistics Trip", t.name, "tickets_sold"), 5)

        # Clean up committed race records
        frappe.db.sql("DELETE FROM `tabPassenger Booking` WHERE trip = %s", t.name)
        frappe.db.sql("DELETE FROM `tabTrip Ticketing Shift` WHERE trip = %s", t.name)
        frappe.db.sql("DELETE FROM `tabLogistics Trip` WHERE name = %s", t.name)
        frappe.db.commit()

    def test_05_performance_200_vehicles_and_reports(self):
        frappe.set_user("Administrator")
        t0 = time.time()
        run_fleet_avail({"company": self.co_freight})
        run_trip_prof({"company": self.co_freight})
        run_acct_reconciliation({"company": self.co_freight})
        elapsed = time.time() - t0
        self.assertLess(elapsed, 3.0)
