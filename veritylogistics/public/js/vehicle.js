frappe.ui.form.on("Vehicle", {
    refresh(frm) {
        if (frm.is_new()) return;
        const company = frm.doc.company || frappe.defaults.get_user_default("Company");

        frm.add_custom_button(__("New Trip"), () => {
            frappe.new_doc("Logistics Trip", { company, vehicle: frm.doc.name });
        }, __("Logistics"));

        frm.add_custom_button(__("Record Fuel"), () => {
            frappe.new_doc("Fuel Log", { company, vehicle: frm.doc.name });
        }, __("Logistics"));

        frm.add_custom_button(__("Schedule Maintenance"), () => {
            frappe.new_doc("Fleet Maintenance Job", { company, vehicle: frm.doc.name });
        }, __("Logistics"));

        frm.add_custom_button(__("Log Inspection"), () => {
            frappe.new_doc("Vehicle Inspection", { company, vehicle: frm.doc.name });
        }, __("Logistics"));

        frm.add_custom_button(__("Compliance Document"), () => {
            frappe.new_doc("Compliance Document", { company, vehicle: frm.doc.name });
        }, __("Logistics"));

        frm.add_custom_button(__("Vehicle Profitability"), () => {
            frappe.set_route("query-report", "Trip Profitability", {
                company,
                vehicle: frm.doc.name,
            });
        }, __("Logistics"));
    },
});
