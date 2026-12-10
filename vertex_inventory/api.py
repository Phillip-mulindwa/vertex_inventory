# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Read-only API for other Vertex screens (the Operations dashboard)."""

import frappe
from frappe import _

from vertex_inventory.movement_engine import has_any_role
from vertex_inventory.permissions import APPROVER, MANAGER, lead_team

CACHE_PREFIX = "vxi_dash::"
CACHE_SECONDS = 60


GENERATION = "vxi_dash_generation"


def clear_cache(*_args, **_kwargs):
	"""Called on every movement submit / cancel: the next dashboard read is fresh. Bumps a generation
	number that is part of every cache key (cheap; old entries simply expire after 60 seconds)."""
	frappe.cache.set_value(GENERATION, frappe.generate_hash(length=8))


@frappe.whitelist()
def dashboard_summary():
	"""Gadget totals per category (with people / office-store / missing), the missing-right-now list
	(person, item, reason, since), blocked / at-risk line counts and blocks per team.

	Overview rules: Inventory Manager / Approver see everything; an Inventory Team Lead sees their own
	team; everyone else is refused. Cached for 60 seconds, cleared by any movement."""
	user = frappe.session.user
	if user == "Administrator" or has_any_role(user, MANAGER, APPROVER):
		team = None
	elif team := lead_team(user):
		pass
	else:
		frappe.throw(_("Only inventory managers, approvers and team leads see the inventory summary."),
			frappe.PermissionError)
	key = f"{CACHE_PREFIX}{frappe.cache.get_value(GENERATION) or 0}:{team or 'all'}"
	if (cached := frappe.cache.get_value(key)) is not None:
		return cached
	data = build(team)
	frappe.cache.set_value(key, data, expires_in_sec=CACHE_SECONDS)
	return data


def build(team: str | None = None) -> dict:
	from vertex_inventory import insights
	from vertex_inventory.devices import Picture

	p = Picture()
	missing = insights.missing_list(p)
	if team:
		from vertex_outreach.vertex_outreach.doctype.team.team import members, pair

		people = set(members(team)) | set(pair(team))
		missing = [m for m in missing if m["person"] in people]
		lines = [l for l in p.lines.values() if p.person(l) in people or (l.holder_type == "Team" and l.team == team)]
	else:
		lines = list(p.lines.values())
	return {
		"team": team,
		"gadgets": insights.tiles(p, missing, team=team),
		"missing": [{"person": m["person_name"], "item": m["item"], "item_type": m["item_type"], "reason": m["text"],
			"since": m["since"]} for m in missing],
		"lines": {"blocked": sum(l.status == "Blocked" for l in lines), "at_risk": sum(l.status == "At risk" for l in lines),
			"total": len(lines)},
		"block_rate": insights.block_rate(p, team_filter=team),
	}
