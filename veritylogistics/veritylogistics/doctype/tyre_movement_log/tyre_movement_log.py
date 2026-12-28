import frappe
from frappe.model.document import Document
from frappe.utils import flt


class TyreMovementLog(Document):
    def after_insert(self):
        tyre = frappe.get_doc("Tyre", self.tyre)
        if self.event_type == "Install":
            tyre.assigned_vehicle = self.vehicle
            tyre.assigned_trailer = self.trailer
            tyre.wheel_position = self.wheel_position
            tyre.installation_odometer = flt(self.odometer)
            if tyre.condition == "New":
                tyre.condition = "Good"
        elif self.event_type == "Rotate":
            tyre.wheel_position = self.wheel_position
        elif self.event_type == "Remove":
            if flt(self.odometer) > flt(tyre.installation_odometer):
                tyre.total_mileage_km = flt(tyre.total_mileage_km) + (flt(self.odometer) - flt(tyre.installation_odometer))
            tyre.assigned_vehicle = None
            tyre.assigned_trailer = None
            tyre.wheel_position = None
        elif self.event_type == "Retread":
            tyre.retread_count = int(tyre.retread_count or 0) + 1
            tyre.condition = "Retreaded"
        elif self.event_type == "Dispose":
            if flt(self.odometer) > flt(tyre.installation_odometer) and tyre.assigned_vehicle:
                tyre.total_mileage_km = flt(tyre.total_mileage_km) + (flt(self.odometer) - flt(tyre.installation_odometer))
            tyre.assigned_vehicle = None
            tyre.assigned_trailer = None
            tyre.wheel_position = None
            tyre.condition = "Disposed"
        tyre.save(ignore_permissions=True)
