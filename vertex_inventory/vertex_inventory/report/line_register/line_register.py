# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Every phone line: status, where it is, who holds it, accounts on it, top-up and blocks."""

import frappe

from vertex_inventory.movement_rules import LINE
from vertex_inventory.report_utils import col, names, team_labels


def execute(filters=None):
	f = frappe._dict(filters or {})
	where = {k: f[k] for k in ("team", "status", "sim_type") if f.get(k)}
	if (f.registered_under or "").strip():
		where["registered_under"] = ["like", f"%{f.registered_under.strip()}%"]
	labels = team_labels()
	accounts = {}
	for a in frappe.get_all("Line Account", fields=["line", "app", "status", "activated_using_person"], order_by="app"):
		accounts.setdefault(a.line, []).append(a)
	lines = frappe.get_all(LINE, filters=where, fields=["name", "network", "sim_type", "registered_under", "status",
		"holder", "team", "purpose",
		"location_kind", "in_device", "in_slot", "last_top_up", "last_checked_working", "blocked_on", "blocked_reason"],
		order_by="name")
	if person := (f.activated_using or "").strip().lower():  # lines with an account activated using this person
		lines = [l for l in lines if any(person in (a.activated_using_person or "").lower() for a in accounts.get(l.name, []))]
	full = names(l.holder for l in lines)
	rows = []
	for l in lines:
		acc = accounts.get(l.name, [])
		rows.append({**l, "holder_name": full.get(l.holder, l.holder or ""), "team": labels.get(l.team, l.team),
			"phone": f"{l.in_device} {l.in_slot or ''}".strip() if l.in_device else l.location_kind,
			"accounts": ", ".join(f"{a.app} ({a.status})" for a in acc),
			"activated_using": ", ".join(sorted({a.activated_using_person for a in acc if a.activated_using_person}))})
	return [
		col("name", "Line", "Link", 140, LINE), col("network", "Network", width=90), col("sim_type", "SIM type", width=90),
		col("registered_under", "Registered under", width=150), col("status", "Status", width=90),
		col("phone", "Phone / slot", width=150), col("holder", "Holder", "Link", 170, "User"),
		col("holder_name", "Name", width=130), col("team", "Team", width=130), col("purpose", "Purpose", width=110),
		col("accounts", "Accounts", width=220), col("activated_using", "Activated using", width=150),
		col("last_top_up", "Last top-up", "Date", 100), col("last_checked_working", "Last working", "Date", 100),
		col("blocked_on", "Blocked on", "Date", 100), col("blocked_reason", "Blocked reason", width=160),
	], rows
