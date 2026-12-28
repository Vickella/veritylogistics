import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from veritylogistics.services.finance_service import create_fuel_stock_entry
from veritylogistics.services.settings_service import get_logistics_settings, validate_feature_enabled


class FuelLog(Document):
    def validate(self):
        validate_feature_enabled("enable_fuel_management", self.company, "Fuel Management")
        if self.trip:
            trip_info = frappe.db.get_value(
                "Logistics Trip", self.trip, ["company", "vehicle", "primary_driver"], as_dict=True
            )
            if trip_info:
                if not self.company:
                    self.company = trip_info.company
                if not self.vehicle:
                    self.vehicle = trip_info.vehicle
                if not self.driver and trip_info.primary_driver:
                    self.driver = trip_info.primary_driver

        if flt(self.quantity_litres) <= 0 or flt(self.unit_price) < 0:
            frappe.throw(_("Fuel quantity must be positive and unit price cannot be negative."))

        self.total_cost = flt(flt(self.quantity_litres) * flt(self.unit_price), 2)
        self.title = f"{self.vehicle or 'Vehicle'} — {flt(self.quantity_litres, 1)}L {self.fuel_type or 'Fuel'} ({self.fuel_date or ''})".strip()
        self._compute_efficiency_and_anomalies()

    def _compute_efficiency_and_anomalies(self):
        anomalies = []
        v = frappe.db.get_value(
            "Vehicle",
            self.vehicle,
            ["last_odometer", "fuel_tank_capacity", "expected_fuel_consumption"],
            as_dict=True,
        ) or {}

        if flt(v.get("fuel_tank_capacity")) > 0 and flt(self.quantity_litres) > flt(v.get("fuel_tank_capacity")):
            anomalies.append(
                f"Quantity ({self.quantity_litres} L) exceeds tank capacity ({v.get('fuel_tank_capacity')} L)."
            )

        prev_odo = flt(v.get("last_odometer"))
        self.previous_odometer = prev_odo
        self.expected_km_per_litre = flt(v.get("expected_fuel_consumption"))

        if flt(self.odometer_reading) > 0:
            if prev_odo > 0 and flt(self.odometer_reading) < prev_odo:
                anomalies.append(f"Odometer ({self.odometer_reading}) is lower than vehicle's last odometer ({prev_odo}).")
            elif prev_odo > 0 and flt(self.odometer_reading) > prev_odo:
                dist = flt(self.odometer_reading - prev_odo, 2)
                self.distance_covered = dist
                self.km_per_litre = flt(dist / flt(self.quantity_litres), 2)
                self.litres_per_100km = flt((flt(self.quantity_litres) / dist) * 100.0, 2) if dist > 0 else 0
                self.cost_per_km = flt(self.total_cost / dist, 3) if dist > 0 else 0

                if self.expected_km_per_litre > 0:
                    tol = flt(get_logistics_settings(self.company).get("fuel_variance_tolerance_pct") or 15) / 100.0
                    min_expected = self.expected_km_per_litre * (1.0 - tol)
                    if self.km_per_litre < min_expected:
                        anomalies.append(
                            f"Low efficiency: {self.km_per_litre} km/L vs expected {self.expected_km_per_litre} km/L."
                        )

        if self.receipt_reference:
            dup = frappe.db.exists(
                "Fuel Log",
                {
                    "vehicle": self.vehicle,
                    "receipt_reference": self.receipt_reference,
                    "name": ["!=", self.name or ""],
                },
            )
            if dup:
                anomalies.append(f"Possible duplicate fuel receipt '{self.receipt_reference}' (see {dup}).")

        self.anomaly_flag = 1 if anomalies else 0
        self.anomaly_notes = "\n".join(anomalies)

    def on_update(self):
        if flt(self.odometer_reading) > 0:
            curr_odo = flt(frappe.db.get_value("Vehicle", self.vehicle, "last_odometer"))
            if flt(self.odometer_reading) > curr_odo:
                frappe.db.set_value("Vehicle", self.vehicle, "last_odometer", flt(self.odometer_reading))

    @frappe.whitelist()
    def issue_from_company_tank(self):
        validate_feature_enabled("enable_fuel_inventory", self.company, "Fuel Inventory Management")
        return create_fuel_stock_entry(self.name)
