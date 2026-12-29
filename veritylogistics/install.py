import os

import frappe
from veritylogistics.setup.custom_fields import setup_custom_fields
from veritylogistics.setup.master_data import seed_master_data
from veritylogistics.setup.roles import create_roles

_POS_TAG_START = "<!-- veritylogistics-pos-integration:start -->"
_POS_TAG_END = "<!-- veritylogistics-pos-integration:end -->"
_POS_SNIPPET = (
    f"{_POS_TAG_START}\n"
    '  <link rel="stylesheet" href="/assets/veritylogistics/css/veritypos_passenger.css">\n'
    '  <script defer src="/assets/veritylogistics/js/veritypos_passenger.js"></script>\n'
    f"  {_POS_TAG_END}"
)


def _sync_pos_next_passenger_hook():
    """Idempotently register VerityLogistics Passenger POS bundle inside pos_next /pos."""
    if "pos_next" not in frappe.get_installed_apps():
        return
    try:
        pos_html = frappe.get_app_path("pos_next", "www", "pos.html")
    except Exception:
        return
    if not os.path.exists(pos_html):
        return
    with open(pos_html, "r", encoding="utf-8") as f:
        content = f.read()
    if _POS_TAG_START in content and _POS_TAG_END in content:
        import re
        updated = re.sub(
            re.escape(_POS_TAG_START) + r".*?" + re.escape(_POS_TAG_END),
            _POS_SNIPPET,
            content,
            flags=re.DOTALL,
        )
        if updated != content:
            with open(pos_html, "w", encoding="utf-8") as f:
                f.write(updated)
        return
    if "</body>" in content:
        updated = content.replace("</body>", f"{_POS_SNIPPET}\n</body>", 1)
        with open(pos_html, "w", encoding="utf-8") as f:
            f.write(updated)


def _sync_passenger_workspace_shortcuts():
    """Ensure Sell Tickets (VerityPOS) opens /pos when pos_next is installed, else fallback page."""
    if not frappe.db.exists("Workspace", "Passenger Transport"):
        return
    use_pos = "pos_next" in frappe.get_installed_apps()
    ws = frappe.get_doc("Workspace", "Passenger Transport")
    changed = False
    for sc in ws.shortcuts or []:
        if sc.label == "Sell Tickets (VerityPOS)":
            if use_pos and (sc.type != "URL" or sc.url != "/pos" or sc.link_to):
                sc.type = "URL"
                sc.url = "/pos"
                sc.link_to = ""
                changed = True
            elif not use_pos and (sc.type != "Page" or sc.link_to != "passenger-ticketing" or sc.url):
                sc.type = "Page"
                sc.link_to = "passenger-ticketing"
                sc.url = ""
                changed = True
    if changed:
        ws.save(ignore_permissions=True)
        frappe.clear_cache(doctype="Workspace")


def _ensure_own_workspaces_visible():
    """Ensure VerityLogistics and its child workspaces remain visible, public, and ordered."""
    seq_map = {
        "VerityLogistics": 3.0,
        "Freight Transport": 3.1,
        "Passenger Transport": 3.2,
        "Fleet Management": 3.3,
    }
    for name, seq in seq_map.items():
        if frappe.db.exists("Workspace", name):
            frappe.db.set_value(
                "Workspace", name, {"is_hidden": 0, "public": 1, "sequence_id": seq}, update_modified=False
            )


def after_install():
    """Run idempotent setup on app installation."""
    create_roles()
    setup_custom_fields()
    seed_master_data()
    _sync_pos_next_passenger_hook()
    _sync_passenger_workspace_shortcuts()
    _ensure_own_workspaces_visible()
    frappe.db.commit()


def _cleanup_legacy_workspaces():
    """Remove superseded prefixed child workspace records and redundant settings links."""
    legacy_names = (
        "VerityLogistics Freight",
        "VerityLogistics Passenger",
        "VerityLogistics Fleet",
    )
    removed = False
    for name in legacy_names:
        if frappe.db.exists("Workspace", name):
            frappe.delete_doc("Workspace", name, force=1, ignore_permissions=True)
            removed = True

    # Ensure Logistics Company Settings is not exposed as a separate workspace link
    stale_links = frappe.get_all(
        "Workspace Link",
        filters={"link_to": "Logistics Company Settings", "parenttype": "Workspace"},
        fields=["name", "parent"],
    )
    for ln in stale_links:
        frappe.db.delete("Workspace Link", {"name": ln.name})
        removed = True

    if removed:
        frappe.clear_cache(doctype="Workspace")


def _backfill_human_readable_titles():
    """Populate `title` on existing VerityLogistics transactions that predate title_field."""
    from veritylogistics.services.title_service import set_human_readable_title

    for dt in (
        "Logistics Trip", "Freight Booking", "Fuel Log", "Fleet Maintenance Job",
        "Transport Load", "Proof of Delivery", "Driver Advance", "Transport Expense",
        "Vehicle Inspection", "Logistics Incident", "Compliance Document",
        "Tyre Movement Log", "Passenger Booking", "Commuter Daily Shift",
        "Trip Ticketing Shift", "Conductor Daily Settlement", "Transport Contract",
    ):
        if not frappe.db.exists("DocType", dt) or not frappe.db.has_column(dt, "title"):
            continue
        names = frappe.get_all(dt, filters={"title": ["in", ["", None]]}, pluck="name", limit=500)
        for name in names:
            doc = frappe.get_doc(dt, name)
            set_human_readable_title(doc)
            if doc.title:
                frappe.db.set_value(dt, name, "title", doc.title, update_modified=False)


def after_migrate():
    """Ensure roles, custom fields, and baseline master data stay synced across migrations."""
    create_roles()
    setup_custom_fields()
    seed_master_data()
    _cleanup_legacy_workspaces()
    _sync_pos_next_passenger_hook()
    _sync_passenger_workspace_shortcuts()
    _ensure_own_workspaces_visible()
    _backfill_human_readable_titles()
