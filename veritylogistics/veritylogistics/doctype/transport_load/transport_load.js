frappe.ui.form.on("Transport Load", {
    refresh(frm) {
        if (!frm.is_new() && !frm.doc.is_internal_operation && frm.doc.billing_status !== "Fully Billed") {
            frm.add_custom_button(__("Generate Sales Invoice"), () => {
                frm.call("generate_sales_invoice", { submit: false }).then((r) => {
                    if (r.message) {
                        frappe.set_route("Form", "Sales Invoice", r.message);
                    }
                });
            }, __("Billing"));
        }
        if (!frm.is_new() && ["In Transit", "Partially Delivered", "Delivered"].includes(frm.doc.status)) {
            frm.add_custom_button(__("Record Proof of Delivery"), () => {
                frappe.new_doc("Proof of Delivery", {
                    company: frm.doc.company,
                    transport_load: frm.doc.name,
                    trip: frm.doc.current_trip,
                    customer: frm.doc.customer,
                    delivery_location: frm.doc.delivery_location,
                    expected_quantity: frm.doc.net_weight || frm.doc.quantity,
                });
            }, __("Actions"));
        }
    }
});
