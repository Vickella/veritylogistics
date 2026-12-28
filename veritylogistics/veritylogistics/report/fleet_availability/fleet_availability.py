import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Vehicle"), "fieldname": "name", "fieldtype": "Link", "options": "Vehicle", "width": 130},
        {"label": _("Type"), "fieldname": "vehicle_type", "fieldtype": "Data", "width": 130},
        {"label": _("Ownership"), "fieldname": "ownership_type", "fieldtype": "Data", "width": 120},
        {"label": _("Operational Status"), "fieldname": "operational_status", "fieldtype": "Data", "width": 130},
        {"label": _("Maintenance Status"), "fieldname": "maintenance_status", "fieldtype": "Data", "width": 130},
        {"label": _("Assigned Driver"), "fieldname": "assigned_driver", "fieldtype": "Link", "options": "Driver", "width": 130},
        {"label": _("Odometer"), "fieldname": "last_odometer", "fieldtype": "Float", "width": 100},
        {"label": _("Next Service Date"), "fieldname": "next_service_date", "fieldtype": "Date", "width": 110},
    ]
    comp_clause, params = get_report_company_clause(filters)
    data = frappe.db.sql(
        f"""
        SELECT name, vehicle_type, ownership_type, operational_status,
               maintenance_status, assigned_driver, last_odometer, next_service_date
        FROM `tabVehicle`
        WHERE is_active = 1 {comp_clause}
        ORDER BY operational_status ASC, name ASC
        """,
        params,
        as_dict=True,
    )
    return columns, data
