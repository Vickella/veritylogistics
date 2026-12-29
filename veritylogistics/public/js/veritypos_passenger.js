(function () {
    "use strict";

    const API = "/api/method/veritylogistics.services.passenger_pos_service";
    let state = {
        ctx: null,
        selectedTrip: null,
        selectedProfile: null,
        resolvedFare: 0,
        dismissed: false,
    };

    function getCsrf() {
        return (window.frappe && frappe.csrf_token) || window.csrf_token || "";
    }

    async function callApi(method, args) {
        const res = await fetch(`${API}.${method}`, {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "Content-Type": "application/json",
                "X-Frappe-CSRF-Token": getCsrf(),
            },
            body: JSON.stringify(args || {}),
        });
        const data = await res.json();
        if (!res.ok || data.exc || data._server_messages) {
            let msg = data.exception || "Request failed";
            if (data._server_messages) {
                try {
                    const msgs = JSON.parse(data._server_messages);
                    msg = JSON.parse(msgs[0]).message || msg;
                } catch (_) {}
            }
            throw new Error(msg);
        }
        return data.message;
    }

    function esc(v) {
        return String(v == null ? "" : v)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    }

    function printTicketReceipt(t, ticket) {
        const w = window.open("", "_blank", "width=380,height=540");
        if (!w) return;
        w.document.write(`
            <html><head><title>Ticket ${esc(ticket.passenger_booking)}</title>
            <style>body{font-family:monospace;padding:16px;font-size:13px}h3{margin:0 0 8px}hr{border:none;border-top:1px dashed #333;margin:8px 0}</style>
            </head><body>
            <h3>VerityPOS Passenger Ticket</h3>
            <div>Ticket: <strong>${esc(ticket.passenger_booking)}</strong></div>
            <div>Invoice: ${esc(ticket.sales_invoice || "-")}</div>
            <hr>
            <div>Trip: ${esc(t.name)}</div>
            <div>Vehicle: ${esc(t.vehicle)}</div>
            <div>Route: ${esc(t.route)}</div>
            <div>Passengers: ${esc(ticket.passenger_count || 1)}</div>
            <div>Fare: ${esc(t.currency || "USD")} ${Number(ticket.net_amount || 0).toFixed(2)}</div>
            <div>Status: Paid</div>
            <hr>
            <div>Conductor: ${esc(state.ctx.conductor_name || "")}</div>
            <script>window.print();</script>
            </body></html>
        `);
        w.document.close();
    }

    function render() {
        if (state.dismissed || !state.ctx || !state.ctx.is_passenger_mode) return;
        let root = document.getElementById("vl-veritypos-passenger-root");
        if (!root) {
            root = document.createElement("div");
            root.id = "vl-veritypos-passenger-root";
            document.body.appendChild(root);
        }

        const ctx = state.ctx;
        const profiles = ctx.passenger_profiles || [];
        const activeProfile =
            profiles.find((p) => p.name === state.selectedProfile) ||
            profiles.find((p) => p.name === ctx.active_pos_profile) ||
            profiles[0] ||
            null;
        if (activeProfile) state.selectedProfile = activeProfile.name;

        const trips = ctx.trips || [];
        const trip = trips.find((t) => t.name === state.selectedTrip) || trips[0] || null;
        if (trip) state.selectedTrip = trip.name;

        const st = trip ? trip.ticketing_status || "Not Opened" : "No Active Trip";
        const isClosed = ["Manually Closed", "Sold Out / Automatically Closed", "Cancelled"].includes(st);
        const isFull = st === "Full Capacity";
        const canSell = Boolean(trip) && !isClosed && !isFull;

        const stops = (trip && trip.route_stops) || [];
        const paymentMethods = (activeProfile && activeProfile.payment_methods && activeProfile.payment_methods.length)
            ? activeProfile.payment_methods.map((m) => m.mode_of_payment)
            : ["Cash", "Mobile Money", "Card"];

        const fareVal = state.resolvedFare > 0 ? state.resolvedFare : (trip ? Number(trip.default_fare || 0) : 0);

        root.innerHTML = `
            <div class="vl-pos-topbar">
                <div class="vl-pos-brand">
                    <span>VerityPOS — Passenger Ticketing</span>
                    <span class="vl-pos-badge">${esc(ctx.conductor_name || "Conductor")}</span>
                    <span class="vl-pos-badge">${ctx.open_pos_shift ? "POS Shift: " + esc(ctx.open_pos_shift.name) : "No POS Shift Open"}</span>
                </div>
                <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
                    <select id="vl-pos-profile-sel" style="padding:6px 10px;border-radius:8px;border:none;font-size:13px;">
                        ${profiles.map((p) => `<option value="${esc(p.name)}" ${activeProfile && p.name === activeProfile.name ? "selected" : ""}>${esc(p.name)}</option>`).join("")}
                    </select>
                    ${!ctx.open_pos_shift && activeProfile ? `<button class="vl-btn vl-btn-success" id="vl-open-pos-shift-btn">Open POS Shift</button>` : ""}
                    ${ctx.open_pos_shift ? `<button class="vl-btn vl-btn-warning" id="vl-close-pos-shift-btn">Close POS Shift</button>` : ""}
                    <button class="vl-btn vl-btn-light" id="vl-refresh-pos-btn">Refresh</button>
                    <a class="vl-btn vl-btn-light" href="/app/passenger-transport" style="text-decoration:none;">Desk</a>
                </div>
            </div>

            <div class="vl-pos-wrap">
                <div class="vl-pos-card" style="margin-bottom:14px;">
                    <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end;justify-content:space-between;">
                        <div class="vl-pos-field" style="flex:1;min-width:260px;">
                            <label>Active Passenger Trip</label>
                            <select id="vl-pos-trip-sel">
                                ${trips.length ? trips.map((t) => `<option value="${esc(t.name)}" ${trip && t.name === trip.name ? "selected" : ""}>${esc(t.name)} | ${esc(t.vehicle || "-")} | ${esc(t.route || "-")} (${t.available_capacity} avail)</option>`).join("") : `<option value="">No active passenger trips</option>`}
                            </select>
                        </div>
                        <div class="vl-pos-actions" style="margin-top:0;">
                            <button class="vl-btn vl-btn-primary" id="vl-start-trip-btn">Start Trip</button>
                            <button class="vl-btn vl-btn-warning" id="vl-close-ticketing-btn" ${!trip || isClosed || st === "Not Opened" ? "disabled" : ""}>Close Ticketing</button>
                            <button class="vl-btn vl-btn-light" id="vl-depart-btn" ${!trip ? "disabled" : ""}>Depart</button>
                            <button class="vl-btn vl-btn-light" id="vl-arrive-btn" ${!trip ? "disabled" : ""}>Confirm Arrival</button>
                            <button class="vl-btn vl-btn-success" id="vl-complete-btn" ${!trip ? "disabled" : ""}>Complete Trip</button>
                            <button class="vl-btn vl-btn-primary" id="vl-next-trip-btn" ${!trip ? "disabled" : ""}>Start Next Trip</button>
                        </div>
                    </div>
                </div>

                ${trip ? `
                <div class="vl-pos-kpis">
                    <div class="vl-pos-kpi"><small>Vehicle</small><strong>${esc(trip.vehicle || "-")}</strong></div>
                    <div class="vl-pos-kpi"><small>Route</small><strong>${esc(trip.route || "-")}</strong></div>
                    <div class="vl-pos-kpi"><small>Capacity</small><strong>${trip.seating_capacity || 0} seats</strong></div>
                    <div class="vl-pos-kpi"><small>Tickets Issued</small><strong>${trip.tickets_sold || 0}</strong></div>
                    <div class="vl-pos-kpi"><small>Boarded / Dropped Off</small><strong>${trip.passengers_boarded || 0} / ${trip.passengers_alighted || 0}</strong></div>
                    <div class="vl-pos-kpi"><small>Onboard Now</small><strong>${trip.current_onboard_passengers || 0}</strong></div>
                    <div class="vl-pos-kpi"><small>Seats Available</small><strong style="color:${trip.available_capacity > 0 ? "#15803d" : "#dc2626"}">${trip.available_capacity || 0}</strong></div>
                    <div class="vl-pos-kpi"><small>Trip Revenue</small><strong>${esc(trip.currency || "USD")} ${Number(trip.actual_ticket_sales || 0).toFixed(2)}</strong></div>
                    <div class="vl-pos-kpi"><small>Ticketing Status</small><strong>${esc(st)}</strong></div>
                </div>` : ""}

                <div class="vl-pos-grid">
                    <div class="vl-pos-card">
                        <h3>Sell Ticket (VerityPOS)</h3>
                        <div class="vl-pos-form-grid">
                            <div class="vl-pos-field">
                                <label>Pickup Stop</label>
                                <select id="vl-boarding-stop">
                                    ${stops.map((s, idx) => `<option value="${esc(s.location)}" ${idx === 0 ? "selected" : ""}>${esc(s.location)}</option>`).join("")}
                                    ${!stops.length ? `<option value="">-- Origin / Direct --</option>` : ""}
                                </select>
                            </div>
                            <div class="vl-pos-field">
                                <label>Destination Stop</label>
                                <select id="vl-alighting-stop">
                                    ${stops.map((s, idx) => `<option value="${esc(s.location)}" ${idx === stops.length - 1 ? "selected" : ""}>${esc(s.location)}</option>`).join("")}
                                    ${!stops.length ? `<option value="">-- Destination / Direct --</option>` : ""}
                                </select>
                            </div>
                            <div class="vl-pos-field">
                                <label>Passengers</label>
                                <input id="vl-pax-qty" type="number" min="1" value="1" />
                            </div>
                            <div class="vl-pos-field">
                                <label>Payment Method</label>
                                <select id="vl-pay-method">
                                    ${paymentMethods.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("")}
                                </select>
                            </div>
                            <div class="vl-pos-field">
                                <label>Passenger Name (Optional)</label>
                                <input id="vl-pax-name" type="text" placeholder="Walk-In Passenger" />
                            </div>
                            <div class="vl-pos-field">
                                <label>Unit Fare (${esc(trip ? trip.currency || "USD" : "USD")})</label>
                                <input id="vl-unit-fare" type="text" readonly value="${fareVal.toFixed(2)}" />
                            </div>
                        </div>
                        <div class="vl-pos-actions">
                            ${stops.slice(1).map((s) => `<button type="button" class="vl-btn vl-btn-light vl-quick-dest-btn" data-dest="${esc(s.location)}" style="padding:5px 10px;font-size:12px;">To ${esc(s.location)}</button>`).join("")}
                        </div>
                        <div class="vl-pos-actions">
                            <button class="vl-btn vl-btn-primary" id="vl-sell-ticket-btn" ${canSell ? "" : "disabled"}>
                                ${isClosed ? "Ticketing Closed (" + esc(st) + ")" : isFull ? "Full Capacity — Drop-off Required" : "Sell Ticket & Collect"}
                            </button>
                        </div>
                        <div id="vl-pos-feedback" style="margin-top:10px;font-size:13px;"></div>

                        <hr style="margin:16px 0;border:none;border-top:1px solid #e2e8f0;" />
                        <h3>Passenger Drop-off & Day-End Settlement</h3>
                        <div class="vl-pos-form-grid">
                            <div class="vl-pos-field">
                                <label>Drop-off Stop</label>
                                <select id="vl-dropoff-stop">
                                    <option value="">-- Stop --</option>
                                    ${stops.map((s) => `<option value="${esc(s.location)}">${esc(s.location)}</option>`).join("")}
                                </select>
                            </div>
                            <div class="vl-pos-field">
                                <label>Alighting Count</label>
                                <input id="vl-dropoff-qty" type="number" min="1" value="1" />
                            </div>
                            <div class="vl-pos-field">
                                <label>Cash Counted (Day-End)</label>
                                <input id="vl-cash-counted" type="number" min="0" step="0.01" value="0" />
                            </div>
                        </div>
                        <div class="vl-pos-actions">
                            <button class="vl-btn vl-btn-warning" id="vl-dropoff-btn" ${!trip ? "disabled" : ""}>Record Drop-off</button>
                            <button class="vl-btn vl-btn-success" id="vl-settlement-btn">Day-End Settlement</button>
                        </div>
                    </div>

                    <div class="vl-pos-card">
                        <h3>Issued Tickets (${trip ? (trip.recent_tickets || []).length : 0})</h3>
                        <div style="overflow-x:auto;">
                            <table class="vl-ticket-table">
                                <thead><tr><th>Ticket</th><th>Pax</th><th>Route Stops</th><th>Amount</th><th>Status</th><th></th></tr></thead>
                                <tbody>
                                    ${(trip && trip.recent_tickets ? trip.recent_tickets : []).map((tk) => `
                                        <tr>
                                            <td><strong>${esc(tk.name)}</strong><br><small>${esc(tk.sales_invoice || "")}</small></td>
                                            <td>${tk.passenger_count || 1}</td>
                                            <td>${esc(tk.boarding_stop || "-")} → ${esc(tk.alighting_stop || "-")}</td>
                                            <td>${Number(tk.net_amount || 0).toFixed(2)} (${esc(tk.payment_method || "")})</td>
                                            <td>${esc(tk.status)}</td>
                                            <td>${tk.status !== "Refunded" && tk.status !== "Cancelled" ? `<button class="vl-btn vl-btn-danger vl-refund-btn" data-booking="${esc(tk.name)}" style="padding:4px 8px;font-size:11px;">Refund</button>` : ""}</td>
                                        </tr>
                                    `).join("")}
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
            </div>
        `;

        bindEvents(activeProfile, trip);
    }

    function bindEvents(activeProfile, trip) {
        const setMsg = (html, color) => {
            const el = document.getElementById("vl-pos-feedback");
            if (el) {
                el.style.color = color || "#0f172a";
                el.innerHTML = html;
            }
        };

        document.getElementById("vl-pos-profile-sel")?.addEventListener("change", (e) => {
            state.selectedProfile = e.target.value;
            loadContext();
        });
        document.getElementById("vl-pos-trip-sel")?.addEventListener("change", (e) => {
            state.selectedTrip = e.target.value;
            state.resolvedFare = 0;
            render();
        });
        document.getElementById("vl-refresh-pos-btn")?.addEventListener("click", loadContext);

        document.getElementById("vl-open-pos-shift-btn")?.addEventListener("click", async () => {
            try {
                await callApi("open_conductor_pos_shift", { pos_profile: state.selectedProfile });
                await loadContext();
            } catch (err) {
                setMsg(esc(err.message), "#dc2626");
            }
        });

        document.getElementById("vl-close-pos-shift-btn")?.addEventListener("click", async () => {
            if (!state.ctx || !state.ctx.open_pos_shift) return;
            try {
                const res = await fetch("/api/method/pos_next.api.shifts.get_closing_shift_data", {
                    method: "POST",
                    credentials: "same-origin",
                    headers: { "Content-Type": "application/json", "X-Frappe-CSRF-Token": getCsrf() },
                    body: JSON.stringify({ opening_shift: state.ctx.open_pos_shift.name }),
                });
                const d = await res.json();
                if (!res.ok || d.exc) throw new Error(d.exception || "Failed to load closing shift");
                const sub = await fetch("/api/method/pos_next.api.shifts.submit_closing_shift", {
                    method: "POST",
                    credentials: "same-origin",
                    headers: { "Content-Type": "application/json", "X-Frappe-CSRF-Token": getCsrf() },
                    body: JSON.stringify({ closing_shift: d.message }),
                });
                const sd = await sub.json();
                if (!sub.ok || sd.exc) throw new Error(sd.exception || "Failed to submit closing shift");
                await loadContext();
                setMsg(`Closed POS Shift: <strong>${esc(sd.message && sd.message.name)}</strong>`, "#15803d");
            } catch (err) {
                setMsg(esc(err.message), "#dc2626");
            }
        });

        document.getElementById("vl-start-trip-btn")?.addEventListener("click", async () => {
            try {
                const name = await callApi("start_passenger_trip", { pos_profile: state.selectedProfile });
                state.selectedTrip = name;
                await loadContext();
            } catch (err) {
                setMsg(esc(err.message), "#dc2626");
            }
        });

        const updateFare = async () => {
            if (!trip) return;
            const b = document.getElementById("vl-boarding-stop")?.value || null;
            const a = document.getElementById("vl-alighting-stop")?.value || null;
            if (!b || !a) return;
            try {
                const res = await callApi("resolve_passenger_fare", { trip: trip.name, boarding_stop: b, alighting_stop: a });
                state.resolvedFare = Number(res.fare || 0);
                const el = document.getElementById("vl-unit-fare");
                if (el) el.value = state.resolvedFare.toFixed(2);
                setMsg("", "#0f172a");
            } catch (err) {
                setMsg(esc(err.message), "#dc2626");
            }
        };
        document.getElementById("vl-boarding-stop")?.addEventListener("change", updateFare);
        document.getElementById("vl-alighting-stop")?.addEventListener("change", updateFare);
        document.querySelectorAll(".vl-quick-dest-btn").forEach((btn) => {
            btn.addEventListener("click", () => {
                const sel = document.getElementById("vl-alighting-stop");
                if (sel) {
                    sel.value = btn.getAttribute("data-dest");
                    updateFare();
                }
            });
        });
        if (trip && document.getElementById("vl-boarding-stop")?.value && document.getElementById("vl-alighting-stop")?.value && state.resolvedFare === 0) {
            updateFare();
        }

        document.getElementById("vl-sell-ticket-btn")?.addEventListener("click", async () => {
            if (!trip) return;
            const qty = parseInt(document.getElementById("vl-pax-qty")?.value || "1", 10);
            const payment_method = document.getElementById("vl-pay-method")?.value || "Cash";
            const boarding_stop = document.getElementById("vl-boarding-stop")?.value || null;
            const alighting_stop = document.getElementById("vl-alighting-stop")?.value || null;
            const passenger_name = document.getElementById("vl-pax-name")?.value || null;
            const idempotency_key = `VLPOS-${trip.name}-${Date.now()}`;
            try {
                const ticket = await callApi("sell_passenger_tickets", {
                    trip: trip.name,
                    passenger_count: qty,
                    payment_method,
                    boarding_stop,
                    alighting_stop,
                    passenger_name,
                    idempotency_key,
                    pos_profile: state.selectedProfile,
                    pos_opening_shift: state.ctx.open_pos_shift ? state.ctx.open_pos_shift.name : null,
                });
                ticket.passenger_count = qty;
                await loadContext();
                setMsg(`<strong>Issued:</strong> ${esc(ticket.passenger_booking)} | Invoice: ${esc(ticket.sales_invoice)}`, "#15803d");
                printTicketReceipt(trip, ticket);
            } catch (err) {
                setMsg(esc(err.message), "#dc2626");
            }
        });

        document.getElementById("vl-dropoff-btn")?.addEventListener("click", async () => {
            if (!trip) return;
            try {
                const count = parseInt(document.getElementById("vl-dropoff-qty")?.value || "1", 10);
                const stop = document.getElementById("vl-dropoff-stop")?.value || null;
                await callApi("record_passenger_dropoff", { trip: trip.name, passenger_count: count, alighting_stop: stop });
                await loadContext();
                setMsg(`Recorded drop-off for ${count} passenger(s).`, "#15803d");
            } catch (err) {
                setMsg(esc(err.message), "#dc2626");
            }
        });

        document.getElementById("vl-close-ticketing-btn")?.addEventListener("click", async () => {
            if (!trip) return;
            try {
                await callApi("close_trip_ticketing", { trip: trip.name, reason: "Manual closure from VerityPOS" });
                await loadContext();
            } catch (err) {
                setMsg(esc(err.message), "#dc2626");
            }
        });

        ["depart", "arrive", "complete", "next_trip"].forEach((act) => {
            const btnId = act === "next_trip" ? "vl-next-trip-btn" : `vl-${act}-btn`;
            document.getElementById(btnId)?.addEventListener("click", async () => {
                if (!trip) return;
                try {
                    const res = await callApi("transition_passenger_trip", { trip: trip.name, action: act });
                    if (res && res.next_trip) state.selectedTrip = res.next_trip;
                    await loadContext();
                } catch (err) {
                    setMsg(esc(err.message), "#dc2626");
                }
            });
        });

        document.getElementById("vl-settlement-btn")?.addEventListener("click", async () => {
            try {
                const cash = parseFloat(document.getElementById("vl-cash-counted")?.value || "0");
                const res = await callApi("create_conductor_day_end_settlement", {
                    conductor: state.ctx.conductor,
                    actual_cash_counted: cash,
                    submit: 0,
                });
                setMsg(`Day-End Settlement created: <strong>${esc(res.settlement)}</strong> (Expected Cash: ${Number(res.expected_cash_remittance || 0).toFixed(2)})`, "#15803d");
            } catch (err) {
                setMsg(esc(err.message), "#dc2626");
            }
        });

        document.querySelectorAll(".vl-refund-btn").forEach((btn) => {
            btn.addEventListener("click", async () => {
                const booking = btn.getAttribute("data-booking");
                try {
                    const res = await callApi("refund_passenger_ticket", { passenger_booking: booking });
                    await loadContext();
                    setMsg(`Refunded ${esc(booking)} (Credit Note: ${esc(res.refund_invoice || "-")})`, "#d97706");
                } catch (err) {
                    setMsg(esc(err.message), "#dc2626");
                }
            });
        });
    }

    async function loadContext() {
        try {
            state.ctx = await callApi("get_veritypos_passenger_context", { pos_profile: state.selectedProfile });
            render();
        } catch (_) {}
    }

    if (window.location.pathname.startsWith("/pos")) {
        if (document.readyState === "loading") {
            document.addEventListener("DOMContentLoaded", loadContext);
        } else {
            loadContext();
        }
    }
})();
