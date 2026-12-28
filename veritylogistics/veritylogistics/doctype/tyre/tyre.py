from frappe.model.document import Document
from frappe.utils import flt
from veritylogistics.services.settings_service import validate_feature_enabled


class Tyre(Document):
    def validate(self):
        validate_feature_enabled("enable_tyre_management", self.company, "Tyre Management")
        if flt(self.total_mileage_km) > 0 and flt(self.purchase_cost) > 0:
            self.cost_per_km = flt(flt(self.purchase_cost) / flt(self.total_mileage_km), 4)
