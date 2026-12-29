frappe.ui.form.on("POS Profile", {
    setup(frm) {
        frm.set_query("default_conductor", () => ({
            filters: {
                company: frm.doc.company,
                driver_type: "Conductor",
                status: "Active",
            },
        }));
        frm.set_query("default_vehicle", () => ({
            filters: {
                company: frm.doc.company,
            },
        }));
        frm.set_query("default_passenger_item", () => ({
            filters: {
                is_stock_item: 0,
                disabled: 0,
            },
        }));
        frm.set_query("conductor_clearing_account", () => ({
            filters: {
                company: frm.doc.company,
                is_group: 0,
                root_type: "Asset",
                account_type: ["not in", ["Cash", "Bank"]],
            },
        }));
    },

    refresh(frm) {
        frm.trigger("toggle_passenger_mode_fields");
        if (frm.doc.pos_operational_mode === "Passenger Ticketing POS" && !frm.is_new()) {
            frm.add_custom_button(__("Auto-Configure Passenger Defaults"), () => {
                frappe.call({
                    method: "veritylogistics.services.passenger_pos_service.auto_configure_passenger_pos_defaults",
                    args: { company: frm.doc.company, pos_profile: frm.doc.name },
                    callback(r) {
                        if (r.message) {
                            frappe.show_alert({ message: __("Passenger POS defaults applied."), indicator: "green" });
                            frm.reload_doc();
                        }
                    },
                });
            }, __("VerityLogistics"));
            frm.add_custom_button(__("Check Readiness"), () => {
                frappe.call({
                    method: "veritylogistics.services.passenger_pos_service.check_passenger_pos_readiness",
                    args: { company: frm.doc.company, pos_profile: frm.doc.name },
                    callback(r) {
                        const res = r.message || {};
                        if (res.ready) {
                            frappe.msgprint({ title: __("POS Profile Ready"), message: __("All required passenger POS settings are configured."), indicator: "green" });
                        } else {
                            frappe.msgprint({
                                title: __("Configuration Incomplete"),
                                message: (res.missing || []).map((m) => `<li>${frappe.utils.escape_html(m)}</li>`).join(""),
                                indicator: "orange",
                            });
                        }
                    },
                });
            }, __("VerityLogistics"));
        }
    },

    pos_operational_mode(frm) {
        frm.trigger("toggle_passenger_mode_fields");
    },

    toggle_passenger_mode_fields(frm) {
        const is_pax = frm.doc.pos_operational_mode === "Passenger Ticketing POS";
        const retail_only = [
            "warehouse", "campaign", "item_groups", "hide_images",
            "hide_unavailable_items", "auto_add_item_to_cart", "validate_stock_on_save",
        ];
        retail_only.forEach((f) => frm.set_df_property(f, "hidden", is_pax ? 1 : 0));
        frm.set_df_property("warehouse", "reqd", is_pax ? 0 : 1);
        frm.refresh_fields();
    },
});
