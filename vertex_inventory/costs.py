# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""What an asset or a line has cost in UGX: its purchase price plus every submitted expense on it."""

import frappe
from frappe.utils import flt

from vertex_inventory.money import UGX, rate_for

ASSET, LINE = "Inventory Asset", "Phone Line"


def expenses_ugx(field: str, name: str) -> float:
	return flt(frappe.db.sql(
		f"select sum(amount_ugx) from `tabEquipment Expense` where docstatus = 1 and `{field}` = %s", name)[0][0])


def asset_price_ugx(doc) -> float:
	price = flt(doc.get("purchase_price"))
	if not price:
		return 0.0
	return flt(price * rate_for(doc.get("currency") or UGX, doc.get("purchase_date") or doc.get("creation")), 2)


def asset_total(doc) -> float:
	return flt(asset_price_ugx(doc) + (expenses_ugx("asset", doc.name) if doc.name else 0), 2)


def line_total(doc) -> float:
	return flt(flt(doc.get("purchase_price")) + (expenses_ugx("line", doc.name) if doc.name else 0), 2)


def refresh(asset: str | None = None, line: str | None = None):
	"""Recalculate after an expense is submitted or cancelled (no other field changes)."""
	if asset and frappe.db.exists(ASSET, asset):
		frappe.db.set_value(ASSET, asset, "total_cost_ugx", asset_total(frappe.get_doc(ASSET, asset)),
			update_modified=False)
	if line and frappe.db.exists(LINE, line):
		frappe.db.set_value(LINE, line, "total_cost_ugx", line_total(frappe.get_doc(LINE, line)),
			update_modified=False)
