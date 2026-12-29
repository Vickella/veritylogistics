frappe.ui.form.on("Freight Booking", {
    refresh(frm) {
        if (frm.is_new() || frm.doc.status === "Cancelled") return;

        frm.add_custom_button(__("Confirm & Create Load"), () => {
            frm.call("confirm_and_create_load").then((r) => {
                if (r.message) {
                    frappe.msgprint(__("Transport Load {0} ready.", [r.message]));
                    frm.reload_doc();
                }
            });
        }, __("Actions"));

        frm.add_custom_button(__("Create Trip"), () => {
            frappe.new_doc("Logistics Trip", {
                company: frm.doc.company,
                trip_type: "Freight",
                route: frm.doc.route,
                planned_departure: frm.doc.planned_loading_date || frappe.datetime.now_datetime(),
            });
        }, __("Actions"));

        frm.add_custom_button(__("View Loads"), () => {
            frappe.set_route("List", "Transport Load", { freight_booking: frm.doc.name });
        }, __("View"));

        if (frm.doc.customer) {
            frm.add_custom_button(__("Customer Profitability"), () => {
                frappe.set_route("query-report", "Customer Profitability", {
                    company: frm.doc.company,
                    customer: frm.doc.customer,
                });
            }, __("View"));
        }
    },
});
