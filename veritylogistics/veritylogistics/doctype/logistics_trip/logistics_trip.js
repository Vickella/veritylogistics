frappe.ui.form.on("Logistics Trip", {
    refresh(frm) {
        if (frm.is_new()) return;
        if (["Draft", "Planned"].includes(frm.doc.status)) {
            frm.add_custom_button(__("Assign Resources"), () => {
                frm.call("assign_resources").then(() => frm.reload_doc());
            }, __("Dispatch"));
        }
        if (["Draft", "Planned", "Assigned", "Ready for Dispatch"].includes(frm.doc.status)) {
            frm.add_custom_button(__("Dispatch Trip"), () => {
                frm.call("dispatch_trip").then(() => frm.reload_doc());
            }, __("Dispatch"));
        }
        if (["Dispatched", "In Transit", "Arrived", "Unloading"].includes(frm.doc.status)) {
            frm.add_custom_button(__("Complete Trip"), () => {
                frm.call("complete_trip").then(() => frm.reload_doc());
            }, __("Dispatch"));
        }
        frm.add_custom_button(__("Record Fuel"), () => {
            frappe.new_doc("Fuel Log", {
                company: frm.doc.company,
                trip: frm.doc.name,
                vehicle: frm.doc.vehicle,
                driver: frm.doc.primary_driver,
            });
        }, __("Operations"));
        frm.add_custom_button(__("Record Expense"), () => {
            frappe.new_doc("Transport Expense", {
                company: frm.doc.company,
                trip: frm.doc.name,
                vehicle: frm.doc.vehicle,
                driver: frm.doc.primary_driver,
            });
        }, __("Operations"));
        frm.add_custom_button(__("Issue Driver Advance"), () => {
            frappe.new_doc("Driver Advance", {
                company: frm.doc.company,
                trip: frm.doc.name,
                vehicle: frm.doc.vehicle,
                driver: frm.doc.primary_driver,
            });
        }, __("Operations"));
        frm.add_custom_button(__("Log Inspection"), () => {
            frappe.new_doc("Vehicle Inspection", {
                company: frm.doc.company,
                trip: frm.doc.name,
                vehicle: frm.doc.vehicle,
                driver: frm.doc.primary_driver,
            });
        }, __("Compliance"));
        frm.add_custom_button(__("Report Incident"), () => {
            frappe.new_doc("Logistics Incident", {
                company: frm.doc.company,
                trip: frm.doc.name,
                vehicle: frm.doc.vehicle,
                driver: frm.doc.primary_driver,
            });
        }, __("Compliance"));
        frm.add_custom_button(__("Trip Profitability"), () => {
            frappe.set_route("query-report", "Trip Profitability", {
                company: frm.doc.company,
                vehicle: frm.doc.vehicle,
            });
        }, __("View"));
        if (frm.doc.is_subcontracted && frm.doc.external_transporter && !frm.doc.subcontractor_purchase_invoice) {
            frm.add_custom_button(__("Create Subcontractor Invoice"), () => {
                frm.call("generate_subcontractor_invoice", { submit: false }).then((r) => {
                    if (r.message) frappe.set_route("Form", "Purchase Invoice", r.message);
                });
            }, __("Billing"));
        }
    },
});
