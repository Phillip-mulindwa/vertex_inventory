# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Every movement of one item, oldest first, with the state before and after."""

import json

import frappe
from frappe import _

from vertex_inventory.report_utils import col


def execute(filters=None):
	f = frappe._dict(filters or {})
	if not (f.item_type and f.item):
		return columns(), []
	if not frappe.has_permission(f.item_type, "read", f.item):
		frappe.throw(_("You cannot see {0}.").format(f.item), frappe.PermissionError)
	rows = []
	for r in frappe.db.sql("""
			select m.name, m.movement_type, m.posting_datetime, m.owner, m.docstatus, m.reason, m.to_user,
				i.qty, i.before_state, i.after_state
			from `tabInventory Movement Item` i
			join `tabInventory Movement` m on m.name = i.parent and i.parenttype = 'Inventory Movement'
			where m.docstatus > 0 and i.item_type = %s and i.item = %s
			order by m.posting_datetime, m.creation""", (f.item_type, f.item), as_dict=True):
		before, after = (json.loads(r.before_state or "{}") or {}), (json.loads(r.after_state or "{}") or {})
		rows.append({"posting_datetime": r.posting_datetime, "movement": r.name, "movement_type": r.movement_type,
			"from_status": before.get("status"), "to_status": after.get("status"),
			"from_holder": before.get("holder") or before.get("holder_type"),
			"to_holder": after.get("holder") or after.get("holder_type"), "qty": r.qty, "by": r.owner,
			"reason": r.reason, "cancelled": _("Cancelled") if r.docstatus == 2 else ""})
	return columns(), rows


def columns():
	return [
		col("posting_datetime", "When", "Datetime", 160), col("movement", "Movement", "Link", 150, "Inventory Movement"),
		col("movement_type", "Type", width=120), col("from_status", "From status", width=110),
		col("to_status", "To status", width=110), col("from_holder", "From holder", width=160),
		col("to_holder", "To holder", width=160), col("qty", "Qty", "Int", 60), col("by", "By", "Link", 160, "User"),
		col("reason", "Reason", width=200), col("cancelled", "", width=90),
	]
