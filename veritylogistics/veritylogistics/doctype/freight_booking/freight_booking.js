frappe.ui.form.on("Freight Booking", {
    refresh(frm) {
        if (!frm.is_new() && frm.doc.status !== "Cancelled") {
            frm.add_custom_button(__("Confirm & Create Load"), () => {
                frm.call("confirm_and_create_load").then((r) => {
                    if (r.message) {
                        frappe.msgprint(__("Transport Load {0} ready.", [r.message]));
                        frm.reload_doc();
                    }
                });
            }, __("Actions"));
        }
    }
});
