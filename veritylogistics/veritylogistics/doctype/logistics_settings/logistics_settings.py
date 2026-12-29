import frappe
from frappe import _
from frappe.model.document import Document


COMPANY_SYNC_FIELDS = (
    "default_branch",
    "default_cost_center",
    "enable_freight_transport",
    "enable_scheduled_passenger",
    "enable_commuter_transport",
    "enable_charter_transport",
    "enable_internal_transport",
    "enable_subcontracted_transport",
    "enable_fleet_management",
    "enable_passenger_transport",
    "enable_load_management",
    "enable_trailer_management",
    "enable_weighbridge_recording",
    "enable_partial_loading",
    "enable_proof_of_delivery",
    "default_billing_policy",
    "invoice_generation_policy",
    "enable_passenger_ticketing",
    "enable_veritypos_ticketing",
    "default_pos_profile",
    "walk_in_passenger_customer",
    "ticket_print_format",
    "enable_seat_reservations",
    "enable_recurring_schedules",
    "enable_conductor_assignments",
    "auto_close_ticketing_at_capacity",
    "enable_daily_conductor_settlements",
    "enable_passenger_manifests",
    "enable_segment_capacity_mode",
    "enable_fuel_management",
    "enable_fuel_inventory",
    "enable_maintenance_management",
    "enable_tyre_management",
    "enable_driver_advances",
    "enable_expense_approvals",
    "enable_cargo_insurance",
    "enable_multi_currency",
    "fuel_variance_tolerance_pct",
    "default_income_account",
    "passenger_income_account",
    "brokerage_income_account",
    "default_expense_account",
    "fuel_expense_account",
    "subcontractor_expense_account",
    "driver_advance_account",
    "conductor_cash_clearing_account",
    "cash_shortage_account",
    "default_cash_account",
    "default_bank_account",
    "default_fuel_warehouse",
    "default_freight_item",
    "default_passenger_item",
    "default_subcontract_item",
)


class LogisticsSettings(Document):
    def validate(self):
        self.enable_passenger_transport = int(
            bool(
                self.enable_scheduled_passenger
                or self.enable_commuter_transport
                or self.enable_charter_transport
                or self.enable_passenger_transport
            )
        )
        if self.driver_advance_account:
            acc_type = frappe.db.get_value("Account", self.driver_advance_account, "account_type")
            if acc_type in ("Cash", "Bank"):
                frappe.throw(
                    _(
                        "Driver Advance Clearing Account ({0}) cannot be a Cash or Bank account. Select a Current Asset / Advance Clearing account."
                    ).format(self.driver_advance_account)
                )

    def on_update(self):
        target_company = self.company or self.default_company or frappe.defaults.get_user_default("Company")
        if not target_company or not frappe.db.exists("Company", target_company):
            return
        if self.flags.get("skip_company_settings_sync"):
            return

        if frappe.db.exists("Logistics Company Settings", target_company):
            cs = frappe.get_doc("Logistics Company Settings", target_company)
        else:
            cs = frappe.new_doc("Logistics Company Settings")
            cs.company = target_company

        for fieldname in COMPANY_SYNC_FIELDS:
            if hasattr(cs, fieldname):
                cs.set(fieldname, self.get(fieldname))

        cs.flags.ignore_permissions = True
        cs.save()
