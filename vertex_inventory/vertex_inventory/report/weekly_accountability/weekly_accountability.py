# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Per team per check week: checks done, late, missed, verified by the lead, spot scans."""

import frappe
from frappe.utils import add_days, cint, now_datetime

from vertex_inventory import weekly
from vertex_inventory.report_utils import col, team_labels


def execute(filters=None):
	f = frappe._dict(filters or {})
	latest = weekly.check_week(now_datetime())
	first = add_days(latest, -7 * (max(cint(f.weeks or 8), 1) - 1))
	args = {"first": first, "team": f.team or ""}
	stats = {}
	for r in frappe.db.sql("""select week_start, team, count(*) total,
				sum(status in ('Confirmed', 'Has issues')) on_time, sum(status = 'Submitted late') late,
				sum(status = 'Missed') missed, sum(status = 'Pending') pending, sum(status = 'Has issues') issues,
				sum(lead_verified_by is not null and lead_verified_by != '') verified
			from `tabWeekly Check` where week_start >= %(first)s and (%(team)s = '' or team = %(team)s)
			group by week_start, team""", args, as_dict=True):
		stats[(str(r.week_start), r.team)] = dict(r)
	for r in frappe.db.sql("""select c.week_start, c.team, sum(r.result = 'Found') found, sum(r.result = 'Missing') missing
			from `tabStock Count Row` r join `tabStock Count` c on c.name = r.parent
			where c.count_type = 'Weekly spot' and c.docstatus = 1 and c.week_start >= %(first)s
				and (%(team)s = '' or c.team = %(team)s)
			group by c.week_start, c.team""", args, as_dict=True):
		stats.setdefault((str(r.week_start), r.team), {"week_start": r.week_start, "team": r.team}).update(
			spot_found=r.found, spot_missing=r.missing)
	labels = team_labels()
	rows = []
	for (_week, team), r in sorted(stats.items(), reverse=True):
		rows.append({**{k: cint(r.get(k)) for k in ("total", "on_time", "late", "missed", "pending", "issues", "verified",
			"spot_found", "spot_missing")}, "week_start": r["week_start"], "team": labels.get(team, team) or ""})
	return [
		col("week_start", "Week of", "Date", 100), col("team", "Team", width=150), col("total", "Checks", "Int", 70),
		col("on_time", "On time", "Int", 70), col("late", "Late", "Int", 60), col("missed", "Missed", "Int", 70),
		col("pending", "Pending", "Int", 70), col("issues", "With issues", "Int", 90), col("verified", "Lead-verified", "Int", 100),
		col("spot_found", "Spot found", "Int", 90), col("spot_missing", "Spot missing", "Int", 100),
	], rows
