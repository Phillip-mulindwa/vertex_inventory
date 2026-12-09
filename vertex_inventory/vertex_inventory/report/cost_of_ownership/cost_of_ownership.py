# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""What each asset has cost: purchase plus every submitted expense, and per month owned."""

import frappe
from frappe.utils import date_diff, flt, getdate, today

from vertex_inventory.movement_rules import ASSET
from vertex_inventory.report_utils import col, money_only, team_labels, ugx


def execute(filters=None):
	money_only()
	f = frappe._dict(filters or {})
	where = {k: f[k] for k in ("category", "team") if f.get(k)}
	spent = {}
	for r in frappe.db.sql("""select asset, expense_type = 'Repair' as repair, sum(amount_ugx) as total
			from `tabEquipment Expense` where docstatus = 1 and asset is not null and asset != ''
			group by asset, expense_type = 'Repair'""", as_dict=True):
		spent.setdefault(r.asset, [0, 0])[0 if r.repair else 1] += flt(r.total)
	labels = team_labels()
	rows = []
	for a in frappe.get_all(ASSET, filters=where, fields=["name", "category", "status", "team", "purchase_date",
			"creation", "total_cost_ugx"], order_by="total_cost_ugx desc"):
		repairs, other = spent.get(a.name, [0, 0])
		since = getdate(a.purchase_date or a.creation)
		months = max(date_diff(today(), since) / 30.44, 1)
		rows.append({"asset": a.name, "category": a.category, "status": a.status, "team": labels.get(a.team, a.team),
			"since": since, "months": round(months, 1), "purchase_ugx": flt(a.total_cost_ugx) - repairs - other,
			"repairs_ugx": repairs, "other_ugx": other, "total_ugx": flt(a.total_cost_ugx),
			"per_month_ugx": flt(a.total_cost_ugx) / months, "ugx_currency": "UGX"})
	return [
		col("asset", "Asset", "Link", 140, ASSET), col("category", "Category", width=110), col("status", "Status", width=100),
		col("team", "Team", width=130), col("since", "Owned since", "Date", 100), col("months", "Months", "Float", 80),
		ugx("purchase_ugx", "Purchase"), ugx("repairs_ugx", "Repairs"), ugx("other_ugx", "Other expenses"),
		ugx("total_ugx", "Total"), ugx("per_month_ugx", "Per month"),
	], rows
