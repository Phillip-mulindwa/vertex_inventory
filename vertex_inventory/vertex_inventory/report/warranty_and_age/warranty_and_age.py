# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Live assets whose warranty ends soon (default the next 60 days), with their age."""

import frappe
from frappe.utils import add_days, cint, date_diff, getdate, today

from vertex_inventory.movement_rules import ASSET
from vertex_inventory.report_utils import col
from vertex_inventory.weekly import ASSET_DEAD


def execute(filters=None):
	f = frappe._dict(filters or {})
	days = cint(f.days) if f.days not in (None, "") else 60
	where = {"status": ["not in", ASSET_DEAD], "warranty_until": ["between", [today(), add_days(today(), days)]]}
	if f.category:
		where["category"] = f.category
	rows = []
	for a in frappe.get_all(ASSET, filters=where, fields=["name", "category", "make", "model", "status", "holder",
			"supplier", "purchase_date", "creation", "warranty_until"], order_by="warranty_until"):
		since = getdate(a.purchase_date or a.creation)
		rows.append({**a, "days_left": date_diff(a.warranty_until, today()),
			"age_months": round(date_diff(today(), since) / 30.44, 1)})
	return [
		col("name", "Asset", "Link", 140, ASSET), col("category", "Category", width=110), col("model", "Model", width=120),
		col("status", "Status", width=100), col("holder", "Holder", "Link", 160, "User"),
		col("supplier", "Supplier", "Link", 140, "Inventory Supplier"), col("warranty_until", "Warranty until", "Date", 110),
		col("days_left", "Days left", "Int", 80), col("age_months", "Age (months)", "Float", 100),
	], rows
