import frappe
from frappe.model.document import Document
from veritylogistics.services.fleet_service import update_vehicle_operational_status


class VehicleInspection(Document):
    def on_update(self):
        if self.has_critical_defect or self.overall_result == "Failed":
            update_vehicle_operational_status(
                self.vehicle,
                "Out of Service",
                "Vehicle Inspection",
                self.name,
                "Failed inspection / critical defect",
            )
