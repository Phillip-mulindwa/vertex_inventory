# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Who sees which assets and lines.

Inventory Manager, Approver and Clerk see every record (their DocType permissions decide the
rest). Everyone else sees only what they hold, and an Inventory Team Lead also sees their team's
records. A user's team is vertex_outreach's team_of_user(), used as-is; no team, no team records."""

import frappe

from vertex_outreach.vertex_outreach.doctype.team.team import team_of_user

MANAGER = "Inventory Manager"
APPROVER = "Inventory Approver"
CLERK = "Inventory Clerk"
TEAM_LEAD = "Inventory Team Lead"
ROLES = (MANAGER, APPROVER, CLERK, TEAM_LEAD)
SEE_ALL = (MANAGER, APPROVER, CLERK)


def sees_all(user: str) -> bool:
	return user == "Administrator" or not set(SEE_ALL).isdisjoint(frappe.get_roles(user))


def lead_team(user: str) -> str | None:
	if TEAM_LEAD not in frappe.get_roles(user):
		return None
	return team_of_user(user)


def _conditions(doctype: str, user: str | None) -> str:
	user = user or frappe.session.user
	if sees_all(user):
		return ""
	table = f"`tab{doctype}`"
	conds = [f"{table}.`holder` = {frappe.db.escape(user)}"]
	if team := lead_team(user):
		conds.append(f"{table}.`team` = {frappe.db.escape(team)}")
	return "(" + " or ".join(conds) + ")"


def _allowed(doc, user: str | None) -> bool:
	user = user or frappe.session.user
	if sees_all(user):
		return True
	if doc.get("holder") and doc.get("holder") == user:
		return True
	team = lead_team(user)
	return bool(team and doc.get("team") == team)


def asset_conditions(user=None, doctype=None):
	return _conditions("Inventory Asset", user)


def line_conditions(user=None, doctype=None):
	return _conditions("Phone Line", user)


def asset_permission(doc, ptype=None, user=None, debug=False):
	return _allowed(doc, user)


def line_permission(doc, ptype=None, user=None, debug=False):
	return _allowed(doc, user)
