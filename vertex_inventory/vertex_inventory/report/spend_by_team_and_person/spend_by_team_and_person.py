# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Expenses per team and person (the team/person recorded on each expense), in UGX."""

import frappe
from frappe.utils import flt

from vertex_inventory.report_utils import col, money_only, names, team_labels, ugx


def execute(filters=None):
	money_only()
	f = frappe._dict(filters or {})
	args = {"start": f.from_date or "2000-01-01", "end": f.to_date or "2100-01-01", "team": f.team or ""}
	data = frappe.db.sql("""
		select team, for_user, expense_type, count(*) as expenses, sum(amount_ugx) as amount_ugx
		from `tabEquipment Expense` where docstatus = 1 and expense_date between %(start)s and %(end)s
			and (%(team)s = '' or team = %(team)s)
		group by team, for_user, expense_type order by team, for_user, expense_type""", args, as_dict=True)
	labels, full = team_labels(), names(r.for_user for r in data)
	rows = [{"team": labels.get(r.team, r.team) or "", "person": r.for_user, "name": full.get(r.for_user, ""),
		"expense_type": r.expense_type, "expenses": r.expenses, "amount_ugx": flt(r.amount_ugx), "ugx_currency": "UGX"}
		for r in data]
	return [col("team", "Team", width=150), col("person", "Person", "Link", 180, "User"), col("name", "Name", width=140),
		col("expense_type", "Type", width=120), col("expenses", "Count", "Int", 70), ugx("amount_ugx", "Amount (UGX)", 150)], rows
