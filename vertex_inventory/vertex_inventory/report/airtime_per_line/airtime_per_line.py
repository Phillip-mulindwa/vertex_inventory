# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Airtime and data per line per month (UGX); spending on lines that are not live is flagged."""

import frappe
from frappe import _
from frappe.utils import flt

from vertex_inventory.report_utils import col, money_only, team_labels, ugx

NOT_LIVE = ("Off", "Disconnected", "Lost", "Retired")


def execute(filters=None):
	money_only()
	f = frappe._dict(filters or {})
	args = {"start": f.from_date or "2000-01-01", "end": f.to_date or "2100-01-01", "team": f.team or ""}
	data = frappe.db.sql("""
		select e.line, date_format(e.expense_date, '%%Y-%%m') as month, l.status, l.team, l.holder,
			sum(e.expense_type = 'Airtime') as top_ups,
			sum(case when e.expense_type = 'Airtime' then e.amount_ugx else 0 end) as airtime_ugx,
			sum(case when e.expense_type = 'Data bundle' then e.amount_ugx else 0 end) as data_ugx
		from `tabEquipment Expense` e join `tabPhone Line` l on l.name = e.line
		where e.docstatus = 1 and e.expense_type in ('Airtime', 'Data bundle')
			and e.expense_date between %(start)s and %(end)s and (%(team)s = '' or l.team = %(team)s)
		group by e.line, month order by month, e.line""", args, as_dict=True)
	labels = team_labels()
	rows = [{**r, "team": labels.get(r.team, r.team), "airtime_ugx": flt(r.airtime_ugx), "data_ugx": flt(r.data_ugx),
		"total_ugx": flt(r.airtime_ugx) + flt(r.data_ugx), "ugx_currency": "UGX",
		"flag": _("Spend on a line that is {0}").format(_(r.status)) if r.status in NOT_LIVE else ""} for r in data]
	return [
		col("month", "Month", width=90), col("line", "Line", "Link", 140, "Phone Line"), col("status", "Status now", width=100),
		col("team", "Team", width=130), col("holder", "Holder", "Link", 160, "User"), col("top_ups", "Top-ups", "Int", 70),
		ugx("airtime_ugx", "Airtime"), ugx("data_ugx", "Data"), ugx("total_ugx", "Total"), col("flag", "Flag", width=220),
	], rows
