frappe.ui.form.on("Supplier", {
    refresh(frm) {
        if (frm.is_new()) return;
        if (frm.doc.is_transporter || frm.doc.supplier_group === "Transporters") {
            const company = frappe.defaults.get_user_default("Company");
            frm.add_custom_button(__("Assign Subcontracted Trip"), () => {
                frappe.new_doc("Logistics Trip", {
                    company,
                    is_subcontracted: 1,
                    external_transporter: frm.doc.name,
                });
            }, __("Logistics"));

            frm.add_custom_button(__("Transporter Profitability"), () => {
                frappe.set_route("query-report", "Transporter Profitability", {
                    external_transporter: frm.doc.name,
                });
            }, __("Logistics"));
        }
    },
});
