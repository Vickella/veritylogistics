import frappe
from frappe.model.document import Document
from veritylogistics.services.settings_service import validate_feature_enabled


class PassengerSchedule(Document):
    def validate(self):
        validate_feature_enabled("enable_passenger_transport", self.company, "Passenger Transportation")
        if self.vehicle and not self.seating_capacity:
            self.seating_capacity = frappe.db.get_value("Vehicle", self.vehicle, "seating_capacity") or 0
