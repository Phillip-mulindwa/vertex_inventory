# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Money out per month: purchases by category and expenses by type, in UGX."""

import frappe
from frappe.utils import flt

from vertex_inventory.report_utils import col, money_only, ugx


def execute(filters=None):
	money_only()
	f = frappe._dict(filters or {})
	args = {"start": f.from_date or "2000-01-01", "end": f.to_date or "2100-01-01"}
	rows = [dict(r, kind="Purchase") for r in frappe.db.sql("""
		select date_format(p.purchase_date, '%%Y-%%m') as month,
			coalesce(nullif(l.category, ''), b.category, l.item_kind) as category,
			sum(l.amount * p.total_ugx / nullif(p.total, 0)) as amount_ugx
		from `tabEquipment Purchase Line` l
		join `tabEquipment Purchase` p on p.name = l.parent and l.parenttype = 'Equipment Purchase'
		left join `tabBulk Item` b on b.name = l.bulk_item
		where p.docstatus = 1 and p.purchase_date between %(start)s and %(end)s
		group by month, category""", args, as_dict=True)]
	rows += [dict(r, kind="Expense") for r in frappe.db.sql("""
		select date_format(expense_date, '%%Y-%%m') as month, expense_type as category, sum(amount_ugx) as amount_ugx
		from `tabEquipment Expense` where docstatus = 1 and expense_date between %(start)s and %(end)s
		group by month, expense_type""", args, as_dict=True)]
	rows.sort(key=lambda r: (r["month"], r["kind"], r["category"] or ""))
	for r in rows:
		r["amount_ugx"], r["ugx_currency"] = flt(r["amount_ugx"]), "UGX"
	months = sorted({r["month"] for r in rows})
	chart = {"data": {"labels": months, "datasets": [{"name": kind, "values": [sum(r["amount_ugx"] for r in rows
		if r["month"] == m and r["kind"] == kind) for m in months]} for kind in ("Purchase", "Expense")]},
		"type": "bar", "barOptions": {"stacked": 1}}
	return [col("month", "Month", width=90), col("kind", "Kind", width=90), col("category", "Category / type", width=160),
		ugx("amount_ugx", "Amount (UGX)", 150)], rows, None, chart
