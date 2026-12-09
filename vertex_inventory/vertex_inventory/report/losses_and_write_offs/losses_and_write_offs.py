# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Items reported lost, retired or written off in the period, with who held them and their cost."""

import json

import frappe
from frappe.utils import add_days, flt

from vertex_inventory.report_utils import col, money_only, team_labels, ugx

TYPES = ("Report lost", "Report line lost", "Retire", "Retire line", "Write off stock")


def execute(filters=None):
	money_only()
	f = frappe._dict(filters or {})
	labels = team_labels()
	rows = []
	for r in frappe.db.sql("""
			select m.name, m.movement_type, m.posting_datetime, m.reason, m.police_reference, m.owner,
				i.item_type, i.item, i.qty, i.before_state
			from `tabInventory Movement Item` i
			join `tabInventory Movement` m on m.name = i.parent and i.parenttype = 'Inventory Movement'
			where m.docstatus = 1 and m.movement_type in %(types)s
				and m.posting_datetime >= %(start)s and m.posting_datetime < %(end)s
			order by m.posting_datetime""", {"types": TYPES, "start": f.from_date or "2000-01-01",
			"end": add_days(f.to_date, 1) if f.to_date else "2100-01-01"}, as_dict=True):
		before = json.loads(r.before_state or "{}") or {}
		if f.team and before.get("team") != f.team:
			continue
		value = flt(frappe.db.get_value(r.item_type, r.item, "total_cost_ugx")) if r.item_type != "Bulk Item" else 0
		rows.append({"posting_datetime": r.posting_datetime, "movement": r.name, "movement_type": r.movement_type,
			"item_type": r.item_type, "item": r.item, "qty": r.qty or 1, "holder": before.get("holder"),
			"team": labels.get(before.get("team"), before.get("team")), "reason": r.reason,
			"police_reference": r.police_reference, "value_ugx": value, "ugx_currency": "UGX"})
	return [
		col("posting_datetime", "When", "Datetime", 150), col("movement", "Movement", "Link", 140, "Inventory Movement"),
		col("movement_type", "Type", width=120), col("item_type", "Item type", width=110),
		col("item", "Item", "Dynamic Link", 140, "item_type"), col("qty", "Qty", "Int", 60),
		col("holder", "Held by", "Link", 160, "User"), col("team", "Team", width=130), col("reason", "Reason", width=180),
		col("police_reference", "Police ref", width=110), ugx("value_ugx", "Cost to date (UGX)"),
	], rows
