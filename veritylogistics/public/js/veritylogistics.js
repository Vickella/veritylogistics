frappe.provide("veritylogistics");

veritylogistics.get_company_features = function (company) {
    return frappe.call({
        method: "veritylogistics.services.settings_service.get_enabled_features",
        args: { company: company || frappe.defaults.get_user_default("Company") },
    });
};

// Dynamically adapt VerityLogistics Workspace cards/shortcuts to the active company's enabled models
$(document).on("page-change", function () {
    const route = frappe.get_route();
    if (!route || route[0] !== "Workspaces" || route[1] !== "VerityLogistics") return;

    veritylogistics.get_company_features().then((r) => {
        const f = r.message || {};
        setTimeout(() => {
            if (!f.enable_freight_transport && !f.enable_subcontracted_transport) {
                $('[data-card-name="Freight & Dispatch"]').closest(".ce-block").hide();
                $('[data-shortcut-name="New Booking"]').closest(".ce-block").hide();
            }
            if (!f.enable_passenger_transport) {
                $('[data-card-name="Passenger Transport"]').closest(".ce-block").hide();
                $('[data-shortcut-name="Passenger Booking"]').closest(".ce-block").hide();
            }
        }, 400);
    });
});
