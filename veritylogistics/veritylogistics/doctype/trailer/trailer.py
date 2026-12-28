import frappe
from frappe import _
from frappe.model.document import Document
from veritylogistics.services.settings_service import validate_feature_enabled


class Trailer(Document):
    def validate(self):
        validate_feature_enabled("enable_trailer_management", self.company, "Trailer Management")
        if self.ownership_type in ("Subcontracted", "Third-Party Managed", "Hired") and self.asset:
            frappe.throw(_("External or hired trailers cannot be linked to a company fixed Asset."))
        if self.ownership_type in ("Subcontracted", "Third-Party Managed") and not self.external_transporter:
            frappe.throw(_("External Transporter is required for {0} trailers.").format(self.ownership_type))
