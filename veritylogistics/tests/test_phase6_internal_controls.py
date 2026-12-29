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

        trip = start_passenger_trip(pos_profile=self.profile, vehicle=self.veh_allowed, route=self.route_name, default_fare=8.0)
        sell_passenger_tickets(trip=trip, passenger_count=2, payment_method="Cash", boarding_stop=self.loc_a, alighting_stop=self.loc_c, pos_profile=self.profile)

        # Conductor cannot self-submit (submit=1) settlement
        with self.assertRaises(frappe.PermissionError):
            create_conductor_day_end_settlement(company=self.company, conductor=self.cond1, actual_cash_counted=16.0, submit=1)

    def test_02_strict_dropoff_and_route_fare_precedence(self):
        """Drop-offs must reject mismatched destinations and unboarded reservations; route-level fare_rules resolve automatically."""
        trip = start_passenger_trip(pos_profile=self.profile, vehicle=self.veh_allowed, route=self.route_name, default_fare=8.0)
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

        trip = start_passenger_trip(pos_profile=self.profile, vehicle=self.veh_allowed, route=self.route_name, default_fare=8.0)
        with self.assertRaises(frappe.ValidationError):
            sell_passenger_tickets(trip=trip, passenger_count=1, payment_method="NonExistentPay", pos_profile=self.profile)

        if frappe.db.exists("Mode of Payment", "Card"):
            with self.assertRaises(frappe.PermissionError):
                sell_passenger_tickets(trip=trip, passenger_count=1, payment_method="Card", pos_profile=self.profile)
