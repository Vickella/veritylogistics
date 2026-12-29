frappe.ui.form.on("Logistics Settings", {
    setup(frm) {
        const company_filter = () => ({
            filters: {
                company: frm.doc.company || frm.doc.default_company || frappe.defaults.get_user_default("Company"),
            },
        });
        const non_group_account_filter = () => ({
            filters: {
                company: frm.doc.company || frm.doc.default_company || frappe.defaults.get_user_default("Company"),
                is_group: 0,
            },
        });

        [
            "default_cost_center",
            "default_fuel_warehouse",
            "default_pos_profile",
        ].forEach((fn) => frm.set_query(fn, company_filter));

        [
            "default_income_account",
            "passenger_income_account",
            "brokerage_income_account",
            "default_expense_account",
            "fuel_expense_account",
            "subcontractor_expense_account",
            "driver_advance_account",
            "conductor_cash_clearing_account",
            "cash_shortage_account",
            "default_cash_account",
            "default_bank_account",
        ].forEach((fn) => frm.set_query(fn, non_group_account_filter));
    },

    onload(frm) {
        const default_co =
            frappe.defaults.get_user_default("Company") ||
            frm.doc.company ||
            frm.doc.default_company;
        if (default_co) {
            frm._loading_company_settings = true;
            frm.doc.company = default_co;
            load_company_into_settings_form(frm, default_co);
        }
    },

    refresh(frm) {
        render_company_status(frm);
        setup_company_save_action(frm);
    },

    company(frm) {
        if (frm._loading_company_settings) {
            frm._loading_company_settings = false;
            return;
        }
        setup_company_save_action(frm);
        if (!frm.doc.company) {
            render_company_status(frm);
            return;
        }
        load_company_into_settings_form(frm, frm.doc.company);
    },
});

function setup_company_save_action(frm) {
    if (!frm.doc.company) {
        return;
    }
    frm.page.set_primary_action(__("Save"), () => {
        save_active_company_settings(frm);
    });
}

function save_active_company_settings(frm) {
    const company = frm.doc.company;
    if (!company) {
        return frm.save();
    }
    const payload = {};
    (frm.meta.fields || []).forEach((df) => {
        if (
            df.fieldname &&
            !["Tab Break", "Section Break", "Column Break", "HTML", "Button"].includes(df.fieldtype) &&
            !["company"].includes(df.fieldname)
        ) {
            payload[df.fieldname] = frm.doc[df.fieldname];
        }
    });

    frappe.call({
        method: "veritylogistics.services.settings_service.save_company_settings",
        args: {
            company,
            values: payload,
        },
        freeze: true,
        freeze_message: __("Saving settings for {0}...", [company]),
        callback(r) {
            if (!r.message) return;
            const { values, has_company_override } = r.message;
            Object.keys(values || {}).forEach((k) => {
                if (k !== "name" && k !== "doctype" && k !== "company") {
                    frm.doc[k] = values[k];
                }
            });
            frm._has_company_override = Boolean(has_company_override);
            frm.doc.__unsaved = 0;
            frm.refresh_fields();
            frm.toolbar.refresh();
            render_company_status(frm);
            frappe.show_alert({
                message: __("Saved Logistics Settings for {0} (global defaults unchanged).", [company]),
                indicator: "green",
            });
        },
    });
}

function load_company_into_settings_form(frm, company) {
    frappe.call({
        method: "veritylogistics.services.settings_service.get_company_settings_for_ui",
        args: { company },
        callback(r) {
            frm._loading_company_settings = false;
            if (!r.message) return;
            const { values, has_company_override } = r.message;
            Object.keys(values || {}).forEach((k) => {
                if (k !== "name" && k !== "doctype" && k !== "company") {
                    frm.doc[k] = values[k];
                }
            });
            frm._has_company_override = Boolean(has_company_override);
            frm.doc.__unsaved = 0;
            frm.refresh_fields();
            frm.toolbar.refresh();
            render_company_status(frm);
            setup_company_save_action(frm);
        },
    });
}

function render_company_status(frm) {
    const field = frm.get_field("settings_sync_note");
    if (!field) return;
    const co = frm.doc.company;
    if (!co) {
        field.$wrapper.html(
            '<div class="text-muted small">Select an <b>Active Company</b> above to manage company-specific settings independently of global defaults.</div>'
        );
        return;
    }
    const badge = frm._has_company_override
        ? '<span class="indicator-pill green">Independent company profile active</span>'
        : '<span class="indicator-pill blue">Using global defaults (saving creates independent company profile)</span>';
    field.$wrapper.html(
        `<div class="small" style="padding: 6px 0;">${badge} <span class="text-muted">for <b>${frappe.utils.escape_html(co)}</b> &mdash; saves do not alter global defaults or other companies.</span></div>`
    );
}
