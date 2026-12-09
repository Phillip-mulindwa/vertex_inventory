# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Who is short of their kit, per team (Member kit / Lead kit in Inventory Settings)."""

import frappe

from vertex_inventory.report_utils import col
from vertex_inventory.screens import kit_rows, team_label


def execute(filters=None):
	f = frappe._dict(filters or {})
	teams = [f.team] if f.team else frappe.get_all("Team", filters={"active": 1}, pluck="name", order_by="name")
	rows = []
	for team in teams:
		for m in kit_rows(team):
			for category, short in sorted(m["gaps"].items()):
				rows.append({"team": team_label(team), "user": m["user"], "name": m["name"], "kit": m["kit"],
					"category": category, "want": m["want"][category], "held": m["held"].get(category, 0), "short": short})
	return [
		col("team", "Team", width=150), col("user", "Member", "Link", 180, "User"), col("name", "Name", width=140),
		col("kit", "Kit", "Link", 130, "Kit Template"), col("category", "Category", "Link", 120, "Inventory Category"),
		col("want", "Kit", "Int", 60), col("held", "Holds", "Int", 70), col("short", "Short", "Int", 70),
	], rows
