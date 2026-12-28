// VerityLogistics global desk helpers
frappe.provide("veritylogistics");

veritylogistics.get_company_features = function (company) {
    return frappe.call({
        method: "veritylogistics.services.settings_service.get_enabled_features",
        args: { company: company || frappe.defaults.get_user_default("Company") },
    });
};
