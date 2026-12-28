frappe.ui.form.on("Fuel Log", {
    setup(frm) {
        frm.set_query("supplier", () => ({
            query: "veritylogistics.services.link_query.get_fuel_suppliers",
        }));
        frm.set_query("driver", () => ({
            query: "veritylogistics.services.link_query.get_eligible_drivers",
            filters: { company: frm.doc.company, role_mode: "driver" },
        }));
        frm.set_query("trip", () => {
            const filters = {};
            if (frm.doc.company) filters.company = frm.doc.company;
            if (frm.doc.vehicle) filters.vehicle = frm.doc.vehicle;
            return { filters };
        });
        frm.set_query("fuel_warehouse", () => {
            const filters = { is_group: 0 };
            if (frm.doc.company) filters.company = frm.doc.company;
            return { filters };
        });
        frm.set_query("vehicle", () => {
            const filters = {};
            if (frm.doc.company) filters.company = frm.doc.company;
            return { filters };
        });
    },

    trip(frm) {
        if (!frm.doc.trip) return;
        frappe.db.get_value("Logistics Trip", frm.doc.trip, ["company", "vehicle", "driver", "currency"], (r) => {
            if (!r) return;
            if (r.company && !frm.doc.company) frm.set_value("company", r.company);
            if (r.vehicle && !frm.doc.vehicle) frm.set_value("vehicle", r.vehicle);
            if (r.driver && !frm.doc.driver) frm.set_value("driver", r.driver);
            if (r.currency && !frm.doc.currency) frm.set_value("currency", r.currency);
        });
    },

    vehicle(frm) {
        if (!frm.doc.vehicle) return;
        frappe.db.get_value("Vehicle", frm.doc.vehicle, ["company", "assigned_driver", "fuel_type"], (r) => {
            if (!r) return;
            if (r.company && !frm.doc.company) frm.set_value("company", r.company);
            if (r.assigned_driver && !frm.doc.driver) frm.set_value("driver", r.assigned_driver);
            if (r.fuel_type && !frm.doc.fuel_type) frm.set_value("fuel_type", r.fuel_type);
        });
    },

    quantity_litres(frm) {
        frm.set_value("total_cost", flt(frm.doc.quantity_litres) * flt(frm.doc.unit_price));
    },

    unit_price(frm) {
        frm.set_value("total_cost", flt(frm.doc.quantity_litres) * flt(frm.doc.unit_price));
    },
});
