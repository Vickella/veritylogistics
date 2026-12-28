frappe.provide("veritylogistics");

veritylogistics.get_company_features = function (company) {
    return frappe.call({
        method: "veritylogistics.services.settings_service.get_enabled_features",
        args: { company: company || frappe.defaults.get_user_default("Company") },
    });
};

// Dynamically adapt VerityLogistics Workspace cards/shortcuts to the active company's enabled models
$(document).on("page-change", function () {
    const route = frappe.get_route();
    if (!route || route[0] !== "Workspaces" || route[1] !== "VerityLogistics") return;

    veritylogistics.get_company_features().then((r) => {
        const f = r.message || {};
        setTimeout(() => {
            if (!f.enable_freight_transport && !f.enable_subcontracted_transport) {
                $('[data-card-name="Freight & Dispatch"]').closest(".ce-block").hide();
                $('[data-shortcut-name="New Booking"]').closest(".ce-block").hide();
            }
            if (!f.enable_passenger_transport) {
                $('[data-card-name="Passenger Transport"]').closest(".ce-block").hide();
                $('[data-shortcut-name="Passenger Booking"]').closest(".ce-block").hide();
            }
        }, 400);
    });
});

// System-wide contextual Link filters for VerityLogistics operational forms
const VL_OPERATIONAL_DOCTYPES = [
    "Logistics Trip",
    "Freight Booking",
    "Transport Load",
    "Fleet Maintenance Job",
    "Driver Advance",
    "Transport Expense",
    "Vehicle Inspection",
    "Logistics Incident",
    "Passenger Booking",
    "Commuter Daily Shift",
    "Trip Ticketing Shift",
    "Conductor Daily Settlement",
];

VL_OPERATIONAL_DOCTYPES.forEach((dt) => {
    frappe.ui.form.on(dt, {
        setup(frm) {
            if (frm.fields_dict.driver) {
                frm.set_query("driver", () => ({
                    query: "veritylogistics.services.link_query.get_eligible_drivers",
                    filters: { company: frm.doc.company, role_mode: "driver" },
                }));
            }
            if (frm.fields_dict.conductor) {
                frm.set_query("conductor", () => ({
                    query: "veritylogistics.services.link_query.get_eligible_drivers",
                    filters: { company: frm.doc.company, role_mode: "conductor" },
                }));
            }
            if (frm.fields_dict.external_transporter) {
                frm.set_query("external_transporter", () => ({
                    query: "veritylogistics.services.link_query.get_external_transporters",
                }));
            }
            if (frm.fields_dict.vehicle) {
                frm.set_query("vehicle", () => {
                    const filters = {};
                    if (frm.doc.company) filters.company = frm.doc.company;
                    return { filters };
                });
            }
            if (frm.fields_dict.trailer) {
                frm.set_query("trailer", () => {
                    const filters = {};
                    if (frm.doc.company) filters.company = frm.doc.company;
                    return { filters };
                });
            }
            if (frm.fields_dict.trip) {
                frm.set_query("trip", () => {
                    const filters = {};
                    if (frm.doc.company) filters.company = frm.doc.company;
                    if (frm.doc.vehicle) filters.vehicle = frm.doc.vehicle;
                    return { filters };
                });
            }
        },
    });
});
