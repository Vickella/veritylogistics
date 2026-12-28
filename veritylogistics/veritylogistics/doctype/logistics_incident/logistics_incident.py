from frappe.model.document import Document
from veritylogistics.services.fleet_service import update_vehicle_operational_status


class LogisticsIncident(Document):
    def on_update(self):
        if self.incident_type == "Breakdown" and self.vehicle and self.status == "Open":
            update_vehicle_operational_status(
                self.vehicle, "Breakdown", "Logistics Incident", self.name, "Vehicle breakdown reported"
            )
