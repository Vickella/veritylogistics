import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, flt, now_datetime, nowdate

from veritylogistics.services.finance_service import (
    create_maintenance_purchase_invoice,
    issue_maintenance_parts_stock_entry,
)
from veritylogistics.services.fleet_service import update_vehicle_operational_status
from veritylogistics.services.settings_service import validate_feature_enabled


class FleetMaintenanceJob(Document):
    def validate(self):
        validate_feature_enabled("enable_maintenance_management", self.company, "Maintenance Management")
        parts_total = 0.0
        for row in self.parts or []:
            row.amount = flt(flt(row.qty) * flt(row.rate), 2)
            parts_total += row.amount
        self.parts_cost = flt(parts_total, 2)
        self.total_cost = flt(self.parts_cost + flt(self.labour_cost) + flt(self.external_service_cost), 2)

    @frappe.whitelist()
    def start_maintenance(self):
        self.db_set("status", "In Progress")
        self.db_set("start_date", self.start_date or now_datetime())
        if self.asset_type == "Vehicle" and self.vehicle:
            frappe.db.set_value("Vehicle", self.vehicle, "maintenance_status", "Under Maintenance")
            update_vehicle_operational_status(self.vehicle, "Under Maintenance", "Fleet Maintenance Job", self.name, "Workshop job started")
        elif self.asset_type == "Trailer" and self.trailer:
            frappe.db.set_value("Trailer", self.trailer, "operational_status", "Under Maintenance")
        return "In Progress"

    @frappe.whitelist()
    def complete_maintenance(self):
        self.db_set("status", "Completed")
        self.db_set("completion_date", self.completion_date or now_datetime())
        if self.asset_type == "Vehicle" and self.vehicle:
            v = frappe.db.get_value(
                "Vehicle",
                self.vehicle,
                ["service_interval_km", "service_interval_days", "last_odometer"],
                as_dict=True,
            ) or {}
            odo = flt(self.odometer_at_service) or flt(v.get("last_odometer"))
            next_odo = self.next_service_odometer or (int(odo) + int(v.get("service_interval_km") or 10000))
            next_date = self.next_service_date or add_days(nowdate(), int(v.get("service_interval_days") or 90))
            frappe.db.set_value("Vehicle", self.vehicle, {
                "maintenance_status": "Operational",
                "next_service_odometer": next_odo,
                "next_service_date": next_date,
            })
            update_vehicle_operational_status(self.vehicle, "Available", "Fleet Maintenance Job", self.name, "Maintenance completed")
        elif self.asset_type == "Trailer" and self.trailer:
            frappe.db.set_value("Trailer", self.trailer, "operational_status", "Available")
        return "Completed"

    @frappe.whitelist()
    def issue_spare_parts(self):
        return issue_maintenance_parts_stock_entry(self.name)

    @frappe.whitelist()
    def create_workshop_invoice(self, submit=False):
        return create_maintenance_purchase_invoice(self.name, submit=bool(submit))
