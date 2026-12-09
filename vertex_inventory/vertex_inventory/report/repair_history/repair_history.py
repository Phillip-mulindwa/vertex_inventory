# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Repair jobs in the period; assets repaired more than twice in six months are flagged."""

import frappe
from frappe import _
from frappe.utils import add_days, add_months, date_diff, getdate, today

from vertex_inventory.report_utils import col


def execute(filters=None):
	f = frappe._dict(filters or {})
	end = add_days(f.to_date, 1) if f.to_date else "2100-01-01"
	jobs = frappe.get_all("Repair Job", filters=[["creation", ">=", f.from_date or "2000-01-01"], ["creation", "<", end]],
		fields=["name", "asset", "repairer", "fault", "status", "outcome", "sent_on",
		"returned_on", "creation"], order_by="creation")
	all_jobs = frappe.get_all("Repair Job", fields=["name", "asset", "sent_on", "creation"])
	rows = []
	for j in jobs:
		day = getdate(j.sent_on or j.creation)
		recent = sum(1 for o in all_jobs if o.asset == j.asset and o.creation <= j.creation
			and add_months(day, -6) <= getdate(o.sent_on or o.creation) <= day)  # this job and the six months before
		rows.append({**j, "days_out": date_diff(j.returned_on or today(), j.sent_on) if j.sent_on else None,
			"in_six_months": recent, "flag": _("More than 2 repairs in 6 months") if recent > 2 else ""})
	return [
		col("name", "Job", "Link", 120, "Repair Job"), col("asset", "Asset", "Link", 130, "Inventory Asset"),
		col("repairer", "Repairer", "Link", 140, "Inventory Supplier"), col("fault", "Fault", width=180),
		col("status", "Status", width=90), col("outcome", "Outcome", width=100), col("sent_on", "Sent", "Date", 100),
		col("returned_on", "Back", "Date", 100), col("days_out", "Days out", "Int", 80),
		col("in_six_months", "Repairs in 6 months", "Int", 130), col("flag", "Flag", width=200),
	], rows
