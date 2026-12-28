import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from veritylogistics.services.finance_service import post_conductor_settlement_journal
from veritylogistics.services.settings_service import validate_feature_enabled


class ConductorDailySettlement(Document):
    def validate(self):
        validate_feature_enabled("enable_passenger_transport", self.company, "Passenger Transportation")
        if not self.conductor_user and self.conductor:
            self.conductor_user = frappe.db.get_value("Driver", self.conductor, "conductor_user")
        self._recalculate_totals()

    def _recalculate_totals(self):
        vehicles = set()
        tickets = 0
        gross = 0.0
        disc = 0.0
        refunds = 0.0
        net = 0.0
        cash = 0.0
        electronic = 0.0
        credit = 0.0
        trip_names = []

        for row in self.shifts or []:
            if not row.trip_ticketing_shift:
                continue
            s = frappe.db.get_value(
                "Trip Ticketing Shift",
                row.trip_ticketing_shift,
                [
                    "trip", "vehicle", "route", "tickets_sold",
                    "gross_ticket_revenue", "discounts_total", "refunds_total",
                    "net_ticket_revenue", "cash_sales", "electronic_sales", "credit_sales",
                ],
                as_dict=True,
            ) or {}
            row.trip = s.get("trip")
            row.vehicle = s.get("vehicle")
            row.route = s.get("route")
            row.tickets_sold = int(s.get("tickets_sold") or 0)
            row.cash_sales = flt(s.get("cash_sales"))
            row.electronic_sales = flt(s.get("electronic_sales"))
            row.net_ticket_revenue = flt(s.get("net_ticket_revenue"))

            if s.get("vehicle"):
                vehicles.add(s.get("vehicle"))
            if s.get("trip"):
                trip_names.append(s.get("trip"))
            tickets += int(s.get("tickets_sold") or 0)
            gross += flt(s.get("gross_ticket_revenue"))
            disc += flt(s.get("discounts_total"))
            refunds += flt(s.get("refunds_total"))
            net += flt(s.get("net_ticket_revenue"))
            cash += flt(s.get("cash_sales"))
            electronic += flt(s.get("electronic_sales"))
            credit += flt(s.get("credit_sales"))

        # Auto-sum approved cash expenses paid from Conductor Collections for these trips if not overridden
        if trip_names and not flt(self.approved_cash_expenses):
            exp = frappe.db.sql(
                """
                SELECT COALESCE(SUM(amount), 0)
                FROM `tabTransport Expense`
                WHERE trip IN %s AND payment_source = 'Conductor Collections' AND status = 'Approved'
                """,
                (tuple(trip_names),),
            )[0][0]
            self.approved_cash_expenses = flt(exp, 2)

        self.vehicles_operated = ", ".join(sorted(vehicles))
        self.trips_completed = len(self.shifts or [])
        self.tickets_sold = tickets
        self.gross_ticket_revenue = flt(gross, 2)
        self.discounts_total = flt(disc, 2)
        self.refunds_total = flt(refunds, 2)
        self.net_ticket_revenue = flt(net, 2)
        self.expected_cash_collections = flt(cash, 2)
        self.expected_electronic_collections = flt(electronic, 2)
        self.credit_sales = flt(credit, 2)

        expected_remit = flt(
            flt(self.opening_cash_float)
            + self.expected_cash_collections
            - flt(self.approved_cash_expenses)
            - flt(self.interim_cash_remittances),
            2,
        )
        self.expected_cash_remittance = expected_remit

        actual_remit = flt(self.actual_cash_remitted)
        diff = flt(actual_remit - expected_remit, 2)
        if diff < 0:
            self.cash_shortage = abs(diff)
            self.cash_overage = 0.0
            if self.discrepancy_status == "None":
                self.discrepancy_status = "Pending Review"
        elif diff > 0:
            self.cash_shortage = 0.0
            self.cash_overage = diff
            if self.discrepancy_status == "None":
                self.discrepancy_status = "Pending Review"
        else:
            self.cash_shortage = 0.0
            self.cash_overage = 0.0
            self.discrepancy_status = "None"

    @frappe.whitelist()
    def consolidate_shifts(self):
        """Auto-fetch all closed, unlinked Trip Ticketing Shifts for this conductor and date."""
        shifts = frappe.get_all(
            "Trip Ticketing Shift",
            filters={
                "company": self.company,
                "conductor": self.conductor,
                "shift_date": self.settlement_date,
                "status": ["in", ["Sold Out / Auto Closed", "Manually Closed"]],
                "conductor_settlement": ["in", ["", None]],
            },
            pluck="name",
        )
        existing = {r.trip_ticketing_shift for r in (self.shifts or [])}
        for s_name in shifts:
            if s_name not in existing:
                s_doc = frappe.get_doc("Trip Ticketing Shift", s_name)
                s_doc.recompute_totals()
                self.append("shifts", {"trip_ticketing_shift": s_name})
        self.save(ignore_permissions=True)
        return len(self.shifts or [])

    @frappe.whitelist()
    def submit_settlement(self):
        self._recalculate_totals()
        self.status = "Submitted"
        self.save(ignore_permissions=True)
        return "Submitted"

    @frappe.whitelist()
    def approve_settlement(self):
        """Enforce maker-checker: conductor cannot approve their own settlement."""
        approver_roles = {
            "System Manager", "Logistics Manager", "Passenger Transport Manager",
            "Settlement Approver", "Transport Approver",
        }
        if not (set(frappe.get_roles(frappe.session.user)) & approver_roles):
            frappe.throw(_("You do not have permission to approve Conductor Settlements."), frappe.PermissionError)

        if self.conductor_user and self.conductor_user == frappe.session.user and frappe.session.user != "Administrator":
            frappe.throw(_("Segregation of duties: Conductors cannot approve their own settlement."), frappe.PermissionError)

        self.approved_by = frappe.session.user
        self.status = "Approved"
        self.save(ignore_permissions=True)
        return "Approved"

    @frappe.whitelist()
    def settle_and_post(self):
        """Post remittance & discrepancy Journal Entry and mark linked shifts Settled."""
        if self.status not in ("Approved", "Submitted"):
            frappe.throw(_("Settlement must be Submitted or Approved before posting."))
        je = post_conductor_settlement_journal(self.name)
        for row in self.shifts or []:
            if row.trip_ticketing_shift:
                frappe.db.set_value("Trip Ticketing Shift", row.trip_ticketing_shift, {
                    "status": "Settled",
                    "conductor_settlement": self.name,
                })
        self.reload()
        return je
