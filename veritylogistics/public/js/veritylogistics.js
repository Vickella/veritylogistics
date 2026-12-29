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

// Contextual filtering & automatic data retrieval across operational DocTypes
frappe.ui.form.on("Logistics Trip", {
    setup(frm) {
        frm.set_query("vehicle", () => ({
            filters: {
                company: frm.doc.company,
                operational_status: ["in", ["Available", "Reserved", "Booked"]],
            },
        }));
        frm.set_query("trailer", () => ({
            filters: { company: frm.doc.company, status: "Available" },
        }));
        frm.set_query("primary_driver", () => ({
            filters: { company: frm.doc.company, driver_type: ["!=", "Conductor"], status: "Active" },
        }));
        frm.set_query("conductor", () => ({
            filters: { company: frm.doc.company, driver_type: "Conductor", status: "Active" },
        }));
        frm.set_query("external_transporter", () => ({
            filters: { is_external_transporter: 1 },
        }));
    },
});

frappe.ui.form.on("Fuel Log", {
    setup(frm) {
        frm.set_query("supplier", () => ({ filters: { is_fuel_supplier: 1 } }));
        frm.set_query("trip", () => ({ filters: { company: frm.doc.company } }));
        frm.set_query("vehicle", () => ({ filters: { company: frm.doc.company } }));
    },
    trip(frm) {
        if (!frm.doc.trip) return;
        frappe.db.get_value("Logistics Trip", frm.doc.trip, ["company", "vehicle", "primary_driver"], (r) => {
            if (!r) return;
            if (r.company && !frm.doc.company) frm.set_value("company", r.company);
            if (r.vehicle && !frm.doc.vehicle) frm.set_value("vehicle", r.vehicle);
            if (r.primary_driver && !frm.doc.driver) frm.set_value("driver", r.primary_driver);
        });
    },
    vehicle(frm) {
        if (!frm.doc.vehicle) return;
        frappe.db.get_value("Vehicle", frm.doc.vehicle, ["last_odometer", "company"], (r) => {
            if (!r) return;
            if (r.company && !frm.doc.company) frm.set_value("company", r.company);
            if (r.last_odometer && !frm.doc.odometer_reading) frm.set_value("odometer_reading", r.last_odometer);
        });
    },
    quantity_litres(frm) {
        frm.set_value("total_cost", flt(frm.doc.quantity_litres) * flt(frm.doc.unit_price));
    },
    unit_price(frm) {
        frm.set_value("total_cost", flt(frm.doc.quantity_litres) * flt(frm.doc.unit_price));
    },
});

["Transport Expense", "Driver Advance"].forEach((dt) => {
    frappe.ui.form.on(dt, {
        trip(frm) {
            if (!frm.doc.trip) return;
            frappe.db.get_value("Logistics Trip", frm.doc.trip, ["company", "vehicle", "primary_driver"], (r) => {
                if (!r) return;
                if (r.company && !frm.doc.company) frm.set_value("company", r.company);
                if (r.vehicle && frm.fields_dict.vehicle && !frm.doc.vehicle) frm.set_value("vehicle", r.vehicle);
                if (r.primary_driver && frm.fields_dict.driver && !frm.doc.driver) frm.set_value("driver", r.primary_driver);
            });
        },
    });
});

frappe.ui.form.on("Freight Booking", {
    route(frm) {
        if (!frm.doc.route) return;
        frappe.db.get_value("Logistics Route", frm.doc.route, ["origin", "destination"], (r) => {
            if (!r) return;
            if (r.origin && !frm.doc.loading_location) frm.set_value("loading_location", r.origin);
            if (r.destination && !frm.doc.delivery_location) frm.set_value("delivery_location", r.destination);
        });
    },
});

frappe.ui.form.on("Logistics Company Settings", {
    refresh(frm) {
        if (frm.is_new() || !frm.doc.enable_passenger_transport) return;
        frm.add_custom_button(__("Auto-Configure Passenger POS"), () => {
            frappe.call({
                method: "veritylogistics.services.passenger_pos_service.auto_configure_passenger_pos_defaults",
                args: { company: frm.doc.company, pos_profile: frm.doc.default_pos_profile },
                callback() {
                    frappe.show_alert({ message: __("Passenger POS defaults configured."), indicator: "green" });
                    frm.reload_doc();
                },
            });
        }, __("VerityPOS"));
        frm.add_custom_button(__("Check Passenger POS Readiness"), () => {
            frappe.call({
                method: "veritylogistics.services.passenger_pos_service.check_passenger_pos_readiness",
                args: { company: frm.doc.company, pos_profile: frm.doc.default_pos_profile },
                callback(r) {
                    const res = r.message || {};
                    frappe.msgprint({
                        title: res.ready ? __("Ready for Operations") : __("Configuration Incomplete"),
                        message: res.ready ? __("All required Passenger POS settings are configured.") : (res.missing || []).join("<br>"),
                        indicator: res.ready ? "green" : "orange",
                    });
                },
            });
        }, __("VerityPOS"));
    },
});
