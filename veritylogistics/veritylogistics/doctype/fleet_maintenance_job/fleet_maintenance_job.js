frappe.ui.form.on("Fleet Maintenance Job", {
    refresh(frm) {
        if (frm.is_new()) return;
        if (frm.doc.status === "Scheduled") {
            frm.add_custom_button(__("Start Maintenance"), () => {
                frm.call("start_maintenance").then(() => frm.reload_doc());
            }, __("Actions"));
        }
        if (["Scheduled", "In Progress", "Awaiting Parts"].includes(frm.doc.status)) {
            frm.add_custom_button(__("Complete Maintenance"), () => {
                frm.call("complete_maintenance").then(() => frm.reload_doc());
            }, __("Actions"));
        }
    }
});
