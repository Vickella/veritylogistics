import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import nowdate

from veritylogistics.services.passenger_pos_service import (
    _ensure_conductor_clearing_account,
    auto_configure_passenger_pos_defaults,
    create_conductor_day_end_settlement,
    open_conductor_pos_shift,
    record_passenger_dropoff,
    resolve_passenger_fare,
    sell_passenger_tickets,
    start_passenger_trip,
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


class TestPhase6InternalControls(FrappeTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        cls.company = _ensure_company("Phase6 Controls Co", "P6C")
        _ensure_logistics_company_settings(cls.company)
        lcs = frappe.get_doc("Logistics Company Settings", cls.company)
        lcs.update({
            "enable_passenger_transport": 1,
            "enable_passenger_ticketing": 1,
            "enable_veritypos_ticketing": 1,
            "enable_segment_capacity_mode": 1,
        })
        lcs.save(ignore_permissions=True)

        cls.loc_a = _ensure_loc("P6C Stop A", "Terminal")
        cls.loc_b = _ensure_loc("P6C Stop B", "Bus Stop")
        cls.loc_c = _ensure_loc("P6C Stop C", "Terminal")

        cls.route_name = "P6C Route A-C"
        if not frappe.db.exists("Logistics Route", cls.route_name):
            frappe.get_doc({
                "doctype": "Logistics Route",
                "route_name": cls.route_name,
                "origin": cls.loc_a,
                "destination": cls.loc_c,
                "planned_distance_km": 120,
                "stops": [
                    {"stop_sequence": 1, "location": cls.loc_a, "distance_from_origin_km": 0},
                    {"stop_sequence": 2, "location": cls.loc_b, "distance_from_origin_km": 50},
                    {"stop_sequence": 3, "location": cls.loc_c, "distance_from_origin_km": 120},
                ],
                "fare_rules": [
                    {"boarding_stop": cls.loc_a, "alighting_stop": cls.loc_b, "adult_fare": 4.0},
                    {"boarding_stop": cls.loc_a, "alighting_stop": cls.loc_c, "adult_fare": 8.0},
                ],
            }).insert(ignore_permissions=True)

        cls.veh_allowed = _ensure_vehicle("P6C-BUS-01", cls.company, "Commuter Omnibus", "Company Owned", capacity=0)
        frappe.db.set_value("Vehicle", cls.veh_allowed, "seating_capacity", 18)
        cls.veh_other = _ensure_vehicle("P6C-BUS-02", cls.company, "Commuter Omnibus", "Company Owned", capacity=0)
        frappe.db.set_value("Vehicle", cls.veh_other, "seating_capacity", 18)

        cls.cond1 = _ensure_driver("P6C Conductor 1", cls.company, "Conductor")
        frappe.db.set_value("Driver", cls.cond1, "driver_type", "Conductor")
        cls.user1 = "p6c_cond1@example.com"
        if not frappe.db.exists("User", cls.user1):
            frappe.get_doc({
                "doctype": "User",
                "email": cls.user1,
                "first_name": "P6C",
                "last_name": "Conductor1",
                "send_welcome_email": 0,
                "roles": [{"role": "Conductor"}],
            }).insert(ignore_permissions=True)
        frappe.db.set_value("Driver", cls.cond1, "conductor_user", cls.user1)

        cls.user_unauth = "p6c_unauth@example.com"
        if not frappe.db.exists("User", cls.user_unauth):
            frappe.get_doc({
                "doctype": "User",
                "email": cls.user_unauth,
                "first_name": "P6C",
                "last_name": "Unauth",
                "send_welcome_email": 0,
                "roles": [{"role": "Conductor"}],
            }).insert(ignore_permissions=True)

        cls.profile = "P6C Cash Only POS"
        if not frappe.db.exists("POS Profile", cls.profile):
            frappe.get_doc({
                "doctype": "POS Profile",
                "__newname": cls.profile,
                "company": cls.company,
                "pos_operational_mode": "Passenger Ticketing POS",
                "default_conductor": cls.cond1,
                "default_vehicle": cls.veh_allowed,
                "default_route": cls.route_name,
                "capacity_management_policy": "Multi-Stop Segment Capacity",
                "permitted_vehicles": [{"vehicle": cls.veh_allowed}],
                "permitted_routes": [{"route": cls.route_name}],
                "applicable_for_users": [{"user": cls.user1, "default": 1}],
                "payments": [{"mode_of_payment": "Cash", "default": 1}],
            }).insert(ignore_permissions=True)

        frappe.db.commit()

    def tearDown(self):
        frappe.set_user("Administrator")

    def test_01_conductor_permissions_and_settlement_approval_gate(self):
        """Conductors cannot run manager setup, open unassigned profiles, use unpermitted vehicles, or self-approve settlements."""
        frappe.set_user(self.user_unauth)
        with self.assertRaises(frappe.PermissionError):
            auto_configure_passenger_pos_defaults(self.company, self.profile)
        with self.assertRaises(frappe.PermissionError):
            start_passenger_trip(pos_profile=self.profile, vehicle=self.veh_allowed, route=self.route_name)

        frappe.set_user(self.user1)
        with self.assertRaises(frappe.PermissionError):
            start_passenger_trip(pos_profile=self.profile, vehicle=self.veh_other, route=self.route_name)

        trip = start_passenger_trip(pos_profile=self.profile, vehicle=self.veh_allowed, route=self.route_name)
        sell_passenger_tickets(trip=trip, passenger_count=2, payment_method="Cash", boarding_stop=self.loc_a, alighting_stop=self.loc_c, pos_profile=self.profile)

        # Conductor cannot self-submit (submit=1) settlement
        with self.assertRaises(frappe.PermissionError):
            create_conductor_day_end_settlement(company=self.company, conductor=self.cond1, actual_cash_counted=16.0, submit=1)

    def test_02_strict_dropoff_and_route_fare_precedence(self):
        """Drop-offs must reject mismatched destinations and unboarded reservations; route-level fare_rules resolve automatically."""
        trip = start_passenger_trip(pos_profile=self.profile, vehicle=self.veh_allowed, route=self.route_name)
        # Route-level fare_rules resolution
        self.assertEqual(resolve_passenger_fare(trip, self.loc_a, self.loc_b)["fare"], 4.0)
        self.assertEqual(resolve_passenger_fare(trip, self.loc_a, self.loc_c)["fare"], 8.0)

        # Sell 2 tickets A -> C
        sell_passenger_tickets(trip=trip, passenger_count=2, payment_method="Cash", boarding_stop=self.loc_a, alighting_stop=self.loc_c, pos_profile=self.profile)

        # Attempt drop-off at Stop B (no passenger has alighting_stop = Stop B) -> MUST fail!
        with self.assertRaises(frappe.ValidationError):
            record_passenger_dropoff(trip=trip, passenger_count=1, alighting_stop=self.loc_b)

        # Unboarded advance booking cannot be dropped off
        adv = frappe.get_doc({
            "doctype": "Passenger Booking",
            "company": self.company,
            "trip": trip,
            "travel_date": nowdate(),
            "is_advance_booking": 1,
            "passenger_name": "Advance Guest",
            "passenger_count": 1,
            "boarding_stop": self.loc_a,
            "alighting_stop": self.loc_b,
            "fare_amount": 4.0,
            "status": "Confirmed",
            "boarded": 0,
        }).insert(ignore_permissions=True)
        with self.assertRaises(frappe.ValidationError):
            record_passenger_dropoff(trip=trip, passenger_count=1, alighting_stop=self.loc_b, passenger_booking=adv.name)

    def test_03_payment_integrity_and_clearing_account_specificity(self):
        """Invalid/unauthorised payment methods must be rejected; clearing account must be explicitly named Conductor Cash Clearing."""
        clearing = _ensure_conductor_clearing_account(self.company)
        self.assertTrue(clearing)
        self.assertIn("Conductor", frappe.db.get_value("Account", clearing, "account_name"))

        trip = start_passenger_trip(pos_profile=self.profile, vehicle=self.veh_allowed, route=self.route_name)
        with self.assertRaises(frappe.ValidationError):
            sell_passenger_tickets(trip=trip, passenger_count=1, payment_method="NonExistentPay", pos_profile=self.profile)

        if frappe.db.exists("Mode of Payment", "Card"):
            with self.assertRaises(frappe.PermissionError):
                sell_passenger_tickets(trip=trip, passenger_count=1, payment_method="Card", pos_profile=self.profile)

    def test_04_role_company_discount_fare_and_transition_gates(self):
        """Users without logistics roles, cross-company users, conductor discounts/fare overrides, and invalid transitions are blocked."""
        from veritylogistics.services.passenger_pos_service import get_veritypos_passenger_context, transition_passenger_trip

        no_role_user = "p6c_norole@example.com"
        if not frappe.db.exists("User", no_role_user):
            frappe.get_doc({
                "doctype": "User",
                "email": no_role_user,
                "first_name": "No",
                "last_name": "Role",
                "send_welcome_email": 0,
            }).insert(ignore_permissions=True)
        frappe.set_user(no_role_user)
        with self.assertRaises(frappe.PermissionError):
            get_veritypos_passenger_context()

        frappe.set_user(self.user1)
        # Conductor cannot override trip default_fare
        with self.assertRaises(frappe.PermissionError):
            start_passenger_trip(pos_profile=self.profile, vehicle=self.veh_allowed, route=self.route_name, default_fare=1.0)

        trip = start_passenger_trip(pos_profile=self.profile, vehicle=self.veh_allowed, route=self.route_name)
        # Conductor cannot apply discount when allow_discount_change is disabled
        with self.assertRaises(frappe.PermissionError):
            sell_passenger_tickets(trip=trip, passenger_count=1, payment_method="Cash", discount_amount=1.0, pos_profile=self.profile)

        # Invalid transition: depart twice or depart after complete
        transition_passenger_trip(trip, "depart")
        with self.assertRaises(frappe.ValidationError):
            transition_passenger_trip(trip, "depart")
        transition_passenger_trip(trip, "complete")
        with self.assertRaises(frappe.ValidationError):
            transition_passenger_trip(trip, "depart")

    def test_05_worked_18_seat_multi_trip_financial_integrity(self):
        """Worked 18-seat multi-trip example verifying revenue, approved expenses, cash variance, GL balance, and 0 SLEs."""
        from frappe.utils import flt
        from veritylogistics.services.passenger_pos_service import transition_passenger_trip

        # Clear any prior unsettled shifts for cond1 so settlement numbers are exact
        for old_s in frappe.get_all("Trip Ticketing Shift", filters={"conductor": self.cond1, "conductor_settlement": ["is", "not set"]}, pluck="name"):
            frappe.db.set_value("Trip Ticketing Shift", old_s, "conductor_settlement", "IGNORED-PRE")

        # Trip 1: 10 pax A->C @ 8.0 = 80.0 (Cash)
        # Approved Conductor Collections expense = 10.0 (deducted)
        # Approved Company Bank expense = 50.0 (MUST NOT be deducted from conductor cash)
        t1 = start_passenger_trip(pos_profile=self.profile, vehicle=self.veh_allowed, route=self.route_name, default_fare=8.0)
        s1 = sell_passenger_tickets(trip=t1, passenger_count=10, payment_method="Cash", boarding_stop=self.loc_a, alighting_stop=self.loc_c, pos_profile=self.profile)
        frappe.get_doc({
            "doctype": "Transport Expense",
            "company": self.company,
            "trip": t1,
            "vehicle": self.veh_allowed,
            "expense_date": nowdate(),
            "expense_category": "Tolls",
            "payment_source": "Conductor Collections",
            "amount": 10.0,
            "currency": "USD",
            "status": "Approved",
        }).insert(ignore_permissions=True)
        frappe.get_doc({
            "doctype": "Transport Expense",
            "company": self.company,
            "trip": t1,
            "vehicle": self.veh_allowed,
            "expense_date": nowdate(),
            "expense_category": "Repairs",
            "payment_source": "Company Bank",
            "amount": 50.0,
            "currency": "USD",
            "status": "Approved",
        }).insert(ignore_permissions=True)
        transition_passenger_trip(t1, "complete")

        # Trip 2: 5 pax A->B @ 4.0 = 20.0 (Cash)
        t2 = start_passenger_trip(pos_profile=self.profile, vehicle=self.veh_allowed, route=self.route_name, default_fare=8.0)
        s2 = sell_passenger_tickets(trip=t2, passenger_count=5, payment_method="Cash", boarding_stop=self.loc_a, alighting_stop=self.loc_b, pos_profile=self.profile)
        transition_passenger_trip(t2, "complete")

        # Expected cash = (80 + 20) - 10 conductor cash expense = 90.0; remit 85.0 -> 5.0 shortage
        stl_res = create_conductor_day_end_settlement(company=self.company, conductor=self.cond1, actual_cash_counted=85.0, submit=1)
        stl = frappe.get_doc("Conductor Daily Settlement", stl_res["settlement"])
        self.assertAlmostEqual(flt(stl.gross_ticket_revenue), 100.0, places=2)
        self.assertAlmostEqual(flt(stl.approved_cash_expenses), 10.0, places=2)
        self.assertAlmostEqual(flt(stl.expected_cash_remittance), 90.0, places=2)
        self.assertAlmostEqual(flt(stl.cash_shortage), 5.0, places=2)
        self.assertTrue(stl.remittance_journal_entry)

        # Verify Conductor Cash Clearing GL entries (SI debited 100, Settlement JE credited 100 -> net 0)
        clearing_acc = _ensure_conductor_clearing_account(self.company)
        vouchers = [s1["sales_invoice"], s2["sales_invoice"], stl.remittance_journal_entry]
        gl_net = flt(
            frappe.db.sql(
                "SELECT COALESCE(SUM(debit - credit), 0) FROM `tabGL Entry` WHERE account = %s AND voucher_no IN %s AND is_cancelled = 0",
                (clearing_acc, tuple(vouchers)),
            )[0][0]
        )
        self.assertAlmostEqual(gl_net, 0.0, places=2)

        # Verify 0 SLEs across both POS invoices
        self.assertEqual(frappe.db.count("Stock Ledger Entry", {"voucher_no": ["in", [s1["sales_invoice"], s2["sales_invoice"]]]}), 0)

    def test_06_multi_company_omitted_param_isolation(self):
        """When company param is omitted, User Permission restricts returned profiles and trips."""
        from veritylogistics.services.passenger_pos_service import get_veritypos_passenger_context

        other_co = _ensure_company("Phase6 Other Co", "P6O")
        _ensure_logistics_company_settings(other_co)
        other_veh = _ensure_vehicle("P6O-BUS-01", other_co, "Commuter Omnibus", "Company Owned", capacity=0)
        frappe.db.set_value("Vehicle", other_veh, "seating_capacity", 18)
        other_trip = start_passenger_trip(company=other_co, vehicle=other_veh, default_fare=5.0)

        # Restrict user1 to self.company via User Permission
        if not frappe.db.exists("User Permission", {"user": self.user1, "allow": "Company", "for_value": self.company}):
            frappe.get_doc({
                "doctype": "User Permission",
                "user": self.user1,
                "allow": "Company",
                "for_value": self.company,
            }).insert(ignore_permissions=True)

        frappe.set_user(self.user1)
        ctx = get_veritypos_passenger_context()
        self.assertTrue(all(p["company"] == self.company for p in ctx["passenger_profiles"]))
        self.assertNotIn(other_trip, [t["name"] for t in ctx["trips"]])

    def test_07_unified_logistics_settings_and_workspace_consolidation(self):
        """Unified Logistics Settings saves per-company via save_company_settings without mutating global Singles."""
        from veritylogistics.services.settings_service import (
            get_company_settings_for_ui,
            get_logistics_settings,
            save_company_settings,
        )

        frappe.set_user("Administrator")
        other_co = _ensure_company("Phase6 Unified Co", "P6U")
        _ensure_logistics_company_settings(other_co)
        lcs_other = frappe.get_doc("Logistics Company Settings", other_co)
        lcs_other.enable_freight_transport = 1
        lcs_other.enable_commuter_transport = 0
        lcs_other.save(ignore_permissions=True)

        # Record global Singles baseline before company save
        frappe.db.set_single_value("Logistics Settings", "enable_freight_transport", 1)
        frappe.db.set_single_value("Logistics Settings", "enable_commuter_transport", 1)

        # Save self.company via save_company_settings with freight=0, commuter=1
        save_company_settings(
            self.company,
            {"enable_freight_transport": 0, "enable_commuter_transport": 1},
        )

        # Verify global Singles was NOT overwritten by company save
        self.assertEqual(int(frappe.db.get_single_value("Logistics Settings", "enable_freight_transport")), 1)
        self.assertEqual(int(frappe.db.get_single_value("Logistics Settings", "enable_commuter_transport")), 1)

        # Verify self.company and other_co remain completely independent
        self.assertEqual(int(get_logistics_settings(self.company).get("enable_commuter_transport")), 1)
        self.assertEqual(int(get_logistics_settings(self.company).get("enable_freight_transport")), 0)
        self.assertEqual(int(get_logistics_settings(other_co).get("enable_freight_transport")), 1)
        self.assertEqual(int(get_logistics_settings(other_co).get("enable_commuter_transport")), 0)

        ui_other = get_company_settings_for_ui(other_co)
        self.assertTrue(ui_other["has_company_override"])
        self.assertEqual(int(ui_other["values"]["enable_freight_transport"]), 1)

        # Verify only Logistics Settings (and zero Logistics Company Settings) appears in Workspaces
        self.assertEqual(
            frappe.db.count("Workspace Link", {"link_to": "Logistics Company Settings", "parenttype": "Workspace"}),
            0,
        )
        self.assertGreaterEqual(
            frappe.db.count("Workspace Link", {"link_to": "Logistics Settings", "parenttype": "Workspace"}),
            1,
        )

    def test_08_settings_company_permission_isolation_dashboards_and_report_grouping(self):
        """Restricted users cannot read/save another company's settings; dashboards and grouped profitability execute."""
        from veritylogistics.services.dashboard_service import extend_supplier_dashboard, extend_vehicle_dashboard
        from veritylogistics.services.settings_service import get_company_settings_for_ui, save_company_settings
        from veritylogistics.veritylogistics.doctype.freight_booking.freight_booking_dashboard import get_data as fb_dash
        from veritylogistics.veritylogistics.doctype.logistics_trip.logistics_trip_dashboard import get_data as trip_dash
        from veritylogistics.veritylogistics.report.trip_profitability.trip_profitability import execute as exec_tp

        other_co = _ensure_company("Phase6 Unified Co", "P6U")
        frappe.set_user("Administrator")
        if not frappe.db.exists("User Permission", {"user": self.user1, "allow": "Company", "for_value": self.company}):
            frappe.get_doc({
                "doctype": "User Permission",
                "user": self.user1,
                "allow": "Company",
                "for_value": self.company,
            }).insert(ignore_permissions=True)

        # Grant Logistics Manager temporarily to test company-level isolation even with settings role
        u1 = frappe.get_doc("User", self.user1)
        u1.add_roles("Logistics Manager")
        frappe.set_user(self.user1)

        # Permitted company succeeds
        res = get_company_settings_for_ui(self.company)
        self.assertEqual(res["company"], self.company)
        save_company_settings(self.company, {"enable_cargo_insurance": 1})

        # Unpermitted company is blocked on both read and write
        with self.assertRaises(frappe.PermissionError):
            get_company_settings_for_ui(other_co)
        with self.assertRaises(frappe.PermissionError):
            save_company_settings(other_co, {"enable_freight_transport": 0})

        frappe.set_user("Administrator")
        # Dashboards & grouped Trip Profitability report
        self.assertTrue(len(extend_vehicle_dashboard({})["transactions"]) >= 3)
        self.assertTrue(len(extend_supplier_dashboard({})["transactions"]) >= 1)
        self.assertTrue(len(fb_dash()["transactions"]) >= 2)
        self.assertTrue(len(trip_dash()["transactions"]) >= 3)

        for grp in ("Trip", "Vehicle", "External Transporter", "Company"):
            cols, rows = exec_tp({"company": self.company, "group_by": grp})
            self.assertTrue(len(cols) >= 5)
