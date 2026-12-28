frappe.ui.form.on("Driver Advance", {
    refresh(frm) {
        if (frm.is_new()) return;
        if (["Draft", "Requested"].includes(frm.doc.status)) {
            frm.add_custom_button(__("Approve Advance"), () => {
                frm.call("approve_advance").then(() => frm.reload_doc());
            }, __("Actions"));
        }
        if (["Approved", "Requested", "Draft"].includes(frm.doc.status) && !frm.doc.payment_journal_entry) {
            frm.add_custom_button(__("Pay Advance"), () => {
                frm.call("pay_advance").then(() => frm.reload_doc());
            }, __("Actions"));
        }
        if (["Paid", "Settlement Submitted"].includes(frm.doc.status) && !frm.doc.settlement_journal_entry) {
            frm.add_custom_button(__("Settle Advance"), () => {
                frm.call("settle_advance").then(() => frm.reload_doc());
            }, __("Actions"));
        }
    }
});
