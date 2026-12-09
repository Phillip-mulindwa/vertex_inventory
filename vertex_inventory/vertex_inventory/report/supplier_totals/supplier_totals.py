# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Per supplier: purchases, expenses and repair jobs in the period (UGX)."""

import frappe
from frappe.utils import flt

from vertex_inventory.report_utils import col, money_only, ugx


def execute(filters=None):
	money_only()
	f = frappe._dict(filters or {})
	args = {"start": f.from_date or "2000-01-01", "end": f.to_date or "2100-01-01"}
	out = {}

	def add(supplier, **values):
		row = out.setdefault(supplier, {"supplier": supplier, "purchases": 0, "purchases_ugx": 0, "expenses": 0,
			"expenses_ugx": 0, "repairs": 0, "ugx_currency": "UGX"})
		for k, v in values.items():
			row[k] += flt(v)

	for r in frappe.db.sql("""select supplier, count(*) n, sum(total_ugx) t from `tabEquipment Purchase`
			where docstatus = 1 and purchase_date between %(start)s and %(end)s group by supplier""", args, as_dict=True):
		add(r.supplier, purchases=r.n, purchases_ugx=r.t)
	for r in frappe.db.sql("""select supplier, count(*) n, sum(amount_ugx) t from `tabEquipment Expense`
			where docstatus = 1 and supplier is not null and supplier != '' and expense_date between %(start)s and %(end)s
			group by supplier""", args, as_dict=True):
		add(r.supplier, expenses=r.n, expenses_ugx=r.t)
	for r in frappe.db.sql("""select repairer, count(*) n from `tabRepair Job`
			where date(creation) between %(start)s and %(end)s group by repairer""", args, as_dict=True):
		add(r.repairer, repairs=r.n)
	rows = sorted(out.values(), key=lambda r: -(r["purchases_ugx"] + r["expenses_ugx"]))
	for r in rows:
		r["total_ugx"] = r["purchases_ugx"] + r["expenses_ugx"]
	return [
		col("supplier", "Supplier", "Link", 180, "Inventory Supplier"), col("purchases", "Purchases", "Int", 90),
		ugx("purchases_ugx", "Purchases (UGX)", 150), col("expenses", "Expenses", "Int", 90),
		ugx("expenses_ugx", "Expenses (UGX)", 150), col("repairs", "Repair jobs", "Int", 100), ugx("total_ugx", "Total (UGX)", 150),
	], rows
