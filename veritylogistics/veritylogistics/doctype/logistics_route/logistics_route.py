from frappe.model.document import Document
from frappe.utils import flt


class LogisticsRoute(Document):
    def validate(self):
        if self.stops and not flt(self.planned_distance_km):
            self.planned_distance_km = sum(flt(s.distance_from_previous_km) for s in self.stops)
        if any(s.is_border_crossing for s in (self.stops or [])):
            self.is_cross_border = 1
