frappe.query_reports["Trip Profitability"] = {
    filters: [
        {
            fieldname: "company",
            label: __("Company"),
            fieldtype: "Link",
            options: "Company",
        },
        {
            fieldname: "group_by",
            label: __("Group By"),
            fieldtype: "Select",
            options: "Trip\nVehicle\nExternal Transporter\nTrip Type\nCompany",
            default: "Trip",
        },
        {
            fieldname: "trip_type",
            label: __("Trip Type"),
            fieldtype: "Select",
            options: "\nFreight\nScheduled Passenger\nCommuter\nCharter\nInternal Fleet\nSubcontracted",
        },
        {
            fieldname: "vehicle",
            label: __("Vehicle"),
            fieldtype: "Link",
            options: "Vehicle",
        },
        {
            fieldname: "external_transporter",
            label: __("External Transporter"),
            fieldtype: "Link",
            options: "Supplier",
        },
        {
            fieldname: "from_date",
            label: __("From Date"),
            fieldtype: "Date",
        },
        {
            fieldname: "to_date",
            label: __("To Date"),
            fieldtype: "Date",
        },
    ],
};
