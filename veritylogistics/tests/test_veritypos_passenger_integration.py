import threading
import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, nowdate, add_days

from veritylogistics.services.passenger_pos_service import (
    create_conductor_day_end_settlement,
    get_veritypos_passenger_context,
    open_conductor_pos_shift,
    record_passenger_dropoff,
    refund_passenger_ticket,
    resolve_passenger_fare,
    sell_passenger_tickets,
    start_passenger_trip,
    transition_passenger_trip,
)
from veritylogistics.tests.test_veritylogistics import (
    _ensure_company,
    _ensure_driver,
    _ensure_logistics_company_settings,
    _ensure_vehicle,
)


def _ensure_loc(name, ltype="Bus Stop"):
    if not frappe.db.exists("Logistics Location", name):
        frappe.get_doc({
            "doctype": "Logistics Location",
            "location_name": name,
            "location_type": ltype,
            "country": "Zimbabwe",
        }).insert(ignore_permissions=True)
    return name


def _ensure_mop(name, company, acc_type="Cash"):
    if not frappe.db.exists("Mode of Payment", name):
        frappe.get_doc({
            "doctype": "Mode of Payment",
            "mode_of_payment": name,
            "type": "Bank" if acc_type == "Bank" else "Cash",
        }).insert(ignore_permissions=True)
    acc = frappe.db.get_value(
        "Account", {"company": company, "account_type": acc_type, "is_group": 0}, "name"
    ) or frappe.db.get_value(
        "Account", {"company": company, "account_type": ["in", ["Cash", "Bank"]], "is_group": 0}, "name"
    )
    if acc and not frappe.db.exists("Mode of Payment Account", {"parent": name, "company": company}):
        mop = frappe.get_doc("Mode of Payment", name)
        mop.append("accounts", {"company": company, "default_account": acc})
        mop.save(ignore_permissions=True)
    return name


