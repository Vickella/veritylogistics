frappe.pages["passenger-ticketing"].on_page_load = function (wrapper) {
    frappe.call({
        method: "veritylogistics.services.settings_service.get_pos_redirect_url",
        callback(r) {
            if (r.message) {
                window.location.href = r.message;
            }
        },
    });

    const page = frappe.ui.make_app_page({
        parent: wrapper,
        title: __("Passenger Ticketing"),
        single_column: true,
    });

    const $container = $(`<div class="vl-ticketing-shell p-3">
        <div class="row mb-3">
            <div class="col-md-6">
                <label class="control-label">${__("Active Passenger Trip")}</label>
                <select class="form-control vl-trip-select"></select>
            </div>
            <div class="col-md-6 d-flex align-items-end gap-2 mt-2 mt-md-0">
                <button class="btn btn-default btn-sm vl-refresh-btn">${__("Refresh")}</button>
                <button class="btn btn-warning btn-sm vl-close-shift-btn">${__("Close Ticketing")}</button>
            </div>
        </div>
        <div class="vl-trip-card card p-3 mb-3" style="display:none;">
            <div class="row text-center">
                <div class="col-4 col-md-2"><small class="text-muted">${__("Vehicle")}</small><div class="font-weight-bold vl-vehicle"></div></div>
                <div class="col-4 col-md-2"><small class="text-muted">${__("Route")}</small><div class="font-weight-bold vl-route"></div></div>
                <div class="col-4 col-md-2"><small class="text-muted">${__("Fare")}</small><div class="font-weight-bold vl-fare"></div></div>
                <div class="col-4 col-md-2"><small class="text-muted">${__("Sold / Cap")}</small><div class="font-weight-bold vl-cap"></div></div>
                <div class="col-4 col-md-2"><small class="text-muted">${__("Available")}</small><div class="font-weight-bold text-success vl-avail"></div></div>
                <div class="col-4 col-md-2"><small class="text-muted">${__("Status")}</small><div class="font-weight-bold vl-tstatus"></div></div>
            </div>
        </div>
        <div class="card p-3">
            <div class="row">
                <div class="col-md-4 mb-2">
                    <label>${__("Passengers")}</label>
                    <input type="number" min="1" value="1" class="form-control vl-pax-count" />
                </div>
                <div class="col-md-4 mb-2">
                    <label>${__("Payment Method")}</label>
                    <select class="form-control vl-pay-method">
                        <option value="Cash">Cash</option>
                        <option value="Mobile Money">Mobile Money</option>
                        <option value="Card">Card</option>
                        <option value="Bank Transfer">Bank Transfer</option>
                    </select>
                </div>
                <div class="col-md-4 mb-2 d-flex align-items-end">
                    <button class="btn btn-primary btn-block vl-sell-btn">${__("Issue Ticket & Collect")}</button>
                </div>
            </div>
            <div class="vl-last-ticket mt-3 text-muted"></div>
        </div>
    </div>`).appendTo(page.body);

    let tripsMap = {};

    function loadContext() {
        frappe.call({
            method: "veritylogistics.services.passenger_pos_service.get_conductor_ticketing_context",
            callback(r) {
                const msg = r.message || {};
                if (msg.pos_next_installed && msg.is_passenger_mode !== false) {
                    frappe.show_alert({ message: __("Redirecting to VerityPOS Passenger Ticketing..."), indicator: "blue" });
                    window.location.href = "/pos";
                    return;
                }
                const trips = msg.trips || [];
                tripsMap = {};
                const $sel = $container.find(".vl-trip-select").empty();
                trips.forEach((t) => {
                    tripsMap[t.name] = t;
                    $sel.append(`<option value="${t.name}">${t.name} | ${t.vehicle || ""} | ${t.route || ""} (${t.available_capacity} left)</option>`);
                });
                renderSelectedTrip();
            },
        });
    }

    function renderSelectedTrip() {
        const name = $container.find(".vl-trip-select").val();
        const t = tripsMap[name];
        if (!t) {
            $container.find(".vl-trip-card").hide();
            return;
        }
        $container.find(".vl-trip-card").show();
        $container.find(".vl-vehicle").text(t.vehicle || "-");
        $container.find(".vl-route").text(t.route || "-");
        $container.find(".vl-fare").text(`${t.currency || "USD"} ${flt(t.default_fare, 2)}`);
        $container.find(".vl-cap").text(`${t.tickets_sold || 0} / ${t.seating_capacity || 0} (Onboard: ${t.current_onboard_passengers || 0}, Off: ${t.passengers_alighted || 0})`);
        $container.find(".vl-avail").text(t.available_capacity || 0);
        const st = t.ticketing_status || "Not Opened";
        $container.find(".vl-tstatus").text(st);
        const isClosed = ["Manually Closed", "Sold Out / Automatically Closed", "Cancelled"].includes(st);
        const isFull = st === "Full Capacity";
        $container.find(".vl-sell-btn").prop("disabled", isClosed || isFull);
        $container.find(".vl-close-shift-btn").prop("disabled", isClosed || st === "Not Opened");
    }

    $container.find(".vl-trip-select").on("change", renderSelectedTrip);
    $container.find(".vl-refresh-btn").on("click", loadContext);
    $container.find(".vl-close-shift-btn").on("click", () => {
        const trip = $container.find(".vl-trip-select").val();
        if (!trip) return;
        frappe.call({
            method: "veritylogistics.services.passenger_pos_service.close_trip_ticketing",
            args: { trip, reason: "Manual closure from ticketing console" },
            callback(r) {
                if (r.message) {
                    frappe.show_alert({ message: __("Ticketing closed: {0}", [r.message]), indicator: "orange" });
                    loadContext();
                }
            },
        });
    });
    $container.find(".vl-sell-btn").on("click", () => {
        const trip = $container.find(".vl-trip-select").val();
        const passenger_count = parseInt($container.find(".vl-pax-count").val() || "1", 10);
        const payment_method = $container.find(".vl-pay-method").val();
        if (!trip) return;
        frappe.call({
            method: "veritylogistics.services.passenger_pos_service.sell_passenger_tickets",
            args: { trip, passenger_count, payment_method },
            callback(r) {
                if (r.message) {
                    $container.find(".vl-last-ticket").html(
                        `<strong>${__("Issued:")}</strong> ${r.message.passenger_booking} | ${__("Invoice:")} ${r.message.sales_invoice || "-"} | ${__("Remaining:")} ${r.message.available_capacity}`
                    );
                    loadContext();
                }
            },
        });
    });

    loadContext();
};
