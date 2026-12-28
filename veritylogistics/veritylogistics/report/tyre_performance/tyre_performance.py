import frappe
from frappe import _
from veritylogistics.services.permission_service import get_report_company_clause


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Tyre Serial"), "fieldname": "serial_number", "fieldtype": "Link", "options": "Tyre", "width": 140},
        {"label": _("Brand"), "fieldname": "brand", "fieldtype": "Data", "width": 120},
        {"label": _("Size"), "fieldname": "tyre_size", "fieldtype": "Data", "width": 110},
        {"label": _("Condition"), "fieldname": "condition", "fieldtype": "Data", "width": 110},
        {"label": _("Vehicle"), "fieldname": "assigned_vehicle", "fieldtype": "Link", "options": "Vehicle", "width": 120},
        {"label": _("Position"), "fieldname": "wheel_position", "fieldtype": "Data", "width": 100},
        {"label": _("Purchase Cost"), "fieldname": "purchase_cost", "fieldtype": "Currency", "width": 110},
        {"label": _("Mileage (km)"), "fieldname": "total_mileage_km", "fieldtype": "Float", "width": 110},
        {"label": _("Cost / km"), "fieldname": "cost_per_km", "fieldtype": "Currency", "width": 100},
        {"label": _("Retreads"), "fieldname": "retread_count", "fieldtype": "Int", "width": 80},
    ]
    comp_clause, params = get_report_company_clause(filters)
    data = frappe.db.sql(
        f"""
        SELECT serial_number, brand, tyre_size, `condition`, assigned_vehicle,
               wheel_position, purchase_cost, total_mileage_km, cost_per_km, retread_count
        FROM `tabTyre`
        WHERE 1=1 {comp_clause}
        ORDER BY total_mileage_km DESC
        """,
        params,
        as_dict=True,
    )
    return columns, data
