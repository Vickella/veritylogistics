frappe.ui.form.on("Commuter Daily Shift", {
    refresh(frm) {
        if (!frm.is_new() && !frm.doc.sales_invoice) {
            frm.add_custom_button(__("Post Consolidated Revenue"), () => {
                frm.call("post_consolidated_revenue", { submit: true }).then((r) => {
                    if (r.message) frappe.set_route("Form", "Sales Invoice", r.message);
                });
            }, __("Billing"));
        }
    }
});