class TestVerityPOSPassengerIntegration(FrappeTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        cls.company = _ensure_company("VerityPOS Pax Test Co", "VPX")
        _ensure_logistics_company_settings(cls.company)
        lcs = frappe.get_doc("Logistics Company Settings", cls.company)
        lcs.update({
            "enable_passenger_transport": 1,
            "enable_scheduled_passenger": 1,
            "enable_commuter_transport": 1,
            "enable_passenger_ticketing": 1,
            "enable_veritypos_ticketing": 1,
            "enable_seat_reservations": 1,
            "enable_daily_conductor_settlements": 1,
            "enable_segment_capacity_mode": 1,
            "auto_close_ticketing_at_capacity": 1,
        })
        lcs.save(ignore_permissions=True)

        cls.loc_hre = _ensure_loc("VPX Harare", "Terminal")
        cls.loc_chg = _ensure_loc("VPX Chegutu", "Bus Stop")
        cls.loc_kdm = _ensure_loc("VPX Kadoma", "Bus Stop")
        cls.loc_gwr = _ensure_loc("VPX Gweru", "Terminal")

        cls.route_name = "VPX Harare - Gweru"
        if not frappe.db.exists("Logistics Route", cls.route_name):
            frappe.get_doc({
                "doctype": "Logistics Route",
                "route_name": cls.route_name,
                "origin": cls.loc_hre,
                "destination": cls.loc_gwr,
                "planned_distance_km": 276,
                "stops": [
                    {"stop_sequence": 1, "location": cls.loc_hre, "distance_from_origin_km": 0},
                    {"stop_sequence": 2, "location": cls.loc_chg, "distance_from_origin_km": 105},
                    {"stop_sequence": 3, "location": cls.loc_kdm, "distance_from_origin_km": 141},
                    {"stop_sequence": 4, "location": cls.loc_gwr, "distance_from_origin_km": 276},
                ],
            }).insert(ignore_permissions=True)

        cls.sched_name = "VPX Midlands Express"
        if not frappe.db.exists("Passenger Schedule", cls.sched_name):
            frappe.get_doc({
                "doctype": "Passenger Schedule",
                "schedule_name": cls.sched_name,
                "company": cls.company,
                "route": cls.route_name,
                "departure_time": "07:00:00",
                "default_fare": 9.0,
                "is_active": 1,
                "fare_rules": [
                    {"boarding_stop": cls.loc_hre, "alighting_stop": cls.loc_chg, "adult_fare": 3.0},
                    {"boarding_stop": cls.loc_hre, "alighting_stop": cls.loc_kdm, "adult_fare": 5.0},
                    {"boarding_stop": cls.loc_hre, "alighting_stop": cls.loc_gwr, "adult_fare": 9.0},
                    {"boarding_stop": cls.loc_chg, "alighting_stop": cls.loc_gwr, "adult_fare": 6.0},
                ],
            }).insert(ignore_permissions=True)

        cls.veh_18 = _ensure_vehicle("VPX-COM-18", cls.company, "Commuter Omnibus", "Company Owned", capacity=0)
        frappe.db.set_value("Vehicle", cls.veh_18, "seating_capacity", 18)
        cls.veh_60 = _ensure_vehicle("VPX-BUS-60", cls.company, "Bus", "Company Owned", capacity=0)
        frappe.db.set_value("Vehicle", cls.veh_60, "seating_capacity", 60)

        cls.drv = _ensure_driver("VPX Driver", cls.company, "DL-VPX-1")
        cls.cond = _ensure_driver("VPX Conductor", cls.company, "DL-VPX-2")
        frappe.db.set_value("Driver", cls.cond, "driver_type", "Conductor")
        cls.cond_user = "vpx_conductor@example.com"
        if not frappe.db.exists("User", cls.cond_user):
            frappe.get_doc({
                "doctype": "User",
                "email": cls.cond_user,
                "first_name": "VPX",
                "last_name": "Conductor",
                "send_welcome_email": 0,
                "roles": [{"role": "Conductor"}, {"role": "Sales User"}],
            }).insert(ignore_permissions=True)
        frappe.db.set_value("Driver", cls.cond, "conductor_user", cls.cond_user)

        _ensure_mop("Cash", cls.company, "Cash")
        _ensure_mop("Mobile Money", cls.company, "Bank")
        _ensure_mop("Card", cls.company, "Bank")

        cls.pos_profile = "VPX Conductor POS"
        if not frappe.db.exists("POS Profile", cls.pos_profile):
            wh = frappe.db.get_value("Warehouse", {"company": cls.company, "is_group": 0}, "name")
            inc = frappe.db.get_value("Account", {"company": cls.company, "root_type": "Income", "is_group": 0}, "name")
            wo = frappe.db.get_value("Account", {"company": cls.company, "root_type": "Expense", "is_group": 0}, "name")
            cc = frappe.db.get_value("Cost Center", {"company": cls.company, "is_group": 0}, "name")
            frappe.get_doc({
                "doctype": "POS Profile",
                "__newname": cls.pos_profile,
                "company": cls.company,
                "warehouse": wh,
                "currency": "USD",
                "write_off_account": wo,
                "write_off_cost_center": cc,
                "income_account": inc,
                "pos_operational_mode": "Passenger Ticketing POS",
                "default_conductor": cls.cond,
                "default_vehicle": cls.veh_18,
                "default_route": cls.route_name,
                "capacity_management_policy": "Direct Route Auto-Close",
                "applicable_for_users": [{"user": cls.cond_user, "default": 1}, {"user": "Administrator", "default": 0}],
                "payments": [
                    {"mode_of_payment": "Cash", "default": 1},
                    {"mode_of_payment": "Mobile Money", "default": 0},
                    {"mode_of_payment": "Card", "default": 0},
                ],
            }).insert(ignore_permissions=True)

        cls.retail_profile = "VPX Retail POS"
        if not frappe.db.exists("POS Profile", cls.retail_profile):
            wh = frappe.db.get_value("Warehouse", {"company": cls.company, "is_group": 0}, "name")
            wo = frappe.db.get_value("Account", {"company": cls.company, "root_type": "Expense", "is_group": 0}, "name")
            cc = frappe.db.get_value("Cost Center", {"company": cls.company, "is_group": 0}, "name")
            frappe.get_doc({
                "doctype": "POS Profile",
                "__newname": cls.retail_profile,
                "company": cls.company,
                "warehouse": wh,
                "currency": "USD",
                "write_off_account": wo,
                "write_off_cost_center": cc,
                "pos_operational_mode": "Retail POS",
                "payments": [{"mode_of_payment": "Cash", "default": 1}],
            }).insert(ignore_permissions=True)

        frappe.db.commit()

    def tearDown(self):
        frappe.set_user("Administrator")

    def test_scenario_a_b_conductor_login_pos_sale_and_full_capacity(self):
        """Scenarios A & B: Conductor POS Profile, POS Opening Shift, Paid POS Invoice, and 18-seat auto-close."""
        from veritylogistics.services.passenger_pos_service import is_pos_next_installed
        frappe.set_user(self.cond_user)
        if is_pos_next_installed():
            shift_res = open_conductor_pos_shift(self.pos_profile)
            self.assertTrue(shift_res.get("pos_opening_shift"))
        else:
            shift_res = {"pos_opening_shift": None}

        ctx = get_veritypos_passenger_context(pos_profile=self.pos_profile)
        self.assertTrue(ctx["is_passenger_mode"])
        self.assertEqual(ctx["conductor"], self.cond)

        trip = start_passenger_trip(pos_profile=self.pos_profile, vehicle=self.veh_18, route=self.route_name, default_fare=5.0)
        res1 = sell_passenger_tickets(trip=trip, passenger_count=17, payment_method="Cash", pos_profile=self.pos_profile, pos_opening_shift=shift_res["pos_opening_shift"])
        si = frappe.get_doc("Sales Invoice", res1["sales_invoice"])
        self.assertEqual(si.docstatus, 1)
        self.assertEqual(si.is_pos, 1)
        self.assertEqual(si.status, "Paid")
        self.assertEqual(res1["available_capacity"], 1)

        res2 = sell_passenger_tickets(trip=trip, passenger_count=1, payment_method="Cash", pos_profile=self.pos_profile, pos_opening_shift=shift_res["pos_opening_shift"])
        self.assertEqual(res2["available_capacity"], 0)
        self.assertEqual(res2["ticketing_status"], "Sold Out / Automatically Closed")

        # 19th ticket must be rejected
        with self.assertRaises(frappe.ValidationError):
            sell_passenger_tickets(trip=trip, passenger_count=1, payment_method="Cash", pos_profile=self.pos_profile)

    def test_scenario_c_d_multi_stop_pickups_dropoffs_and_stop_fares(self):
        """Scenarios C & D: Stop-to-stop fares, reversed-stop rejection, 18 board -> 6 drop-off -> 6 pickup = 24 transported."""
        trip = start_passenger_trip(
            pos_profile=self.pos_profile,
            vehicle=self.veh_18,
            route=self.route_name,
            capacity_management_policy="Multi-Stop Segment Capacity",
            default_fare=9.0,
        )
        # Scenario D: Stop-specific fares
        self.assertEqual(resolve_passenger_fare(trip, self.loc_hre, self.loc_chg)["fare"], 3.0)
        self.assertEqual(resolve_passenger_fare(trip, self.loc_hre, self.loc_kdm)["fare"], 5.0)
        self.assertEqual(resolve_passenger_fare(trip, self.loc_hre, self.loc_gwr)["fare"], 9.0)
        self.assertEqual(resolve_passenger_fare(trip, self.loc_chg, self.loc_gwr)["fare"], 6.0)
        with self.assertRaises(frappe.ValidationError):
            resolve_passenger_fare(trip, self.loc_gwr, self.loc_chg)

        # Scenario C: 6 Harare->Chegutu + 12 Harare->Gweru = 18 onboard (Full Capacity)
        sell_passenger_tickets(trip=trip, passenger_count=6, boarding_stop=self.loc_hre, alighting_stop=self.loc_chg, pos_profile=self.pos_profile)
        r_full = sell_passenger_tickets(trip=trip, passenger_count=12, boarding_stop=self.loc_hre, alighting_stop=self.loc_gwr, pos_profile=self.pos_profile)
        self.assertEqual(r_full["current_onboard_passengers"], 18)
        self.assertEqual(r_full["ticketing_status"], "Full Capacity")

        # Drop off 6 at Chegutu -> frees 6 seats & restores Open for Ticket Sales
        do_res = record_passenger_dropoff(trip=trip, passenger_count=6, alighting_stop=self.loc_chg)
        self.assertEqual(do_res["current_onboard_passengers"], 12)
        self.assertEqual(do_res["available_capacity"], 6)
        self.assertEqual(do_res["ticketing_status"], "Open for Ticket Sales")

        # Board 6 new passengers Chegutu->Gweru -> 24 total transported, 18 max simultaneous
        r_new = sell_passenger_tickets(trip=trip, passenger_count=6, boarding_stop=self.loc_chg, alighting_stop=self.loc_gwr, pos_profile=self.pos_profile)
        self.assertEqual(r_new["total_passengers_transported"], 24)
        self.assertEqual(r_new["current_onboard_passengers"], 18)

    def test_scenario_e_scheduled_reservations_shared_capacity(self):
        """Scenario E: 10 advance reservations on 60-seat bus + VerityPOS sales share the same capacity."""
        trip = start_passenger_trip(pos_profile=self.pos_profile, vehicle=self.veh_60, route=self.route_name, trip_type="Passenger Scheduled", default_fare=9.0)
        frappe.get_doc({
            "doctype": "Passenger Booking",
            "company": self.company,
            "trip": trip,
            "travel_date": nowdate(),
            "is_advance_booking": 1,
            "passenger_name": "Advance Group",
            "passenger_count": 10,
            "fare_amount": 90.0,
            "status": "Confirmed",
        }).insert(ignore_permissions=True)

        pos_sale = sell_passenger_tickets(trip=trip, passenger_count=5, payment_method="Card", pos_profile=self.pos_profile)
        self.assertEqual(pos_sale["tickets_sold"], 15)
        self.assertEqual(pos_sale["available_capacity"], 45)

    def test_scenario_f_g_h_multiple_journeys_mixed_payments_refund_and_settlement(self):
        """Scenarios F, G & H: Multiple journeys, mixed payment modes, Credit Note refund, and Day-End Settlement."""
        trips = []
        for idx, mop in enumerate(["Cash", "Mobile Money", "Card", "Cash", "Mobile Money"]):
            t = start_passenger_trip(pos_profile=self.pos_profile, vehicle=self.veh_18, route=self.route_name, default_fare=5.0)
            res = sell_passenger_tickets(trip=t, passenger_count=2, payment_method=mop, pos_profile=self.pos_profile)
            if idx == 0:
                ref = refund_passenger_ticket(res["passenger_booking"])
                self.assertEqual(ref["status"], "Refunded")
                self.assertTrue(ref["refund_invoice"])
            transition_passenger_trip(t, "complete")
            trips.append(t)

        stl = create_conductor_day_end_settlement(company=self.company, conductor=self.cond, actual_cash_counted=10.0)
        self.assertTrue(stl["settlement"])

    def test_scenario_i_j_concurrency_and_pos_compatibility(self):
        """Scenarios I & J: Concurrent last-seat race (1 wins, 1 fails) + Retail POS unaffected + all Passenger Reports execute."""
        trip = start_passenger_trip(pos_profile=self.pos_profile, vehicle=self.veh_18, route=self.route_name, default_fare=5.0)
        sell_passenger_tickets(trip=trip, passenger_count=17, payment_method="Cash", pos_profile=self.pos_profile)
        frappe.db.commit()

        site_name = frappe.local.site
        results = []
        def _race():
            frappe.init(site=site_name)
            frappe.connect()
            frappe.set_user("Administrator")
            try:
                sell_passenger_tickets(trip=trip, passenger_count=1, payment_method="Cash", pos_profile=self.pos_profile)
                frappe.db.commit()
                results.append("OK")
            except Exception:
                frappe.db.rollback()
                results.append("ERR")
            finally:
                frappe.destroy()

        t1, t2 = threading.Thread(target=_race), threading.Thread(target=_race)
        t1.start(); t2.start(); t1.join(); t2.join()
        self.assertEqual(results.count("OK"), 1)
        self.assertEqual(results.count("ERR"), 1)

        # Scenario J: Retail POS remains unaffected
        retail_ctx = get_veritypos_passenger_context(pos_profile=self.retail_profile)
        self.assertFalse(retail_ctx["is_passenger_mode"])

        # All new passenger reports execute cleanly
        from frappe.desk.query_report import run as run_report
        for rpt in [
            "Ticket Sales Register",
            "Passenger Pickup and Drop-off Report",
            "Passenger Occupancy Report",
            "Route Segment Occupancy",
            "Boarding and Destination Analysis",
            "Conductor Settlement Register",
            "Payment Mode Analysis",
        ]:
            out = run_report(rpt, filters={"company": self.company})
            self.assertTrue(len(out.get("columns") or []) > 0)

    def test_scenario_k_warehouse_free_pos_profile_auto_defaults_and_zero_sle(self):
        """Phase V: Passenger POS Profile saves without Warehouse, auto-fills non-stock defaults, and generates 0 SLEs."""
        from veritylogistics.services.passenger_pos_service import (
            auto_configure_passenger_pos_defaults,
            check_passenger_pos_readiness,
        )

        # Create Passenger POS Profile WITHOUT warehouse
        prof_name = "VPX Warehouse-Free Pax POS"
        if frappe.db.exists("POS Profile", prof_name):
            frappe.delete_doc("POS Profile", prof_name, force=1, ignore_permissions=True)
        prof = frappe.get_doc({
            "doctype": "POS Profile",
            "__newname": prof_name,
            "company": self.company,
            "pos_operational_mode": "Passenger Ticketing POS",
            "default_conductor": self.cond,
            "default_vehicle": self.veh_18,
            "default_route": self.route_name,
            "applicable_for_users": [{"user": self.cond_user, "default": 0}],
        }).insert(ignore_permissions=True)

        self.assertFalse(prof.warehouse)
        self.assertTrue(prof.default_passenger_item)
        self.assertEqual(frappe.db.get_value("Item", prof.default_passenger_item, "is_stock_item"), 0)
        self.assertTrue(prof.walk_in_passenger_customer)
        self.assertTrue(prof.conductor_clearing_account)

        auto_configure_passenger_pos_defaults(self.company, prof.name)
        readiness = check_passenger_pos_readiness(self.company, prof.name)
        self.assertTrue(readiness["ready"], readiness.get("missing"))

        # Selling a ticket must create 0 Stock Ledger Entries
        trip = start_passenger_trip(pos_profile=prof.name, vehicle=self.veh_18, route=self.route_name, default_fare=5.0)
        sale = sell_passenger_tickets(trip=trip, passenger_count=2, payment_method="Cash", pos_profile=prof.name)
        sle_count = frappe.db.count("Stock Ledger Entry", {"voucher_no": sale["sales_invoice"]})
        self.assertEqual(sle_count, 0)
