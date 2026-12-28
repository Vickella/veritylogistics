import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from veritylogistics.services.finance_service import _get_company_accounts, _get_or_create_service_item
from veritylogistics.services.settings_service import validate_feature_enabled


class CommuterDailyShift(Document):
    def validate(self):
        validate_feature_enabled("enable_passenger_transport", self.company, "Passenger Transportation")
        if flt(self.expected_revenue) == 0 and self.passenger_count and flt(self.standard_fare) > 0:
            self.expected_revenue = flt(self.passenger_count * flt(self.standard_fare), 2)

        self.total_collections = flt(flt(self.cash_collected) + flt(self.electronic_collected), 2)
        self.cash_variance = flt(self.total_collections - flt(self.expected_revenue), 2)
        self.net_profit = flt(self.total_collections - flt(self.fuel_cost) - flt(self.daily_operating_expenses), 2)

    @frappe.whitelist()
    def post_consolidated_revenue(self, submit=True):
        """Idempotently create a consolidated Sales Invoice for commuter shift collections."""
        if self.sales_invoice and frappe.db.exists("Sales Invoice", self.sales_invoice):
            if frappe.db.get_value("Sales Invoice", self.sales_invoice, "docstatus") != 2:
                return self.sales_invoice

        if flt(self.total_collections) <= 0:
            frappe.throw(_("Total Collections must be greater than zero to post consolidated revenue."))

        customer = self.customer or frappe.db.get_value("Customer", {"customer_name": "Commuter Cash Passenger"}, "name")
        if not customer:
            cust = frappe.get_doc({
                "doctype": "Customer",
                "customer_name": "Commuter Cash Passenger",
                "customer_type": "Individual",
                "customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "Individual",
                "territory": frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories",
            })
            cust.insert(ignore_permissions=True)
            customer = cust.name

        accounts = _get_company_accounts(self.company)
        item_code = _get_or_create_service_item(accounts.passenger_item, "Passenger Fare Revenue")

        si = frappe.get_doc({
            "doctype": "Sales Invoice",
            "company": self.company,
            "customer": customer,
            "posting_date": self.shift_date,
            "currency": self.currency or frappe.get_cached_value("Company", self.company, "default_currency"),
            "cost_center": accounts.cost_center,
            "logistics_vehicle": self.vehicle,
            "items": [
                {
                    "item_code": item_code,
                    "item_name": f"Commuter Daily Fare Collection ({self.vehicle})",
                    "description": f"Shift {self.name} | Route {self.route} | Trips: {self.number_of_trips}",
                    "qty": 1,
                    "rate": flt(self.total_collections),
                    "income_account": accounts.passenger_income_account,
                    "cost_center": accounts.cost_center,
                }
            ],
        })
        si.insert(ignore_permissions=True)
        if submit:
            si.submit()

        self.db_set("sales_invoice", si.name)
        self.db_set("status", "Settled")
        return si.name
