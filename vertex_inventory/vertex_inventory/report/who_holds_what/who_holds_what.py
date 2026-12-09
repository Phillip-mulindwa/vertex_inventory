# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Everything held by a person or team now (live assets and lines)."""

import frappe
from frappe import _

from vertex_inventory.movement_rules import ASSET, LINE, LINE_DEAD
from vertex_inventory.report_utils import col, names, team_labels
from vertex_inventory.weekly import ASSET_DEAD


def execute(filters=None):
	f = frappe._dict(filters or {})
	labels = team_labels()
	rows = []
	for doctype, dead in ((ASSET, ASSET_DEAD), (LINE, LINE_DEAD)):
		if f.item_type and f.item_type != doctype:
			continue
		where = {"holder_type": ["!=", "Store"], "status": ["not in", dead]}
		if f.team:
			where["team"] = f.team
		if f.holder:
			where["holder"] = f.holder
		extra = ["category", "make", "model", "location", "out_overnight", "out_overdue"] if doctype == ASSET else [
			"network", "purpose", "in_device", "in_slot"]
		for r in frappe.get_all(doctype, filters=where, fields=["name", "status", "holder_type", "holder", "team", *extra],
				order_by="holder, name"):
			if doctype == ASSET:
				what = " ".join(x for x in (r.make, r.model) if x) or r.category
				where_ = r.location
				out = _("Overdue") if r.out_overdue else (_("Taken out") if r.out_overnight else "")
			else:
				what = " ".join(x for x in (r.network, r.purpose) if x)
				where_ = f"{r.in_device} {r.in_slot or ''}".strip() if r.in_device else _("Loose")
				out = ""
			rows.append({"item_type": doctype, "item": r.name, "what": what, "status": r.status,
				"holder_type": r.holder_type, "holder": r.holder, "team": labels.get(r.team, r.team), "where": where_,
				"out": out})
	full = names(r["holder"] for r in rows)
	for r in rows:
		r["holder_name"] = full.get(r["holder"], r["holder"] or "")
	return [
		col("item_type", "Type", width=110), col("item", "Item", "Dynamic Link", 150, "item_type"),
		col("what", "What", width=160), col("status", "Status", width=100), col("holder_type", "Held by", width=80),
		col("holder", "Holder", "Link", 170, "User"), col("holder_name", "Name", width=140), col("team", "Team", width=140),
		col("where", "Where / in phone", width=150), col("out", "Out", width=90),
	], rows
