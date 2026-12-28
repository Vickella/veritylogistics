frappe.ui.form.on("Passenger Booking", {
    refresh(frm) {
        if (!frm.is_new() && ["Confirmed", "Boarded"].includes(frm.doc.status)) {
            frm.add_custom_button(__("Cancel & Refund"), () => {
                frm.call("cancel_and_refund").then(() => frm.reload_doc());
            }, __("Actions"));
        }
    }
});
