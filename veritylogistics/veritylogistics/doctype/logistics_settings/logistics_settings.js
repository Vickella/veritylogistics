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
            frm.doc.company ||
            frappe.defaults.get_user_default("Company") ||
            frm.doc.default_company;
        if (default_co) {
            frm._loading_company_settings = true;
            frm.doc.company = default_co;
            load_company_into_settings_form(frm, default_co);
        }
    },

    refresh(frm) {
        render_company_status(frm);
    },

    company(frm) {
        if (frm._loading_company_settings) {
            frm._loading_company_settings = false;
            return;
        }
        if (!frm.doc.company) {
            render_company_status(frm);
            return;
        }
        load_company_into_settings_form(frm, frm.doc.company);
    },
});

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
            frm.refresh_fields();
            render_company_status(frm);
        },
    });
}

function render_company_status(frm) {
    const field = frm.get_field("settings_sync_note");
    if (!field) return;
    const co = frm.doc.company || frm.doc.default_company;
    if (!co) {
        field.$wrapper.html(
            '<div class="text-muted small">Select an <b>Active Company</b> above to manage company-specific settings.</div>'
        );
        return;
    }
    const badge = frm._has_company_override
        ? '<span class="indicator-pill green">Company configuration active</span>'
        : '<span class="indicator-pill blue">Using global defaults (save to create company profile)</span>';
    field.$wrapper.html(
        `<div class="small" style="padding: 6px 0;">${badge} <span class="text-muted">for <b>${frappe.utils.escape_html(co)}</b></span></div>`
    );
}
