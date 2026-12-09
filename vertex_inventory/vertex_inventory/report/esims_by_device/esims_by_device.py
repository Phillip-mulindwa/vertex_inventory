# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Every eSIM installed on a device, grouped by device; personal (BYOD) phones are flagged, because a
company number living on someone's own phone leaves with them."""

import frappe

from vertex_inventory.movement_rules import ASSET, BYOD, LINE
from vertex_inventory.report_utils import col, names


def execute(filters=None):
	f = frappe._dict(filters or {})
	lines = frappe.get_all(LINE, filters={"sim_type": "eSIM", "location_kind": "In phone", "in_device": ["is", "set"]},
		fields=["name", "network", "status", "registered_under", "holder", "in_device"], order_by="in_device, name")
	devices = {a.name: a for a in frappe.get_all(ASSET, filters={"name": ["in", [l.in_device for l in lines] or [""]]},
		fields=["name", "label", "make", "model", "ownership", "byod_owner_name", "holder"])}
	people = names([l.holder for l in lines] + [d.holder for d in devices.values()])
	counts = {}
	for l in lines:
		counts[l.in_device] = counts.get(l.in_device, 0) + 1
	rows = []
	for l in lines:
		d = devices.get(l.in_device) or frappe._dict()
		personal = int(d.ownership == BYOD)
		if f.personal_only and not personal:
			continue
		rows.append({"device": l.in_device, "label": d.label or "", "model": " ".join(x for x in (d.make, d.model) if x),
			"personal": personal, "owner": d.byod_owner_name if personal else people.get(d.holder, d.holder or ""),
			"esims_here": counts[l.in_device], "line": l.name, "network": l.network, "status": l.status,
			"registered_under": l.registered_under, "line_holder": people.get(l.holder, l.holder or "")})
	return [
		col("device", "Device", "Link", 130, ASSET), col("label", "Label", width=90), col("model", "Model", width=130),
		col("personal", "Personal (BYOD)", "Check", 110), col("owner", "Owner / holder", width=150),
		col("esims_here", "eSIMs on it", "Int", 90), col("line", "eSIM line", "Link", 140, LINE),
		col("network", "Network", width=90), col("status", "Status", width=90),
		col("registered_under", "Registered under", width=150), col("line_holder", "Line used by", width=150),
	], rows
